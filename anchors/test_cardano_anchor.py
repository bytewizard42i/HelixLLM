"""Offline tests for Cardano Preprod metadata anchor encoding and verification."""
from pathlib import Path
import tempfile
import unittest

import cardano_anchor

REPORT = Path(__file__).resolve().parent.parent / "experiments/qwen/two-host-report.json"
PINNED_DIGEST = "d0b76a71538ebe2fa5db0920cccfeb936b1da5ef1bd34cdbe38995d47a01a7e7"


class CardanoAnchorTest(unittest.TestCase):
    def test_encode_and_verify_pinned_report(self):
        meta = cardano_anchor.build_metadata(REPORT, "ember-v1-two-host-baseline")
        entry = meta[str(cardano_anchor.DEFAULT_LABEL)]
        self.assertEqual(entry["sha256"], PINNED_DIGEST)
        self.assertEqual(entry["network"], "preprod")
        self.assertTrue(all(1 <= len(c.encode("utf-8")) <= 64 for c in entry["run_id"]))
        self.assertTrue(cardano_anchor.verify_metadata(meta, REPORT, "ember-v1-two-host-baseline"))

    def test_one_byte_flip_rejected(self):
        meta = cardano_anchor.build_metadata(REPORT, "ember-v1-two-host-baseline")
        raw = bytearray(REPORT.read_bytes())
        raw[0] ^= 0x01
        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            tmp.write(raw)
            flipped = Path(tmp.name)
        try:
            self.assertFalse(cardano_anchor.verify_metadata(meta, flipped, "ember-v1-two-host-baseline"))
        finally:
            flipped.unlink(missing_ok=True)

    def test_utf8_boundary_63_ascii_plus_accent(self):
        # Regression test: 63 ASCII bytes + 2-byte 'é' must not split mid-codepoint.
        run_id = ("a" * 63) + "é"
        meta = cardano_anchor.build_metadata(REPORT, run_id)
        chunks = meta[str(cardano_anchor.DEFAULT_LABEL)]["run_id"]
        self.assertEqual(chunks, ["a" * 63, "é"])
        self.assertTrue(cardano_anchor.verify_metadata(meta, REPORT, run_id))

    def test_rejects_oversized_empty_and_malformed_chunks(self):
        meta = cardano_anchor.build_metadata(REPORT, "x" * 65)
        self.assertTrue(cardano_anchor.verify_metadata(meta, REPORT, "x" * 65))
        # Direct 65-byte chunk must be rejected on read-back.
        meta[str(cardano_anchor.DEFAULT_LABEL)]["run_id"] = ["x" * 65]
        self.assertFalse(cardano_anchor.verify_metadata(meta, REPORT, "x" * 65))
        # Empty chunk and empty list rejected.
        meta[str(cardano_anchor.DEFAULT_LABEL)]["run_id"] = [""]
        self.assertFalse(cardano_anchor.verify_metadata(meta, REPORT, ""))
        meta[str(cardano_anchor.DEFAULT_LABEL)]["run_id"] = []
        self.assertFalse(cardano_anchor.verify_metadata(meta, REPORT, ""))

    def test_rejects_extra_keys_wrong_schema_wrong_network_and_labels(self):
        meta = cardano_anchor.build_metadata(REPORT, "run-a")
        self.assertFalse(cardano_anchor.verify_metadata(meta, REPORT, "run-b"))
        self.assertFalse(cardano_anchor.verify_metadata(meta, REPORT, "run-a", label=999))
        extra_label = dict(meta, **{"999": {}})
        self.assertFalse(cardano_anchor.verify_metadata(extra_label, REPORT, "run-a"))
        entry = dict(meta[str(cardano_anchor.DEFAULT_LABEL)])
        entry["extra"] = 1
        self.assertFalse(cardano_anchor.verify_metadata({str(cardano_anchor.DEFAULT_LABEL): entry}, REPORT, "run-a"))
        bad_net = dict(meta[str(cardano_anchor.DEFAULT_LABEL)], network="preview")
        self.assertFalse(cardano_anchor.verify_metadata({str(cardano_anchor.DEFAULT_LABEL): bad_net}, REPORT, "run-a"))
        bad_schema = dict(meta[str(cardano_anchor.DEFAULT_LABEL)], schema="other:v1")
        self.assertFalse(cardano_anchor.verify_metadata({str(cardano_anchor.DEFAULT_LABEL): bad_schema}, REPORT, "run-a"))
        upper_sha = dict(meta[str(cardano_anchor.DEFAULT_LABEL)], sha256=PINNED_DIGEST.upper())
        self.assertFalse(cardano_anchor.verify_metadata({str(cardano_anchor.DEFAULT_LABEL): upper_sha}, REPORT, "run-a"))


if __name__ == "__main__":
    unittest.main()
