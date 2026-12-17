"""Expected answers for the three FreeBid scorer follow-ups, written before the code.

open_questions:
1. --reference on an /open key:
   - Open question: Report an unused /open reference key in the existing
     `reference_unused` list, or in a new field such as `reference_ignored_open`?
   - Suggestion (tested below): Reuse `reference_unused` (sorted alphabetically
     alongside absent and omitted reference keys). Open parts are compared by
     presence only, so a reference entry for `<line>/open` is never used,
     whether its row status is `open_present` or `missing`.
   - Existing tests note: `sc50` in `tests/score_examples.json` currently expects
     `reference_unused: []` when `item_5/open` is in `reference`, and will need
     updating when this lands.

2. --omit records a reason:
   - Backward compatibility: `README.md` does not document `freebid.score` or
     promise backward compatibility for `--omit`. Refuse the old list/tuple
     form (`["2.1"]`, `[]`) rather than keeping it.
   - Open question A (input format and refusal codes): Use `{key: reason}`
     (a JSON object / Python dict, with `omit=None` as the Python default for
     no omits). Refuse non-dict inputs including old lists/tuples with
     `MeasureError("missing_field")` (CLI exit 2, `{"error": "missing_field"}`,
     matching `--reference []`). Refuse entries with a missing, blank,
     invisible-only, or non-string reason with `MeasureError("missing_reason")`
     (CLI exit 2, `{"error": "missing_reason"}`, paralleling `missing_source`).
     Keep `MeasureError("bad_choice")` for a blank key.
   - Open question B (report shape): Add top-level `"omitted": {key: reason}`
     (sorted by key; `{}` when nothing is omitted) listing every key supplied in
     `omit` with its reason as given, while keeping `"omitted_absent"` for
     omitted keys that appeared in no run. Alternative: a list of
     `{"item": key, "reason": reason}` dicts.
   - Open question C (omitting an /open key on re-score): Dropping an `/open`
     key with a reason lets a re-score pass after a person reads both runs,
     with the reason recorded in `"omitted"`. If an `/open` key's presence
     should stay checked even when omitted, that would need a separate rule.
   - Existing tests note: Existing cases in `tests/score_examples.json` and
     `tests/test_score.py` pass list `omit` values and expect reports without
     `"omitted"`, and will need updating when this lands.

3. open_present rows carry each run's words (and sum, if present):
   - Open question A (field name and shape): On an `open_present` row, add
     `"runs": {run_name: {"words": ..., "sum": ...}}` keyed by each run's
     unique `run` name in input order, omitting `"sum"` for a run whose `sum`
     has no visible characters (`_filled`). Alternative: a list
     `[{"run": ..., "words": ..., "sum": ...}]`, or always including `"sum"`.
   - Open question B (missing /open rows): Keep `"runs"` on `open_present` rows
     only (not on `missing` `/open` rows and never on non-`/open` rows).
   - Existing tests note: `open_presence_cases` in `tests/score_examples.json`
     currently expect `open_present` rows without `"runs"` and will need
     updating when this lands.
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from freebid.measure import MeasureError
from freebid.score import score

ROOT = Path(__file__).resolve().parents[1]


def make_item(item, *, words="Work item", unit="m", quantity="10",
              kind="measured", sheet="C-1", sum_text="10"):
    return {
        "item": item,
        "words": words,
        "unit": unit,
        "quantity": quantity,
        "kind": kind,
        "sheet": sheet,
        "sum": sum_text,
    }


def make_run(job, run_name, items, *, open_notes=()):
    return {
        "job": job,
        "run": run_name,
        "item_list": "printed",
        "items": list(items),
        "coverage": [],
        "open": list(open_notes),
    }


def cli_score(folder, runs, *extra_args):
    paths = []
    for index, run in enumerate(runs):
        path = Path(folder) / f"run_{index}.json"
        path.write_text(json.dumps(run), encoding="utf-8")
        paths.append(str(path))
    done = subprocess.run(
        [sys.executable, "-m", "freebid.score", *paths, *extra_args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return done.returncode, json.loads(done.stdout)


class ReferenceOnOpenKey(unittest.TestCase):
    """Follow-up 1: a reference entry for a `<line>/open` key is listed in reference_unused."""

    def test_open_present_reference_is_listed_as_unused(self):
        runs = [
            make_run("job-ref-open-1", "r1", [
                make_item("item_5/concrete_wall", words="Wall stem", unit="m3",
                          quantity="50", sheet="S-1", sum_text="50"),
                make_item("item_5/open", words="Unclassified items", unit="each",
                          quantity="1", sheet="S-1", sum_text="1 timber gate"),
            ], open_notes=["item_5/open"]),
            make_run("job-ref-open-1", "r2", [
                make_item("item_5/concrete_wall", words="Wall stem", unit="m3",
                          quantity="50", sheet="S-1", sum_text="50"),
                make_item("item_5/open", words="Unclassified items", unit="each",
                          quantity="4", sheet="S-1", sum_text="1 gate + 3 posts"),
            ], open_notes=["item_5/open"]),
        ]
        reference = {
            "item_5/concrete_wall": {"quantity": "50", "unit": "m3"},
            "item_5/open": {"quantity": "99", "unit": "m"},
            "Z9": {"quantity": "5", "unit": "each"},
        }
        result = score(runs, reference=reference)
        self.assertFalse(result["pass"])
        rows = {row["item"]: row for row in result["rows"]}
        self.assertEqual(rows["item_5/concrete_wall"]["reference"],
                         {"status": "agree", "worst_difference": "0.0000"})
        self.assertEqual(rows["item_5/open"]["status"], "open_present")
        self.assertNotIn("reference", rows["item_5/open"])
        self.assertEqual(result["reference_unused"], ["Z9", "item_5/open"])

    def test_missing_open_key_reference_is_also_unused(self):
        runs = [
            make_run("job-ref-open-2", "r1", [
                make_item("item_5/concrete_wall", words="Wall stem", unit="m3",
                          quantity="20", sheet="S-1", sum_text="20"),
                make_item("item_5/open", words="Special fitting", unit="each",
                          quantity="1", sheet="S-1", sum_text="1 custom bracket"),
            ], open_notes=["item_5/open"]),
            make_run("job-ref-open-2", "r2", [
                make_item("item_5/concrete_wall", words="Wall stem", unit="m3",
                          quantity="20", sheet="S-1", sum_text="20"),
            ]),
        ]
        reference = {
            "item_5/concrete_wall": {"quantity": "20", "unit": "m3"},
            "item_5/open": {"quantity": "1", "unit": "each"},
        }
        result = score(runs, reference=reference)
        self.assertFalse(result["pass"])
        rows = {row["item"]: row for row in result["rows"]}
        self.assertEqual(rows["item_5/open"]["status"], "missing")
        self.assertNotIn("reference", rows["item_5/open"])
        self.assertEqual(result["reference_unused"], ["item_5/open"])

    def test_only_slash_open_suffix_is_unused_not_other_open_names(self):
        runs = [
            make_run("job-ref-open-3", "r1", [
                make_item("item_2/open_channel", words="Open channel", unit="m",
                          quantity="100", sheet="C-1", sum_text="100"),
                make_item("open", words="Open grate", unit="each",
                          quantity="4", sheet="C-2", sum_text="4"),
                make_item("item_2/open", words="Misc", unit="each",
                          quantity="2", sheet="C-2", sum_text="2 plates"),
            ], open_notes=["item_2/open"]),
            make_run("job-ref-open-3", "r2", [
                make_item("item_2/open_channel", words="Open channel", unit="m",
                          quantity="100", sheet="C-1", sum_text="100"),
                make_item("open", words="Open grate", unit="each",
                          quantity="4", sheet="C-2", sum_text="4"),
                make_item("item_2/open", words="Misc", unit="each",
                          quantity="3", sheet="C-2", sum_text="3 plates"),
            ], open_notes=["item_2/open"]),
        ]
        reference = {
            "item_2/open_channel": {"quantity": "100", "unit": "m"},
            "open": {"quantity": "4", "unit": "each"},
            "item_2/open": {"quantity": "2", "unit": "each"},
        }
        result = score(runs, reference=reference)
        rows = {row["item"]: row for row in result["rows"]}
        self.assertEqual(rows["item_2/open_channel"]["reference"],
                         {"status": "agree", "worst_difference": "0.0000"})
        self.assertEqual(rows["open"]["reference"],
                         {"status": "agree", "worst_difference": "0.0000"})
        self.assertEqual(result["reference_unused"], ["item_2/open"])

    def test_cli_reference_file_reports_unused_open_key(self):
        runs = [
            make_run("job-ref-open-4", "r1", [
                make_item("item_5/open", words="Misc", unit="each",
                          quantity="1", sheet="S-1", sum_text="1 ladder"),
            ], open_notes=["item_5/open"]),
            make_run("job-ref-open-4", "r2", [
                make_item("item_5/open", words="Misc", unit="each",
                          quantity="2", sheet="S-1", sum_text="2 ladders"),
            ], open_notes=["item_5/open"]),
        ]
        with tempfile.TemporaryDirectory() as folder:
            ref_path = Path(folder) / "reference.json"
            ref_path.write_text(json.dumps({
                "item_5/open": {"quantity": "1", "unit": "each"},
            }), encoding="utf-8")
            code, payload = cli_score(folder, runs, "--reference", str(ref_path))
        self.assertEqual(code, 1)
        self.assertEqual(payload["reference_unused"], ["item_5/open"])


class OmitWithReason(unittest.TestCase):
    """Follow-up 2: omit requires {key: reason}, reports each omitted key with reason, refuses old form."""

    def two_item_runs(self):
        return [
            make_run("job-omit-1", "r1", [
                make_item("1.1", words="Curb", unit="m", quantity="100", sheet="C-1", sum_text="100"),
                make_item("2.1", words="Drain", unit="m", quantity="20", sheet="C-2", sum_text="20"),
            ]),
            make_run("job-omit-1", "r2", [
                make_item("1.1", words="Curb", unit="m", quantity="101", sheet="C-1", sum_text="101"),
                make_item("2.1", words="Drain", unit="m", quantity="40", sheet="C-2", sum_text="40"),
            ]),
        ]

    def test_report_includes_empty_omitted_when_nothing_omitted(self):
        runs = [
            make_run("job-omit-0", "r1", [make_item("1.1", quantity="50")]),
            make_run("job-omit-0", "r2", [make_item("1.1", quantity="50")]),
        ]
        for call in ({}, {"omit": None}, {"omit": {}}):
            with self.subTest(call=call):
                result = score(runs, **call)
                self.assertTrue(result["pass"])
                self.assertEqual(result["omitted"], {})
                self.assertEqual(result["omitted_absent"], [])

    def test_omit_dict_records_reason_in_report_and_passes(self):
        omit = {
            "A1": "Removed by addendum before measuring",
            "2.1": "Settled by estimator after checking detail C-2",
        }
        result = score(self.two_item_runs(), omit=omit)
        self.assertTrue(result["pass"])
        self.assertEqual([row["item"] for row in result["rows"]], ["1.1"])
        self.assertEqual(list(result["omitted"]), ["2.1", "A1"])
        self.assertEqual(result["omitted"], {
            "2.1": "Settled by estimator after checking detail C-2",
            "A1": "Removed by addendum before measuring",
        })
        self.assertEqual(result["omitted_absent"], ["A1"])

    def test_omitting_open_key_with_reason_records_reason_on_rescore(self):
        runs = [
            make_run("job-omit-open", "r1", [
                make_item("item_5/concrete_wall", words="Wall", unit="m3",
                          quantity="12.0", sheet="S-1", sum_text="12.0"),
                make_item("item_5/open", words="Timber gate", unit="each",
                          quantity="1", sheet="S-1", sum_text="1 gate"),
            ], open_notes=["item_5/open"]),
            make_run("job-omit-open", "r2", [
                make_item("item_5/concrete_wall", words="Wall", unit="m3",
                          quantity="12.1", sheet="S-1", sum_text="12.1"),
                make_item("item_5/open", words="Custom gate", unit="each",
                          quantity="1", sheet="S-1", sum_text="1 gate"),
            ], open_notes=["item_5/open"]),
        ]
        reason = "Read both runs; both describe the single timber gate"
        result = score(runs, omit={"item_5/open": reason})
        self.assertTrue(result["pass"])
        self.assertEqual(result["open_rows"], 0)
        self.assertEqual([row["item"] for row in result["rows"]], ["item_5/concrete_wall"])
        self.assertEqual(result["omitted"], {"item_5/open": reason})
        self.assertEqual(result["omitted_absent"], [])

    def test_old_list_and_tuple_omit_forms_are_refused(self):
        runs = self.two_item_runs()
        for old_form in (["2.1"], [], ("2.1",), ()):
            with self.subTest(omit=old_form):
                with self.assertRaises(MeasureError) as caught:
                    score(runs, omit=old_form)
                self.assertEqual(caught.exception.code, "missing_field")

    def test_omit_without_reason_is_refused(self):
        runs = self.two_item_runs()
        for bad_reason in ("", "   ", "\t\n", "\u200b", "\u00a0", None, 123, ["reason"]):
            with self.subTest(reason=bad_reason):
                with self.assertRaises(MeasureError) as caught:
                    score(runs, omit={"2.1": bad_reason})
                self.assertEqual(caught.exception.code, "missing_reason")

    def test_omit_with_blank_key_is_refused(self):
        runs = self.two_item_runs()
        for bad_key in ("", "  ", "\u200b"):
            with self.subTest(key=bad_key):
                with self.assertRaises(MeasureError) as caught:
                    score(runs, omit={bad_key: "Settled"})
                self.assertEqual(caught.exception.code, "bad_choice")

    def test_cli_omit_with_reason_and_refusals(self):
        runs = self.two_item_runs()
        with tempfile.TemporaryDirectory() as folder:
            good = Path(folder) / "omit_good.json"
            good.write_text(json.dumps({"2.1": "Settled from detail C-2"}), encoding="utf-8")
            code, payload = cli_score(folder, runs, "--omit", str(good))
            self.assertEqual(code, 0)
            self.assertTrue(payload["pass"])
            self.assertEqual(payload["omitted"], {"2.1": "Settled from detail C-2"})

            empty_obj = Path(folder) / "omit_empty.json"
            empty_obj.write_text("{}", encoding="utf-8")
            code, payload = cli_score(folder, runs, "--omit", str(empty_obj))
            self.assertEqual(code, 1)
            self.assertEqual(payload["omitted"], {})

            for name, body, expected_code in (
                ("old_list.json", ["2.1"], "missing_field"),
                ("old_empty_list.json", [], "missing_field"),
                ("blank_reason.json", {"2.1": ""}, "missing_reason"),
                ("null_reason.json", {"2.1": None}, "missing_reason"),
            ):
                with self.subTest(file=name):
                    bad = Path(folder) / name
                    bad.write_text(json.dumps(body), encoding="utf-8")
                    code, payload = cli_score(folder, runs, "--omit", str(bad))
                    self.assertEqual(code, 2)
                    self.assertEqual(payload, {"error": expected_code})


class OpenPresentWords(unittest.TestCase):
    """Follow-up 3: open_present rows carry each run's words (and sum, if present)."""

    def test_open_present_row_carries_each_runs_words_and_sum(self):
        runs = [
            make_run("job-open-words-1", "r1", [
                make_item("item_5/concrete_wall", words="Concrete wall", unit="m3",
                          quantity="12.0", sheet="S-1", sum_text="12.0"),
                make_item("item_5/open", words="Timber gate", unit="each",
                          quantity="1", sheet="S-1", sum_text="1 custom timber gate"),
                make_item("item_7/open", words="Lone note", unit="each",
                          quantity="1", sheet="S-3", sum_text="1 hatch"),
            ], open_notes=["item_5/open", "item_7/open"]),
            make_run("job-open-words-1", "r2", [
                make_item("item_5/concrete_wall", words="Concrete wall", unit="m3",
                          quantity="12.0", sheet="S-1", sum_text="12.0"),
                make_item("item_5/open", words="Gate and plaques", unit="each",
                          quantity="7", sheet="S-1", sum_text="1 timber gate + 6 plaques"),
            ], open_notes=["item_5/open"]),
        ]
        result = score(runs)
        self.assertFalse(result["pass"])
        rows = {row["item"]: row for row in result["rows"]}
        self.assertEqual(rows["item_5/open"], {
            "item": "item_5/open",
            "status": "open_present",
            "units": ["each"],
            "printed": None,
            "runs": {
                "r1": {"words": "Timber gate", "sum": "1 custom timber gate"},
                "r2": {"words": "Gate and plaques", "sum": "1 timber gate + 6 plaques"},
            },
        })
        self.assertNotIn("runs", rows["item_5/concrete_wall"])
        self.assertEqual(rows["item_7/open"]["status"], "missing")
        self.assertNotIn("runs", rows["item_7/open"])

    def test_open_present_omits_blank_sum_per_run_and_keeps_three_runs_in_order(self):
        runs = [
            make_run("job-open-words-2", "alpha", [
                make_item("item_6/open", words="Site sign", unit="each",
                          quantity=None, kind="unresolved", sheet="", sum_text=""),
            ], open_notes=["item_6/open"]),
            make_run("job-open-words-2", "beta", [
                make_item("item_6/open", words="Project signboard", unit="each",
                          quantity="1", kind="unresolved", sheet="S-2", sum_text="unclear detail note"),
            ], open_notes=["item_6/open"]),
            make_run("job-open-words-2", "gamma", [
                make_item("item_6/open", words="Entry sign", unit="each",
                          quantity=None, kind="unresolved", sheet="", sum_text="   "),
            ], open_notes=["item_6/open"]),
        ]
        result = score(runs)
        row = result["rows"][0]
        self.assertEqual(row["status"], "open_present")
        self.assertEqual(list(row["runs"]), ["alpha", "beta", "gamma"])
        self.assertEqual(row["runs"], {
            "alpha": {"words": "Site sign"},
            "beta": {"words": "Project signboard", "sum": "unclear detail note"},
            "gamma": {"words": "Entry sign"},
        })

    def test_cli_open_present_prints_runs_words_and_sum(self):
        runs = [
            make_run("job-open-words-3", "r1", [
                make_item("item_5/open", words="Custom handrail", unit="m",
                          quantity="8", sheet="A-1", sum_text="8 m steel rail"),
            ], open_notes=["item_5/open"]),
            make_run("job-open-words-3", "r2", [
                make_item("item_5/open", words="Steel handrail", unit="m",
                          quantity=None, kind="unresolved", sheet="", sum_text=""),
            ], open_notes=["item_5/open"]),
        ]
        with tempfile.TemporaryDirectory() as folder:
            code, payload = cli_score(folder, runs)
        self.assertEqual(code, 1)
        self.assertEqual(payload["rows"][0]["runs"], {
            "r1": {"words": "Custom handrail", "sum": "8 m steel rail"},
            "r2": {"words": "Steel handrail"},
        })


if __name__ == "__main__":
    unittest.main()
