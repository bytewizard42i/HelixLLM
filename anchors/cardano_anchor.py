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


def file_sha256(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def chunk_text(text: str, limit: int = MAX_CHUNK_BYTES) -> list[str]:
    encoded = text.encode("utf-8")
    return [encoded[i:i + limit].decode("utf-8") for i in range(0, len(encoded), limit)]


def build_metadata(report_path: Path, run_id: str, label: int = DEFAULT_LABEL) -> dict:
    """Build a Cardano transaction metadata object for a frozen public report."""
    if not run_id or not run_id.strip():
        raise ValueError("run_id must be non-empty")
    digest = file_sha256(report_path)
    return {
        str(label): {
            "schema": SCHEMA,
            "network": "preprod",
            "run_id": chunk_text(run_id.strip()),
            "sha256": digest,
        }
    }


def verify_metadata(metadata: dict, report_path: Path, run_id: str, label: int = DEFAULT_LABEL) -> bool:
    """Return True iff metadata matches the exact SHA-256 digest and run_id."""
    entry = metadata.get(str(label))
    if not isinstance(entry, dict):
        return False
    expected_digest = file_sha256(report_path)
    recorded_run_id = "".join(entry.get("run_id", [])) if isinstance(entry.get("run_id"), list) else ""
    return (
        entry.get("schema") == SCHEMA
        and entry.get("network") == "preprod"
        and recorded_run_id == run_id.strip()
        and entry.get("sha256") == expected_digest
    )


def fetch_koios_metadata(tx_hash: str) -> dict:
    """Read confirmed transaction metadata from free Koios Preprod."""
    if len(tx_hash) != 64 or any(c not in "0123456789abcdefABCDEF" for c in tx_hash):
        raise ValueError("tx_hash must be a 64-character hex string")
    payload = json.dumps({"_tx_hashes": [tx_hash.lower()]}).encode("utf-8")
    req = urllib.request.Request(
        f"{KOIOS_PREPROD}/tx_metadata",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        rows = json.loads(resp.read().decode("utf-8"))
    if not rows:
        raise LookupError(f"Transaction {tx_hash} not found on Koios Preprod")
    return rows[0].get("metadata") or {}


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
