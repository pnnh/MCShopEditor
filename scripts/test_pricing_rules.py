"""Unit tests for post-CA pricing rules (no game required)."""

from __future__ import annotations

import unittest

from pricing_rules import (
    ExactOverride,
    MultiplierRule,
    PricingRules,
    SoftMultiplierRule,
    apply_pricing_rules,
    rules_from_config,
)


class PricingRulesTests(unittest.TestCase):
    def test_ca_only(self) -> None:
        r = apply_pricing_rules(
            item_id="minecraft:cobblestone",
            mod_id="minecraft",
            tags=[],
            ca_score=1.5,
            rules=PricingRules(),
        )
        self.assertEqual(r.pricing_source, "ca_only")
        self.assertEqual(r.effective_score, 1.5)
        self.assertIsNone(r.buy_vss_override)

    def test_buy_vss_override(self) -> None:
        rules = PricingRules(
            overrides={
                "minecraft:diamond": ExactOverride(
                    "minecraft:diamond", buy_vss=500, note="anchor"
                )
            }
        )
        r = apply_pricing_rules(
            item_id="minecraft:diamond",
            mod_id="minecraft",
            tags=[],
            ca_score=12.0,
            rules=rules,
        )
        self.assertEqual(r.pricing_source, "override")
        self.assertEqual(r.buy_vss_override, 500)
        self.assertIn("anchor", r.pricing_notes)

    def test_namespace_multiplier(self) -> None:
        rules = PricingRules(
            multipliers=[
                MultiplierRule(multiplier=2.0, namespace="ae2", note="ae2×2"),
            ]
        )
        r = apply_pricing_rules(
            item_id="ae2:certus_quartz_crystal",
            mod_id="ae2",
            tags=[],
            ca_score=10.0,
            rules=rules,
        )
        self.assertEqual(r.pricing_source, "adjusted")
        self.assertEqual(r.effective_score, 20.0)

    def test_soft_food(self) -> None:
        rules = PricingRules(
            soft_multipliers=[
                SoftMultiplierRule(
                    multiplier=0.9,
                    max_ca_score=2.0,
                    tag_contains="foods",
                    note="food soft",
                )
            ]
        )
        low = apply_pricing_rules(
            item_id="minecraft:apple",
            mod_id="minecraft",
            tags=["minecraft:foods"],
            ca_score=1.0,
            rules=rules,
        )
        self.assertEqual(low.pricing_source, "adjusted")
        self.assertAlmostEqual(low.effective_score, 0.9)

        high = apply_pricing_rules(
            item_id="minecraft:golden_apple",
            mod_id="minecraft",
            tags=["minecraft:foods"],
            ca_score=50.0,
            rules=rules,
        )
        self.assertEqual(high.pricing_source, "ca_only")
        self.assertEqual(high.effective_score, 50.0)

    def test_from_config(self) -> None:
        section = {
            "overrides": [{"id": "minecraft:emerald", "buy_vss": 100, "note": "e"}],
            "multipliers": [{"namespace": "minecraft", "multiplier": 1.1}],
            "soft_multipliers": [
                {"tag_contains": "foods", "max_ca_score": 2.0, "multiplier": 0.9}
            ],
        }
        rules = rules_from_config(section)
        self.assertIn("minecraft:emerald", rules.overrides)
        self.assertEqual(len(rules.multipliers), 1)
        self.assertEqual(len(rules.soft_multipliers), 1)


if __name__ == "__main__":
    unittest.main()
