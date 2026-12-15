"""Expected measuring answers, written before the code, and checks of the rulings."""

import hashlib
import json
import re
import unittest
from copy import deepcopy
from pathlib import Path

from freebid.measure import PARAMS, MeasureError, agree, coverage, same_items, trench

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).with_name("measure_examples.json").read_bytes()
DATA = json.loads(FIXTURE)
DEFAULTS = json.loads((ROOT / "rules" / "measuring_defaults.json").read_bytes())
ITEMS = json.loads((ROOT / "rules" / "standard_items.json").read_bytes())
BASE = DATA["trench"][0]
SOURCE = {"kind": "drawing", "sheet": "C-101", "sum": "12.0 x 3.5"}
CALLS = {
    "trench": lambda case: trench(case["inputs"], case["params"]),
    "agree": lambda case: agree(case["a"], case["b"], case["tolerance"]),
    "same_items": lambda case: same_items(case["runs"]),
    "coverage": lambda case: coverage(case["entries"]),
}


def run(inputs=None, params=None):
    return trench(dict(BASE["inputs"], **(inputs or {})), dict(BASE["params"], **(params or {})))


def entry(item, quantity="42.5", source=SOURCE):
    return {"item": item, "quantity": quantity, "source": source}


class ExpectedAnswers(unittest.TestCase):
    def test_expected_file_unchanged(self):
        self.assertEqual(hashlib.sha256(FIXTURE).hexdigest(),
                         "c5dc625c95647d3d13eeba73a5487286f0e80ffdadfe87f93e0f41e2dd2b411f")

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
                        self.assertEqual(call(case), case["expected"])
        self.assertEqual(count, 60)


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
        # Each input fits, but the volume has more digits than Decimal holds.
        self.assertCode("bad_number", run, {"invert_depth_m": "9" * 15, "length_m": "9" * 15})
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

    def test_defaults_measure_a_trench(self):
        params = {name: row["value"] for name, row in DEFAULTS["params"].items()}
        result = trench(BASE["inputs"], params)
        self.assertEqual(result["width_m"], "0.9000")
        self.assertTrue(result["needs_support"])

    def test_standard_item_codes(self):
        items = ITEMS["items"]
        codes = [item["code"] for item in items]
        self.assertEqual(len(codes), len(set(codes)))
        outputs = set(trench(BASE["inputs"], BASE["params"]))
        for item in items:
            with self.subTest(code=item["code"]):
                self.assertRegex(item["code"], re.compile(r"[a-z][a-z0-9_]*\Z", re.ASCII))
                self.assertTrue(item["words"].strip() and item["unit"].strip())
                fed = (item["trench_output"], item["measure"])
                self.assertEqual(sum(value is not None for value in fed), 1)
                if item["trench_output"] is not None:
                    self.assertIn(item["trench_output"], outputs)
        covered = sorted(item["coverage"] for item in items if "coverage" in item)
        self.assertEqual(covered, ["excavation", "fill", "truck"])


if __name__ == "__main__":
    unittest.main()
