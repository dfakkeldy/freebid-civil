"""Score separate measuring runs of one job against each other.

Each run measures the job on its own. A row agrees only when every run measured
the item in the same unit and the lowest and highest quantities are within the
tolerance. For keys ending in /open, only presence is compared and a person
reads the runs' words. Such a row is "open_present" and keeps the job from
passing until that person omits it with a reason. A number copied from the buyer's
printed list is never a measurement.

Any other row that every run marks "unresolved", in one unit, is agreement that the
documents don't give the number. It is listed in "for_a_person", who settles it
once, and it doesn't fail the job. Its row's "runs" shows each run's subtotal,
words and sum (when given), and subtotals are never compared. A reference can fail
it: if the reference does not call the row unresolved too, all the runs missed its
number. A job with rows fails if none of them agrees on a number. Where no run
measured the row but not every run says "unresolved", the row is "printed_only" or
"unmeasured_all", and fails.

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
import re
import sys
from decimal import Decimal

from .measure import BLANK_LETTERS, MeasureError, _filled, _number, _require, agree, coverage, same_items

RUN_FIELDS = ("job", "run", "item_list", "items", "coverage", "open")
ITEM_FIELDS = ("item", "words", "unit", "quantity", "kind", "sheet", "sum")
ITEM_LISTS = ("printed", "standard")
KINDS = ("drawing", "measured", "unresolved")
OPEN = ("unresolved_all", "unmeasured_all", "printed_only", "open_present")
# These show nothing on their own, but str.isprintable lets them through: letters, joiners, fillers and a
# note head that are never drawn, then the variation selectors, which only choose how the character before
# them is drawn. The list holds every such character that Unicode ignores by default, and the few it doesn't.
BLANKS = BLANK_LETTERS + "\u034f\u17b4\u17b5\u2d7f\U0001107f\U00013441\U00013442\U00016fe4\U0001d159"
SELECTORS = "\u180b-\u180f\ufe00-\ufe0f\U000e0100-\U000e01ef"
# A selector after a visible character outside ASCII, such as a heart, is part of what shows.
UNSEEN = re.compile(f"(?:[{BLANKS}]|(?<![^\\x00-\\x7f{BLANKS}{SELECTORS}])[{SELECTORS}])")
UNSEEN_BESIDE = re.compile(f"(?:^|/){UNSEEN.pattern}|{UNSEEN.pattern}(?:/|\\Z)")


def _text(value):
    _require(isinstance(value, str), "bad_choice")
    return value


def _key(value):
    """An item's key. A space or an invisible character beside it would hide its omit or its /open suffix.

    An accent, or the mark that makes a heart red, shows, so it stays."""
    _require(_filled(value) and value == value.strip() and value.isprintable(), "bad_choice")
    # One inside the suffix hides it just as well as one beside it.
    _require(not UNSEEN_BESIDE.search(value)
             and UNSEEN.sub("", value).endswith("/open") == value.endswith("/open"), "bad_choice")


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
        _key(entry["item"])
        _require(_filled(entry["unit"]), "bad_choice")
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
        kind = entry.get("kind", "measured")
        _key(key)
        _require(_filled(entry["unit"]) and kind in KINDS, "bad_choice")
        # Only a row the reference calls unresolved may lack a number; a number there is a subtotal.
        _require(entry["quantity"] is not None or kind == "unresolved", "missing_field")
        _optional_quantity(entry["quantity"])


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


def _subtotals(entries, names):
    """What each run could measure of a row that all of them mark unresolved, for the person who settles it."""
    detail = _open_detail(entries, names)
    return {name: {"quantity": entry["quantity"], **detail[name]} for name, entry in zip(names, entries)}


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
    elif all(entry["kind"] == "unresolved" for entry in entries):
        row["status"] = "unresolved_all"
        row["runs"] = _subtotals(entries, names)
    elif all(unmeasured):
        row["status"] = "printed_only" if row["printed"] is not None else "unmeasured_all"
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


def _against_reference(status, entries, wanted, tolerance):
    if wanted is None:
        return {"status": "no_reference", "worst_difference": None}
    if any(entry["unit"] != wanted["unit"] for entry in entries):
        return {"status": "unit_differs", "worst_difference": None}
    known = wanted.get("kind") != "unresolved"
    if status == "unresolved_all":
        return {"status": "key_has_number" if known else "agree", "worst_difference": None}
    if not known:
        return {"status": "key_unresolved", "worst_difference": None}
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
        _key(key)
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
        if reference is not None and row["status"] in ("agree", "differs", "unresolved_all"):
            row["reference"] = _against_reference(row["status"], entries, reference.get(key), tolerance)
        rows.append(row)

    states = [coverage(run["coverage"]) for run in runs]
    covered = {item: [state[item] for state in states] for item in states[0]}
    passed = seen["same"] and all(
        row["status"] in ("agree", "unresolved_all")
        and (reference is None or row["reference"]["status"] == "agree") for row in rows)
    # Runs that measured nothing have not shown that they agree.
    if rows and not any(row["status"] == "agree" for row in rows):
        passed = False
    return {
        "pass": passed,
        "same": seen["same"],
        "missing_by_run": seen["missing_by_run"],
        "rows": rows,
        "coverage": covered,
        "open_rows": sum(row["status"] in OPEN for row in rows),
        "for_a_person": [row["item"] for row in rows if row["status"] == "unresolved_all"],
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


class _Once(argparse.Action):
    """An option given twice would let the second file hide the first."""

    def __call__(self, parser, namespace, values, option_string=None):
        if self.dest in getattr(namespace, "given", ()):
            parser.error(f"{option_string} given twice")
        namespace.given = {*getattr(namespace, "given", ()), self.dest}
        setattr(namespace, self.dest, values)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m freebid.score",
                                     description="Score separate measuring runs of one job.")
    parser.add_argument("runs", nargs="+", metavar="RUN.json")
    parser.add_argument("--omit", action=_Once, metavar="FILE", help="JSON object mapping each omitted item to a reason")
    parser.add_argument("--reference", action=_Once, metavar="FILE",
                        help='JSON object {item: {"quantity": text, "unit": text}}; '
                             'where the documents do not settle the number, "kind": "unresolved", '
                             'with "quantity" null or a subtotal that is never compared')
    parser.add_argument("--tolerance", action=_Once, default="0.02")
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
