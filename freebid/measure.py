"""Measure a buried-pipe trench and check that two measurements agree.

The rules behind every formula are in rules/MEASURING.md. Every number comes in
as decimal text and goes out rounded once, so two runs can be compared exactly.
Nothing here fills in a default: a job passes every value it uses.
"""

import re
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal, InvalidOperation

PI = Decimal("3.141592653589793")
PLACES = Decimal("0.0001")
# Plain decimal text only: no exponents, spaces, underscores or signs other than minus.
NUMBER = re.compile(r"-?[0-9]{1,15}(?:\.[0-9]{1,12})?")

INPUTS = ("od_mm", "invert_depth_m", "length_m", "walls", "surface")
PARAMS = ("min_width_m", "side_clearance_m", "bedding_below_m", "cover_above_m",
          "slope_h_per_v", "support_depth_m", "swell", "truck_m3",
          "bedding_compaction", "bedding_waste", "cutback_m")
CHOICES = {"walls": ("vertical", "sloped"), "surface": ("paved", "unpaved")}
# Zero would make a trench, a pipe or a truck that does not exist.
ABOVE_ZERO = ("od_mm", "invert_depth_m", "length_m", "min_width_m", "truck_m3")
COVERED = ("excavation", "fill", "truck")
SOURCE_KINDS = ("drawing", "measured")


class MeasureError(ValueError):
    """A measurement input is refused. `code` names the reason."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _require(ok, code):
    if not ok:
        raise MeasureError(code)


def _number(value):
    _require(isinstance(value, str) and NUMBER.fullmatch(value), "bad_number")
    return Decimal(value)


def _out(value):
    try:
        return str(value.quantize(PLACES, rounding=ROUND_HALF_UP))
    except InvalidOperation:
        # More digits than the decimal context holds: no real trench is this big.
        raise MeasureError("bad_number") from None


def trench(inputs, params):
    """Return the quantities of one straight pipe run between two points."""
    _require(isinstance(inputs, dict) and isinstance(params, dict), "missing_field")
    fields = {**{name: (inputs, name) for name in INPUTS},
              **{name: (params, name) for name in PARAMS}}
    # Check each kind of fault across every field before the next kind, so the
    # same bad input always gives the same error: missing, number, choice, sign.
    for source, name in fields.values():
        _require(name in source, "missing_field")
    raw = {name: source[name] for name, (source, _) in fields.items()}
    value = {name: _number(raw[name]) for name in fields if name not in CHOICES}
    for name, words in CHOICES.items():
        _require(raw[name] in words, "bad_choice")
    for name, amount in value.items():
        _require(amount > 0 if name in ABOVE_ZERO else amount >= 0, "not_positive")
    od = value["od_mm"] / 1000
    _require(od + value["cover_above_m"] <= value["invert_depth_m"], "cover_above_ground")

    length = value["length_m"]
    width = max(value["min_width_m"], od + 2 * value["side_clearance_m"])
    depth = value["invert_depth_m"] + value["bedding_below_m"]
    zone_depth = value["bedding_below_m"] + od + value["cover_above_m"]
    sloped = raw["walls"] == "sloped"
    top = width + 2 * depth * value["slope_h_per_v"] if sloped else width
    excavation = (width + top) / 2 * depth * length
    zone = width * zone_depth * length
    pipe = PI * (od / 2) ** 2 * length
    bedding = zone - pipe
    loose = zone * (1 + value["swell"])
    loads = (loose / value["truck_m3"]).to_integral_value(rounding=ROUND_CEILING)
    order = bedding * (1 + value["bedding_compaction"]) * (1 + value["bedding_waste"])
    paving = (top + 2 * value["cutback_m"]) * length if raw["surface"] == "paved" else Decimal(0)
    return {
        "width_m": _out(width),
        "depth_m": _out(depth),
        "top_width_m": _out(top),
        "excavation_m3": _out(excavation),
        "bedding_m3": _out(bedding),
        "backfill_m3": _out(excavation - zone),
        "haul_bank_m3": _out(zone),
        "haul_loose_m3": _out(loose),
        "truck_loads": int(loads),
        "bedding_order_m3": _out(order),
        "paving_m2": _out(paving),
        "needs_support": not sloped and depth > value["support_depth_m"],
    }


def agree(a, b, tolerance):
    """Compare two separate measurements of one quantity. Never averages them."""
    first, second, limit = _number(a), _number(b), _number(tolerance)
    _require(min(first, second, limit) >= 0, "not_positive")
    larger = max(first, second)
    difference = abs(first - second) / larger if larger else Decimal(0)
    return {"agree": difference <= limit, "difference": _out(difference)}


def same_items(runs):
    """Show which item codes each separate run left out."""
    _require(isinstance(runs, list) and len(runs) >= 2, "too_few_runs")
    for run in runs:
        _require(isinstance(run, list), "bad_choice")
        for code in run:
            _require(isinstance(code, str) and code.strip(), "bad_choice")
        _require(len(set(run)) == len(run), "duplicate_item")
    union = sorted(set().union(*runs))
    missing = [[code for code in union if code not in run] for run in runs]
    return {"same": not any(missing), "union": union, "missing_by_run": missing}


def _positive_text(value):
    if not isinstance(value, str) or not NUMBER.fullmatch(value):
        return False
    return Decimal(value) > 0


def _filled(value):
    return isinstance(value, str) and bool(value.strip())


def _supported(entry):
    source = entry.get("source")
    return (_positive_text(entry.get("quantity")) and isinstance(source, dict)
            and source.get("kind") in SOURCE_KINDS
            and _filled(source.get("sheet")) and _filled(source.get("sum")))


def coverage(entries):
    """Mark site cut, fill and trucking supported only by their own measured source.

    Agreement on trench quantities says nothing about these three, so each one
    stays unresolved for a person unless it has its own sheet and sum.
    """
    _require(isinstance(entries, list), "missing_field")
    for entry in entries:
        _require(isinstance(entry, dict) and entry.get("item") in COVERED, "bad_choice")
    seen = [entry["item"] for entry in entries]
    _require(len(set(seen)) == len(seen), "duplicate_item")
    found = {entry["item"]: entry for entry in entries}
    return {item: "supported" if item in found and _supported(found[item]) else "unresolved"
            for item in COVERED}
