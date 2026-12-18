"""Measure a buried-pipe trench and check that two measurements agree.

The rules behind every formula are in rules/MEASURING.md. Every number comes in
as decimal text and goes out rounded once, so two runs can be compared exactly.
Nothing here fills in a default: a job passes every value it uses.
"""

import re
import unicodedata
from decimal import (ROUND_HALF_UP, Context, Decimal, DivisionByZero, Inexact,
                     InvalidOperation, Overflow, localcontext)

PI = Decimal("3.141592653589793")
PLACES = Decimal("0.0001")
# Plain decimal text only: no exponents, spaces, underscores or signs other than minus.
NUMBER = re.compile(r"-?[0-9]{1,15}(?:\.[0-9]{1,12})?")
# Inputs hold at most 27 digits, so the longest product (bedding to order) needs
# well under 200. Inexact is trapped: if a sum were ever rounded, it raises
# instead of giving a slightly wrong ceiling or comparison.
EXACT = Context(prec=400, traps=[InvalidOperation, DivisionByZero, Overflow, Inexact])
ROUNDING = Context(prec=400, rounding=ROUND_HALF_UP, traps=[InvalidOperation, Overflow])
# Control, format and space characters, and marks that only change the letter before them.
INVISIBLE = {"Cc", "Cf", "Zs", "Zl", "Zp", "Mn", "Me"}
# Letters and a symbol by category, but they print as nothing on their own.
BLANK_LETTERS = "\u115f\u1160\u2800\u3164\uffa0"

INPUTS = ("od_mm", "invert_depth_m", "length_m", "walls", "surface")
PARAMS = ("min_width_m", "side_clearance_m", "bedding_below_m", "cover_above_m",
          "slope_h_per_v", "support_depth_m", "swell", "truck_m3",
          "bedding_compaction", "bedding_waste", "cutback_m")
CHOICES = {"walls": ("vertical", "sloped"), "surface": ("paved", "unpaved")}
# Zero would make a trench, a pipe or a truck that does not exist.
ABOVE_ZERO = ("od_mm", "invert_depth_m", "length_m", "min_width_m", "truck_m3")
# Nova Scotia allows a sloped wall no steeper than 1 m rise to 1 m run.
SAFE_SLOPE = Decimal(1)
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
    return str(value.quantize(PLACES, context=ROUNDING))


def _filled(value):
    """Text with at least one visible character."""
    return isinstance(value, str) and any(
        not char.isspace() and unicodedata.category(char) not in INVISIBLE
        and char not in BLANK_LETTERS for char in value)


def _ceiling(amount, size):
    whole, rest = divmod(amount, size)
    return int(whole) + (rest > 0)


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

    with localcontext(EXACT):
        od = value["od_mm"] / 1000
        _require(od + value["cover_above_m"] <= value["invert_depth_m"], "cover_above_ground")
        length = value["length_m"]
        slope = value["slope_h_per_v"]
        width = max(value["min_width_m"], od + 2 * value["side_clearance_m"])
        depth = value["invert_depth_m"] + value["bedding_below_m"]
        zone_depth = value["bedding_below_m"] + od + value["cover_above_m"]
        sloped = raw["walls"] == "sloped"
        top = width + 2 * depth * slope if sloped else width
        excavation = (width + top) / 2 * depth * length
        zone = width * zone_depth * length
        pipe = PI * (od / 2) ** 2 * length
        bedding = zone - pipe
        loose = zone * (1 + value["swell"])
        order = bedding * (1 + value["bedding_compaction"]) * (1 + value["bedding_waste"])
        paving = (top + 2 * value["cutback_m"]) * length if raw["surface"] == "paved" else Decimal(0)
        unsafe_walls = not sloped or slope < SAFE_SLOPE
        result = {
            "width_m": width,
            "depth_m": depth,
            "top_width_m": top,
            "excavation_m3": excavation,
            "bedding_m3": bedding,
            "backfill_m3": excavation - zone,
            "haul_bank_m3": zone,
            "haul_loose_m3": loose,
            "truck_loads": _ceiling(loose, value["truck_m3"]),
            "bedding_order_m3": order,
            "paving_m2": paving,
            "needs_support": depth > value["support_depth_m"] and unsafe_walls,
        }
    return {name: _out(amount) if isinstance(amount, Decimal) else amount
            for name, amount in result.items()}


def agree(a, b, tolerance):
    """Compare two separate measurements of one quantity. Never averages them."""
    first, second, limit = _number(a), _number(b), _number(tolerance)
    _require(min(first, second, limit) >= 0, "not_positive")
    with localcontext(EXACT):
        larger = max(first, second)
        gap = abs(first - second)
        if not larger:
            return {"agree": True, "difference": "0.0000"}
        # Compare gap / larger <= limit without dividing, so nothing is rounded.
        together = gap <= limit * larger
        # Round gap / larger half up to 4 places from an exact quotient and remainder.
        whole, rest = divmod(gap * 10000, larger)
        whole += 2 * rest >= larger
        shown = _out(whole.scaleb(-4))
    return {"agree": together, "difference": shown}


def same_items(runs):
    """Show which item codes each separate run left out."""
    _require(isinstance(runs, list) and len(runs) >= 2, "too_few_runs")
    for run in runs:
        _require(isinstance(run, list), "bad_choice")
        for code in run:
            _require(_filled(code), "bad_choice")
        _require(len(set(run)) == len(run), "duplicate_item")
    union = sorted(set().union(*runs))
    missing = [[code for code in union if code not in run] for run in runs]
    return {"same": not any(missing), "union": union, "missing_by_run": missing}


def _positive_text(value):
    if not isinstance(value, str) or not NUMBER.fullmatch(value):
        return False
    return Decimal(value) > 0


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
