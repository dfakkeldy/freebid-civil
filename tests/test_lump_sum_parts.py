"""Check the fixed list of lump-sum part codes and that MEASURING.md agrees with it."""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARTS = json.loads((ROOT / "rules" / "lump_sum_parts.json").read_text(encoding="utf-8"))["parts"]

# The pinned list: changing a code, its unit or its place (first code wins) must be deliberate.
EXPECTED = [
    ("general", "lump sum"), ("environmental", "lump sum"), ("clearing", "m2"),
    ("repair_concrete", "m2"), ("crack_repair", "m"), ("removal_pavement", "m2"),
    ("removal_concrete", "m3"), ("removal_other", "each"), ("excavation_trench", "m3"),
    ("excavation_structure", "m3"), ("excavation_bulk", "m3"), ("excavation_support", "m"),
    ("rock_extra", "m3"), ("fill", "m3"), ("granular", "m3"), ("riprap", "m3"),
    ("geotextile", "m2"), ("surplus_haul", "m3 loose"), ("concrete_footing", "m3"),
    ("concrete_wall", "m3"), ("concrete_frame", "m3"), ("concrete_slab", "m3"),
    ("formwork", "m2"), ("reinforcing", "kg"), ("anchors_dowels", "each"), ("piles", "m"),
    ("steel", "t"), ("coating_steel", "m2"), ("coating_concrete", "m2"), ("paving_asphalt", "m2"),
    ("pipe", "m"), ("installed_unit", "each"), ("sheet_piling", "m2"),
    ("topsoil_seeding", "m2"), ("open", "each"),
]


class LumpSumPartTests(unittest.TestCase):
    def test_not_empty_and_every_entry_complete(self):
        self.assertIsInstance(PARTS, list)
        self.assertTrue(PARTS)
        for part in PARTS:
            with self.subTest(code=part.get("code")):
                self.assertIsInstance(part, dict)
                self.assertEqual(set(part), {"code", "words", "unit", "how"})
                for field in ("code", "words", "unit", "how"):
                    self.assertIsInstance(part[field], str)
                    self.assertTrue(part[field].strip())

    def test_pinned_codes_units_and_order(self):
        self.assertEqual([(part["code"], part["unit"]) for part in PARTS], EXPECTED)
        self.assertTrue(20 <= len(EXPECTED) <= 35)
        for code, _ in EXPECTED:
            self.assertRegex(code, r"^[a-z][a-z0-9_]*$")
        self.assertEqual(EXPECTED[-1][0], "open")  # Last, so first-code-wins never picks it.

    def test_codes_named_in_hows_exist(self):
        codes = {code for code, _ in EXPECTED}
        for part in PARTS:
            for named in re.findall(r"\(([a-z_]+)\)", part["how"]):
                with self.subTest(code=part["code"], named=named):
                    self.assertIn(named, codes)

    def test_measuring_has_the_rule(self):
        text = (ROOT / "rules" / "MEASURING.md").read_text(encoding="utf-8")
        self.assertIn("## 13. Lump-sum items and jobs without trenches", text)
        self.assertIn("rules/lump_sum_parts.json", text)
        self.assertIn("printed_quantity", text)


if __name__ == "__main__":
    unittest.main()
