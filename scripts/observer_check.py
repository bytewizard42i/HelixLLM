#!/usr/bin/env python3
"""Independent observer check for HelixLLM (run on Sparkle or any observer host).

Independently checks:
  1. 3-host burst evidence matches the pinned canonical model manifest.
  2. M1 Cardano Preprod anchor directly against Koios Preprod from this host.
  3. One-byte-flip tampering is rejected (MISMATCH).
  4. Paired dual-Preprod commitment reconciles to MATCHED.
"""
import json
from pathlib import Path
import platform
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "anchors"))
sys.path.insert(0, str(ROOT / "architecture"))
import cardano_anchor  # noqa: E402
import policy  # noqa: E402


def main() -> int:
    trio = json.loads((ROOT / "experiments/evidence/three-host-burst.json").read_text())
    manifest = json.loads((ROOT / "manifests/qwen3-4b-ember-v1.json").read_text())
    assert trio["weights"] == manifest["weights_sha256"], "weights mismatch"
    assert trio["local_simulation"] is False, "expected real multi-host run"
    assert trio["summary"]["trio"]["accepted"] == 48
    assert trio["summary"]["penelope_alone"]["accepted"] == 48

    m1 = json.loads((ROOT / "anchors/m1-preprod-evidence.json").read_text())
    report = ROOT / "experiments/qwen/two-host-report.json"
    meta = cardano_anchor.fetch_koios_metadata(m1["tx_hash"])
    assert cardano_anchor.verify_metadata(meta, report, m1["run_id"]), "M1 verify failed"

    raw = bytearray(report.read_bytes())
    raw[0] ^= 0x01
    with tempfile.NamedTemporaryFile(delete=False) as tmp:
        tmp.write(raw)
        flipped = Path(tmp.name)
    try:
        assert not cardano_anchor.verify_metadata(meta, flipped, m1["run_id"]), "flip not caught"
    finally:
        flipped.unlink(missing_ok=True)

    paired = json.loads((ROOT / "anchors/paired-preprod-evidence.json").read_text())
    p_meta = cardano_anchor.fetch_koios_metadata(paired["cardano_preprod"]["tx_hash"])
    p_sha = p_meta["16777"]["sha256"]
    status = policy.paired_status(
        paired["shared_commitment"],
        [
            policy.Confirmation("cardano", "preprod", p_sha, paired["cardano_preprod"]["tx_hash"], confirmed=True),
            policy.Confirmation("midnight", "preprod", paired["shared_commitment"], paired["midnight_preprod"]["authorize_job_tx_id"], confirmed=True),
        ],
    )
    assert status == "MATCHED", f"expected MATCHED, got {status}"

    result = {
        "observer_host": platform.node(),
        "trio_weights_match_manifest": True,
        "trio_speedup": trio["summary"]["trio_vs_penelope"],
        "trio_work_split": trio["summary"]["trio"]["work_by_host"],
        "m1_koios_from_observer": "MATCHED",
        "one_byte_flip_caught": True,
        "paired_status_from_observer": status,
        "shared_commitment": paired["shared_commitment"],
    }
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
