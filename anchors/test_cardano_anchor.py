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
        self.assertTrue(all(len(c.encode("utf-8")) <= 64 for c in entry["run_id"]))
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

    def test_long_run_id_chunked_to_64_bytes(self):
        long_id = "ember-" + ("x" * 140)
        meta = cardano_anchor.build_metadata(REPORT, long_id)
        chunks = meta[str(cardano_anchor.DEFAULT_LABEL)]["run_id"]
        self.assertGreater(len(chunks), 2)
        self.assertTrue(all(len(c.encode("utf-8")) <= 64 for c in chunks))
        self.assertTrue(cardano_anchor.verify_metadata(meta, REPORT, long_id))

    def test_wrong_run_id_or_label_rejected(self):
        meta = cardano_anchor.build_metadata(REPORT, "run-a")
        self.assertFalse(cardano_anchor.verify_metadata(meta, REPORT, "run-b"))
        self.assertFalse(cardano_anchor.verify_metadata(meta, REPORT, "run-a", label=999))


if __name__ == "__main__":
    unittest.main()
