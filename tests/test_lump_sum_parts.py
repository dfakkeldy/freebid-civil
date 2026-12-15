"""Check the fixed list of lump-sum part codes and that MEASURING.md agrees with it."""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARTS = json.loads((ROOT / "rules" / "lump_sum_parts.json").read_text(encoding="utf-8"))["parts"]
UNITS = {"m", "m2", "m3", "m3 loose", "kg", "t", "each", "lump sum"}


class LumpSumPartTests(unittest.TestCase):
    def test_shape(self):
        self.assertTrue(20 <= len(PARTS) <= 35, len(PARTS))
        for part in PARTS:
            with self.subTest(code=part.get("code")):
                self.assertEqual(set(part), {"code", "words", "unit", "how"})
                self.assertRegex(part["code"], r"^[a-z][a-z0-9_]*$")
                self.assertIn(part["unit"], UNITS)
                self.assertTrue(part["words"].strip() and part["how"].strip())

    def test_codes_unique_and_open_reserved(self):
        codes = [part["code"] for part in PARTS]
        self.assertEqual(len(codes), len(set(codes)))
        self.assertIn("general", codes)
        self.assertEqual(codes[-1], "open")  # Last, so the first-code-wins rule never picks it.

    def test_codes_named_in_hows_exist(self):
        codes = {part["code"] for part in PARTS}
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
