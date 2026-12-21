#!/usr/bin/env python3
"""Build, dry-run, sign, and submit a fee-only M1 metadata anchor on Cardano Preprod.

Uses free Koios Preprod (https://preprod.koios.rest/api/v1) for protocol params,
UTxO reads, and submission — no API key or Blockfrost token required.
Dry-run is the default; pass --submit to broadcast once.
"""
import argparse
import json
from pathlib import Path
import sys
import urllib.request

from pycardano import (
    Address,
    AuxiliaryData,
    AlonzoMetadata,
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

import cardano_anchor

KOIOS = cardano_anchor.KOIOS_PREPROD
DEFAULT_ENV = Path(__file__).resolve().parent.parent / ".env.preprod"


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for line in path.read_text().splitlines():
        s = line.strip()
        if s and not s.startswith("#") and "=" in s:
            k, _, v = s.partition("=")
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def koios_get(endpoint: str):
    req = urllib.request.Request(f"{KOIOS}/{endpoint}", headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def koios_post_json(endpoint: str, body: dict):
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        f"{KOIOS}/{endpoint}",
        data=data,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def koios_submit_cbor(cbor_bytes: bytes) -> str:
    req = urllib.request.Request(
        f"{KOIOS}/submittx",
        data=cbor_bytes,
        headers={"Content-Type": "application/cbor"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8").strip().strip('"')


def build_signed_anchor_tx(
    report_path: Path,
    run_id: str,
    label: int,
    env_path: Path,
) -> tuple[Transaction, dict]:
    env = load_env(env_path)
    skey = PaymentSigningKey.load(env["CARDANO_PAYMENT_SIGNING_KEY_FILE"])
    vkey = PaymentVerificationKey.load(env["CARDANO_PAYMENT_VERIFICATION_KEY_FILE"])
    derived_addr = Address(vkey.hash(), network=Network.TESTNET)
    expected_addr = env["CARDANO_PREPROD_ADDRESS"]
    if str(derived_addr) != expected_addr:
        raise ValueError(f"Derived address {derived_addr} != configured {expected_addr}")

    tip = koios_get("tip")[0]
    epoch_no = int(tip["epoch_no"])
    params = koios_get(f"epoch_params?epoch_no=eq.{epoch_no}")[0]
    min_fee_a = int(params["min_fee_a"])
    min_fee_b = int(params["min_fee_b"])
    ttl = int(tip["abs_slot"]) + 3600

    utxos = koios_post_json("address_utxos", {"_addresses": [expected_addr]})
    ada_only = [u for u in utxos if not u.get("is_spent") and not u.get("asset_list")]
    if not ada_only:
        raise RuntimeError("No spendable ADA-only UTxO available for Adele on Preprod")
    utxo = max(ada_only, key=lambda u: int(u["value"]))
    input_lovelace = int(utxo["value"])
    tx_in = TransactionInput.from_primitive([utxo["tx_hash"], int(utxo["tx_index"])])

    raw_meta = cardano_anchor.build_metadata(report_path, run_id, label)
    aux_data = AuxiliaryData(AlonzoMetadata(metadata=Metadata({label: raw_meta[str(label)]})))
    aux_hash = aux_data.hash()

    # Two-pass fee calculation: estimate with placeholder fee, then rebuild exact.
    fee = 200_000
    for _ in range(3):
        change = input_lovelace - fee
        if change < 1_500_000:
            raise RuntimeError(f"Insufficient UTxO lovelace ({input_lovelace}) after fee {fee}")
        body = TransactionBody(
            inputs=[tx_in],
            outputs=[TransactionOutput(derived_addr, Value(change, MultiAsset()))],
            fee=fee,
            ttl=ttl,
            auxiliary_data_hash=aux_hash,
        )
        sig = skey.sign(body.hash())
        tx = Transaction(
            body,
            TransactionWitnessSet(vkey_witnesses=[VerificationKeyWitness(vkey, sig)]),
            auxiliary_data=aux_data,
        )
        exact_fee = min_fee_a * len(tx.to_cbor()) + min_fee_b
        if exact_fee <= fee and abs(fee - exact_fee) < 50:
            break
        fee = exact_fee + 200

    # Safety assertions: single input, single change output back to Adele, no mint/certs.
    assert len(tx.transaction_body.outputs) == 1
    assert tx.transaction_body.outputs[0].address == derived_addr
    assert tx.transaction_body.mint is None
    assert tx.transaction_body.certificates is None

    summary = {
        "network": "preprod",
        "tx_id": tx.id.payload.hex(),
        "input": f"{utxo['tx_hash']}#{utxo['tx_index']}",
        "input_lovelace": input_lovelace,
        "fee_lovelace": tx.transaction_body.fee,
        "change_lovelace": tx.transaction_body.outputs[0].amount.coin,
        "change_address": str(derived_addr),
        "ttl": ttl,
        "cbor_bytes": len(tx.to_cbor()),
        "metadata": raw_meta,
    }
    return tx, summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--label", type=int, default=cardano_anchor.DEFAULT_LABEL)
    parser.add_argument("--env-file", type=Path, default=DEFAULT_ENV)
    parser.add_argument("--submit", action="store_true", help="Broadcast signed tx to Koios Preprod")
    args = parser.parse_args()

    tx, summary = build_signed_anchor_tx(args.report, args.run_id, args.label, args.env_file)
    print(json.dumps(summary, indent=2))
    if not args.submit:
        print("DRY_RUN_ONLY (pass --submit to broadcast)")
        return 0
    submitted_id = koios_submit_cbor(tx.to_cbor())
    print(f"SUBMITTED_TX_ID={submitted_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
