"""Score separate measuring runs of one job against each other.

Each run measures the job on its own. A row agrees only when every run measured
the item in the same unit and the lowest and highest quantities are within the
tolerance. For keys ending in /open, only presence is compared and a person
reads the runs' words. Such a row is "open_present" and, like any row a person
must read, it keeps the job from passing. A number copied from the buyer's
printed list is never a measurement.

Omitting a key, with a reason, drops it from the rows. An omitted key ending in
/open is still checked for presence: a run that lacks it is listed in
missing_by_run and the job fails. When every run has it, "omitted_open" shows
each run's words (and sum, when given), so the person who omitted it can see
what they settled. When no run has it, it is listed in "omitted_absent".
Omission reasons and references are inputs: no job data lives here.

    python3 -m freebid.score RUN.json RUN.json ... [--omit FILE] [--reference FILE] [--tolerance T]

Prints the result as JSON. Exit 0 if it passes, 1 if not, 2 on a bad input.
"""

import argparse
import json
import sys
from decimal import Decimal

from .measure import MeasureError, _filled, _number, _require, agree, coverage, same_items

RUN_FIELDS = ("job", "run", "item_list", "items", "coverage", "open")
ITEM_FIELDS = ("item", "words", "unit", "quantity", "kind", "sheet", "sum")
ITEM_LISTS = ("printed", "standard")
KINDS = ("drawing", "measured", "unresolved")
OPEN = ("unresolved_all", "printed_only", "open_present")


def _text(value):
    _require(isinstance(value, str), "bad_choice")
    return value


def _quantity(value):
    """Decimal text, never below zero."""
    _require(_number(value) >= 0, "not_positive")
    return value


def _optional_quantity(value):
    """Decimal text or null."""
    return value if value is None else _quantity(value)


def _check_run(run):
    _require(isinstance(run, dict), "missing_field")
    for name in RUN_FIELDS:
        _require(name in run, "missing_field")
    _require(isinstance(run["items"], list) and isinstance(run["open"], list), "missing_field")
    for entry in run["items"]:
        _require(isinstance(entry, dict), "missing_field")
        for name in ITEM_FIELDS:
            _require(name in entry, "missing_field")
    _require(_filled(run["job"]), "bad_choice")
    _text(run["run"])
    _require(run["item_list"] in ITEM_LISTS, "bad_choice")
    for note in run["open"]:
        _text(note)
    for entry in run["items"]:
        _require(_filled(entry["item"]) and _filled(entry["unit"]), "bad_choice")
        # A key with spaces around it would not match its omit or its /open suffix.
        _require(entry["item"] == entry["item"].strip(), "bad_choice")
        for name in ("words", "sheet", "sum"):
            _text(entry[name])
        # A person reads the words of an open or omitted row, so they can't be blank.
        _require(_filled(entry["words"]), "bad_choice")
        _require(entry["kind"] in KINDS, "bad_choice")
        _optional_quantity(entry["quantity"])
        _optional_quantity(entry.get("printed_quantity"))
        # A measurement names the sheet it came from and the sum that gives it.
        if not _unmeasured(entry):
            _require(_filled(entry["sheet"]) and _filled(entry["sum"]), "missing_source")
    keys = [entry["item"] for entry in run["items"]]
    _require(len(set(keys)) == len(keys), "duplicate_item")


def _check_reference(reference):
    _require(isinstance(reference, dict), "missing_field")
    for key, entry in reference.items():
        _require(isinstance(entry, dict) and "quantity" in entry and "unit" in entry,
                 "missing_field")
        _require(_filled(key) and _filled(entry["unit"]), "bad_choice")
        _quantity(entry["quantity"])


def _unmeasured(entry):
    return entry["quantity"] is None or entry["kind"] == "unresolved"


def _worse(first, second):
    """The comparison with the larger difference; on a tie, the one that does not agree."""
    return max(first, second, key=lambda result: (Decimal(result["difference"]), not result["agree"]))


def _printed(entries):
    given = {entry["printed_quantity"] for entry in entries
             if entry.get("printed_quantity") is not None}
    if not given:
        return None
    return given.pop() if len(given) == 1 else "differs"


def _open_detail(entries, names):
    """Each run's words, and its sum when filled, in the order the runs were given."""
    runs = {}
    for name, entry in zip(names, entries):
        detail = {"words": entry["words"]}
        if _filled(entry["sum"]):
            detail["sum"] = entry["sum"]
        runs[name] = detail
    return runs


def _row(key, entries, names, tolerance):
    units = sorted({entry["unit"] for entry in entries})
    row = {"item": key, "units": units, "printed": _printed(entries)}
    if key.endswith("/open"):
        if len(entries) < len(names):
            row["status"] = "missing"
            return row
        row["status"] = "open_present"
        row["runs"] = _open_detail(entries, names)
        return row
    unmeasured = [_unmeasured(entry) for entry in entries]
    if len(units) > 1:
        row["status"] = "unit_differs"
    elif len(entries) < len(names):
        row["status"] = "missing"
    elif all(unmeasured):
        row["status"] = "printed_only" if row["printed"] is not None else "unresolved_all"
    elif any(unmeasured):
        row["status"] = "unresolved_some"
    else:
        # Lowest and highest as given; the first run wins a tie between equal texts.
        texts = [entry["quantity"] for entry in entries]
        low = min(texts, key=Decimal)
        high = max(texts, key=Decimal)
        result = agree(low, high, tolerance)
        row.update(status="agree" if result["agree"] else "differs",
                   low=low, high=high, difference=result["difference"])
        if row["printed"] not in (None, "differs"):
            row["against_printed"] = _worse(agree(high, row["printed"], tolerance),
                                            agree(low, row["printed"], tolerance))
    return row


def _against_reference(entries, wanted, tolerance):
    if wanted is None:
        return {"status": "no_reference", "worst_difference": None}
    if any(entry["unit"] != wanted["unit"] for entry in entries):
        return {"status": "unit_differs", "worst_difference": None}
    worst = None
    for entry in entries:
        result = agree(entry["quantity"], wanted["quantity"], tolerance)
        worst = result if worst is None else _worse(worst, result)
    return {"status": "agree" if worst["agree"] else "differs",
            "worst_difference": worst["difference"]}


def score(runs, omit=None, reference=None, tolerance="0.02"):
    """Compare separate runs item by item. Never averages them."""
    _require(isinstance(runs, list) and len(runs) >= 2, "too_few_runs")
    for run in runs:
        _check_run(run)
    _require(len({run["job"] for run in runs}) == 1, "job_differs")
    # One file given twice must not count as two separate runs.
    names = [run["run"] for run in runs]
    _require(all(_filled(name) for name in names) and len(set(names)) == len(names),
             "duplicate_run")
    if omit is None:
        omit = {}
    _require(isinstance(omit, dict), "missing_field")
    for key, reason in omit.items():
        _require(_filled(key) and key == key.strip(), "bad_choice")
        _require(_filled(reason), "missing_reason")
    if reference is not None:
        _check_reference(reference)
    _require(_number(tolerance) >= 0, "not_positive")

    dropped = set(omit)
    # An omitted /open key makes no row, but every run must still have it.
    held = {key for key in dropped if key.endswith("/open")}
    by_run = [{entry["item"]: entry for entry in run["items"]} for run in runs]
    everywhere = {key for items in by_run for key in items}
    seen = same_items([[key for key in items if key not in dropped or key in held]
                       for items in by_run])

    rows = []
    for key in seen["union"]:
        if key in dropped:
            continue
        entries = [items[key] for items in by_run if key in items]
        row = _row(key, entries, names, tolerance)
        if reference is not None and row["status"] in ("agree", "differs"):
            row["reference"] = _against_reference(entries, reference.get(key), tolerance)
        rows.append(row)

    states = [coverage(run["coverage"]) for run in runs]
    covered = {item: [state[item] for state in states] for item in states[0]}
    passed = seen["same"] and all(
        row["status"] == "agree"
        and (reference is None or row["reference"]["status"] == "agree") for row in rows)
    return {
        "pass": passed,
        "same": seen["same"],
        "missing_by_run": seen["missing_by_run"],
        "rows": rows,
        "coverage": covered,
        "open_rows": sum(row["status"] in OPEN for row in rows),
        "omitted": dict(sorted(omit.items())),
        "omitted_absent": sorted(dropped - everywhere),
        # Shown only when every run has the key; missing_by_run lists the others.
        "omitted_open": {key: _open_detail([items[key] for items in by_run], names)
                         for key in sorted(held) if all(key in items for items in by_run)},
        "reference_unused": sorted(set(reference or ()) - {
            key for key in seen["union"] if not key.endswith("/open")
        }),
    }


def _unique(pairs):
    # A field given twice would let the second copy hide the first.
    keys = [key for key, _ in pairs]
    _require(len(set(keys)) == len(keys), "duplicate_field")
    return dict(pairs)


def _load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle, object_pairs_hook=_unique)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m freebid.score",
                                     description="Score separate measuring runs of one job.")
    parser.add_argument("runs", nargs="+", metavar="RUN.json")
    parser.add_argument("--omit", metavar="FILE", help="JSON object mapping each omitted item to a reason")
    parser.add_argument("--reference", metavar="FILE",
                        help='JSON object {item: {"quantity": text, "unit": text}}')
    parser.add_argument("--tolerance", default="0.02")
    args = parser.parse_args(argv)
    try:
        runs = [_load(path) for path in args.runs]
        omit = _load(args.omit) if args.omit is not None else {}
        _require(isinstance(omit, dict), "missing_field")
        reference = None
        if args.reference is not None:
            reference = _load(args.reference)
            # A given reference file always checks; null must not turn the check off.
            _require(isinstance(reference, dict), "missing_field")
        result = score(runs, omit=omit, reference=reference, tolerance=args.tolerance)
    except OSError:
        print(json.dumps({"error": "unreadable_file"}))
        return 2
    except ValueError as error:
        # MeasureError and json.JSONDecodeError are both ValueError.
        code = error.code if isinstance(error, MeasureError) else "bad_json"
        print(json.dumps({"error": code}))
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
