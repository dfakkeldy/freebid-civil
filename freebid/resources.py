"""Exact resource extensions. All amounts are CAD before tax."""

import re
from fractions import Fraction
from math import ceil

from .codec import require


class Hold(ValueError):
    """An incomplete or invalid input prevents pricing."""


def number(value):
    if value is None or value == "":
        raise Hold("missing_amount")
    if not isinstance(value, str) or not re.fullmatch(r"-?[0-9]{1,15}(?:\.[0-9]{1,12})?", value):
        raise Hold("invalid_decimal")
    return Fraction(value)


def positive(value):
    amount = number(value)
    if amount <= 0:
        raise Hold("nonpositive_quantity")
    return amount


def nonnegative(value):
    amount = number(value)
    if amount < 0:
        raise Hold("negative_charge")
    return amount


def cents(amount):
    """Round nonnegative rational dollars half up, without a context precision limit."""
    if not isinstance(amount, (Fraction, int)) or amount < 0:
        raise ValueError("expected nonnegative exact dollars")
    whole, remainder = divmod(amount * 100, 1)
    return whole + (remainder * 2 >= 1)


def money(value):
    if value is None:
        return None
    dollars, pennies = divmod(abs(value), 100)
    return f"{'-' if value < 0 else ''}{dollars}.{pennies:02d}"


# How the buyer pays and what a line divides by. freebid.buildup, freebid.pricing
# and freebid.estimate all price a line this way.

_PAY_BASES = ("remeasured", "fixed_quantity")
# The only units that rules/MEASURING.md writes with a figure in them, as people also type them.
_SUPERSCRIPT_UNITS = {"m²": "m2", "m³": "m3", "m³ loose": "m3 loose"}
# Overhead and profit when the client gives no markup of their own.
_DEFAULT_MARKUP = "0.10"


def _blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def _one(value, parse):
    return None if _blank(value) else parse(value)


def _portion(value):
    fraction = nonnegative(value)
    require(fraction <= 1, "not_a_fraction")
    return fraction


def _read_columns(values, parse, *, falling=False, inverted="range_inverted"):
    """Read [low, likely, high] in cost order. A blank column stays None; the others must be in order."""
    parsed = tuple(_one(v, parse) for v in values)
    known = [v for v in parsed if v is not None]
    require(known == sorted(known, reverse=falling), inverted)
    return parsed


def _unit(written):
    """Read a unit as a person would, so that T, t and t. are the same."""
    return written and written.casefold().removesuffix(".")


def _spelling(written):
    """Write a unit as rules/MEASURING.md spells it, so that M2., m2 and m² are the same.

    Only comparisons use this. The issued terms keep _unit, so old jobs keep their digest."""
    unit = _unit(written)
    return unit and _SUPERSCRIPT_UNITS.get(unit, unit)


def _same_unit(written, *others):
    return written is not None and _spelling(written) in map(_spelling, others)


def _read_pay_basis(value, unit, lump=False):
    """Return remeasured, fixed_quantity or None for a blank. A lump sum is never remeasured."""
    basis = _one(value, lambda v: v)
    if not (basis is None or (isinstance(basis, str) and basis in _PAY_BASES)):
        raise Hold("unknown_pay_basis")
    if basis == "remeasured" and (lump or _same_unit(unit, "lump sum")):
        raise Hold("lump_sum_cannot_be_remeasured")
    return basis


def _markup(direct, shared, factor):
    return cents(Fraction(direct + shared, 100) * factor)


def _form(target, quantity):
    """The form shows a rounded rate, so extend that rate and not the target."""
    shown = cents(Fraction(target, 100) / quantity)
    return shown, cents(quantity * Fraction(shown, 100))


def _pay_basis_form(target, quantity, divisor, form=_form):
    """Return the rate, the form's extension and what we expect to be paid.

    The rate is the target over the quantity we expect to be paid for. Unless the
    line is remeasured that is the form's own quantity, and the two extensions are one.
    freebid.buildup passes its own form, which its fault checks replace."""
    shown, paid = form(target, divisor)
    return shown, paid if divisor == quantity else cents(quantity * Fraction(shown, 100)), paid


def _zero_reviewed(resource):
    """A zero rate stands only with a written reason and a review."""
    reason = resource.get("zero_rate_reason")
    return bool(isinstance(reason, str) and reason.strip() and resource.get("zero_rate_reviewed") is True)


def rate(resource, field):
    value = nonnegative(resource.get(field))
    if not value and not _zero_reviewed(resource):
        raise Hold("zero_rate_needs_reason_and_review")
    return value


def loads_for(quantity, haul):
    loose = positive(quantity) * positive(haul.get("swell"))
    capacity = positive(haul.get("loose_m3_per_load"))
    return loose, capacity, ceil(loose / capacity)


def disposal(quantity, haul, resource):
    loose, capacity, count = loads_for(quantity, haul)
    if count > 100_000:
        raise Hold("too_many_loads_to_list")
    return dict(loose_m3=loose, loads=str(count),
                load_sizes_loose_m3=[capacity] * (count - 1) + [loose - (count - 1) * capacity],
                component_cost=money(cents(count * rate(resource, "rate_per_load"))))


def fleet(loads, cycle, terms):
    required = loads * positive(cycle) / 60
    trucks = required / positive(terms.get("billed_hours_per_truck"))
    return dict(truck_hours_required=required, trucks_before_rounding_up=trucks,
                trucks=str(ceil(trucks)))


def fixed_trucks(loads, interval, cycle, terms):
    result = fleet(loads, cycle, terms)
    count = int(result["trucks"])
    # Keep the quoted fleet. Dispatch each truck only after its prior return.
    spacing = max(count * interval, positive(cycle))
    rotations, index = divmod(loads - 1, count)
    start = rotations * spacing + index * interval
    end = start + positive(cycle)
    result.update(last_start_minute=start, last_return_minute=end,
                  same_truck_interval_minutes=spacing)
    if end > positive(terms.get("last_return_allowed_minute")):
        return dict(result, outcome="held", component_cost=None, reason="return_after_quoted_window")
    hours = count * positive(terms["billed_hours_per_truck"])
    return dict(result, truck_hours_paid=hours, outcome="included",
                component_cost=money(cents(hours * rate(terms, "rate_per_hour"))))


def overtime(span, terms):
    minimum = positive(terms.get("minimum_hours"))
    block = positive(terms.get("overtime_block_minutes"))
    hourly = rate(terms, "rate_per_hour")
    blocks = ceil(max(0, span - minimum * 60) / block)
    extra = blocks * block * hourly / 60
    return dict(overtime_blocks=str(blocks), overtime=money(cents(extra)),
                truck_cost=money(cents(minimum * hourly + extra)))


def hourly_trucks(loads, interval, cycle, terms):
    count = positive(terms.get("trucks"))
    if count.denominator != 1 or count > min(loads, 10_000):
        raise Hold("invalid_fleet")
    count = int(count)
    spacing = max(interval * count, cycle)
    trucks = []
    for index in range(count):
        trips = 1 + (loads - index - 1) // count
        first = index * interval
        span = (trips - 1) * spacing + cycle
        charges = overtime(span, terms)
        trucks.append(dict(truck=str(index + 1), loads=str(trips), first_start=first,
                           last_return=first + span, span_minutes=span,
                           cost=charges.pop("truck_cost"), **charges))
    total = sum(number(t["cost"]) for t in trucks)
    extra = sum(number(t["overtime"]) for t in trucks)
    return dict(trucks=trucks, overtime_total=money(cents(extra)),
                component_cost=money(cents(total)))


def component(line, resource, billing_confirmed=False):
    kind = resource["kind"]
    if kind == "unit_cost":
        cost = positive(resource.get("quantity")) * rate(resource, "rate")
        return dict(component_cost=money(cents(cost)))
    activity = line.get("activity", {})
    if not activity.get("unit"):
        raise Hold("missing_unit")
    quantity = positive(activity.get("quantity"))
    if kind == "material":
        cost = quantity * (1 + nonnegative(resource.get("waste_rate"))) * rate(resource, "rate")
        return dict(component_cost=money(cents(cost)))
    if kind == "started_load":
        _, _, loads = loads_for(activity["quantity"], line["haul"])
        return dict(component_cost=money(cents(loads * rate(resource, "rate_per_load"))))
    production = number(activity.get("production_per_hour"))
    if production <= 0:
        raise Hold("zero_production")
    hours = quantity / production
    if kind == "hourly":
        paid = max(hours, nonnegative(resource.get("minimum_hours", "0")))
        hourly = rate(resource, "rate_per_hour") * (1 + nonnegative(resource.get("burden_rate")))
        return dict(hours=paid, crew_hours=hours, component_cost=money(cents(positive(resource.get("count")) * paid * hourly)))
    if kind not in ("truck_block", "truck_hourly"):
        raise Hold("unknown_resource")
    if billing_confirmed is not True:
        raise Hold("billing_terms_unconfirmed")
    haul = line["haul"]
    loose, capacity, loads = loads_for(activity["quantity"], haul)
    cycle = positive(haul.get("cycle_minutes"))
    interval = capacity / positive(haul["swell"]) / production * 60
    start = (loads - 1) * interval
    timing = dict(crew_hours=hours, loose_m3=loose, loads=str(loads),
                  start_interval_minutes=interval, last_start_minute=start,
                  last_return_minute=start + cycle)
    if kind == "truck_block":
        charges = fixed_trucks(loads, interval, haul["cycle_minutes"], resource)
        if charges.pop("outcome") == "held":
            raise Hold(charges["reason"])
        cost = charges.pop("component_cost")
        timing.update(charges)
        charges = dict(component_cost=cost)
    else:
        charges = hourly_trucks(loads, interval, cycle, resource)
        end = max(truck["last_return"] for truck in charges["trucks"])
        timing.update(last_start_minute=end - cycle, last_return_minute=end,
                      same_truck_interval_minutes=max(interval * positive(resource["trucks"]), cycle))
    # The crew quote covers production hours. Surface delay without assuming a standby rate.
    timing["unpriced_wait_minutes"] = timing["last_start_minute"] - start
    return dict(haul_timing=timing, **charges)
