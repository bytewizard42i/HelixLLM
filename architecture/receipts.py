"""Ed25519-signed stage receipts and manifest binding (ADR-004 / ADR-010).

Each stage receipt commits to:
  (job_id, attempt_id, model_id, stage_begin, stage_end,
   prior_receipt, input_hash, output_hash, worker_id)

Verification rejects tampered fields, wrong signing keys, mismatched model
manifests, and broken prior_receipt links.
"""
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

RECEIPT_SCHEMA = "helixllm:stage-receipt:v1"
GENESIS_PRIOR = "0" * 64


def canonical_digest(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def _canonical_bytes(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


@dataclass(frozen=True)
class StageReceipt:
    schema: str
    job_id: str
    attempt_id: str
    model_id: str
    stage_begin: int
    stage_end: int
    prior_receipt: str
    input_hash: str
    output_hash: str
    worker_id: str
    public_key_hex: str
    signature_hex: str

    def body(self) -> dict:
        data = asdict(self)
        data.pop("public_key_hex")
        data.pop("signature_hex")
        return data

    def receipt_hash(self) -> str:
        return hashlib.sha256(_canonical_bytes(self.body())).hexdigest()


def sign_receipt(
    private_key: Ed25519PrivateKey,
    *,
    job_id: str,
    attempt_id: str,
    model_id: str,
    stage_begin: int,
    stage_end: int,
    prior_receipt: str,
    input_hash: str,
    output_hash: str,
    worker_id: str,
) -> StageReceipt:
    if not (0 <= stage_begin < stage_end):
        raise ValueError("Invalid stage range")
    body = {
        "schema": RECEIPT_SCHEMA,
        "job_id": job_id,
        "attempt_id": attempt_id,
        "model_id": model_id,
        "stage_begin": stage_begin,
        "stage_end": stage_end,
        "prior_receipt": prior_receipt,
        "input_hash": input_hash,
        "output_hash": output_hash,
        "worker_id": worker_id,
    }
    signature = private_key.sign(_canonical_bytes(body))
    pub_hex = private_key.public_key().public_bytes_raw().hex()
    return StageReceipt(
        **body,
        public_key_hex=pub_hex,
        signature_hex=signature.hex(),
    )


def verify_receipt(
    receipt: StageReceipt,
    *,
    expected_model_id: str,
    expected_public_key_hex: str | None = None,
) -> bool:
    if receipt.schema != RECEIPT_SCHEMA or receipt.model_id != expected_model_id:
        return False
    if expected_public_key_hex is not None and receipt.public_key_hex != expected_public_key_hex:
        return False
    try:
        pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(receipt.public_key_hex))
        pub.verify(bytes.fromhex(receipt.signature_hex), _canonical_bytes(receipt.body()))
        return True
    except (InvalidSignature, ValueError):
        return False


def verify_chain(
    receipts: list[StageReceipt],
    *,
    expected_model_id: str,
    expected_layers: int,
    trusted_keys: dict[str, str],
) -> bool:
    """Verify contiguous stage coverage, signatures, manifest match, and hash links."""
    if not receipts:
        return False
    prior = GENESIS_PRIOR
    cursor = 0
    for r in receipts:
        key = trusted_keys.get(r.worker_id)
        if key is None or not verify_receipt(r, expected_model_id=expected_model_id, expected_public_key_hex=key):
            return False
        if r.prior_receipt != prior or r.stage_begin != cursor:
            return False
        prior = r.receipt_hash()
        cursor = r.stage_end
    return cursor == expected_layers
