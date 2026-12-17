"""Expected scoring answers, written before the code, and checks of the command line."""

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from freebid.measure import MeasureError
from freebid.score import score

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).with_name("score_examples.json").read_bytes()
DATA = json.loads(FIXTURE)
CASES = {case["id"]: case for case in DATA["cases"]}


def runs_of(case_id):
    return deepcopy(CASES[case_id]["call"]["runs"])


class ExpectedAnswers(unittest.TestCase):
    def test_expected_file_unchanged(self):
        self.assertEqual(hashlib.sha256(FIXTURE).hexdigest(),
                         "d144b46f65028de01049f280d2bf11310bdff91de3723c471c9a2cfb5e1c2879")

    def test_every_case(self):
        for case in DATA["cases"]:
            with self.subTest(case=case["id"]):
                call = deepcopy(case["call"])
                if "expect_error" in case:
                    with self.assertRaises(MeasureError) as caught:
                        score(**call)
                    self.assertEqual(caught.exception.code, case["expect_error"])
                else:
                    self.assertEqual(score(**call), case["expect"])
        self.assertEqual(len(DATA["cases"]), 40)

    def test_open_presence_cases(self):
        for case in DATA["open_presence_cases"]:
            with self.subTest(case=case["id"]):
                call = deepcopy(case["call"])
                if "expect_error" in case:
                    with self.assertRaises(MeasureError) as caught:
                        score(**call)
                    self.assertEqual(caught.exception.code, case["expect_error"])
                else:
                    self.assertEqual(score(**call), case["expect"])
        self.assertEqual(len(DATA["open_presence_cases"]), 10)

    def test_inputs_are_not_changed(self):
        call = deepcopy(CASES["sc22"]["call"])
        score(**call)
        self.assertEqual(call, CASES["sc22"]["call"])


class Rulings(unittest.TestCase):
    def test_duplicate_is_checked_before_omit(self):
        runs = runs_of("sc31")
        with self.assertRaises(MeasureError) as caught:
            score(runs, omit={"1.1": "Checked separately"})
        self.assertEqual(caught.exception.code, "duplicate_item")

    def test_missing_field_beats_job_differs(self):
        runs = runs_of("sc30")
        del runs[1]["items"][0]["kind"]
        with self.assertRaises(MeasureError) as caught:
            score(runs)
        self.assertEqual(caught.exception.code, "missing_field")

    def test_bad_quantity_text_is_refused(self):
        for text in ("1e3", " 50", "+50", "-", 50):
            with self.subTest(text=text):
                runs = runs_of("sc03")
                runs[0]["items"][0]["quantity"] = text
                with self.assertRaises(MeasureError) as caught:
                    score(runs)
                self.assertEqual(caught.exception.code, "bad_number")

    def test_bad_tolerance_is_refused_even_with_no_rows(self):
        with self.assertRaises(MeasureError) as caught:
            score(runs_of("sc16"), omit={"1.1": "Checked separately"}, tolerance="two")
        self.assertEqual(caught.exception.code, "bad_number")

    def test_bad_kind_is_refused(self):
        runs = runs_of("sc03")
        runs[0]["items"][0]["kind"] = "guessed"
        with self.assertRaises(MeasureError) as caught:
            score(runs)
        self.assertEqual(caught.exception.code, "bad_choice")

    def test_reference_entry_without_unit(self):
        with self.assertRaises(MeasureError) as caught:
            score(runs_of("sc03"), reference={"1.1": {"quantity": "100"}})
        self.assertEqual(caught.exception.code, "missing_field")

    def test_tie_against_printed_shows_the_failing_end(self):
        # Both ends show 0.0200 against printed 100: 2.04/102.04 is within 2%, 2.001/100 is not.
        runs = runs_of("sc03")
        runs[0]["items"][0]["quantity"] = "102.04"
        runs[1]["items"][0]["quantity"] = "97.999"
        runs[0]["items"][0]["printed_quantity"] = "100"
        row = score(runs)["rows"][0]
        self.assertEqual(row["against_printed"], {"agree": False, "difference": "0.0200"})

    def assert_code(self, runs, code, **options):
        with self.assertRaises(MeasureError) as caught:
            score(runs, **options)
        self.assertEqual(caught.exception.code, code)

    def test_custom_tolerance_with_printed_and_reference(self):
        # 98 vs 100 is 2/100 = 0.0200. Against printed 104: 6/104 = 0.0577 (worse) and
        # 4/104 = 0.0385. Against reference 103: 5/103 = 0.0485 (worse) and 3/103 = 0.0291.
        runs = runs_of("sc03")
        runs[1]["items"][0]["printed_quantity"] = "104"
        reference = {"1.1": {"quantity": "103", "unit": "m"}}
        result = score(runs, reference=reference, tolerance="0.05")
        self.assertTrue(result["pass"])
        self.assertEqual(result["rows"][0], {
            "item": "1.1", "status": "agree", "units": ["m"], "low": "98", "high": "100",
            "difference": "0.0200", "printed": "104",
            "against_printed": {"agree": False, "difference": "0.0577"},
            "reference": {"status": "agree", "worst_difference": "0.0485"}})
        tight = score(runs, reference=reference, tolerance="0.04")
        self.assertFalse(tight["pass"])
        self.assertEqual(tight["rows"][0]["reference"], {"status": "differs", "worst_difference": "0.0485"})
        # At 0.06 the printed comparison must flip to agree: proves it uses the given tolerance.
        loose = score(runs, reference=reference, tolerance="0.06")
        self.assertEqual(loose["rows"][0]["against_printed"], {"agree": True, "difference": "0.0577"})

    def test_measured_item_needs_sheet_and_sum(self):
        for field in ("sheet", "sum"):
            for blank in ("", "  ", "\u200b\t", "\u00a0"):
                with self.subTest(field=field, blank=blank):
                    runs = runs_of("sc03")
                    runs[1]["items"][0][field] = blank
                    self.assert_code(runs, "missing_source")

    def test_unmeasured_item_may_have_blank_source(self):
        runs = runs_of("sc03")
        runs[0]["items"][0].update(kind="unresolved", sheet="", sum="")
        self.assertEqual(score(runs)["rows"][0]["status"], "unresolved_some")
        runs = runs_of("sc03")
        runs[0]["items"][0].update(quantity=None, sheet="", sum="")
        self.assertEqual(score(runs)["rows"][0]["status"], "unresolved_some")

    def test_run_names_must_be_filled_and_different(self):
        runs = runs_of("sc03")
        self.assert_code([runs[0], deepcopy(runs[0])], "duplicate_run")
        for blank in ("", " ", "\u200b"):
            with self.subTest(blank=blank):
                runs = runs_of("sc03")
                runs[1]["run"] = blank
                self.assert_code(runs, "duplicate_run")

    def test_negative_numbers_are_refused_everywhere(self):
        runs = runs_of("sc03")
        runs[0]["items"][0]["quantity"] = "-1"
        self.assert_code(runs, "not_positive")
        runs = runs_of("sc03")
        runs[0]["items"][0]["printed_quantity"] = "-100"
        self.assert_code(runs, "not_positive")
        # Even on a row that ends up unresolved, or on an omitted item.
        runs = runs_of("sc09")
        runs[0]["items"][0]["quantity"] = "-10"
        self.assert_code(runs, "not_positive")
        runs = runs_of("sc13")
        runs[0]["items"][-1]["quantity"] = "-10"
        self.assert_code(runs, "not_positive", omit={"2.1": "Checked separately"})
        # And on an unused reference entry.
        self.assert_code(runs_of("sc03"), "not_positive",
                         reference={"Z9": {"quantity": "-5", "unit": "m"}})

    def test_open_entries_must_be_text(self):
        for value in (1, None, ["1.1"], {"item": "1.1"}):
            with self.subTest(value=value):
                runs = runs_of("sc03")
                runs[0]["open"] = ["1.1", value]
                self.assert_code(runs, "bad_choice")


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def write(self, name, data):
        path = Path(self.folder.name) / name
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        return str(path)

    def cli(self, *args):
        done = subprocess.run([sys.executable, "-m", "freebid.score", *args], cwd=ROOT,
                              capture_output=True, text=True, timeout=60)
        return done.returncode, done.stdout

    def run_files(self, case_id):
        return [self.write(f"{case_id}_run{n}.json", run) for n, run in enumerate(runs_of(case_id))]

    def test_pass_exits_zero(self):
        code, out = self.cli(*self.run_files("sc01"))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), CASES["sc01"]["expect"])

    def test_fail_exits_one(self):
        code, out = self.cli(*self.run_files("sc02"))
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out), CASES["sc02"]["expect"])

    def test_omit_reference_and_tolerance_files(self):
        call = CASES["sc22"]["call"]
        code, out = self.cli(*self.run_files("sc22"),
                             "--omit", self.write("omit.json", call["omit"]),
                             "--reference", self.write("reference.json", call["reference"]))
        self.assertEqual((code, json.loads(out)), (0, CASES["sc22"]["expect"]))
        code, out = self.cli(*self.run_files("sc27"), "--tolerance", "0.05")
        self.assertEqual((code, json.loads(out)), (0, CASES["sc27"]["expect"]))
        code, _ = self.cli(*self.run_files("sc27"))
        self.assertEqual(code, 1)

    def test_bad_inputs_exit_two_with_code(self):
        runs = self.run_files("sc01")
        broken = self.write("broken.json", "{not json")
        missing = str(Path(self.folder.name) / "absent.json")
        for args, error in (
            ((runs[0],), "too_few_runs"),
            ((*self.run_files("sc30"),), "job_differs"),
            ((runs[0], broken), "bad_json"),
            ((runs[0], missing), "unreadable_file"),
            ((*runs, "--tolerance", "1e-2"), "bad_number"),
            ((*runs, "--omit", ""), "unreadable_file"),
            ((*runs, "--reference", ""), "unreadable_file"),
            ((*runs, "--reference", self.write("null.json", "null")), "missing_field"),
            ((*runs, "--reference", self.write("list.json", [])), "missing_field"),
            ((*runs, "--omit", self.write("omit_null.json", "null")), "missing_field"),
            ((runs[0], runs[0]), "duplicate_run"),
        ):
            with self.subTest(error=error):
                code, out = self.cli(*args)
                self.assertEqual(code, 2)
                self.assertEqual(json.loads(out), {"error": error})


if __name__ == "__main__":
    unittest.main()
