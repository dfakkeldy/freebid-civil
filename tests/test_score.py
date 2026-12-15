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
                         "719e53d443ab72a1a04882057f61d7b09eab10d4d63bf84b95c92d7551855e66")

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

    def test_inputs_are_not_changed(self):
        call = deepcopy(CASES["sc22"]["call"])
        score(**call)
        self.assertEqual(call, CASES["sc22"]["call"])


class Rulings(unittest.TestCase):
    def test_duplicate_is_checked_before_omit(self):
        runs = runs_of("sc31")
        with self.assertRaises(MeasureError) as caught:
            score(runs, omit=["1.1"])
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
            score(runs_of("sc16"), omit=["1.1"], tolerance="two")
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
        ):
            with self.subTest(error=error):
                code, out = self.cli(*args)
                self.assertEqual(code, 2)
                self.assertEqual(json.loads(out), {"error": error})


if __name__ == "__main__":
    unittest.main()
