"""Expected refusals for items with blank `words`, written before the code.

Rule: every item in a run needs `words` with at least one visible character, and
a blank value (empty, spaces, tab, new line, non-breaking space, or invisible
characters only) is refused with `MeasureError("bad_choice")`, matching a blank
`item` or `unit`. Blank notes in `run["open"]` and a blank `sheet` or `sum` on
an unmeasured item stay accepted as today.
"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from freebid.measure import MeasureError
from freebid.score import main, score
from tests.score_helpers import make_item, make_run as build_run

BLANKS = ("", "   ", "\t", "\n", "\u00a0", "\u200b")


def make_run(run_name, items, *, job="job-blank-words", open_notes=()):
    return build_run(job, run_name, items, open_notes=open_notes)


def pair_runs(first_items, second_items, *, open_notes=()):
    return [
        make_run("r1", first_items, open_notes=open_notes),
        make_run("r2", second_items, open_notes=open_notes),
    ]


class BlankWordsRefused(unittest.TestCase):
    """Every item kind in either run must be refused with bad_choice when words is blank."""

    def assert_bad_choice(self, runs, **options):
        with self.assertRaises(MeasureError) as caught:
            score(runs, **options)
        self.assertEqual(caught.exception.code, "bad_choice")

    def test_ordinary_item_blank_words_refused_in_either_run(self):
        for run_index in (0, 1):
            for blank in BLANKS:
                with self.subTest(run_index=run_index, blank=blank):
                    runs = pair_runs(
                        [make_item("1.1", words="Curb")],
                        [make_item("1.1", words="Curb")],
                    )
                    runs[run_index]["items"][0]["words"] = blank
                    self.assert_bad_choice(runs)

    def check_blank_open_words(self, **options):
        for run_index in (0, 1):
            for blank in BLANKS:
                with self.subTest(run_index=run_index, blank=blank):
                    runs = pair_runs(
                        [make_item("1.1", words="Curb"),
                         make_item("item_5/open", words="Timber gate", unit="each",
                                   quantity="1", sheet="S-1", sum_text="1 gate")],
                        [make_item("1.1", words="Curb"),
                         make_item("item_5/open", words="Custom gate", unit="each",
                                   quantity="1", sheet="S-1", sum_text="1 gate")],
                        open_notes=["item_5/open"],
                    )
                    runs[run_index]["items"][1]["words"] = blank
                    self.assert_bad_choice(runs, **options)

    def test_open_item_blank_words_refused_in_either_run(self):
        self.check_blank_open_words()

    def test_omitted_open_item_blank_words_refused_in_either_run(self):
        self.check_blank_open_words(omit={"item_5/open": "Read both runs"})

    def test_unmeasured_item_blank_words_refused_in_either_run(self):
        unmeasured_forms = (
            {"kind": "unresolved", "quantity": "10", "sheet": "", "sum_text": ""},
            {"kind": "unresolved", "quantity": None, "sheet": "", "sum_text": ""},
            {"kind": "measured", "quantity": None, "sheet": "", "sum_text": ""},
        )
        for run_index in (0, 1):
            for form in unmeasured_forms:
                for blank in BLANKS:
                    with self.subTest(run_index=run_index, form=form, blank=blank):
                        runs = pair_runs(
                            [make_item("1.1", words="North wall", **form)],
                            [make_item("1.1", words="North wall", **form)],
                        )
                        runs[run_index]["items"][0]["words"] = blank
                        self.assert_bad_choice(runs)

    def test_omitted_ordinary_item_blank_words_refused_in_either_run(self):
        for run_index in (0, 1):
            for blank in BLANKS:
                with self.subTest(run_index=run_index, blank=blank):
                    runs = pair_runs(
                        [make_item("1.1", words="Curb"), make_item("2.1", words="Drain")],
                        [make_item("1.1", words="Curb"), make_item("2.1", words="Drain")],
                    )
                    runs[run_index]["items"][1]["words"] = blank
                    self.assert_bad_choice(runs, omit={"2.1": "Checked separately"})

    def test_cli_refuses_blank_words_with_exit_two(self):
        runs = pair_runs(
            [make_item("1.1", words="Curb"),
             make_item("item_5/open", words="   ", unit="each",
                       quantity="1", sheet="S-1", sum_text="1 gate")],
            [make_item("1.1", words="Curb"),
             make_item("item_5/open", words="Timber gate", unit="each",
                       quantity="1", sheet="S-1", sum_text="1 gate")],
        )
        with tempfile.TemporaryDirectory() as folder:
            first = Path(folder) / "r1.json"
            second = Path(folder) / "r2.json"
            omit_path = Path(folder) / "omit.json"
            first.write_text(json.dumps(runs[0]), encoding="utf-8")
            second.write_text(json.dumps(runs[1]), encoding="utf-8")
            omit_path.write_text(json.dumps({"item_5/open": "Read both runs"}), encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                code = main([str(first), str(second), "--omit", str(omit_path)])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out.getvalue()), {"error": "bad_choice"})


class HonestCasesNearBlankWords(unittest.TestCase):
    """Visible words, blank open notes, and blank unmeasured sources behave as today."""

    def test_visible_words_including_short_and_padded_are_accepted(self):
        for words in ("x", "1", "  Gate  ", "\tCurb\n", "\u00a0Sign\u00a0"):
            with self.subTest(words=words):
                runs = pair_runs(
                    [make_item("1.1", words=words),
                     make_item("item_5/open", words=words, unit="each",
                               quantity="1", sheet="S-1", sum_text="1")],
                    [make_item("1.1", words="Curb"),
                     make_item("item_5/open", words="Gate", unit="each",
                               quantity="1", sheet="S-1", sum_text="1")],
                )
                result = score(runs, omit={"item_5/open": "Read both runs"})
                self.assertTrue(result["pass"])
                self.assertEqual(result["omitted_open"]["item_5/open"]["r1"]["words"], words)

    def test_blank_notes_in_open_stay_accepted(self):
        runs = pair_runs(
            [make_item("1.1", words="Curb")],
            [make_item("1.1", words="Curb")],
            open_notes=BLANKS,
        )
        result = score(runs)
        self.assertTrue(result["pass"])

    def test_blank_sheet_and_sum_on_unmeasured_items_stay_accepted(self):
        for blank in BLANKS:
            for form in (
                {"kind": "unresolved", "quantity": "5"},
                {"kind": "unresolved", "quantity": None},
                {"kind": "measured", "quantity": None},
            ):
                with self.subTest(blank=blank, form=form):
                    runs = pair_runs(
                        [make_item("1.1", words="North wall", sheet=blank, sum_text=blank, **form)],
                        [make_item("1.1", words="North wall", sheet=blank, sum_text=blank, **form)],
                    )
                    result = score(runs)
                    self.assertFalse(result["pass"])
                    self.assertEqual(result["rows"][0]["status"],
                                     "unresolved_all" if form["kind"] == "unresolved" else "unmeasured_all")

        # Unmeasured /open item with visible words and blank sheet/sum omits sum in detail.
        runs = pair_runs(
            [make_item("item_5/open", words="Site sign", unit="each",
                       quantity=None, kind="unresolved", sheet="", sum_text="\u00a0")],
            [make_item("item_5/open", words="Entry sign", unit="each",
                       quantity=None, kind="unresolved", sheet="  ", sum_text="\t\n")],
        )
        shown = score(runs)
        self.assertEqual(shown["rows"][0]["status"], "open_present")
        self.assertEqual(shown["rows"][0]["runs"], {
            "r1": {"words": "Site sign"},
            "r2": {"words": "Entry sign"},
        })
        omitted = score(runs, omit={"item_5/open": "Checked both"})
        self.assertTrue(omitted["pass"])
        self.assertEqual(omitted["omitted_open"], {
            "item_5/open": {
                "r1": {"words": "Site sign"},
                "r2": {"words": "Entry sign"},
            },
        })

    def test_non_string_words_refused_with_bad_choice(self):
        for bad in (None, 123, ["Curb"]):
            with self.subTest(words=bad):
                runs = pair_runs(
                    [make_item("1.1", words=bad)],
                    [make_item("1.1", words="Curb")],
                )
                with self.assertRaises(MeasureError) as caught:
                    score(runs)
                self.assertEqual(caught.exception.code, "bad_choice")


if __name__ == "__main__":
    unittest.main()
