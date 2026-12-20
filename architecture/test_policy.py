import unittest
from dataclasses import replace
from policy import Confirmation, Offer, Request, choose, paired_status


class PolicyTest(unittest.TestCase):
    def setUp(self):
        self.request = Request("weight-pin", 18, 21, 400, 200)
        self.a = Offer("A", "weight-pin", ((18, 21),), 1, 600, 10, 70, 20, 0, True, True)
        self.b = replace(self.a, worker="B", compute_ms=45)
        self.root = "a" * 64
        self.midnight = Confirmation("midnight", "preprod", self.root, "example-m", True)
        self.cardano = Confirmation("cardano", "preprod", self.root, "example-c", True)

    def pick(self, offers, **options):
        return choose(offers, self.request, quorum_confirmed=True, **options)

    def test_no_authority_no_assignment(self):
        self.assertIsNone(choose([self.a], self.request))
        for change in (dict(authorized=False), dict(proof_clear=None), dict(age_seconds=15),
                       dict(free_mib=399), dict(draining=True), dict(ranges=((0, 3),)),
                       dict(model="other"), dict(transfer_ms=205), dict(load_ms=float("nan"))):
            self.assertIsNone(self.pick([replace(self.a, **change)]))

    def test_hysteresis_and_idle_capacity(self):
        self.assertEqual(self.pick([self.a, self.b], preferred="A", wins=2), "A")
        self.assertEqual(self.pick([self.a, self.b], preferred="A", wins=3), "B")
        self.assertEqual(self.pick([self.a, replace(self.b, compute_ms=64)],
                                   preferred="A", wins=6), "A")
        self.assertEqual(self.pick([replace(self.a, draining=True), self.b], preferred="A"), "B")

    def test_price_of_a_slow_link(self):
        self.assertEqual(self.pick([self.a, replace(self.b, transfer_ms=110)]), "A")
        self.assertEqual(self.pick([replace(self.a, worker="Z"), self.a]), "A")
        with self.assertRaises(ValueError):
            self.pick([self.a, self.a])

    def test_two_separate_readers(self):
        self.assertEqual(paired_status(self.root, [self.cardano]), "PENDING")
        self.assertEqual(paired_status(self.root, [self.cardano, self.midnight]), "MATCHED")
        self.assertEqual(paired_status(self.root, [self.midnight, self.midnight]), "RECONCILE")
        for change, outcome in ((dict(network="mainnet"), "REJECTED"),
                                (dict(confirmed=False), "PENDING"),
                                (dict(rolled_back=True), "RECONCILE"),
                                (dict(commitment="b"*64), "RECONCILE")):
            self.assertEqual(paired_status(self.root, [self.cardano,
                                                      replace(self.midnight, **change)]), outcome)


if __name__ == "__main__":
    unittest.main()
