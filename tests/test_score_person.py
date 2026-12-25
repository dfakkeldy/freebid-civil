"""Rows every run marks unresolved go to a person and don't fail the job. Expected answers written before the code."""

import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path

from freebid.measure import MeasureError
from freebid.score import main, score

ROOT = Path(__file__).resolve().parents[1]
CASES = {case["id"]: case for case in json.loads(
    Path(__file__).with_name("score_person_examples.json").read_text("utf-8"))["cases"]}

# Characters that Python calls printable and that show nothing. Each end of every range that Unicode
# lists as ignored by default, then blanks and joiners that it doesn't list.
UNSEEN = ("\u034f", "\u115f", "\u1160", "\u17b4", "\u17b5", "\u180b", "\u180d", "\u180f", "\u3164",
          "\ufe00", "\ufe0f", "\uffa0", "\U000e0100", "\U000e01ef",
          "\u2800", "\u2d7f", "\U0001107f", "\U00013441", "\U00013442", "\U00016fe4", "\U0001d159")


def gate_runs(key, second=True):
    """Two runs that agree on a curb and describe one gate differently. The second may lack the gate."""
    def row(item, words, unit, quantity):
        return dict(item=item, words=words, unit=unit, quantity=quantity, kind="measured", sheet="S-1", sum=quantity)
    runs = [dict(job="invented-gate", run=name, item_list="printed", coverage=[], open=[],
                 items=[row("1.1", "Curb", "m", "10"), row(key, words, "each", "1")])
            for name, words in (("first", "Timber gate"), ("second", "Steel gate"))]
    if not second:
        runs[1]["items"].pop()
    return runs


class HandedToAPerson(unittest.TestCase):
    def refused(self, code, **call):
        with self.assertRaises(MeasureError) as caught:
            score(**call)
        self.assertEqual(caught.exception.code, code)

    def test_every_case(self):
        self.assertEqual(len(CASES), 32)
        for case in CASES.values():
            with self.subTest(case=case["id"]):
                call = deepcopy(case["call"])
                if "expect_error" in case:
                    self.refused(case["expect_error"], **call)
                else:
                    self.assertEqual(score(**call), case["expect"])

    def test_a_different_unit_is_named_first(self):
        call = deepcopy(CASES["pe14"]["call"])
        for entry in ({"quantity": "45", "unit": "t"}, {"quantity": None, "unit": "t", "kind": "unresolved"}):
            with self.subTest(entry=entry):
                result = score(**{**call, "reference": {**call["reference"], "L2": entry, "L1": {**entry}}})
                self.assertEqual([row["reference"]["status"] for row in result["rows"]], ["unit_differs"] * 2)
                self.assertFalse(result["pass"])

    def test_bad_reference_entries(self):
        call = deepcopy(CASES["pe14"]["call"])
        for entry, code in (({"quantity": "45", "unit": "m3", "kind": None}, "bad_choice"),
                            ({"quantity": None, "unit": "m3", "kind": "estimated"}, "bad_choice"),
                            ({"quantity": "-5", "unit": "m3", "kind": "unresolved"}, "not_positive"),
                            ({"quantity": "abc", "unit": "m3", "kind": "unresolved"}, "bad_number")):
            with self.subTest(entry=entry):
                self.refused(code, **{**call, "reference": {**call["reference"], "L2": entry}})

    def test_an_invisible_character_cannot_hide_the_end_of_a_key(self):
        """"K2/open" plus a zero-width space would not end in /open, and an open row would pass."""
        call = deepcopy(CASES["pe14"]["call"])
        for mark in ("\u200b", "\ufeff", "\u00ad", "\u00a0", " ", "\n", *UNSEEN):
            keys = ["L2/open" + mark, mark + "L2", "L2" + mark + "/open"]
            if mark in UNSEEN:
                keys += ["L2" + mark, "L2/" + mark + "open", "L2/op" + mark + "en", "L2/open" + mark * 2]
            for key in keys:
                if mark == " " and key.strip() == key:
                    continue  # An ordinary space inside a key is fine.
                with self.subTest(key=key):
                    runs = deepcopy(call["runs"])
                    for run in runs:
                        next(entry for entry in run["items"] if entry["item"] == "L2")["item"] = key
                    self.refused("bad_choice", **{**call, "runs": runs})
                    self.refused("bad_choice", **{**call, "reference": {**call["reference"], key: call["reference"]["L2"]}})
                    self.refused("bad_choice", **{**call, "omit": {key: "settled"}})

    def test_a_hidden_mark_cannot_turn_an_open_question_into_agreement(self):
        result = score(gate_runs("item_5/open"))
        self.assertEqual((result["pass"], result["open_rows"]), (False, 1))
        result = score(gate_runs("item_5/open", second=False), omit={"item_5/open": "Read both runs."})
        self.assertEqual((result["pass"], result["missing_by_run"][1]), (False, ["item_5/open"]))
        for mark in UNSEEN:
            for key in ("item_5/open" + mark, "item_5/op" + mark + "en"):
                with self.subTest(key=ascii(key)):
                    self.refused("bad_choice", runs=gate_runs(key))
                    self.refused("bad_choice", runs=gate_runs(key, second=False), omit={key: "Read both runs."})

    def test_two_hidden_marks_hide_no_better_than_one(self):
        """A mark that may follow a heart must not count as shown because it follows another hidden one."""
        for first in UNSEEN:
            for second in UNSEEN:
                with self.subTest(marks=ascii(first + second)):
                    self.refused("bad_choice", runs=gate_runs("item_5/open" + first + second))
                    self.refused("bad_choice", runs=gate_runs("item_5/op" + first + second + "en"))

    def test_a_hidden_mark_is_refused_on_the_command_line(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder) / f"run{n}.json" for n in range(2)]
            for path, run in zip(paths, gate_runs("item_5/open\ufe0f")):
                path.write_text(json.dumps(run), encoding="utf-8")
            with redirect_stdout(StringIO()) as out:
                self.assertEqual(main([str(path) for path in paths]), 2)
        self.assertEqual(json.loads(out.getvalue()), {"error": "bad_choice"})

    def test_letters_accents_and_inner_spaces_stay_in_a_key(self):
        """An accent of its own, a vowel sign and the mark that makes a heart red all show."""
        for name in ("Caf\u00e9", "Cafe\u0301", "\u0915\u0941", "\u7ba1 5", "item 5", "\u2764\ufe0f gate",
                     "gate \u2764\ufe0f", "\u845b\U000e0100", "1\ufe0f\u20e3", "a/b"):
            with self.subTest(key=ascii(name)):
                runs = gate_runs(name)
                self.assertTrue(score(runs, reference={"1.1": dict(quantity="10", unit="m"),
                                                       name: dict(quantity="1", unit="each")})["pass"])
                self.assertEqual(score(runs, omit={name: "Settled."})["omitted_absent"], [])
                asked = score(gate_runs(name + "/open"))
                self.assertEqual((asked["pass"], asked["open_rows"]), (False, 1))

    def test_words_keep_every_character(self):
        runs = gate_runs("item_5/open")
        words = "Gate \u2764\ufe0f\u034f"
        runs[0]["items"][1]["words"] = words
        row = next(row for row in score(runs)["rows"] if row["item"] == "item_5/open")
        self.assertEqual(row["runs"]["first"]["words"], words)

    def test_every_run_must_say_unresolved(self):
        """A third run with no number, called a drawing, keeps the row from a person, printed number or not."""
        for printed, status in ((None, "unmeasured_all"), ("250", "printed_only")):
            with self.subTest(printed=printed):
                runs = deepcopy(CASES["pe01"]["call"]["runs"])
                runs.append({**deepcopy(runs[0]), "run": "third"})
                for run in runs:
                    entry = next(entry for entry in run["items"] if entry["item"] == "A2")
                    entry["quantity"] = None
                    if printed:
                        entry["printed_quantity"] = printed
                self.assertTrue(score(runs)["pass"])
                entry["kind"] = "drawing"
                result = score(runs)
                self.assertEqual((result["pass"], result["for_a_person"]), (False, []))
                self.assertEqual({row["item"]: row["status"] for row in result["rows"]}["A2"], status)

    def test_nothing_measured_fails_even_when_the_reference_agrees(self):
        call = deepcopy(CASES["pe28"]["call"])
        units = {entry["item"]: entry["unit"] for entry in call["runs"][0]["items"]}
        result = score(**{**call, "reference": {
            key: {"quantity": None, "unit": unit, "kind": "unresolved"} for key, unit in units.items()}})
        self.assertEqual({row["reference"]["status"] for row in result["rows"]}, {"agree"})
        self.assertFalse(result["pass"])

    def test_rows_that_fail_anyway_are_not_compared_with_the_reference(self):
        for case, key in (("pe07", "G2"), ("pe08", "G2")):
            with self.subTest(case=case):
                call = deepcopy(CASES[case]["call"])
                unit = next(entry["unit"] for entry in call["runs"][0]["items"] if entry["item"] == key)
                result = score(**{**call, "reference": {key: {"quantity": None, "unit": unit, "kind": "unresolved"}}})
                self.assertNotIn("reference", next(row for row in result["rows"] if row["item"] == key))
                self.assertFalse(result["pass"])

    def test_command_line_passes_with_rows_for_a_person(self):
        case = CASES["pe12"]
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for name, data in (*((f"run{n}", run) for n, run in enumerate(case["call"]["runs"])),
                               ("reference", case["call"]["reference"])):
                paths.append(str(Path(folder) / f"{name}.json"))
                Path(paths[-1]).write_text(json.dumps(data), encoding="utf-8")
            done = subprocess.run([sys.executable, "-m", "freebid.score", *paths[:-1], "--reference", paths[-1]],
                                  cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, json.loads(done.stdout)), (0, case["expect"]))
        self.assertEqual(json.loads(done.stdout)["for_a_person"], ["K2"])


    def test_an_option_given_twice_is_refused(self):
        # The second file would otherwise hide the first, and with it a number every run missed.
        for option in ("--reference", "--omit", "--tolerance"):
            with self.subTest(option=option):
                done = subprocess.run([sys.executable, "-m", "freebid.score", "a.json", "b.json", option, "x", option, "y"],
                                      cwd=ROOT, capture_output=True, text=True, timeout=60)
                self.assertEqual((done.returncode, done.stdout), (2, ""))
                self.assertIn(f"{option} given twice", done.stderr)


if __name__ == "__main__":
    unittest.main()
