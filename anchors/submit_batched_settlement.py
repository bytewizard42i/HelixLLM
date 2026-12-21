#!/usr/bin/env python3
"""Build, sign, submit, and verify one batched Cardano Preprod settlement tx (ADR-012).

Reads Sparkle's verified 4-host audit sheet (experiments/evidence/sparkle-telemetry-audit.json)
and distributes exact lovelace payouts (1 unit = 10,000 lovelace = 0.01 tADA) to
5 deterministic, recoverable TestTown role addresses (keys saved owner-only 0600
outside Git), returning all unspent budget + change to Adele.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

from pycardano import (
    Address,
    AlonzoMetadata,
    AuxiliaryData,
    Metadata,
    Network,
    PaymentSigningKey,
    PaymentVerificationKey,
    Transaction,
    TransactionBody,
    TransactionInput,
    TransactionOutput,
    TransactionWitnessSet,
    Value,
    VerificationKeyWitness,
)
from pycardano.transaction import MultiAsset

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cardano_anchor  # noqa: E402
import submit_preprod_anchor as sp  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
AUDIT_PATH = ROOT / "experiments/evidence/sparkle-telemetry-audit.json"
ROLE_DIR = Path.home() / ".local/share/testtown/wallets/cardano-preprod/helixllm-settlement"
EVIDENCE_PATH = ROOT / "anchors/batched-settlement-evidence.json"
LOVELACE_PER_UNIT = 10_000  # 0.01 tADA per unit; ensures every output clears min-ADA.
LABEL = cardano_anchor.DEFAULT_LABEL


def load_or_create_role_address(role: str) -> str:
    ROLE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    skey_path = ROLE_DIR / f"{role}.skey"
    vkey_path = ROLE_DIR / f"{role}.vkey"
    if not skey_path.exists():
        skey = PaymentSigningKey.generate()
        vkey = PaymentVerificationKey.from_signing_key(skey)
        skey.save(str(skey_path))
        vkey.save(str(vkey_path))
        os.chmod(skey_path, 0o600)
        os.chmod(vkey_path, 0o600)
    else:
        vkey = PaymentVerificationKey.load(str(vkey_path))
    return str(Address(vkey.hash(), network=Network.TESTNET))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--submit", action="store_true")
    args = parser.parse_args()

    audit = json.loads(AUDIT_PATH.read_text())
    assert audit["reconciled"] is True
    audit_sha = hashlib.file_digest(AUDIT_PATH.open("rb"), "sha256").hexdigest()
    payouts_units: dict[str, int] = audit["payouts_units"]

    role_addresses = {role: load_or_create_role_address(role) for role in sorted(payouts_units)}
    env = sp.load_env(sp.DEFAULT_ENV)
    skey = PaymentSigningKey.load(env["CARDANO_PAYMENT_SIGNING_KEY_FILE"])
    vkey = PaymentVerificationKey.load(env["CARDANO_PAYMENT_VERIFICATION_KEY_FILE"])
    adele_addr = Address(vkey.hash(), network=Network.TESTNET)
    assert str(adele_addr) == env["CARDANO_PREPROD_ADDRESS"]

    tip = sp.koios_get("tip")[0]
    params = sp.koios_get(f"epoch_params?epoch_no=eq.{int(tip['epoch_no'])}")[0]
    min_fee_a, min_fee_b = int(params["min_fee_a"]), int(params["min_fee_b"])
    ttl = int(tip["abs_slot"]) + 3600

    utxos = sp.koios_post_json("address_utxos", {"_addresses": [str(adele_addr)]})
    utxo = max((u for u in utxos if not u.get("is_spent") and not u.get("asset_list")), key=lambda u: int(u["value"]))
    input_lovelace = int(utxo["value"])
    tx_in = TransactionInput.from_primitive([utxo["tx_hash"], int(utxo["tx_index"])])

    payout_outputs = []
    payout_total = 0
    for role in sorted(payouts_units):
        lovelace = payouts_units[role] * LOVELACE_PER_UNIT
        assert lovelace >= 1_500_000, f"Output for {role} below min-ADA: {lovelace}"
        payout_outputs.append(TransactionOutput(Address.from_primitive(role_addresses[role]), Value(lovelace, MultiAsset())))
        payout_total += lovelace

    meta_body = {
        "schema": "helixllm:settlement:v1",
        "network": "preprod",
        "audit_sha256": audit_sha,
        "jobs_accepted": audit["jobs_accepted"],
        "total_charged_units": audit["total_charged_units"],
        "total_refund_units": audit["total_refund_units"],
        "lovelace_per_unit": LOVELACE_PER_UNIT,
    }
    aux_data = AuxiliaryData(AlonzoMetadata(metadata=Metadata({LABEL: meta_body})))
    aux_hash = aux_data.hash()

    fee = 250_000
    for _ in range(3):
        change = input_lovelace - payout_total - fee
        assert change >= 1_500_000, f"Insufficient change: {change}"
        body = TransactionBody(
            inputs=[tx_in],
            outputs=[*payout_outputs, TransactionOutput(adele_addr, Value(change, MultiAsset()))],
            fee=fee,
            ttl=ttl,
            auxiliary_data_hash=aux_hash,
        )
        tx = Transaction(
            body,
            TransactionWitnessSet(vkey_witnesses=[VerificationKeyWitness(vkey, skey.sign(body.hash()))]),
            auxiliary_data=aux_data,
        )
        exact_fee = min_fee_a * len(tx.to_cbor()) + min_fee_b
        if exact_fee <= fee and abs(fee - exact_fee) < 50:
            break
        fee = exact_fee + 200

    summary = {
        "stage": "TestWired",
        "evidence_label": "REALDEAL_TEST",
        "network": "cardano-preprod",
        "tx_id": tx.id.payload.hex(),
        "input": f"{utxo['tx_hash']}#{utxo['tx_index']}",
        "input_lovelace": input_lovelace,
        "fee_lovelace": tx.transaction_body.fee,
        "payout_total_lovelace": payout_total,
        "change_lovelace": tx.transaction_body.outputs[-1].amount.coin,
        "audit_sha256": audit_sha,
        "outputs": [
            {"role": role, "address": role_addresses[role], "units": payouts_units[role], "lovelace": payouts_units[role] * LOVELACE_PER_UNIT}
            for role in sorted(payouts_units)
        ],
    }
    print(json.dumps(summary, indent=2))
    if not args.submit:
        print("DRY_RUN_ONLY")
        return 0

    submitted = sp.koios_submit_cbor(tx.to_cbor())
    print(f"SUBMITTED_SETTLEMENT_TX={submitted}")
    summary["tx_id"] = submitted
    EVIDENCE_PATH.write_text(json.dumps(summary, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
