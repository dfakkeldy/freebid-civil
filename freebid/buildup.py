"""Build each rate from its parts and spread the costs that have no pay item.

Use price(job) for a first draft and pass the returned state to every later call.
A changed issued term or source, or an allocation ID that the state has not seen,
holds its item until reprice=[item] makes a fresh basis, even if the old terms
come back first. A new pay item clears the check on every shared list and a new
shared cost starts unchecked. Mark the list unchecked and then checked, or use
recheck=[name].

accept=True records that a person accepted what the last call showed. It covers
the whole job only when nothing is held. After that any different input, even one
that moves no price, is not final until someone accepts again. Only the order of
rows and the spelling of a decimal, such as 40 and 40.0, may differ.

A blank fact holds its line, and an unknown cost holds every shared cost it would
help to spread. A line that was held needs a new acceptance, even if its old price
comes back. An invalid input raises ValueError and nothing is priced. No rate,
waste, waiting term or distance has a default. A job with no markup of the client's
own takes 10 percent and says so in its warnings. A price made with it must be shown
before it can be accepted. A client's markup, even 0, wins.
Whether a rate may be used on a paid job is not checked here. Neither acceptance nor
totals.final grants permission to submit.

A line the buyer pays by the quantity actually laid (pay_basis "remeasured") divides
its target, or its imported amount, by our own measured quantity. Any other line divides by the form's
quantity. The form always prints and extends its own quantity.
"""

import re
from dataclasses import dataclass
from fractions import Fraction
from math import ceil

from .codec import canonical, digest, require
from .estimate import _allocate, text
from .pricing import _fields, _portion
from .record import _source_index
from .resources import Hold, cents, money, nonnegative, number, positive


_SHARED_KINDS = ("hourly", "unit_cost")
_PARTS = ("stone", "selection", "grade_premium", "loading", "transport")
_ZERO = " zero_rate_reason zero_rate_reviewed"
_TWICE = " same_cost_reason same_cost_reviewed"
_TONNES = ("t", "tonne", "tonnes", "metric tonne", "metric tonnes")
_PAY_BASES = ("remeasured", "fixed_quantity")
# The only units that rules/MEASURING.md writes with a figure in them, as people also type them.
_SUPERSCRIPT_UNITS = {"m²": "m2", "m³": "m3", "m³ loose": "m3 loose"}
# Overhead and profit when the client gives no markup of their own.
_DEFAULT_MARKUP = "0.10"
# Lists of rows. The order of any other list means low, likely and high.
_ROWS = frozenset("sources resources supply_options grades targets sensitivity_km".split())
_DECIMALS = frozenset(
    "markup_rate pay_quantity amount imported_amount quantity production_per_hour hours "
    "round_up_to_shifts count rate rate_per_hour burden_rate waste_rate events minutes_each "
    "free_minutes block_minutes distance_km sensitivity_km stone_per_t selection_per_t loading_per_t "
    "transport_per_t_km needed_t loss_rate premium_per_t days hours_per_day".split())
# What each kind needs, and the reason it gives while that field is blank.
_RESOURCE_FIELDS = {
    "hourly": dict(count="missing_amount", rate_per_hour="missing_amount", burden_rate="missing_burden"),
    "material": dict(rate="missing_amount", waste_rate="missing_waste"),
    "unit_cost": dict(quantity="missing_amount", rate="missing_amount"),
    "waiting": dict(events="waiting_time_unknown", minutes_each="waiting_time_unknown",
                    terms="waiting_terms_unknown", terms_ref="waiting_terms_unknown"),
    "delivered": dict(grades="missing_quantity", selection_per_t="missing_amount", stone_per_t="missing_amount",
                      loading_per_t="missing_amount", transport_per_t_km="missing_amount",
                      source_ref="supply_source_not_supported", distance_ref="haul_distance_not_supported",
                      distance_km="haul_distance_not_supported"),
}
# A zero here is a free gift of work or goods, so it needs a reason and a review.
_CHARGES = ("rate", "rate_per_hour", "stone_per_t", "loading_per_t", "transport_per_t_km")
_UNSUPPORTED = ("supply_source_not_supported", "haul_distance_not_supported")
_RANGES = dict(dict.fromkeys((*_CHARGES, "selection_per_t", "events", "minutes_each"), nonnegative),
               count=positive, quantity=positive, burden_rate=_portion, waste_rate=_portion)


# Reading. A blank becomes None with a reason. Anything invalid raises here,
# before any price is worked out.

def _blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def _one(value, parse):
    return None if _blank(value) else parse(value)


def _columns(value, parse, *, falling=False):
    """Read one figure or [low, likely, high] in cost order."""
    values = value if isinstance(value, list) else [value] * 3
    require(len(values) == 3, "range_shape")
    parsed = [_one(v, parse) for v in values]
    known = [v for v in parsed if v is not None]
    require(known == sorted(known, reverse=falling), "range_inverted")
    return None if len(known) < 3 else tuple(parsed)


def _has_zero(value):
    """See a zero that is typed, even while another column is still blank."""
    return any(not _blank(v) and number(v) == 0 for v in (value if isinstance(value, list) else [value]))


def _whole_cents(value):
    amount = positive(value) * 100
    require(amount.denominator == 1, "fractional_cent")
    return int(amount)


def _note(gaps, value, reason):
    if value is None and reason not in gaps:
        gaps.append(reason)
    return value


def _words(value, field, gaps):
    return _note(gaps, _one(value, lambda v: text(v, field)), "missing_" + field.replace(" ", "_"))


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


def _flag(value, field):
    require(_blank(value) or type(value) is bool, "invalid_" + field)
    return None if _blank(value) else value


def _ref(value, docs):
    if _blank(value):
        return None
    require(isinstance(value, str) and value in docs, "missing_source")
    return value


def _table(value):
    require(isinstance(value, dict), "table_shape")
    for key in value:
        text(key, "id")
    return value


def _unique(rows, reason):
    require(isinstance(rows, list), "expected_list")
    seen = set()
    for row in rows:
        require(isinstance(row, dict), "row_shape")
        key = text(row.get("id"), "id")
        require(key not in seen, reason)
        seen.add(key)
    return rows


def _read_terms(value):
    names = "free_minutes charge block_minutes rate_per_hour"
    terms = dict.fromkeys(names.split()) if _blank(value) else value
    _fields(terms, names)
    rule, block = _one(terms["charge"], str), _one(terms["block_minutes"], positive)
    require(rule in (None, "started_block", "exact_minutes"), "unknown_charge_rule")
    require(rule != "exact_minutes" or block is None, "conflicting_waiting_terms")
    return dict(free=_one(terms["free_minutes"], nonnegative), rule=rule, block=block,
                rate=_columns(terms["rate_per_hour"], nonnegative))


def _read_grades(value):
    if _blank(value):
        return None
    grades = []
    for grade in _unique(value, "duplicate_grade_id"):
        _fields(grade, "id needed_t loss_rate premium_per_t premium_includes")
        inside = _one(grade["premium_includes"], lambda v: v)
        require(inside in (None, [], ["selection"]), "unknown_premium_part")
        grades.append(dict(needed=_columns(grade["needed_t"], positive), loss=_columns(grade["loss_rate"], _portion),
                           premium=_columns(grade["premium_per_t"], nonnegative), includes=inside,
                           includes_selection=bool(inside)))
    require(grades, "empty_grades")
    return grades


def _read_trials(value):
    trials = [] if _blank(value) else value
    require(isinstance(trials, list), "expected_list")
    return [(km, nonnegative(km)) for km in trials if not _blank(km)]


def _read_field(name, value, docs):
    """Read one field of a resource. It is read the same way while the kind is still blank."""
    if name in _RANGES:
        return _columns(value, _RANGES[name])
    if name.endswith("_ref"):
        return _ref(value, docs)
    if name.endswith("_reviewed"):
        return _flag(value, name)
    if name.endswith("_reason"):
        return _one(value, lambda words: text(words, "reason"))
    if name == "distance_km":
        return _one(value, nonnegative)
    return dict(terms=_read_terms, grades=_read_grades, sensitivity_km=_read_trials)[name](value)


def _resource_gaps(kind, seen, row):
    """List everything that is open on one resource. Its cost is known only when this is empty.

    A range with a blank in it is read as unknown, so a zero is looked for in the row as typed."""
    if kind is None:
        # Nobody can tell which fields it needs, so no other reason is given.
        return ["missing_kind"]
    gaps = []
    terms, grades = seen.get("terms"), seen.get("grades") or []
    for name, reason in _RESOURCE_FIELDS[kind].items():
        if name == "selection_per_t" and grades and all(grade["includes_selection"] for grade in grades):
            continue
        _note(gaps, seen[name], reason)
    for grade in grades:
        for name, reason in (("needed", "missing_quantity"), ("loss", "missing_loss"), ("premium", "missing_amount"),
                             ("includes", "missing_premium_includes")):
            _note(gaps, grade[name], reason)
    if terms and (None in (terms["free"], terms["rate"], terms["rule"])
                  or terms["rule"] == "started_block" and terms["block"] is None):
        _note(gaps, None, "waiting_terms_unknown")
    charges = [row[name] for name in _CHARGES if name in row]
    charges += [] if _blank(row.get("terms")) else [row["terms"]["rate_per_hour"]]
    if any(map(_has_zero, charges)) and not (seen.get("zero_rate_reason") and seen.get("zero_rate_reviewed")):
        gaps.append("zero_rate_not_reviewed")
    # A supply option shows its first reason, so a blank figure comes before a missing source.
    return sorted(gaps, key=_UNSUPPORTED.__contains__)


def _read_resource(row, docs, kinds, refusal):
    kind = None if _blank(row.get("kind")) else row["kind"]
    require(kind is None or (isinstance(kind, str) and kind in _RESOURCE_FIELDS), "unknown_resource")
    require(kind is None or kind in kinds, refusal)
    possible = kinds if kind is None else (kind,)
    names = " ".join(name for one in possible for name in _RESOURCE_FIELDS[one])
    extra = _ZERO + (_TWICE if kinds is _SHARED_KINDS else "") + (" sensitivity_km" if "delivered" in possible else "")
    if kind is None:
        _fields(row, "id kind", names + extra)
    else:
        _fields(row, "id kind " + names, extra)
    seen = {name: _read_field(name, value, docs) for name, value in row.items() if name not in ("id", "kind")}
    # The arithmetic knows each figure by the first word of its name, such as burden or stone.
    figures = {name.partition("_")[0]: value for name, value in seen.items()
               if name in _RANGES or name in ("grades", "distance_km")}
    if kind == "delivered":
        figures.update(selection=figures["selection"] or (0, 0, 0), grades=figures["grades"] or [])
    return dict(figures, **seen.get("terms", {}), id=row["id"], kind=kind, gaps=_resource_gaps(kind, seen, row),
                trials=seen.get("sensitivity_km", []),
                refs={name: ref for name, ref in seen.items() if name.endswith("_ref")},
                separate=bool(seen.get("same_cost_reason") and seen.get("same_cost_reviewed")))


def _read_resources(rows, docs, kinds=tuple(_RESOURCE_FIELDS), refusal="unknown_resource"):
    rows = _unique([] if _blank(rows) else rows, "duplicate_resource_id")
    return [_read_resource(row, docs, kinds, refusal) for row in rows]


def _read_activity(item, kinds):
    """Return the quantity of work, its unit, the hours it takes and what is open about them.

    A stated activity or shift must be whole, even on an item with no crew. With a
    blank left in it nobody could tell whether our quantity differs from the form's.
    Only an output that is left out altogether may stay out, while nothing needs it."""
    work, shift, gaps, steps = item.get("activity"), item.get("shift"), [], []
    if not _blank(shift):
        _fields(shift, "hours round_up_to_shifts")
        steps = [_one(shift[key], positive) for key in ("hours", "round_up_to_shifts")]
    late = ["missing_shift"] if None in steps or ("shift" in item and not steps and not _blank(work)) else []
    if _blank(work):
        # A stated shift has nothing to round, so it needs an activity as much as a crew does.
        needed = ["missing_activity"] if steps or {"hourly", "material"} & kinds else []
        return dict(quantity=None, unit=None, hours=None, gaps=needed + late, partial=False)
    _fields(work, "quantity unit", "production_per_hour production_unit")
    unit = _words(work["unit"], "activity unit", gaps)
    quantity = _note(gaps, _columns(work["quantity"], positive), "missing_quantity")
    output = _columns(work.get("production_per_hour"), nonnegative, falling=True)
    if output is None and ("production_per_hour" in work or steps or "hourly" in kinds):
        gaps.append("missing_output")
    if _has_zero(work.get("production_per_hour")):
        gaps.append("zero_output")
    made = _one(work.get("production_unit"), lambda written: text(written, "production unit"))
    if "production_unit" in work and (made is None or unit and not _same_unit(made, unit)):
        gaps.append("output_unit_differs")
    gaps += late
    hours = None
    if output and not gaps:
        hours = _hours(quantity, output)
        if steps:
            hours = tuple(_whole_shifts(h, steps[0] * steps[1]) for h in hours)
    # Some columns measured and some blank. Nobody can tell yet what the blank ones divide by.
    columns = work["quantity"] if isinstance(work["quantity"], list) else []
    partial = any(map(_blank, columns)) and not all(map(_blank, columns))
    return dict(quantity=quantity, unit=unit, hours=hours, gaps=gaps, partial=partial)


def _included(item):
    return _flag(item["included"], "included")


def _chosen_supply(item):
    """Return the one delivered resource. A blank kind could be another, so then nobody can tell."""
    supplies = [r for r in item["resources"] if r["kind"] in (None, "delivered")]
    return supplies[0] if [r["kind"] for r in supplies] == ["delivered"] else None


def _read_item(item, docs):
    _fields(item, "allocation_id words pay_quantity unit included price_basis",
            "activity shift resources supply_options imported_amount pay_basis")
    cost, offer = [], []
    words, unit = (_words(item[field], field, offer) for field in ("words", "unit"))
    given = _note(offer, _one(item["pay_quantity"], nonnegative), "missing_pay_quantity")
    if given == 0:
        offer.append("nonpositive_pay_quantity")
    require(not given or given == 1 or not _same_unit(unit, "lump sum"), "lump_sum_quantity_must_be_one")
    pay = _one(item.get("pay_basis"), lambda v: v)
    require(pay is None or (isinstance(pay, str) and pay in _PAY_BASES), "unknown_pay_basis")
    require(pay != "remeasured" or not _same_unit(unit, "lump sum"), "lump_sum_cannot_be_remeasured")
    included = _note(cost, _included(item), "missing_included")
    basis = _note(cost, _one(item["price_basis"], lambda v: v), "missing_price_basis")
    require(basis in (None, "build_up", "imported_all_in"), "unknown_price_basis")
    # An item that may or may not be in the job is held with it, never dropped.
    result = dict(id=text(item["allocation_id"], "allocation id"), words=words, unit=unit, quantity=given or None,
                  printed_quantity=item["pay_quantity"], included=included is not False, basis=basis,
                  pay_basis=pay, resources=[], options=[], amount=None)
    if "imported_amount" in item:
        require(basis != "build_up", "mixed_price_basis")
        result["amount"] = _columns(item["imported_amount"], _whole_cents)
    # Other supplies are checked on every item, whatever becomes of them.
    options = _read_resources(item.get("supply_options"), docs, ("delivered",), "invalid_supply_option")
    if basis == "imported_all_in":
        # The price covers the whole line. Parts and supplies left on the item are ignored.
        require("imported_amount" in item, "missing_imported_amount")
        _note(offer, result["amount"], "missing_amount")
    else:
        result.update(resources=_read_resources(item.get("resources"), docs), options=options)
        require(not {r["id"] for r in options} & {r["id"] for r in result["resources"]},
                "invalid_supply_option")
    kinds = {r["kind"] for r in result["resources"]}
    result["work"] = _read_activity(item, kinds)
    if basis != "imported_all_in":
        cost += result["work"]["gaps"]
        if basis and not kinds:
            cost.append("missing_build_up")
        if result["options"] and None not in kinds and not _chosen_supply(result):
            # Another supply is listed, so one supply must be the chosen one. Nobody has chosen yet.
            cost.append("unclear_chosen_supply")
    result["open_cost"] = [dict(reason=reason) for reason in cost] + [
        dict(reason=reason, resource=r["id"]) for r in result["resources"] for reason in r["gaps"]]
    result["open_offer"] = offer
    # Keep the place of each reference. The same two sources swapped is a change.
    sources = {r["id"]: {role: ref and [ref, *docs[ref]] for role, ref in r["refs"].items()}
               for r in result["resources"] if r["refs"]}
    terms = dict(words=words, unit=_unit(unit), quantity=str(given), sources=sources)
    if pay:
        # A job written before pay_basis existed keeps the terms it was priced on.
        terms["pay_basis"] = pay
    result["terms"] = digest(terms)
    return result


def _read_shared(cost, items, docs):
    _fields(cost, "words covered_by targets targets_checked resources", "days hours_per_day")
    gaps = []
    _words(cost["words"], "words", gaps)
    targets = cost["targets"]
    require(isinstance(targets, list), "expected_list")
    require(targets, "empty_target_list")
    require(all(isinstance(key, str) and key in items for key in targets), "unknown_target")
    require(len(set(targets)) == len(targets), "repeated_target")
    checked = _flag(cost["targets_checked"], "targets_checked") is True
    cover = cost["covered_by"]
    require(cover is None or (isinstance(cover, str) and cover in items), "unknown_covering_item")
    resources = _read_resources(cost["resources"], docs, _SHARED_KINDS, "unsupported_shared_resource")
    if not resources:
        gaps.append("missing_build_up")
    for reason in (reason for r in resources for reason in r["gaps"]):
        _note(gaps, None, reason)
    days = _columns(cost.get("days"), nonnegative)
    daily = _columns(cost.get("hours_per_day"), positive)
    crew = any(r["kind"] == "hourly" for r in resources)
    for name, value in (("days", days), ("hours_per_day", daily)):
        if name in cost or crew:
            _note(gaps, value, "missing_" + name)
    hours = None if None in (days, daily) else tuple(d * h for d, h in zip(days, daily))
    return dict(targets=targets, checked=checked, covered_by=cover, gaps=gaps,
                resources=resources, work=dict(quantity=None, unit=None, hours=hours))


def _read(job):
    canonical(job)
    _fields(job, "id paid sources items optional_items buyer_fixed shared_costs takes_no_shared_cost",
            "markup_rate")
    text(job["id"], "id")
    _flag(job["paid"], "paid")
    index = _source_index(job["sources"]) if job["sources"] != [] else {}
    # A reference must name one of these IDs, so this covers the references as well.
    require(all(name == name.strip() for key in index for name in key), "outer_space")
    docs = {key: (revision, doc["sha256"]) for (key, revision), doc in index.items()}
    require(len(docs) == len(index), "ambiguous_source")
    base, options, fixed = (_table(job[key]) for key in ("items", "optional_items", "buyer_fixed"))
    numbers = [*base, *options, *fixed]
    require(base or options, "empty_schedule")
    require(len(set(numbers)) == len(numbers), "duplicate_item_number")
    items = {key: _read_item(row, docs) for key, row in {**base, **options}.items()}
    items = {key: items[key] for key in sorted(items, key=_number)}
    require(len({item["id"] for item in items.values()}) == len(items), "duplicate_allocation_id")
    sums = {}
    for key in sorted(fixed, key=_number):
        _fields(fixed[key], "words amount")
        gaps = []
        words = _words(fixed[key]["words"], "words", gaps)
        amount = _note(gaps, _one(fixed[key]["amount"], _whole_cents), "missing_amount")
        # A held sum has no amount anywhere, even if one was typed.
        sums[key] = dict(words=words, amount=None if gaps else amount, gaps=gaps)
    shared = {key: _read_shared(row, items, docs)
              for key, row in sorted(_table(job["shared_costs"]).items())}
    exempt = _table(job["takes_no_shared_cost"])
    require(exempt.keys() <= items.keys(), "unknown_item")
    exempt = {key for key, reason in exempt.items() if not _blank(reason) and text(reason, "reason")}
    require(not any(exempt & set(cost["targets"]) for cost in shared.values()
                    if cost["covered_by"] is None), "target_takes_no_shared_cost")
    # A markup left out, null or blank means the client gave none. A partly blank range still holds.
    client = not _blank(job.get("markup_rate"))
    markup = _columns(job["markup_rate"] if client else _DEFAULT_MARKUP, _portion)
    return items, sums, shared, exempt, markup, client


# Arithmetic. Exact dollars inside each step, whole cents where the rules round.

def _number(key):
    """Sort display numbers as people read them, so 2 comes before 10."""
    return [(0, int(part), "") if re.fullmatch("[0-9]+", part) else (1, 0, part)
            for part in re.split("([0-9]+)", key) if part], key


def _hours(quantity, output):
    return tuple(q / p for q, p in zip(quantity, output))


def _whole_shifts(hours, step):
    return ceil(hours / step) * step


def _burdened(hourly, burden):
    return hourly * (1 + burden)


def _with_waste(quantity, waste):
    return quantity * (1 + waste)


def _billed_minutes(minutes, free, block):
    """One visit. Free time comes off first and then whole blocks apply."""
    late = max(minutes - free, 0)
    return late if block is None else ceil(late / block) * block


def _waiting_cost(events, minutes, hourly):
    return events * minutes / 60 * hourly


def _extra_tonnes(needed, loss):
    return needed * loss


def _delivered(supply, distance):
    """Keep the tonnes needed and the tonnes lost apart. Round each part once."""
    needed, bought, per_km, columns = [], [], [], []
    for c in range(3):
        parts = dict.fromkeys((*_PARTS, "losses"), Fraction(0))
        tonnes = extra = Fraction(0)
        for grade in supply["grades"]:
            selection = 0 if grade["includes_selection"] else supply["selection"][c]
            each = (supply["stone"][c], selection, grade["premium"][c], supply["loading"][c],
                    supply["transport"][c] * distance)
            lost = _extra_tonnes(grade["needed"][c], grade["loss"][c])
            for name, cost in zip(_PARTS, each):
                parts[name] += grade["needed"][c] * cost
            parts["losses"] += lost * sum(each)
            tonnes += grade["needed"][c]
            extra += lost
        needed.append(tonnes)
        bought.append(tonnes + extra)
        per_km.append((tonnes + extra) * supply["transport"][c])
        columns.append({name: cents(value) for name, value in parts.items()})
    return dict(needed=needed, bought=bought, per_km=per_km, total=tuple(sum(p.values()) for p in columns),
                parts={name: [p[name] for p in columns] for name in columns[0]})


def _component(resource, work):
    """Return whole cents for each column, or None while a figure is unknown."""
    if resource["gaps"]:
        return None
    kind = resource["kind"]
    if kind == "delivered":
        return _delivered(resource, resource["distance"])["total"]
    if kind == "unit_cost":
        costs = [q * r for q, r in zip(resource["quantity"], resource["rate"])]
    elif kind == "waiting":
        costs = [_waiting_cost(n, _billed_minutes(m, resource["free"], resource["block"]), r)
                 for n, m, r in zip(resource["events"], resource["minutes"], resource["rate"])]
    elif kind == "material":
        if work["quantity"] is None:
            return None
        costs = [_with_waste(q, w) * r
                 for q, w, r in zip(work["quantity"], resource["waste"], resource["rate"])]
    else:
        if work["hours"] is None:
            return None
        costs = [n * h * _burdened(r, b) for n, h, r, b in
                 zip(resource["count"], work["hours"], resource["rate"], resource["burden"])]
    return tuple(map(cents, costs))


def _sharers(cost, items):
    """Return targets in item order. An excluded one stays on the list and takes no share."""
    return [key for key, item in items.items() if item["included"] and key in cost["targets"]]


def _shares(amount, costs):
    """Spread one amount over {allocation ID: direct cents}, one column at a time."""
    columns = [_allocate(amount[c], {key: cost[c] for key, cost in costs.items()})[1]
               for c in range(3)]
    return {key: tuple(column[key] for column in columns) for key in costs}


def _spread(ready):
    """Round each shared cost by itself. A share is never a base for another cost."""
    return {name: _shares(amount, costs) for name, (amount, costs) in ready.items()}


def _markup(direct, shared, factor):
    return cents(Fraction(direct + shared, 100) * factor)


def _form(target, quantity):
    """The form shows a rounded rate, so extend that rate and not the target."""
    shown = cents(Fraction(target, 100) / quantity)
    return shown, cents(quantity * Fraction(shown, 100))


def _pay_basis_form(target, quantity, divisor):
    """Return the rate, the form's extension and what we expect to be paid.

    The rate is the target over the quantity we expect to be paid for. Unless the
    line is remeasured that is the form's own quantity, and the two extensions are one."""
    shown, paid = _form(target, divisor)
    return shown, paid if divisor == quantity else cents(quantity * Fraction(shown, 100)), paid


def _form_total(forms, fixed):
    return _sum([*forms, *fixed])


def _sum(rows):
    rows = list(rows)
    return tuple(map(sum, zip(*rows))) if rows else None


def _less(left, right):
    return tuple(a - b for a, b in zip(left, right))


def _money(values):
    return None if values is None else [money(value) for value in values]


def _exact(values):
    return None if values is None else [str(value) for value in values]


# Verdicts. Each thing is judged once, in the order cost, shared cost, line. A fixed
# sum is judged as it is read. Whatever is unknown is None from there on, so no
# later step has to ask again whether something is held.

_HELD = dict(status="held", **dict.fromkeys((
    "direct", "shared", "shared_by_row", "loaded_cost", "markup", "target", "form_rate", "form",
    "variance", "contribution")))


def _judge_cost(item):
    """Return the direct cost, or None while anything behind it is open or it is not ours to know."""
    if item["open_cost"] or item["basis"] == "imported_all_in":
        return None
    return _sum(_component(r, item["work"]) for r in item["resources"])


def _view(item):
    """Show every part that is known, and the trial distances of each haul."""
    work, waits, loads, trials = item["work"], {}, {}, []
    parts = {r["id"]: _component(r, work) for r in item["resources"]}
    for r in item["resources"]:
        key = r["id"]
        if r["kind"] == "waiting":
            known = r["events"] is not None and r["minutes"] is not None
            waits[key] = [n * m / 60 for n, m in zip(r["events"], r["minutes"])] if known else None
        if r["kind"] == "delivered" and not r["gaps"]:
            haul = _delivered(r, r["distance"])
            loads[key] = dict(
                needed_t=_exact(haul["needed"]), bought_t=_exact(haul["bought"]),
                parts={name: _money(cost) for name, cost in haul["parts"].items()},
                total=_money(haul["total"]), cost_per_extra_km=_exact(haul["per_km"]),
                cost_per_needed_t=_exact(Fraction(t, 100) / n for t, n in zip(haul["total"], haul["needed"])))
        if r["kind"] == "delivered" and (r["gaps"] or r["trials"]) and set(r["gaps"]) <= set(_UNSUPPORTED):
            trials.append(dict(
                resource=key, chosen=None, cost_per_extra_km=_exact(_delivered(r, 0)["per_km"]),
                rows=[dict(distance_km=km, total=_money(_delivered(r, distance)["total"]))
                      for km, distance in r["trials"]]))
    return dict(crew_hours=_exact(work["hours"]), waiting_hours={k: _exact(v) for k, v in waits.items()},
                delivered=loads, components={k: _money(v) for k, v in parts.items()}), trials


def _compare(item):
    """Show other supplies beside the chosen one. Never pick the cheapest."""
    chosen, work, rows = _chosen_supply(item), item["work"], []
    current = chosen and _component(chosen, work)
    for option in item["options"]:
        total, reason = _component(option, work), None
        if option["gaps"]:
            reason = option["gaps"][0]
        elif chosen is None:
            reason = "unclear_chosen_supply"
        elif current is None:
            reason = "chosen_supply_not_priced"
        elif _delivered(option, 0)["needed"] != _delivered(chosen, 0)["needed"]:
            reason = "needed_tonnes_differ"
        row = dict(id=option["id"], compared=reason is None, total=_money(total),
                   less_than_chosen=_money(_less(current, total)) if reason is None else None)
        rows.append(row if reason is None else dict(row, reason=reason))
    return rows


def _judge_shared(shared, items, directs, checks):
    """Spread, cover or hold each shared cost. One unknown base holds the whole cost. Never move its share."""
    ready, rows = {}, {}
    for name, cost in shared.items():
        parts = {r["id"]: _component(r, cost["work"]) for r in cost["resources"]}
        amount = _sum(parts.values()) if parts and None not in parts.values() else None
        rows[name] = row = dict(amount=amount, status="held", reasons=list(cost["gaps"]), shares=None,
                                components={k: _money(v) for k, v in parts.items()}, targets=[])
        if cost["covered_by"] is not None:
            # This only stops the spreading. It never moves the cost into the item.
            row.update(status="covered", reasons=[], covered_by=cost["covered_by"])
            continue
        targets = row["targets"] = _sharers(cost, items)
        if not checks[name]:
            row["reasons"].append("target_list_not_checked")
        if any(directs[key] is None for key in targets):
            row["reasons"].append("allocation_base_unknown")
        elif not targets or 0 in _sum(directs[key] for key in targets):
            row["reasons"].append("no_positive_base")
        if not row["reasons"]:
            ready[name] = amount, {items[key]["id"]: directs[key] for key in targets}
    for name, shares in _spread(ready).items():
        rows[name].update(status="spread", shares={key: shares[items[key]["id"]]
                                                   for key in rows[name]["targets"]})
    return rows


def _judge_line(key, item, direct, spread, exempt, markup):
    """Return the line in cents and why it can't be offered. It is priced only when nothing is open."""
    rows = {name: row["shares"] and row["shares"][key] for name, row in spread.items() if key in row["targets"]}
    line = dict(_HELD, direct=direct, waiting_on=[name for name, share in rows.items() if share is None])
    reasons, quantity, work = list(item["open_offer"]), item["quantity"], item["work"]
    imported, differs, divisor = item["basis"] == "imported_all_in", False, None
    if imported and rows:
        reasons.append("imported_price_on_target_list")
    if item["basis"] == "build_up":
        _note(reasons, markup, "missing_markup")
        if not rows and not exempt:
            reasons.append("item_on_no_target_list")
    # The pay basis decides what divides the selling amount, built up or imported.
    # Our measurement counts only in the form's own unit. A stale item has no fresh one.
    same = item["basis"] is not None and not item["stale"] and _same_unit(work["unit"], item["unit"])
    measured = same and None not in (quantity, work["quantity"])
    if measured and item["pay_basis"] == "remeasured":
        # The buyer pays for every unit laid, so each column divides by its own measurement.
        divisor = work["quantity"]
    # Without the pay basis nobody can tell which quantity divides. Show the cost and hold.
    differs = measured and item["pay_basis"] is None and work["quantity"] != (quantity,) * 3
    partial = same and work["partial"]
    if partial and item["pay_basis"] == "remeasured" and not any(
            row["reason"] == "missing_quantity" for row in item["open_cost"]):
        # A built-up line already holds for this, because its cost is unknown too.
        reasons.append("missing_quantity")
    differs = differs or (partial and item["pay_basis"] is None)
    if differs:
        reasons.append("missing_pay_basis")
    if direct is not None and (rows or exempt) and not line["waiting_on"]:
        share = _sum(rows.values()) or (0, 0, 0)
        loaded = _sum((direct, share))
        line.update(shared=share, shared_by_row=rows, loaded_cost=loaded)
        if markup is not None:
            charge = tuple(map(_markup, direct, share, markup))
            line.update(markup=charge, target=_sum((loaded, charge)))
    target = item["amount"] if imported and not item["stale"] else line["target"]
    if None in (target, quantity) or differs:
        return line, reasons
    shown = [_pay_basis_form(t, quantity, d) for t, d in zip(target, divisor or (quantity,) * 3)]
    if not all(form_rate for form_rate, _, _ in shown):
        reasons.append("form_rate_rounds_to_zero")
    if not reasons and not item["open_cost"]:
        form = tuple(extension for _, extension, _ in shown)
        # Rounding and margin are judged on what we expect to be paid, which is the form
        # unless the line is remeasured.
        paid = tuple(extension for _, _, extension in shown)
        line.update(status="priced", target=target, form=form, variance=_less(paid, target),
                    form_rate=tuple(form_rate for form_rate, _, _ in shown),
                    contribution=None if direct is None else _less(paid, line["loaded_cost"]))
    return line, reasons


def _show(line, view):
    figures = {name: _money(value) for name, value in line.items()
               if name not in ("status", "shared_by_row", "waiting_on")}
    shares = line["shared_by_row"]
    return dict(view, status=line["status"], waiting_on=line["waiting_on"], **figures,
                shared_by_row=None if shares is None else {name: _money(v) for name, v in shares.items()})


def _show_shared(row):
    shares = row["shares"]
    return dict({name: value for name, value in row.items() if name != "targets"}, amount=_money(row["amount"]),
                shares=None if shares is None else {key: _money(v) for key, v in shares.items()})


def _totals(lines, sums, held):
    priced = [line for line in lines.values() if line["status"] == "priced"]
    costed = [line for line in priced if line["loaded_cost"] is not None]
    fixed = [(row["amount"],) * 3 for row in sums.values() if row["amount"] is not None]
    known = not held and len(costed) == len(priced)
    forms = [line["form"] for line in priced]
    total = {key: _sum(line[key] for line in costed) if known else None
             for key in ("direct", "shared", "markup", "contribution")}
    total.update(
        our_cost=_sum([*(line["loaded_cost"] for line in costed), *fixed]) if known else None,
        known_cost=_sum([*(line["loaded_cost"] for line in costed), *fixed]),
        form_total=None if held else _form_total(forms, fixed),
        priced_subtotal=_sum([*forms, *fixed]),
        variance=None if held else _sum(line["variance"] for line in priced),
        known_contribution=_sum(line["contribution"] for line in costed),
        buyer_fixed=_sum(fixed or [(0, 0, 0)]) if len(fixed) == len(sums) else None)
    return dict({key: _money(value) for key, value in total.items()},
                margin="known" if known else "unknown")


def _buyer_form(items, lines, sums, total):
    """Print the likely column. Shared costs and items left out never get a row."""
    def likely(values):
        return None if values is None else money(values[1])

    rows = [dict(item=key, words=items[key]["words"], quantity=items[key]["printed_quantity"],
                 unit=items[key]["unit"], form_rate=likely(line["form_rate"]), form=likely(line["form"]))
            for key, line in lines.items()]
    rows += [dict(item=key, words=row["words"], quantity="1", unit="sum", form_rate=money(row["amount"]),
                  form=money(row["amount"])) for key, row in sums.items()]
    return dict(rows=rows, total=None if total is None else total[1])


def _signoffs(lines):
    rows = []
    for key, line in lines.items():
        if line["status"] != "priced":
            continue
        if line["variance"][1]:
            rows.append(dict(type="variance_signature", line=key, amount=money(line["variance"][1])))
        if line["contribution"] and line["contribution"][1] < 0:
            rows.append(dict(type="loss_acknowledgement", line=key, amount=money(-line["contribution"][1])))
    return rows


def _cost_facts(resources, work):
    """Return what each resource could match in another place: alone, with its like, and as part of the whole.

    Its like is the goods, or the hours, at the same rate, whatever the burden or waste on top."""
    amounts = {r["id"]: _component(r, work) for r in resources}
    facts, like = {key: set() for key in amounts}, {}
    for r in resources:
        key, amount = r["id"], amounts[r["id"]]
        if amount is None or not any(r.get("rate", amount)):
            # A free resource costs nothing twice, so it is part of nothing here.
            continue
        facts[key].add(("dollars", amount))
        if r["kind"] == "hourly":
            like.setdefault(("hours", r["rate"]), {})[key] = tuple(
                n * h for n, h in zip(r["count"], work["hours"]))
        elif r["kind"] == "waiting":
            like.setdefault(("hours", r["rate"]), {})[key] = tuple(
                n * _billed_minutes(m, r["free"], r["block"]) / 60 for n, m in zip(r["events"], r["minutes"]))
        elif r["kind"] in ("unit_cost", "material"):
            like.setdefault(("goods", r["rate"]), {})[key] = (
                r["quantity"] if r["kind"] == "unit_cost" else work["quantity"])
    for sort, parts in like.items():
        together = {(*sort, _sum(parts.values())), ("dollars", _sum(amounts[key] for key in parts))}
        for key, part in parts.items():
            facts[key] |= {(*sort, part)} | together
    if None not in amounts.values():
        for key, amount in amounts.items():
            if any(amount):
                facts[key].add(("dollars", _sum(amounts.values())))
    # Two nothings are not one cost typed twice.
    return {key: {fact for fact in found if any(fact[-1])} for key, found in facts.items()}


def _same_cost_twice(shared, items):
    """Find one cost typed both in an item and in a shared cost, also when covered_by was forgotten.

    Every resource that takes part is named. A cost split between two items, or into
    parts at other rates beside other costs, is not found."""
    active = {key: _cost_facts(item["resources"], item["work"]) for key, item in items.items() if item["included"]}
    return [dict(reason="same_cost_twice", item=key, resource=own, shared_cost=name, shared_resource=r["id"])
            for name, cost in shared.items() if cost["covered_by"] is None
            for there in [_cost_facts(cost["resources"], cost["work"])]
            for r in cost["resources"] if not r["separate"]
            for key, here in active.items() for own in here if here[own] & there[r["id"]]]


def _tonnes_differ(items):
    rows = []
    for key, item in items.items():
        grades = [grade["needed"] for r in item["resources"] if r["kind"] == "delivered" for grade in r["grades"]]
        if (item["included"] and _same_unit(item["unit"], *_TONNES) and item["quantity"] is not None
                and grades and None not in grades and _sum(grades) != (item["quantity"],) * 3):
            rows.append(dict(reason="delivered_tonnes_differ", item=key, needed_t=_exact(_sum(grades)),
                             pay_quantity=item["printed_quantity"]))
    return rows


def _warnings(paid, items, shared, client):
    """Point out what this calculator cannot settle. A warning never changes a price."""
    rows = [dict(reason="rate_rights_not_checked")] if paid else []
    rows += [] if client else [dict(reason="default_markup_used", rate=_DEFAULT_MARKUP)]
    rows += _tonnes_differ(items)
    for name, cost in shared.items():
        if cost["covered_by"] is not None:
            cover = items[cost["covered_by"]]
            if not cover["included"] or not ({r["id"] for r in cost["resources"]}
                                             <= {r["id"] for r in cover["resources"]}):
                rows.append(dict(reason="cost_not_seen_in_covering_item", shared_cost=name,
                                 item=cost["covered_by"]))
    return rows


@dataclass(frozen=True)
class BuildUpState:
    """What the last call priced and accepted, by allocation ID and never by display number.

    terms holds the issued terms and sources that each item was last priced on. It is
    None once they have changed, until a reprice. accepted holds one digest for each
    price. offer is the digest of the whole job as it was accepted. It stays None when
    anything was held at that moment."""

    job: str
    input_digest: str
    terms: tuple
    accepted: tuple
    lists: tuple
    offer: str | None = None
    # True when the prices last shown used the 10% default markup. A state saved before
    # the default existed has never shown such a price.
    markup_default: bool = False
    # The offer digest of each price the last call showed. A state saved before this existed
    # counts only its accepted prices as shown.
    shown: tuple | None = None


def _as_given(value, field=None):
    """Fix the order of rows and the spelling of decimals. Keep every other difference."""
    if isinstance(value, dict):
        # The reasons in this table are text, whatever the item number looks like.
        return {key: child if key == "takes_no_shared_cost" else _as_given(child, key)
                for key, child in value.items()}
    if isinstance(value, list):
        rows = [_as_given(child, field) for child in value]
        return sorted(rows, key=canonical) if field in _ROWS else rows
    if field in _DECIMALS and not _blank(value):
        try:
            return str(number(value))
        except Hold:
            # Only a part left on an imported line can reach this. It is ignored but still counts.
            # The mark keeps it apart from a good figure, which is stored as a fraction.
            return ["not a decimal", value]
    return value


def _check_state(state):
    def pairs(rows, key, value):
        return (isinstance(rows, tuple) and all(isinstance(row, tuple) and len(row) == 2
                                                and key(row[0]) and value(row[1]) for row in rows)
                and len({row[0] for row in rows}) == len(rows))

    def word(value):
        return isinstance(value, str)

    def term(value):
        return value is None or word(value)

    def words(value):
        return isinstance(value, tuple) and all(map(word, value))

    require(isinstance(state, BuildUpState) and word(state.job) and word(state.input_digest)
            and (state.offer is None or word(state.offer)) and type(state.markup_default) is bool
            and (state.shown is None or pairs(state.shown, lambda key: words(key) and len(key) == 2, word))
            and pairs(state.terms, word, term)
            and pairs(state.accepted, lambda key: words(key) and len(key) == 2, word)
            and pairs(state.lists, word, lambda seen: seen is None or words(seen)), "invalid_state")


def _prior(job, given, items, sums, shared, previous, reprice, recheck, accept):
    require(type(accept) is bool, "invalid_accept")
    for chosen, allowed, reason in ((reprice, items, "invalid_reprice"), (recheck, shared, "invalid_recheck")):
        require(isinstance(chosen, (list, tuple)) and all(isinstance(k, str) for k in chosen)
                and len(set(chosen)) == len(chosen) and set(chosen) <= set(allowed), reason)
    if previous is not None:
        _check_state(previous)
        require(previous.job == job["id"], "wrong_job")
    if accept:
        require(previous is not None and not reprice and not recheck
                and previous.input_digest == given, "review_changed_inputs")
    if previous is None:
        return {}, {}, {}
    # Forget whatever left the job. If the same ID comes back it is new again.
    ids = {item["id"] for item in items.values()}
    names = {("item", key) for key in ids} | {("buyer_fixed", key) for key in sums}
    return ({key: terms for key, terms in previous.terms if key in ids},
            {key: offer for key, offer in previous.accepted if key in names},
            {name: seen and tuple(key for key in seen if key in ids)
             for name, seen in previous.lists if name in shared})


def _check_lists(shared, included, lists, recheck, first):
    """A check covers the pay items that were in the job when a person made it.

    None means marked as not checked. An empty tuple means the mark is there but it
    covers nothing, as on a shared cost that the last state did not know."""
    current = {}
    for name, cost in shared.items():
        seen = lists.get(name, None if first else ())
        if not cost["checked"]:
            seen = None
        elif seen is None or name in recheck:
            seen = tuple(sorted(included))
        lists[name] = seen
        current[name] = seen is not None and included <= set(seen)
    return current


def price(job, previous=None, *, reprice=(), recheck=(), accept=False):
    """Price every line, then the totals, the buyer's form and what still blocks them."""
    try:
        items, sums, shared, exempt, markup, client = _read(job)
    except Hold as exc:
        # The shared helpers call every bad figure a hold. Here it refuses the job.
        raise ValueError(str(exc)) from None
    given = digest(_as_given(job))
    terms, accepted, lists = _prior(job, given, items, sums, shared, previous, reprice, recheck, accept)
    for key, item in items.items():
        item["stale"] = None
        if previous is None or key in reprice:
            terms[item["id"]] = item["terms"]
        elif item["id"] not in terms:
            item["stale"] = "new_item_needs_reprice"
        elif terms[item["id"]] != item["terms"]:
            # Forget the old terms. If they come back, the item still waits for a reprice.
            item["stale"], terms[item["id"]] = "stale_basis", None
        if item["stale"]:
            item["open_cost"].insert(0, dict(reason=item["stale"]))
    active = {key: item for key, item in items.items() if item["included"]}
    checks = _check_lists(shared, {item["id"] for item in active.values()}, lists, recheck,
                          previous is None)

    directs = {key: _judge_cost(item) for key, item in active.items()}
    spread = _judge_shared(shared, items, directs, checks)
    lines, shown, trials, options = {}, {}, [], []
    holds = [dict(job=job["id"], reason=reason) for reason, held in
             (("nothing_included", not active), ("missing_paid", _blank(job["paid"]))) if held]
    for key, item in active.items():
        lines[key], reasons = _judge_line(key, item, directs[key], spread, key in exempt, markup)
        holds += [dict(item=key, **row) for row in item["open_cost"]]
        holds += [dict(item=key, reason=reason) for reason in reasons]
        view = dict.fromkeys(("crew_hours", "waiting_hours", "delivered", "components"))
        if not item["stale"] and item["basis"] != "imported_all_in":
            # The parts of a stale item belong to its old terms, so they stay hidden.
            view, rows = _view(item)
            trials += [dict(item=key, **row) for row in rows]
            options += [dict(item=key, **row) for row in _compare(item)]
        shown[key] = _show(lines[key], view)
    holds += [dict(shared_cost=name, reason=reason) for name, row in spread.items() for reason in row["reasons"]]
    holds += [dict(buyer_fixed=key, reason=reason) for key, row in sums.items() for reason in row["gaps"]]

    # A price stays accepted only while its issued terms and every shown figure stay the same.
    # Whatever is held has no price, so nothing accepted before survives the hold.
    offers = {("item", items[key]["id"]): (key, line["status"] == "priced" and
                                           digest(dict(terms=items[key]["terms"], line=shown[key])))
              for key, line in lines.items()}
    offers.update({("buyer_fixed", key): (key, row["amount"] is not None and digest(row))
                   for key, row in sums.items()})
    # An item taken out of the job loses its acceptance. Put back, it is accepted again or not at all.
    for name in [name for name in accepted if name not in offers]:
        del accepted[name]
    # A price made with the default markup must be shown before anyone can accept it. A state
    # that never showed the default, such as one saved before it existed, accepts none of them.
    unseen = not client and not (previous and previous.markup_default)
    # Accept only a price that was shown. Different code can work the same inputs to a new price.
    seen = dict((previous.accepted if previous.shown is None else previous.shown) if previous else ())
    pending = []
    for name, (key, offer) in offers.items():
        withheld = (unseen and name[0] == "item" and items[key]["basis"] == "build_up") or seen.get(name) != offer
        if not offer:
            accepted.pop(name, None)
        elif accept and not withheld:
            accepted[name] = offer
        elif accepted.get(name) != offer:
            pending.append(key)

    # A line can keep its price while the job around it changes. The whole job is one offer.
    twice = _same_cost_twice(shared, items)
    totals = _totals(lines, sums, holds)
    if not client:
        # Only the default adds to the whole-job digest, so an unchanged old job stays accepted.
        totals["markup_source"] = "default"
    costs = {name: _show_shared(row) for name, row in spread.items()}
    whole = digest(dict(job=given, lines=shown, shared_costs=costs, totals=totals))
    totals["markup_source"] = "client" if client else "default"
    offer = previous.offer if previous else None
    if accept:
        offer = None if holds or twice or pending else whole
    reasons = ["held_line"] * bool(holds) + ["same_cost_twice"] * bool(twice)
    if pending:
        reasons.append("new_price_not_accepted")
    elif not reasons and offer != whole:
        reasons.append("whole_job_not_accepted")
    totals.update(final=not reasons, not_final=reasons)
    state = BuildUpState(job["id"], given, tuple(terms.items()), tuple(accepted.items()),
                         tuple(lists.items()), offer, not client,
                         tuple((name, offer) for name, (_, offer) in offers.items() if offer))
    return dict(
        lines=shown, totals=totals, holds=holds, sensitivity=trials, supply_options=options,
        shared_costs=costs,
        excluded={key: dict(status="excluded", shared=None, form_rate=None, form=None)
                  for key, item in items.items() if not item["included"]},
        held_items=[key for key, line in lines.items() if line["status"] == "held"],
        priced_items=[key for key, line in lines.items() if line["status"] == "priced"],
        buyer_form=_buyer_form(items, lines, sums, totals["form_total"]),
        signoffs=_signoffs(lines), pending=pending,
        warnings=twice + _warnings(job["paid"] is True, items, shared, client), state=state)
