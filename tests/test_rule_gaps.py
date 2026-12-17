"""Made-up checks for the measuring rules that close the gaps two runs fell into.

Each worked line in rules/MEASURING.md is worked again here from the rule's
own words, and the figure must appear in the text. Where code already reads
the rule (trench(), agree(), score()), the example goes through that code.
"""

import json
import re
import unittest
from decimal import ROUND_HALF_UP, Decimal, localcontext
from math import floor
from pathlib import Path

from freebid.measure import agree, trench
from freebid.score import score

ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / "rules" / "MEASURING.md").read_text(encoding="utf-8")
PARTS = json.loads((ROOT / "rules" / "lump_sum_parts.json").read_text(encoding="utf-8"))["parts"]
ITEMS = json.loads((ROOT / "rules" / "standard_items.json").read_text(encoding="utf-8"))["items"]
DEFAULTS = json.loads((ROOT / "rules" / "measuring_defaults.json").read_text(encoding="utf-8"))
CODES = {part["code"] for part in PARTS}
UNITS = {"m", "m2", "m3", "m3 loose", "kg", "t", "each", "lump sum"}
PI = Decimal("3.14159265358979323846264338327950288")


def four(value):
    return str(Decimal(value).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


def section(heading):
    """The text of one rule, from its heading to the next heading of the same level."""
    level = len(heading.split(" ", 1)[0])
    start = TEXT.index(heading)
    after = re.compile(r"\n#{1,%d} " % level).search(TEXT, start + len(heading))
    return TEXT[start:after.start()] if after else TEXT[start:]


def per_direction(length, spacing, edge=None):
    """Pieces in one direction: floor((L - 2e) / s) + 1, e = s / 2 when none is drawn, at least 1."""
    length, spacing = Decimal(length), Decimal(spacing)
    edge = spacing / 2 if edge is None else Decimal(edge)
    return max(1, floor((length - 2 * edge) / spacing) + 1)


def surface_volume(triangles):
    """Volume between two surfaces on one triangulation: plan area x mean depth, per triangle."""
    total = Decimal(0)
    for (x1, y1, d1), (x2, y2, d2), (x3, y3, d3) in triangles:
        area = Decimal(abs((x2 - x1) * (y3 - y1) - (x3 - x1) * (y2 - y1))) / 2
        total += area * (d1 + d2 + d3) / 3
    return total


def run(name, items):
    return {"job": "made-up", "run": name, "item_list": "printed", "items": items,
            "coverage": [], "open": []}


class GroundAndWalls(unittest.TestCase):
    def test_ground_level_order_is_written(self):
        rule = section("## 2. Trench depth")
        for words in ("existing-ground surface supplied as a file", "interpolate in a straight line",
                      "Never carry a slope past the last level drawn", "use the nearest drawn level",
                      "existing not shown, finished level used", "the depth is unresolved"):
            self.assertIn(words, rule)

    def test_ground_level_worked_line(self):
        level = Decimal("12.40") - (Decimal("12.40") - Decimal("11.60")) * 25 / 40
        self.assertEqual(level, Decimal("11.90"))
        self.assertIn("25 ÷ 40 = 11.90", TEXT)

    def test_walls_when_silent_slope_and_need_no_support(self):
        rule = section("## 4. Sloped walls")
        self.assertIn("walls are `sloped` at `slope_h_per_v` 1.0 from the bottom", rule)
        self.assertIn("Pavement does not count as something to stay", rule)
        self.assertIn("split the run where the crossing", rule)
        self.assertIn("A pit\n  is one piece: any crossing makes its walls vertical.", rule)
        params = {name: row["value"] for name, row in DEFAULTS["params"].items()}
        dig = {"od_mm": "300", "invert_depth_m": "2.5", "length_m": "20", "surface": "unpaved"}
        silent = trench(dict(dig, walls="sloped"), params)
        crossing = trench(dict(dig, walls="vertical"), params)
        self.assertIs(silent["needs_support"], False)
        self.assertIs(crossing["needs_support"], True)
        # Sloped from the bottom: top = W + 2 x D x 1.0 = 0.9 + 2 x 2.65.
        self.assertEqual(silent["top_width_m"], "6.2000")


class PitShape(unittest.TestCase):
    def test_round_structure_gets_a_round_pit(self):
        rule = section("## 5. Overlaps")
        self.assertIn("Never a square pit round a round structure.", rule)
        self.assertIn("Size\n  and shape both use this one outline.", rule)
        how = {part["code"]: part["how"] for part in PARTS}["excavation_structure"]
        self.assertIn("outside size of the base outline", how)
        r = (Decimal("1.2") + 2 * Decimal("0.3")) / 2
        depth, slope = Decimal("2.0"), Decimal("1.0")
        top = r + depth * slope
        with localcontext() as ctx:
            ctx.prec = 40
            cone = PI * depth / 3 * (top * top + top * r + r * r)
        side_bottom, side_top = 2 * r, 2 * top
        middle = (side_bottom + side_top) / 2
        square = depth / 6 * (side_bottom ** 2 + 4 * middle ** 2 + side_top ** 2)
        self.assertEqual((four(cone), four(square)), ("24.7767", "31.5467"))
        self.assertIn("= 24.7767 m3", rule)
        self.assertIn("31.5467 m3, 27 percent more", rule)
        self.assertEqual(round(square / cone - 1, 2), Decimal("0.27"))

    def test_vertical_pit_is_bottom_area_times_depth(self):
        # The prismoid formula gives A x D when top and bottom are the same.
        area, depth = Decimal("3.24"), Decimal("2.0")
        self.assertEqual(depth * (area + 4 * area + area) / 6, area * depth)


class CountedOnce(unittest.TestCase):
    def test_matchline_run_is_one_run(self):
        rule = section("## 5. Overlaps")
        self.assertIn("A run across a matchline is one run.", rule)
        pieces = [(0, 150), (150, 230)]  # sheet C-1 to the matchline, then C-2
        self.assertEqual(sum(end - start for start, end in pieces), 230)
        self.assertIn("150 + 80 = 230 m, not two runs", rule)
        self.assertIn("on the first of the two\n  sheets in the drawing list", rule)

    def test_plan_and_profile_pipe_is_counted_once_from_plan(self):
        rule = section("## 5. Overlaps")
        self.assertIn("A pipe on plan and profile is counted once.", rule)
        plan = Decimal("55.5") - Decimal("10")
        self.assertEqual(plan, Decimal("45.5"))
        result = agree("46", "45.5", "0.02")
        self.assertEqual(result, {"agree": True, "difference": "0.0109"})
        self.assertIn("|46 − 45.5| ÷ 46 = 0.0109", rule)

    def test_surfaces_win_over_sections(self):
        rule = section("## 12. Site cut")
        self.assertIn("come from those surfaces, not from the PDF", rule)
        self.assertIn("the source kind is `measured`", rule)
        flat = [((0, 0, Decimal(1)), (10, 0, Decimal(1)), (10, 10, Decimal(1))),
                ((0, 0, Decimal(1)), (10, 10, Decimal(1)), (0, 10, Decimal(1)))]
        self.assertEqual(surface_volume(flat), 100)
        centre = (5, 5, Decimal(2))
        corners = [(0, 0), (10, 0), (10, 10), (0, 10)]
        dished = [((x1, y1, Decimal(1)), (x2, y2, Decimal(1)), centre)
                  for (x1, y1), (x2, y2) in zip(corners, corners[1:] + corners[:1])]
        self.assertEqual(four(surface_volume(dished)), "133.3333")
        self.assertIn("4 × 25 × (1 + 1 + 2) ÷ 3 = 133.3333 m3", rule)
        self.assertFalse(agree("100", "133.3333", "0.02")["agree"])


class HowFinely(unittest.TestCase):
    def test_spacing_is_rows_times_columns(self):
        rule = section("### 13.5 How each part is measured")
        self.assertIn("never area ÷ spacing²", rule)
        count = per_direction("3.1", "0.3") * per_direction("1.25", "0.3")
        self.assertEqual(count, 40)
        self.assertIn("10 × 4 = 40 dowels", rule)
        self.assertEqual(four(Decimal("3.1") * Decimal("1.25") / Decimal("0.09"))[:5], "43.05")
        self.assertIn("3.875 ÷ 0.09 = 43.06", rule)

    def test_spacing_edge_rules(self):
        # Half the spacing at each edge makes the count floor(L / s).
        for length in ("0.9", "1.0", "1.25", "3.1", "6"):
            with self.subTest(length=length):
                self.assertEqual(per_direction(length, "0.3"),
                                 max(1, floor(Decimal(length) / Decimal("0.3"))))
        self.assertEqual(per_direction("3.1", "0.3", "0.1"), 10)  # floor(2.9 / 0.3) + 1
        self.assertEqual(per_direction("0.2", "0.3"), 1)  # never fewer than 1

    def test_joined_pieces_count_as_one(self):
        rule = section("### 13.5 How each part is measured")
        self.assertIn("Pieces joined to one another, directly", rule)
        self.assertIn("`6 bollards at 2 m`: that is 6", rule)
        self.assertIn("this rule wins and the\n  schedule's words go in the sum", rule)

    def test_removal_named_only_in_the_specification(self):
        rule = section("### 13.5 How each part is measured")
        self.assertIn("A removal the specification names but the drawings do not show", rule)
        self.assertIn("the part is unresolved (13.7), quantity null", rule)
        how = {part["code"]: part["how"] for part in PARTS}["removal_other"]
        self.assertIn("specification names but the drawings do not show", how)


class FlatRunFile(unittest.TestCase):
    def example(self):
        rule = section("### 13.6 What a run writes, and what is compared")
        block = re.search(r"```\n(.*?)\n```", rule, re.DOTALL)
        self.assertIsNotNone(block)
        return json.loads(block.group(1))["items"]

    def test_example_is_flat_and_scores(self):
        items = self.example()
        for row in items:
            with self.subTest(item=row["item"]):
                self.assertNotIn("parts", row)
                self.assertIn(row["unit"], UNITS)
                if "/" in row["item"]:
                    line, code = row["item"].split("/")
                    self.assertIn(line, {other["item"] for other in items})
                    self.assertIn(code, CODES)
                    self.assertNotIn("printed_quantity", row)
        result = score([run("r1", items), run("r2", items)])
        self.assertTrue(result["pass"])
        self.assertEqual([row["status"] for row in result["rows"]], ["agree"] * 3)

    def test_open_is_still_presence_only(self):
        rule = section("### 13.6 What a run writes, and what is compared")
        self.assertIn("for `<line key>/open` only its presence is compared", rule)
        items = self.example() + [{"item": "item_5/open", "words": "odd thing", "unit": "each",
                                   "quantity": "1", "kind": "drawing", "sheet": "S-2", "sum": "1"}]
        other = [dict(row, quantity="3") if row["item"] == "item_5/open" else row for row in items]
        statuses = {row["item"]: row["status"]
                    for row in score([run("r1", items), run("r2", other)])["rows"]}
        self.assertEqual(statuses["item_5/open"], "open_present")


class Unresolved(unittest.TestCase):
    PARTLY = {"item": "item_5/fill", "words": "fill behind wall", "unit": "m3",
              "quantity": "12.0000", "kind": "unresolved", "sheet": "C-1",
              "sum": "4 x 3 x 1; not measured: north end not drawn"}
    WAITING = {"item": "item_5/surplus_haul", "words": "haul", "unit": "m3 loose",
               "quantity": None, "kind": "unresolved", "sheet": "",
               "sum": "waits on item_5/excavation_structure"}

    def test_rule_is_written(self):
        rule = section("### 13.7 Parts partly measured, or waiting on another")
        self.assertIn("the whole part is written with kind `unresolved`", rule)
        self.assertIn("Its `quantity`\n  is the measured subtotal", rule)
        self.assertIn("begins `waits on`", rule)

    def test_two_runs_that_follow_it_hold_the_same_keys(self):
        line = FlatRunFile.example(self)
        items = line + [self.PARTLY, self.WAITING]
        result = score([run("r1", items), run("r2", items)])
        self.assertTrue(result["same"])
        self.assertFalse(result["pass"])  # a person must settle both rows
        statuses = {row["item"]: row["status"] for row in result["rows"]}
        self.assertEqual(statuses["item_5/fill"], "unresolved_all")
        self.assertEqual(statuses["item_5/surplus_haul"], "unresolved_all")

    def test_leaving_one_out_would_break_the_key_match(self):
        line = FlatRunFile.example(self)
        result = score([run("r1", line + [self.PARTLY, self.WAITING]),
                        run("r2", line + [self.PARTLY])])
        self.assertFalse(result["same"])


class Units(unittest.TestCase):
    def table(self):
        rule = section("## 14. One spelling for each unit")
        return {match.group(1) for match in re.finditer(r"^\| `([^`]+)` \|", rule, re.MULTILINE)}

    def test_table_is_the_fixed_list(self):
        self.assertEqual(self.table(), UNITS)

    def test_rule_files_use_only_those_spellings(self):
        for part in PARTS:
            with self.subTest(code=part["code"]):
                self.assertIn(part["unit"], UNITS)
        for item in ITEMS:
            with self.subTest(item=item["code"]):
                self.assertIn(item["unit"], UNITS)

    def test_never_tonne(self):
        self.assertIn("| `t` | tonne, 1000 kg | tonne, tonnes, mt, MT |", TEXT)
        units = {part["unit"] for part in PARTS} | {item["unit"] for item in ITEMS}
        self.assertTrue(units.isdisjoint({"tonne", "tonnes", "LS", "ea", "m²", "m³"}))


if __name__ == "__main__":
    unittest.main()
