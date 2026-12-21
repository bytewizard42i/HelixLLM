"""Unit tests for Ed25519-signed stage receipts and model manifest binding."""
from dataclasses import replace
import json
from pathlib import Path
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import receipts

MANIFEST_PATH = Path(__file__).resolve().parent.parent / "manifests/qwen3-4b-ember-v1.json"


class ReceiptsTest(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads(MANIFEST_PATH.read_text())
        self.k1 = Ed25519PrivateKey.generate()
        self.k2 = Ed25519PrivateKey.generate()
        self.trusted = {
            "penelope": self.k1.public_key().public_bytes_raw().hex(),
            "terry": self.k2.public_key().public_bytes_raw().hex(),
        }

    def _two_stage_chain(self):
        r1 = receipts.sign_receipt(
            self.k1,
            job_id="job-1",
            attempt_id="a-1",
            model_id=self.manifest["model_id"],
            stage_begin=0,
            stage_end=18,
            prior_receipt=receipts.GENESIS_PRIOR,
            input_hash="1" * 64,
            output_hash="2" * 64,
            worker_id="penelope",
        )
        r2 = receipts.sign_receipt(
            self.k2,
            job_id="job-1",
            attempt_id="a-1",
            model_id=self.manifest["model_id"],
            stage_begin=18,
            stage_end=36,
            prior_receipt=r1.receipt_hash(),
            input_hash="2" * 64,
            output_hash="3" * 64,
            worker_id="terry",
        )
        return [r1, r2]

    def test_valid_chain_passes(self):
        chain = self._two_stage_chain()
        self.assertTrue(
            receipts.verify_chain(
                chain,
                expected_model_id=self.manifest["model_id"],
                expected_layers=self.manifest["layers"],
                trusted_keys=self.trusted,
            )
        )

    def test_tampered_output_hash_rejected(self):
        r1, r2 = self._two_stage_chain()
        tampered = replace(r1, output_hash="f" * 64)
        self.assertFalse(
            receipts.verify_chain(
                [tampered, r2],
                expected_model_id=self.manifest["model_id"],
                expected_layers=self.manifest["layers"],
                trusted_keys=self.trusted,
            )
        )

    def test_wrong_model_id_rejected(self):
        chain = self._two_stage_chain()
        self.assertFalse(
            receipts.verify_chain(
                chain,
                expected_model_id="other-model:v9",
                expected_layers=self.manifest["layers"],
                trusted_keys=self.trusted,
            )
        )

    def test_broken_prior_link_and_wrong_signer_rejected(self):
        r1, r2 = self._two_stage_chain()
        broken = replace(r2, prior_receipt="9" * 64)
        self.assertFalse(receipts.verify_receipt(broken, expected_model_id=self.manifest["model_id"]))
        wrong_key = {"penelope": self.k2.public_key().public_bytes_raw().hex(), "terry": self.trusted["terry"]}
        self.assertFalse(
            receipts.verify_chain(
                [r1, r2],
                expected_model_id=self.manifest["model_id"],
                expected_layers=self.manifest["layers"],
                trusted_keys=wrong_key,
            )
        )


if __name__ == "__main__":
    unittest.main()
