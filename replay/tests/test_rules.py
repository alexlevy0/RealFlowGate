"""Tests du moteur de replay sur un cas synthétique.

Lancer : python3 -I -m unittest discover -s replay/tests
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from rules import Params, evaluate, exclusion_root  # noqa: E402

FIXTURE = os.path.join(HERE, "fixture")

# Ce que chaque flux doit déclencher (ensemble vide = flux gardé)
EXPECTED = {
    "pay:0xp1:0": {"R-SELF"},        # payeur = bénéficiaire
    "pay:0xp2:0": {"R-FUND-k"},      # S finance B, puis B paie S (1 saut)
    "pay:0xp3:0": {"R-FUND-k"},      # S -> M -> C, puis C paie S (2 sauts)
    "pay:0xp4:0": {"R-LOOP"},        # D paie S, puis S renvoie à D
    "pay:0xp5:0": {"R-DUST"},        # montant sous le plancher
    "pay:0xp6:0": set(),             # financé par un tiers : gardé
    "pay:0xp7:0": set(),             # financé par S mais hors fenêtre : gardé
    "job:1": {"R-SELF-EVAL"},        # évaluateur = client
    "job:2": {"R-ZERO", "R-DUST"},   # job terminé sans budget
    "job:3": set(),                  # job normal : gardé
}


class TestRules(unittest.TestCase):
    def setUp(self):
        self.p = Params(k_hops=2, fund_window_s=86400, loop_window_s=7 * 86400, dust_floor=5)
        self.v = {x.flow.flow_id: x for x in evaluate(FIXTURE, self.p)}

    def test_expected_hits(self):
        self.assertEqual(set(self.v), set(EXPECTED))
        for fid, rules in EXPECTED.items():
            with self.subTest(flow=fid):
                self.assertEqual({r for r, _ in self.v[fid].hits}, rules)
                self.assertEqual(self.v[fid].excluded, bool(rules))

    def test_evidence_is_replayable(self):
        # La preuve R-FUND-k à 2 sauts contient les deux financements puis le paiement
        ev = dict(self.v["pay:0xp3:0"].hits)["R-FUND-k"]
        self.assertEqual(ev, ["0xf2", "0xf3", "0xp3"])

    def test_k1_misses_two_hop_funding(self):
        p = Params(k_hops=1, fund_window_s=86400, dust_floor=5)
        v = {x.flow.flow_id: x for x in evaluate(FIXTURE, p)}
        self.assertFalse(v["pay:0xp3:0"].excluded)

    def test_root_is_deterministic(self):
        again = evaluate(FIXTURE, self.p)
        self.assertEqual(exclusion_root(list(self.v.values())), exclusion_root(again))


if __name__ == "__main__":
    unittest.main()
