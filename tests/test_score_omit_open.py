"""Expected answers for omitted /open keys, written before the code.

The lead's ruling (Thu 17 Dec) for `score(runs, omit=...)`:

1. An omitted key ending in `/open` is still checked for presence. If it is in
   some runs but not all, the result has `same: false`, the key appears in
   `missing_by_run` for each run that lacks it (same format as any other missing
   key), and `pass` is false. It still produces no row in `rows` and is not
   counted in `open_rows`.
2. If it is in every run: no row, nothing missing, and a new top-level field
   `omitted_open` holds `{key: {run_name: {"words": ..., "sum": ...}}}`, sorted
   by key, with runs in the order given and `sum` only when filled (the same
   per-run detail an `open_present` row builds).
3. If it is in no run: it stays in `omitted_absent` as today, is not in
   `omitted_open`, and does not by itself fail the job.
4. `omitted` stays `{key: reason}`. Omitted keys that do not end in `/open`
   behave exactly as today.
5. `omitted_open` is always present (an empty dict when there is nothing to show).
6. The command line prints the same fields.

Inference, not stated in the ruling: a partly present omitted `/open` key sits in
a run's `missing_by_run` list in the same sorted order as every other missing
key (`test_partly_present_key_sorts_among_other_missing_keys`).

The lead's answer to the open question: a partly present key is not shown in
`omitted_open`, because `missing_by_run` already says where it is missing
(`test_partly_present_key_is_not_shown_beside_one_every_run_has`).

Existing tests note: the fix added `"omitted_open": {}` to every whole-result
case in `tests/score_examples.json` and updated its digests. No existing case
omits a `/open` key.
"""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from freebid.score import main, score

NO_COVERAGE = {
    2: {name: ["unresolved", "unresolved"] for name in ("excavation", "fill", "truck")},
    3: {name: ["unresolved"] * 3 for name in ("excavation", "fill", "truck")},
}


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


def curb(quantity="100"):
    return make_item("1.1", words="Curb", unit="m", quantity=quantity,
                     sheet="C-1", sum_text=quantity)


CURB_ROW = {
    "item": "1.1",
    "units": ["m"],
    "printed": None,
    "status": "agree",
    "low": "100",
    "high": "100",
    "difference": "0.0000",
}


def gate(words, sum_text, *, quantity="1"):
    return make_item("item_5/open", words=words, unit="each", quantity=quantity,
                     sheet="S-1", sum_text=sum_text)


def assert_today_fields(case, result, expected):
    """Check every field that exists today, then the new one, so a missing field fails cleanly."""
    for name, value in expected.items():
        if name == "omitted_open":
            continue
        with case.subTest(field=name):
            case.assertEqual(result[name], value)
    case.assertIn("omitted_open", result)
    case.assertEqual(result["omitted_open"], expected["omitted_open"])
    case.assertEqual(result, expected)


class OmittedOpenPresentEverywhere(unittest.TestCase):
    """Ruling 2: present in every run, so no row, nothing missing, words shown in omitted_open."""

    def test_two_runs_pass_and_show_each_runs_words_in_order_given(self):
        reason = "Read both runs; both describe the one timber gate"
        runs = [
            make_run("job-omit-open-1", "zeta", [
                curb(),
                gate("Timber gate", "1 timber gate"),
            ], open_notes=["item_5/open"]),
            make_run("job-omit-open-1", "alpha", [
                curb(),
                gate("Gate and post", "1 gate + 1 post", quantity="2"),
            ], open_notes=["item_5/open"]),
        ]
        result = score(runs, omit={"item_5/open": reason})
        assert_today_fields(self, result, {
            "pass": True,
            "same": True,
            "missing_by_run": [[], []],
            "rows": [CURB_ROW],
            "coverage": NO_COVERAGE[2],
            "open_rows": 0,
            "for_a_person": [],
            "omitted": {"item_5/open": reason},
            "omitted_absent": [],
            "reference_unused": [],
            "omitted_open": {
                "item_5/open": {
                    "zeta": {"words": "Timber gate", "sum": "1 timber gate"},
                    "alpha": {"words": "Gate and post", "sum": "1 gate + 1 post"},
                },
            },
        })
        self.assertEqual(list(result["omitted_open"]["item_5/open"]), ["zeta", "alpha"])

    def test_three_runs_keys_sorted_runs_in_order_blank_sum_left_out(self):
        omit = {
            "item_7/open": "Read all three runs; same hatch cover",
            "item_2/open": "Read all three runs; same sign",
        }
        runs = [
            make_run("job-omit-open-2", "mid", [
                curb(),
                make_item("item_7/open", words="Hatch", unit="each", quantity="1",
                          sheet="S-3", sum_text="1 hatch"),
                make_item("item_2/open", words="Site sign", unit="each", quantity=None,
                          kind="unresolved", sheet="", sum_text=""),
            ], open_notes=["item_2/open", "item_7/open"]),
            make_run("job-omit-open-2", "zeta", [
                curb(),
                make_item("item_2/open", words="Project sign", unit="each", quantity="1",
                          sheet="S-2", sum_text="1 sign board"),
                make_item("item_7/open", words="Access hatch", unit="each", quantity=None,
                          kind="unresolved", sheet="", sum_text="   "),
            ], open_notes=["item_2/open", "item_7/open"]),
            make_run("job-omit-open-2", "alpha", [
                make_item("item_7/open", words="Hatch cover", unit="each", quantity="1",
                          sheet="S-3", sum_text="1 cover"),
                curb(),
                make_item("item_2/open", words="Entry sign", unit="each", quantity="1",
                          sheet="S-2", sum_text="1 sign"),
            ], open_notes=["item_2/open", "item_7/open"]),
        ]
        result = score(runs, omit=omit)
        assert_today_fields(self, result, {
            "pass": True,
            "same": True,
            "missing_by_run": [[], [], []],
            "rows": [CURB_ROW],
            "coverage": NO_COVERAGE[3],
            "open_rows": 0,
            "for_a_person": [],
            "omitted": {
                "item_2/open": "Read all three runs; same sign",
                "item_7/open": "Read all three runs; same hatch cover",
            },
            "omitted_absent": [],
            "reference_unused": [],
            "omitted_open": {
                "item_2/open": {
                    "mid": {"words": "Site sign"},
                    "zeta": {"words": "Project sign", "sum": "1 sign board"},
                    "alpha": {"words": "Entry sign", "sum": "1 sign"},
                },
                "item_7/open": {
                    "mid": {"words": "Hatch", "sum": "1 hatch"},
                    "zeta": {"words": "Access hatch"},
                    "alpha": {"words": "Hatch cover", "sum": "1 cover"},
                },
            },
        })
        self.assertEqual(list(result["omitted"]), ["item_2/open", "item_7/open"])
        self.assertEqual(list(result["omitted_open"]), ["item_2/open", "item_7/open"])
        for key in ("item_2/open", "item_7/open"):
            with self.subTest(key=key):
                self.assertEqual(list(result["omitted_open"][key]), ["mid", "zeta", "alpha"])

    def test_omitted_open_key_is_not_counted_but_other_open_rows_still_are(self):
        runs = [
            make_run("job-omit-open-3", "r1", [
                curb(),
                gate("Timber gate", "1 gate"),
                make_item("item_9/open", words="Bench", unit="each", quantity="1",
                          sheet="L-1", sum_text="1 bench"),
            ], open_notes=["item_5/open", "item_9/open"]),
            make_run("job-omit-open-3", "r2", [
                curb(),
                gate("Timber gate", "1 gate"),
                make_item("item_9/open", words="Park bench", unit="each", quantity="2",
                          sheet="L-1", sum_text="2 benches"),
            ], open_notes=["item_5/open", "item_9/open"]),
        ]
        result = score(runs, omit={"item_5/open": "Read both runs; same gate"})
        assert_today_fields(self, result, {
            "pass": False,
            "same": True,
            "missing_by_run": [[], []],
            "rows": [
                CURB_ROW,
                {
                    "item": "item_9/open",
                    "units": ["each"],
                    "printed": None,
                    "status": "open_present",
                    "runs": {
                        "r1": {"words": "Bench", "sum": "1 bench"},
                        "r2": {"words": "Park bench", "sum": "2 benches"},
                    },
                },
            ],
            "coverage": NO_COVERAGE[2],
            "open_rows": 1,
            "for_a_person": [],
            "omitted": {"item_5/open": "Read both runs; same gate"},
            "omitted_absent": [],
            "reference_unused": [],
            "omitted_open": {
                "item_5/open": {
                    "r1": {"words": "Timber gate", "sum": "1 gate"},
                    "r2": {"words": "Timber gate", "sum": "1 gate"},
                },
            },
        })


class OmittedOpenPartlyPresent(unittest.TestCase):
    """Ruling 1: an omitted /open key still has to be present in every run."""

    def check_partly_present(self, result, *, missing_by_run, rows, omitted):
        # The fields that exist today come first, so the failure names the broken rule.
        self.assertFalse(result["same"])
        self.assertEqual(result["missing_by_run"], missing_by_run)
        self.assertFalse(result["pass"])
        self.assertEqual(result["rows"], rows)
        self.assertEqual(result["open_rows"], 0)
        self.assertEqual(result["omitted"], omitted)
        self.assertEqual(result["omitted_absent"], [])
        self.assertIn("omitted_open", result)

    def test_two_runs_one_lacks_it_fails_and_is_listed_missing(self):
        reason = "Read the run that has it"
        runs = [
            make_run("job-omit-open-4", "r1", [
                curb(),
                gate("Timber gate", "1 gate"),
            ], open_notes=["item_5/open"]),
            make_run("job-omit-open-4", "r2", [curb()]),
        ]
        result = score(runs, omit={"item_5/open": reason})
        self.check_partly_present(result, missing_by_run=[[], ["item_5/open"]],
                                  rows=[CURB_ROW], omitted={"item_5/open": reason})

    def test_three_runs_each_run_that_lacks_it_is_listed(self):
        reason = "Only one run found a gate"
        runs = [
            make_run("job-omit-open-5", "a", [curb()]),
            make_run("job-omit-open-5", "b", [
                curb(),
                gate("Timber gate", "1 gate"),
            ], open_notes=["item_5/open"]),
            make_run("job-omit-open-5", "c", [curb()]),
        ]
        result = score(runs, omit={"item_5/open": reason})
        self.check_partly_present(
            result, missing_by_run=[["item_5/open"], [], ["item_5/open"]],
            rows=[CURB_ROW], omitted={"item_5/open": reason})

    def test_three_runs_two_have_it_one_lacks_it(self):
        reason = "Two runs found a gate"
        runs = [
            make_run("job-omit-open-6", "a", [curb(), gate("Gate", "1 gate")],
                     open_notes=["item_5/open"]),
            make_run("job-omit-open-6", "b", [curb(), gate("Gate", "1 gate")],
                     open_notes=["item_5/open"]),
            make_run("job-omit-open-6", "c", [curb()]),
        ]
        result = score(runs, omit={"item_5/open": reason})
        self.check_partly_present(
            result, missing_by_run=[[], [], ["item_5/open"]],
            rows=[CURB_ROW], omitted={"item_5/open": reason})

    def test_partly_present_key_sorts_among_other_missing_keys(self):
        # Inference from "same format as any other missing key": one sorted list per run.
        runs = [
            make_run("job-omit-open-7", "r1", [
                curb(),
                gate("Gate", "1 gate"),
                make_item("item_9/kerb", words="Kerb", unit="m", quantity="5",
                          sheet="C-4", sum_text="5"),
                make_item("2.1", words="Drain", unit="m", quantity="20",
                          sheet="C-2", sum_text="20"),
            ], open_notes=["item_5/open"]),
            make_run("job-omit-open-7", "r2", [
                curb(),
                make_item("2.1", words="Drain", unit="m", quantity="20",
                          sheet="C-2", sum_text="20"),
            ]),
        ]
        omit = {"item_5/open": "Read run r1", "2.1": "Settled from detail C-2"}
        result = score(runs, omit=omit)
        self.check_partly_present(
            result,
            missing_by_run=[[], ["item_5/open", "item_9/kerb"]],
            rows=[CURB_ROW, {"item": "item_9/kerb", "units": ["m"], "printed": None,
                             "status": "missing"}],
            omitted={"2.1": "Settled from detail C-2", "item_5/open": "Read run r1"})

    def test_partly_present_open_key_fails_where_a_non_open_one_would_pass(self):
        reason = "Settled after reading"
        runs = [
            make_run("job-omit-open-8", "r1", [
                curb(),
                make_item("item_2/open_channel", words="Open channel", unit="m",
                          quantity="30", sheet="C-5", sum_text="30"),
                gate("Gate", "1 gate"),
            ], open_notes=["item_5/open"]),
            make_run("job-omit-open-8", "r2", [curb()]),
        ]
        omit = {"item_2/open_channel": reason, "item_5/open": reason}
        result = score(runs, omit=omit)
        self.check_partly_present(
            result, missing_by_run=[[], ["item_5/open"]], rows=[CURB_ROW],
            omitted={"item_2/open_channel": reason, "item_5/open": reason})

    def test_partly_present_key_is_not_shown_beside_one_every_run_has(self):
        # The lead's answer: omitted_open shows only keys every run has.
        omit = {"item_5/open": "Read run r1", "item_7/open": "Read both runs; same hatch"}
        runs = [
            make_run("job-omit-open-16", "r1", [
                curb(),
                gate("Timber gate", "1 gate"),
                make_item("item_7/open", words="Hatch", unit="each", quantity="1",
                          sheet="S-3", sum_text="1 hatch"),
            ], open_notes=["item_5/open", "item_7/open"]),
            make_run("job-omit-open-16", "r2", [
                curb(),
                make_item("item_7/open", words="Hatch cover", unit="each", quantity="1",
                          sheet="S-3", sum_text="1 cover"),
            ], open_notes=["item_7/open"]),
        ]
        result = score(runs, omit=omit)
        self.check_partly_present(result, missing_by_run=[[], ["item_5/open"]],
                                  rows=[CURB_ROW], omitted=omit)
        self.assertEqual(result["omitted_open"], {
            "item_7/open": {
                "r1": {"words": "Hatch", "sum": "1 hatch"},
                "r2": {"words": "Hatch cover", "sum": "1 cover"},
            },
        })


class OmittedOpenAbsent(unittest.TestCase):
    """Ruling 3: absent from every run, so listed in omitted_absent only, and no failure."""

    def test_absent_everywhere_passes_with_empty_omitted_open(self):
        reason = "Removed by addendum before measuring"
        runs = [
            make_run("job-omit-open-9", "r1", [curb()]),
            make_run("job-omit-open-9", "r2", [curb()]),
        ]
        result = score(runs, omit={"item_5/open": reason})
        assert_today_fields(self, result, {
            "pass": True,
            "same": True,
            "missing_by_run": [[], []],
            "rows": [CURB_ROW],
            "coverage": NO_COVERAGE[2],
            "open_rows": 0,
            "for_a_person": [],
            "omitted": {"item_5/open": reason},
            "omitted_absent": ["item_5/open"],
            "reference_unused": [],
            "omitted_open": {},
        })

    def test_absent_key_left_out_while_present_key_is_shown(self):
        omit = {
            "item_8/open": "Removed by addendum before measuring",
            "item_5/open": "Read both runs; same gate",
        }
        runs = [
            make_run("job-omit-open-10", "r1", [curb(), gate("Gate", "1 gate")],
                     open_notes=["item_5/open"]),
            make_run("job-omit-open-10", "r2", [
                curb(),
                make_item("item_5/open", words="Steel gate", unit="each", quantity=None,
                          kind="unresolved", sheet="", sum_text=""),
            ],
                     open_notes=["item_5/open"]),
        ]
        result = score(runs, omit=omit)
        assert_today_fields(self, result, {
            "pass": True,
            "same": True,
            "missing_by_run": [[], []],
            "rows": [CURB_ROW],
            "coverage": NO_COVERAGE[2],
            "open_rows": 0,
            "for_a_person": [],
            "omitted": {
                "item_5/open": "Read both runs; same gate",
                "item_8/open": "Removed by addendum before measuring",
            },
            "omitted_absent": ["item_8/open"],
            "reference_unused": [],
            "omitted_open": {
                "item_5/open": {
                    "r1": {"words": "Gate", "sum": "1 gate"},
                    "r2": {"words": "Steel gate"},
                },
            },
        })


class NonOpenOmitUnchanged(unittest.TestCase):
    """Rulings 4 and 5: other omitted keys behave as today, and omitted_open is always there."""

    def test_non_open_keys_present_in_one_run_are_still_just_dropped(self):
        omit = {
            "open": "Read both runs",
            "item_2/open_channel": "Settled from detail C-5",
            "2.1": "Settled from detail C-2",
        }
        runs = [
            make_run("job-omit-open-11", "r1", [
                curb(),
                make_item("item_2/open_channel", words="Open channel", unit="m",
                          quantity="30", sheet="C-5", sum_text="30"),
                make_item("open", words="Open grate", unit="each", quantity="4",
                          sheet="C-6", sum_text="4"),
            ]),
            make_run("job-omit-open-11", "r2", [
                curb(),
                make_item("2.1", words="Drain", unit="m", quantity="20",
                          sheet="C-2", sum_text="20"),
            ]),
        ]
        result = score(runs, omit=omit)
        assert_today_fields(self, result, {
            "pass": True,
            "same": True,
            "missing_by_run": [[], []],
            "rows": [CURB_ROW],
            "coverage": NO_COVERAGE[2],
            "open_rows": 0,
            "for_a_person": [],
            "omitted": {
                "2.1": "Settled from detail C-2",
                "item_2/open_channel": "Settled from detail C-5",
                "open": "Read both runs",
            },
            "omitted_absent": [],
            "reference_unused": [],
            "omitted_open": {},
        })
        self.assertEqual(list(result["omitted"]), ["2.1", "item_2/open_channel", "open"])

    def test_non_open_omit_present_in_three_runs_is_dropped_and_not_shown(self):
        runs = [
            make_run("job-omit-open-12", name, [
                curb(),
                make_item("2.1", words="Drain", unit="m", quantity=quantity,
                          sheet="C-2", sum_text=quantity),
            ])
            for name, quantity in (("r1", "20"), ("r2", "40"), ("r3", "60"))
        ]
        result = score(runs, omit={"2.1": "Settled by estimator"})
        assert_today_fields(self, result, {
            "pass": True,
            "same": True,
            "missing_by_run": [[], [], []],
            "rows": [CURB_ROW],
            "coverage": NO_COVERAGE[3],
            "open_rows": 0,
            "for_a_person": [],
            "omitted": {"2.1": "Settled by estimator"},
            "omitted_absent": [],
            "reference_unused": [],
            "omitted_open": {},
        })

    def test_omitted_open_is_present_and_empty_without_omits(self):
        runs = [
            make_run("job-omit-open-13", "r1", [curb(), gate("Gate", "1 gate")],
                     open_notes=["item_5/open"]),
            make_run("job-omit-open-13", "r2", [curb(), gate("Gate", "1 gate")],
                     open_notes=["item_5/open"]),
        ]
        for call in ({}, {"omit": None}, {"omit": {}}):
            with self.subTest(call=call):
                result = score(runs, **call)
                self.assertFalse(result["pass"])
                self.assertEqual(result["open_rows"], 1)
                self.assertEqual(result["omitted"], {})
                self.assertIn("omitted_open", result)
                self.assertEqual(result["omitted_open"], {})


class CommandLine(unittest.TestCase):
    """Ruling 6: `python3 -m freebid.score ... --omit FILE` prints the same fields."""

    def run_main(self, folder, runs, omit):
        paths = []
        for index, run in enumerate(runs):
            path = Path(folder) / f"run_{index}.json"
            path.write_text(json.dumps(run), encoding="utf-8")
            paths.append(str(path))
        omit_path = Path(folder) / "omit.json"
        omit_path.write_text(json.dumps(omit), encoding="utf-8")
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            code = main([*paths, "--omit", str(omit_path)])
        return code, json.loads(printed.getvalue())

    def test_main_prints_omitted_open_and_fails_a_partly_present_key(self):
        reason = "Read both runs; same gate"
        everywhere = [
            make_run("job-omit-open-14", "r1", [curb(), gate("Timber gate", "1 gate")],
                     open_notes=["item_5/open"]),
            make_run("job-omit-open-14", "r2", [curb(), gate("Gate", "1 timber gate")],
                     open_notes=["item_5/open"]),
        ]
        partly = [
            make_run("job-omit-open-15", "r1", [curb(), gate("Timber gate", "1 gate")],
                     open_notes=["item_5/open"]),
            make_run("job-omit-open-15", "r2", [curb()]),
        ]
        with tempfile.TemporaryDirectory() as folder:
            code, payload = self.run_main(folder, everywhere, {"item_5/open": reason})
        with self.subTest(case="present in every run"):
            self.assertEqual(code, 0)
            assert_today_fields(self, payload, {
                "pass": True,
                "same": True,
                "missing_by_run": [[], []],
                "rows": [CURB_ROW],
                "coverage": NO_COVERAGE[2],
                "open_rows": 0,
                "for_a_person": [],
                "omitted": {"item_5/open": reason},
                "omitted_absent": [],
                "reference_unused": [],
                "omitted_open": {
                    "item_5/open": {
                        "r1": {"words": "Timber gate", "sum": "1 gate"},
                        "r2": {"words": "Gate", "sum": "1 timber gate"},
                    },
                },
            })

        with tempfile.TemporaryDirectory() as folder:
            code, payload = self.run_main(folder, partly, {"item_5/open": reason})
        with self.subTest(case="present in one run only"):
            self.assertEqual(payload["missing_by_run"], [[], ["item_5/open"]])
            self.assertFalse(payload["same"])
            self.assertFalse(payload["pass"])
            self.assertEqual(code, 1)
            self.assertEqual(payload["rows"], [CURB_ROW])
            self.assertEqual(payload["open_rows"], 0)
            self.assertIn("omitted_open", payload)


if __name__ == "__main__":
    unittest.main()
