"""Expected measuring answers, written before the code, and checks of the rulings."""

import hashlib
import json
import re
import unittest
from copy import deepcopy
from decimal import getcontext, localcontext
from fractions import Fraction
from math import ceil, floor
from pathlib import Path

from freebid.measure import PARAMS, MeasureError, agree, coverage, same_items, trench

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).with_name("measure_examples.json").read_bytes()
DATA = json.loads(FIXTURE)
DEFAULTS = json.loads((ROOT / "rules" / "measuring_defaults.json").read_bytes())
ITEMS = json.loads((ROOT / "rules" / "standard_items.json").read_bytes())
BASE = DATA["trench"][0]
SOURCE = {"kind": "drawing", "sheet": "C-101", "sum": "12.0 x 3.5"}
# The unit of every trench() output, as a standard item would be measured in it.
# needs_support feeds trench_support, the trench length of the runs that need it.
# A width or depth is never a quantity, so no item may be fed by one (None).
OUTPUT_UNITS = {
    "width_m": None, "depth_m": None, "top_width_m": None,
    "excavation_m3": "m3", "bedding_m3": "m3", "backfill_m3": "m3", "haul_bank_m3": "m3",
    "haul_loose_m3": "m3 loose", "truck_loads": "load", "bedding_order_m3": "m3",
    "paving_m2": "m2", "needs_support": "m",
}
CALLS = {
    "trench": lambda case: trench(case["inputs"], case["params"]),
    "agree": lambda case: agree(case["a"], case["b"], case["tolerance"]),
    "same_items": lambda case: same_items(case["runs"]),
    "coverage": lambda case: coverage(case["entries"]),
}


def run(inputs=None, params=None):
    return trench(dict(BASE["inputs"], **(inputs or {})), dict(BASE["params"], **(params or {})))


def half_up(amount):
    """Round an exact fraction half up to 4 places, as text."""
    tenths = floor(amount * 10000 + Fraction(1, 2))
    return f"{tenths // 10000}.{tenths % 10000:04d}"


def entry(item, quantity="42.5", source=SOURCE):
    return {"item": item, "quantity": quantity, "source": source}


class ExpectedAnswers(unittest.TestCase):
    def test_expected_file_unchanged(self):
        self.assertEqual(hashlib.sha256(FIXTURE).hexdigest(),
                         "abe7ddd18843f4ea93eca2929b35976dfc4c6c55df87fb878557f06d05f58ac6")

    def test_every_case(self):
        count = 0
        for name, call in CALLS.items():
            for case in DATA[name]:
                count += 1
                with self.subTest(case=case["id"]):
                    if "error" in case:
                        with self.assertRaises(MeasureError) as caught:
                            call(case)
                        self.assertEqual(caught.exception.code, case["error"])
                        self.assertIsInstance(caught.exception, ValueError)
                    else:
                        self.assertStrict(call(case), case["expected"])
        self.assertEqual(count, 60)

    def assertStrict(self, got, expected):
        # bool is bool, truck_loads is int and figures are str: 1 == True will not pass.
        self.assertEqual(got, expected)
        self.assertIs(type(got), type(expected))
        if isinstance(expected, dict):
            for name in expected:
                self.assertStrict(got[name], expected[name])
        elif isinstance(expected, list):
            for mine, theirs in zip(got, expected):
                self.assertStrict(mine, theirs)


class Rulings(unittest.TestCase):
    def assertCode(self, code, call, *args):
        with self.assertRaises(MeasureError) as caught:
            call(*args)
        self.assertEqual(caught.exception.code, code)

    def test_error_order(self):
        # missing_field, then bad_number, then bad_choice, then not_positive, then cover.
        inputs = dict(BASE["inputs"], walls="battered", od_mm="-1", length_m="abc")
        params = dict(BASE["params"])
        del params["swell"]
        self.assertCode("missing_field", trench, inputs, params)
        self.assertCode("bad_number", trench, inputs, BASE["params"])
        self.assertCode("bad_choice", trench, dict(inputs, length_m="5"), BASE["params"])
        self.assertCode("not_positive", run, {"od_mm": "-1", "invert_depth_m": "0.1"})
        self.assertCode("cover_above_ground", run, {"invert_depth_m": "0.1"})

    def test_cutback_required_even_when_unpaved(self):
        params = dict(BASE["params"])
        del params["cutback_m"]
        self.assertEqual(BASE["inputs"]["surface"], "unpaved")
        self.assertCode("missing_field", trench, BASE["inputs"], params)
        self.assertCode("bad_number", run, None, {"cutback_m": "wide"})
        self.assertCode("bad_number", run, None, {"slope_h_per_v": None})

    def test_present_none_is_a_bad_number_not_missing(self):
        self.assertCode("bad_number", run, {"od_mm": None})

    def test_number_text_is_plain_decimal(self):
        for text in (" 1.5", "1.5 ", "1e3", "1_000", "+5", ".5", "5.", "NaN", "Infinity",
                     "1" * 16, "0." + "1" * 13, "1E+999999999"):
            with self.subTest(text=text):
                self.assertCode("bad_number", run, {"length_m": text})
        for value in (True, 50, 50.0, None, [], {}):
            with self.subTest(value=value):
                self.assertCode("bad_number", run, {"length_m": value})

    def test_signs(self):
        for name in ("od_mm", "invert_depth_m", "length_m"):
            self.assertCode("not_positive", run, {name: "0"})
        for name in ("min_width_m", "truck_m3"):
            self.assertCode("not_positive", run, None, {name: "0"})
        for name in set(PARAMS) - {"min_width_m", "truck_m3"}:
            with self.subTest(name=name):
                self.assertCode("not_positive", run, None, {name: "-0.0001"})
                run(None, {name: "0"})

    def test_cover_equal_to_depth_is_allowed(self):
        result = run({"invert_depth_m": "0.6"})
        self.assertEqual(result["backfill_m3"], "0.0000")

    def test_shapes_and_words(self):
        self.assertCode("missing_field", trench, None, BASE["params"])
        self.assertCode("missing_field", trench, BASE["inputs"], [])
        self.assertCode("bad_choice", run, {"walls": "Vertical"})
        self.assertCode("bad_choice", run, {"surface": ["paved"]})

    def test_no_side_effects_on_inputs(self):
        inputs, params = deepcopy(BASE["inputs"]), deepcopy(BASE["params"])
        trench(inputs, params)
        self.assertEqual((inputs, params), (BASE["inputs"], BASE["params"]))

    def test_largest_allowed_numbers_are_exact(self):
        # Inexact is trapped inside trench() and agree(), so any rounding would raise.
        # The answers are checked against exact fractions worked out here.
        big, odd = "999999999999999.999999999999", "123456789012345.678901234567"
        for value in (big, odd):
            params = {name: value for name in PARAMS}
            params.update(truck_m3="0.000000000007", cover_above_m="0.000000000007")
            result = trench({"od_mm": value, "invert_depth_m": big, "length_m": value,
                             "walls": "sloped", "surface": "paved"}, params)
            v, deep = Fraction(value), Fraction(big)
            od = v / 1000
            width = max(v, od + 2 * v)
            depth = deep + v
            top = width + 2 * depth * v
            zone = width * (v + od + Fraction(7, 10 ** 12)) * v
            bedding = zone - Fraction("3.141592653589793") * (od / 2) ** 2 * v
            self.assertEqual(result["excavation_m3"], half_up((width + top) / 2 * depth * v))
            self.assertEqual(result["bedding_order_m3"], half_up(bedding * (1 + v) ** 2))
            self.assertEqual(result["truck_loads"], ceil(zone * (1 + v) / Fraction(7, 10 ** 12)))
        self.assertEqual(agree(big, "0.000000000001", odd), {"agree": True, "difference": "1.0000"})
        self.assertEqual(agree(odd, big, "0.000000000001"), {"agree": False, "difference": "0.8765"})

    def test_astra_ceiling_case(self):
        # Shows as 100.0000 m3 but is a hair over, so it takes an eleventh load.
        result = run({"length_m": "165.573604901641"},
                     {"min_width_m": "1.0000000001", "cover_above_m": "0.153961", "swell": "0"})
        self.assertEqual(result["haul_loose_m3"], "100.0000")
        self.assertEqual(result["truck_loads"], 11)

    def test_astra_tolerance_case(self):
        # The difference rounds to 0.0200 but is a hair over the 0.020000000001 tolerance.
        result = agree("980000.019598999999", "1000000.019999999999", "0.020000000001")
        self.assertEqual(result, {"agree": False, "difference": "0.0200"})

    def test_difference_ignores_the_callers_precision(self):
        with localcontext(prec=3):
            self.assertEqual(agree("1", "3", "0.02"), {"agree": False, "difference": "0.6667"})
            self.assertEqual(run()["bedding_m3"], "30.2157")
            self.assertEqual(getcontext().prec, 3)

    def test_support_needs_a_safe_slope(self):
        deep = {"invert_depth_m": "2.0"}
        self.assertTrue(run(deep)["needs_support"])
        for slope, needed in (("0", True), ("0.5", True), ("0.9999", True), ("1", False),
                              ("1.0", False), ("1.5", False)):
            with self.subTest(slope=slope):
                result = run(dict(deep, walls="sloped"), {"slope_h_per_v": slope})
                self.assertIs(result["needs_support"], needed)
        # Not deeper than the support depth: never needed, whatever the walls.
        shallow = {"invert_depth_m": "1.05"}
        self.assertIs(run(shallow)["needs_support"], False)
        self.assertIs(run(dict(shallow, walls="sloped"), {"slope_h_per_v": "0"})["needs_support"], False)

    def test_trucks_round_up_on_unrounded_volume(self):
        # 0.9 x 0.75 x 59.25926 = 40.0000005 m3: it shows as 40.0000 but needs a fifth load.
        result = run({"length_m": "59.25926"}, {"swell": "0"})
        self.assertEqual(result["haul_loose_m3"], "40.0000")
        self.assertEqual(result["truck_loads"], 5)

    def test_agree_rulings(self):
        self.assertEqual(agree("100", "102", "0.02"), {"agree": True, "difference": "0.0196"})
        self.assertEqual(agree("102", "100", "0.02"), agree("100", "102", "0.02"))
        self.assertCode("not_positive", agree, "1", "2", "-0.1")
        self.assertCode("bad_number", agree, "-1", "x", "0.1")
        self.assertCode("bad_number", agree, "1", "2", None)

    def test_same_items_rulings(self):
        self.assertEqual(same_items([[], ["a"]]),
                         {"same": False, "union": ["a"], "missing_by_run": [["a"], []]})
        self.assertEqual(same_items([[], []]), {"same": True, "union": [], "missing_by_run": [[], []]})
        self.assertEqual(same_items([["b", "B", "a"], ["a", "b", "B"]])["union"], ["B", "a", "b"])
        self.assertCode("too_few_runs", same_items, None)
        self.assertCode("too_few_runs", same_items, ["ab", "cd"][:1])
        self.assertCode("bad_choice", same_items, ["ab", "cd"])
        self.assertCode("bad_choice", same_items, [["a", 1], ["a"]])
        self.assertCode("bad_choice", same_items, [["a", " "], ["a"]])
        self.assertCode("bad_choice", same_items, [[["a"]], ["a"]])
        for blank in ("\u200b", "\ufeff", "\x00", "\u2028\u00a0", "\t\n"):
            with self.subTest(blank=repr(blank)):
                self.assertCode("bad_choice", same_items, [["a", blank], ["a"]])
        self.assertEqual(same_items([["a\u200b"], ["a\u200b"]])["same"], True)

    def test_coverage_never_raises_on_quantity(self):
        for quantity in ("0", "-3", "abc", "", " 4", "1e3", "NaN", "Infinity", 4, 4.5, True, None, []):
            with self.subTest(quantity=quantity):
                self.assertEqual(coverage([entry("fill", quantity)])["fill"], "unresolved")
        self.assertEqual(coverage([{"item": "fill", "source": SOURCE}])["fill"], "unresolved")

    def test_coverage_sources(self):
        good = coverage([entry("truck")])
        self.assertEqual(good, {"excavation": "unresolved", "fill": "unresolved", "truck": "supported"})
        for source in (None, [], "C-101", {}, dict(SOURCE, kind="guess"),
                       dict(SOURCE, kind="inferred_from_trench"), dict(SOURCE, kind="Drawing"),
                       dict(SOURCE, sheet="   "), dict(SOURCE, sum="\t"), dict(SOURCE, sheet=None),
                       dict(SOURCE, sheet="\u200b"), dict(SOURCE, sheet="\ufeff"),
                       dict(SOURCE, sheet="\x00"), dict(SOURCE, sum="\u200b\u2029"),
                       dict(SOURCE, sum="\ufeff \x00"),
                       {"kind": "measured", "sheet": "C-1"}):
            with self.subTest(source=source):
                self.assertEqual(coverage([entry("truck", source=source)])["truck"], "unresolved")

    def test_coverage_refusals(self):
        self.assertCode("missing_field", coverage, None)
        self.assertCode("bad_choice", coverage, ["excavation"])
        self.assertCode("bad_choice", coverage, [{"quantity": "1", "source": SOURCE}])
        self.assertCode("bad_choice", coverage, [entry("Fill")])
        # A bad word is reported before a duplicate in the same list.
        self.assertCode("bad_choice", coverage, [entry("fill"), entry("fill"), entry("rock")])
        self.assertCode("duplicate_item", coverage, [entry("fill"), entry("fill", "0")])


class RuleFiles(unittest.TestCase):
    def test_defaults_hold_every_trench_param(self):
        params = DEFAULTS["params"]
        self.assertEqual(set(params), set(PARAMS))
        for name, row in params.items():
            with self.subTest(name=name):
                self.assertEqual(set(row), {"value", "unit", "source", "freebid_choice",
                                            "waiting_for_blue_book"})
                self.assertIsInstance(row["value"], str)
                self.assertTrue(row["unit"].strip() and row["source"].strip())
                self.assertIsInstance(row["freebid_choice"], bool)
                self.assertIsInstance(row["waiting_for_blue_book"], bool)
                if not row["freebid_choice"]:
                    self.assertIn("https://", row["source"])

    def test_default_values_pinned(self):
        values = {name: row["value"] for name, row in DEFAULTS["params"].items()}
        self.assertEqual(values, {
            "min_width_m": "0.6", "side_clearance_m": "0.3", "bedding_below_m": "0.15",
            "cover_above_m": "0.3", "slope_h_per_v": "1.0", "support_depth_m": "1.2",
            "swell": "0.25", "truck_m3": "10", "bedding_compaction": "0.15",
            "bedding_waste": "0.05", "cutback_m": "0.3",
        })

    def test_defaults_measure_a_trench(self):
        params = {name: row["value"] for name, row in DEFAULTS["params"].items()}
        result = trench(BASE["inputs"], params)
        self.assertEqual(result["width_m"], "0.9000")
        self.assertIs(result["needs_support"], True)

    def test_output_units_cover_every_output(self):
        self.assertEqual(set(OUTPUT_UNITS), set(trench(BASE["inputs"], BASE["params"])))

    def test_standard_item_codes(self):
        items = ITEMS["items"]
        codes = [item["code"] for item in items]
        self.assertEqual(len(codes), len(set(codes)))
        outputs = set(trench(BASE["inputs"], BASE["params"]))
        code = re.compile(r"[a-z][a-z0-9_]*", re.ASCII)
        for item in items:
            with self.subTest(code=item["code"]):
                self.assertIsNotNone(code.fullmatch(item["code"]))
                self.assertLessEqual(set(item), {"code", "words", "unit", "fed_by", "how",
                                                 "coverage"})
                for field in ("words", "unit", "how"):
                    self.assertIsInstance(item[field], str)
                    self.assertTrue(item[field].strip())
                # fed_by is exactly a trench() output name or the word "measured".
                self.assertIn(item["fed_by"], outputs | {"measured"})
                # An item fed by trench() is in the same unit as that output.
                if item["fed_by"] != "measured":
                    self.assertEqual(item["unit"], OUTPUT_UNITS[item["fed_by"]])
        covered = sorted(item["coverage"] for item in items if "coverage" in item)
        self.assertEqual(covered, ["excavation", "fill", "truck"])
        for item in items:
            if "coverage" in item:
                self.assertEqual(item["fed_by"], "measured")

if __name__ == "__main__":
    unittest.main()
