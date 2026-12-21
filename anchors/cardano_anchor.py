#!/usr/bin/env python3
"""Encode and independently verify HelixLLM report anchors on Cardano Preprod.

Uses free Koios Preprod (https://preprod.koios.rest/api/v1) for read-back —
no API key or paid provider required.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import urllib.request

KOIOS_PREPROD = "https://preprod.koios.rest/api/v1"
DEFAULT_LABEL = 16777  # Non-CIP-0190 label; structured JSON metadata payload.
SCHEMA = "helixllm:anchor:v1"
MAX_CHUNK_BYTES = 64
EXPECTED_KEYS = frozenset({"schema", "network", "run_id", "sha256"})


def file_sha256(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def is_lower_hex64(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(c in "0123456789abcdef" for c in value)
    )


def chunk_text(text: str, limit: int = MAX_CHUNK_BYTES) -> list[str]:
    """Split text on UTF-8 character boundaries into nonempty chunks <= limit bytes."""
    if not text:
        raise ValueError("text must be non-empty")
    if limit < 4:
        raise ValueError("limit must be at least 4 bytes for valid UTF-8 characters")
    chunks: list[str] = []
    current = ""
    current_bytes = 0
    for ch in text:
        size = len(ch.encode("utf-8"))
        if current_bytes + size > limit:
            chunks.append(current)
            current = ch
            current_bytes = size
        else:
            current += ch
            current_bytes += size
    if current:
        chunks.append(current)
    return chunks


def _valid_chunks(value: object, limit: int = MAX_CHUNK_BYTES) -> bool:
    if not isinstance(value, list) or not value:
        return False
    for item in value:
        if not isinstance(item, str):
            return False
        size = len(item.encode("utf-8"))
        if size == 0 or size > limit:
            return False
    return True


def build_metadata(report_path: Path, run_id: str, label: int = DEFAULT_LABEL) -> dict:
    """Build a Cardano transaction metadata object for a frozen public report."""
    cleaned = run_id.strip() if isinstance(run_id, str) else ""
    if not cleaned:
        raise ValueError("run_id must be non-empty")
    digest = file_sha256(report_path)
    return {
        str(label): {
            "schema": SCHEMA,
            "network": "preprod",
            "run_id": chunk_text(cleaned),
            "sha256": digest,
        }
    }


def verify_metadata(metadata: object, report_path: Path, run_id: str, label: int = DEFAULT_LABEL) -> bool:
    """Return True iff metadata strictly matches the exact schema, digest, and run_id."""
    if not isinstance(metadata, dict):
        return False
    label_key = str(label)
    if set(metadata.keys()) != {label_key}:
        return False
    entry = metadata.get(label_key)
    if not isinstance(entry, dict) or frozenset(entry.keys()) != EXPECTED_KEYS:
        return False
    if entry.get("schema") != SCHEMA or entry.get("network") != "preprod":
        return False
    if not is_lower_hex64(entry.get("sha256")):
        return False
    chunks = entry.get("run_id")
    if not _valid_chunks(chunks):
        return False
    expected_digest = file_sha256(report_path)
    recorded_run_id = "".join(chunks)
    return recorded_run_id == run_id.strip() and entry["sha256"] == expected_digest


def fetch_koios_metadata(tx_hash: str) -> dict:
    """Read confirmed transaction metadata from free Koios Preprod."""
    if not isinstance(tx_hash, str) or len(tx_hash) != 64 or any(c not in "0123456789abcdefABCDEF" for c in tx_hash):
        raise ValueError("tx_hash must be a 64-character hex string")
    expected = tx_hash.lower()
    payload = json.dumps({"_tx_hashes": [expected]}).encode("utf-8")
    req = urllib.request.Request(
        f"{KOIOS_PREPROD}/tx_metadata",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        rows = json.loads(resp.read().decode("utf-8"))
    if not isinstance(rows, list):
        raise ValueError("Malformed Koios response: expected a list")
    if not rows:
        raise LookupError(f"Transaction {expected} not found on Koios Preprod (may still be pending)")
    if len(rows) != 1 or not isinstance(rows[0], dict):
        raise ValueError(f"Ambiguous or malformed Koios rows for {expected}")
    row_hash = rows[0].get("tx_hash")
    if row_hash is not None and (not isinstance(row_hash, str) or row_hash.lower() != expected):
        raise ValueError(f"Koios returned mismatched tx_hash: {row_hash!r}")
    metadata = rows[0].get("metadata")
    if not isinstance(metadata, dict):
        raise ValueError(f"Transaction {expected} contains no metadata object")
    return metadata


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    enc = sub.add_parser("encode", help="Print Cardano metadata JSON for a report file")
    enc.add_argument("report", type=Path)
    enc.add_argument("--run-id", required=True)
    enc.add_argument("--label", type=int, default=DEFAULT_LABEL)

    ver = sub.add_parser("verify", help="Verify a confirmed Preprod tx via Koios")
    ver.add_argument("tx_hash")
    ver.add_argument("report", type=Path)
    ver.add_argument("--run-id", required=True)
    ver.add_argument("--label", type=int, default=DEFAULT_LABEL)

    args = parser.parse_args()
    if args.cmd == "encode":
        print(json.dumps(build_metadata(args.report, args.run_id, args.label), indent=2))
        return 0
    metadata = fetch_koios_metadata(args.tx_hash)
    ok = verify_metadata(metadata, args.report, args.run_id, args.label)
    print("MATCHED" if ok else "MISMATCH")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
