"""Unit tests for 2-tier packing / fee (no game required)."""

from __future__ import annotations

import unittest

from pricing import DEFAULT_DENOMS, buy_and_sell, pack_two_tiers, score_to_vss


class PricingTests(unittest.TestCase):
    def test_score_floor(self):
        self.assertEqual(score_to_vss(3.9, scale=1.0), 3)
        self.assertEqual(score_to_vss(0.1, scale=1.0, min_vss=1), 1)
        self.assertEqual(score_to_vss(5.3, scale=10.0), 53)
        # scale below 1 is clamped up
        self.assertEqual(score_to_vss(5.0, scale=0.5), 5)

    def test_pack_high_first_two_tiers(self):
        # 10050 VSS → 1 emerald coin (10000) + 5 copper (50) ; 0 truncated
        # wait copper is 10: 50/10=5 copper. Good.
        offer = pack_two_tiers(10050)
        ids = [t.denom_id for t in offer.tiers]
        self.assertEqual(ids[0], "lightmanscurrency:coin_emerald")
        self.assertEqual(offer.tiers[0].count, 1)
        self.assertEqual(ids[1], "lightmanscurrency:coin_copper")
        self.assertEqual(offer.tiers[1].count, 5)
        self.assertEqual(offer.truncated_vss, 0)

    def test_truncate_remainder(self):
        # 10003 → 1 emerald + cannot express 3 VSS in second physical tier without virtual
        # After emerald, rem=3; next try gold(1000) no, ... copper(10) no, vss(1) yes → 3 vss
        offer = pack_two_tiers(10003)
        self.assertEqual(offer.tiers[0].denom_id, "lightmanscurrency:coin_emerald")
        self.assertEqual(offer.tiers[1].denom_id, "vss_gold")
        self.assertEqual(offer.tiers[1].count, 3)

    def test_truncate_when_no_second(self):
        # Exactly 1 copper worth leaves 0
        offer = pack_two_tiers(10)
        self.assertEqual(len(offer.tiers), 1)
        self.assertEqual(offer.tiers[0].denom_id, "lightmanscurrency:coin_copper")

    def test_buy_sell_fee(self):
        # buy 100 VSS → 1 iron; sell 80 → prefer_low may use copper
        r = buy_and_sell(100.0, scale=1.0, fee=0.20, denoms=DEFAULT_DENOMS, sell_prefer_low=True)
        self.assertEqual(r["buy_vss"], 100)
        self.assertEqual(r["sell_vss"], 80)
        self.assertTrue(r["buy_tiers"])
        self.assertTrue(r["sell_tiers"])


if __name__ == "__main__":
    unittest.main()
