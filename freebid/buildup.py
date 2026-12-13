"""Build each rate from its parts and spread the costs that have no pay item.

Use price(job) for a first draft and pass the returned state to every later call.
A changed issued term or source, or an allocation ID that the state has not seen,
holds its item until reprice=[item] makes a fresh basis. A new pay item clears the
check on every shared list and a new shared cost starts unchecked. Mark the list
unchecked and then checked, or use recheck=[name].

accept=True records that a person accepted what the last call showed. It covers
the whole job only when nothing is held. After that any different input, even one
that moves no price, is not final until someone accepts again. Only the order of
rows and the spelling of a decimal, such as 40 and 40.0, may differ.

A blank fact holds its line. An invalid input raises ValueError and nothing is
priced. No rate, waste, waiting term, distance or markup has a default. Whether a
rate may be used on a paid job is not checked here. Neither acceptance nor
totals.final grants permission to submit.
"""

import re
from dataclasses import dataclass
from fractions import Fraction
from math import ceil

from .codec import canonical, digest, require
from .estimate import _allocate, text
from .pricing import _fields, _portion
from .record import _source_index
from .resources import Hold, cents, money, nonnegative, number, positive, rate


_SHARED_KINDS = ("hourly", "unit_cost")
_PARTS = ("stone", "selection", "grade_premium", "loading", "transport")
_ZERO = " zero_rate_reason zero_rate_reviewed"
_TWICE = " same_cost_reason same_cost_reviewed"
_TONNES = ("t", "tonne", "tonnes", "metric tonne", "metric tonnes")
# Lists of rows. The order of any other list means low, likely and high.
_ROWS = frozenset("sources resources supply_options grades targets sensitivity_km".split())
_DECIMALS = frozenset(
    "markup_rate pay_quantity amount imported_amount quantity production_per_hour hours "
    "round_up_to_shifts count rate rate_per_hour burden_rate waste_rate events minutes_each "
    "free_minutes block_minutes distance_km sensitivity_km stone_per_t selection_per_t loading_per_t "
    "transport_per_t_km needed_t loss_rate premium_per_t days hours_per_day".split())
_PORTIONS = frozenset("burden_rate waste_rate loss_rate".split())
_RESOURCE_FIELDS = {
    "hourly": "count rate_per_hour burden_rate",
    "material": "rate waste_rate",
    "unit_cost": "quantity rate",
    "waiting": "events minutes_each terms terms_ref",
    "delivered": "source_ref distance_ref distance_km stone_per_t selection_per_t "
                 "loading_per_t transport_per_t_km grades",
}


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


def _flag(value, field):
    require(_blank(value) or type(value) is bool, "invalid_" + field)
    return None if _blank(value) else value


def _charge(value, row, gaps, reason="missing_amount"):
    """A zero charge for work or goods needs a reason and a review."""
    values = _note(gaps, _columns(value, nonnegative), reason)
    if values and 0 in values:
        try:
            rate(dict(row, charge="0"), "charge")
        except Hold as exc:
            _note(gaps, None, str(exc))
    return values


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


def _read_waiting(row, docs, gaps):
    names = "free_minutes charge block_minutes rate_per_hour"
    terms = dict.fromkeys(names.split()) if _blank(row["terms"]) else row["terms"]
    _fields(terms, names)
    events = _note(gaps, _columns(row["events"], nonnegative), "waiting_time_unknown")
    minutes = _note(gaps, _columns(row["minutes_each"], nonnegative), "waiting_time_unknown")
    unknown = "waiting_terms_unknown"
    ref = _note(gaps, _ref(row["terms_ref"], docs), unknown)
    free = _note(gaps, _one(terms["free_minutes"], nonnegative), unknown)
    hourly = _charge(terms["rate_per_hour"], row, gaps, unknown)
    block = _one(terms["block_minutes"], positive)
    rule = _note(gaps, _one(terms["charge"], str), unknown)
    require(rule in (None, "started_block", "exact_minutes"), "unknown_charge_rule")
    if rule == "started_block":
        _note(gaps, block, unknown)
    require(rule != "exact_minutes" or block is None, "conflicting_waiting_terms")
    return dict(events=events, minutes=minutes, free=free, block=block, rate=hourly,
                refs=dict(terms_ref=ref))


def _read_delivered(row, docs, gaps):
    source = _ref(row["source_ref"], docs)
    road = _ref(row["distance_ref"], docs)
    distance = _one(row["distance_km"], nonnegative)
    trials = [] if _blank(row.get("sensitivity_km")) else row["sensitivity_km"]
    require(isinstance(trials, list), "expected_list")
    grades = []
    unstated = _note(gaps, None if _blank(row["grades"]) else True, "missing_quantity") is None
    for grade in _unique([] if unstated else row["grades"], "duplicate_grade_id"):
        _fields(grade, "id needed_t loss_rate premium_per_t premium_includes")
        inside = _note(gaps, _one(grade["premium_includes"], lambda v: v), "missing_premium_includes")
        require(inside in (None, [], ["selection"]), "unknown_premium_part")
        grades.append(dict(
            needed=_note(gaps, _columns(grade["needed_t"], positive), "missing_quantity"),
            loss=_note(gaps, _columns(grade["loss_rate"], _portion), "missing_loss"),
            premium=_note(gaps, _columns(grade["premium_per_t"], nonnegative), "missing_amount"),
            includes_selection=bool(inside)))
    require(grades or unstated, "empty_grades")
    selection = _columns(row["selection_per_t"], nonnegative)
    if not all(grade["includes_selection"] for grade in grades):
        _note(gaps, selection, "missing_amount")
    unsupported = []
    _note(unsupported, source, "supply_source_not_supported")
    if road is None or distance is None:
        _note(unsupported, None, "haul_distance_not_supported")
    return dict(stone=_charge(row["stone_per_t"], row, gaps), selection=selection or (0, 0, 0),
                loading=_charge(row["loading_per_t"], row, gaps),
                transport=_charge(row["transport_per_t_km"], row, gaps),
                distance=distance, trials=[(km, nonnegative(km)) for km in trials if not _blank(km)],
                grades=grades, unsupported=unsupported,
                refs=dict(source_ref=source, distance_ref=road))


def _check_figures(value, field=None):
    """Refuse an impossible figure on a row whose kind is still blank."""
    if field in _DECIMALS:
        _columns(value, _portion if field in _PORTIONS else nonnegative)
    elif isinstance(value, dict):
        for key, child in value.items():
            _check_figures(child, key)
    elif isinstance(value, list):
        for child in value:
            _check_figures(child)


def _read_resource(row, docs, shared):
    kind = row.get("kind")
    if _blank(kind):
        # Nobody can tell which fields it needs. The ones that are there must still make sense.
        kinds = _SHARED_KINDS if shared else _RESOURCE_FIELDS
        names = " ".join(_RESOURCE_FIELDS[name] for name in kinds)
        _fields(row, "id kind", names + _ZERO + (_TWICE if shared else " sensitivity_km"))
        _check_figures({key: child for key, child in row.items() if key != "sensitivity_km"})
        trials = [] if _blank(row.get("sensitivity_km")) else row["sensitivity_km"]
        require(isinstance(trials, list), "expected_list")
        for km in trials:
            _one(km, nonnegative)
        return dict(id=row["id"], kind=None, gaps=["missing_kind"])
    require(isinstance(kind, str) and kind in _RESOURCE_FIELDS, "unknown_resource")
    require(not shared or kind in _SHARED_KINDS, "unsupported_shared_resource")
    extra = _TWICE if shared else " sensitivity_km" if kind == "delivered" else ""
    _fields(row, "id kind " + _RESOURCE_FIELDS[kind], _ZERO + extra)
    gaps = []
    if kind == "hourly":
        result = dict(count=_note(gaps, _columns(row["count"], positive), "missing_amount"),
                      rate=_charge(row["rate_per_hour"], row, gaps),
                      burden=_note(gaps, _columns(row["burden_rate"], _portion), "missing_burden"))
    elif kind == "material":
        result = dict(rate=_charge(row["rate"], row, gaps),
                      waste=_note(gaps, _columns(row["waste_rate"], _portion), "missing_waste"))
    elif kind == "unit_cost":
        result = dict(quantity=_note(gaps, _columns(row["quantity"], positive), "missing_amount"),
                      rate=_charge(row["rate"], row, gaps))
    elif kind == "waiting":
        result = _read_waiting(row, docs, gaps)
    else:
        result = _read_delivered(row, docs, gaps)
    for mark in ("zero_rate_reviewed", "same_cost_reviewed"):
        _flag(row.get(mark), mark)
    for reason in ("zero_rate_reason", "same_cost_reason"):
        _one(row.get(reason), lambda words: text(words, "reason"))
    twice = not _blank(row.get("same_cost_reason")) and row.get("same_cost_reviewed") is True
    return dict(result, id=row["id"], kind=kind, gaps=gaps, separate=twice)


def _read_resources(rows, docs, shared=False):
    rows = _unique([] if _blank(rows) else rows, "duplicate_resource_id")
    return [_read_resource(row, docs, shared) for row in rows]


def _read_activity(item):
    """Return the quantity of work, its unit and the hours it takes.

    A stated activity or shift must be whole, even on an item with no crew. With a
    blank left in it nobody could tell whether our quantity differs from the form's."""
    work, shift, gaps, steps = item.get("activity"), item.get("shift"), [], None
    if not _blank(shift):
        _fields(shift, "hours round_up_to_shifts")
        steps = [_one(shift[key], positive) for key in ("hours", "round_up_to_shifts")]
    broken_shift = "shift" in item and (None in steps if steps else not _blank(work))
    if _blank(work):
        return dict(quantity=None, unit=None, hours=None, stated=False,
                    gaps=["missing_shift"] if broken_shift else [])
    _fields(work, "quantity unit", "production_per_hour production_unit")
    unit = _words(work["unit"], "activity unit", gaps)
    quantity = _note(gaps, _columns(work["quantity"], positive), "missing_quantity")
    output = _note(gaps, _columns(work.get("production_per_hour"), nonnegative, falling=True), "missing_output")
    if output and 0 in output:
        gaps.append("zero_output")
    _one(work.get("production_unit"), lambda written: text(written, "production unit"))
    if unit is not None and work.get("production_unit", unit) != unit:
        gaps.append("output_unit_differs")
    if broken_shift:
        gaps.append("missing_shift")
    hours = None
    if not gaps:
        hours = _hours(quantity, output)
        if steps:
            hours = tuple(_whole_shifts(h, steps[0] * steps[1]) for h in hours)
    return dict(quantity=quantity, unit=unit, hours=hours, stated=True, gaps=gaps)


def _included(item):
    return _flag(item["included"], "included")


def _read_item(item, docs):
    _fields(item, "allocation_id words pay_quantity unit included price_basis",
            "activity shift resources supply_options imported_amount")
    blanks = []
    words, unit = (_words(item[field], field, blanks) for field in ("words", "unit"))
    quantity = _one(item["pay_quantity"], positive)
    require(unit != "lump sum" or quantity in (None, 1), "lump_sum_quantity_must_be_one")
    included = _note(blanks, _included(item), "missing_included")
    basis = _note(blanks, _one(item["price_basis"], lambda v: v), "missing_price_basis")
    require(basis in (None, "build_up", "imported_all_in"), "unknown_price_basis")
    # An item that may or may not be in the job is held with it, never dropped.
    result = dict(id=text(item["allocation_id"], "allocation id"), words=words, unit=unit,
                  quantity=quantity, printed_quantity=item["pay_quantity"], included=included is not False,
                  basis=basis, blanks=blanks, work=_read_activity(item), resources=[], options=[], amount=None)
    if "imported_amount" in item:
        require(basis != "build_up", "mixed_price_basis")
        result["amount"] = _columns(item["imported_amount"], _whole_cents)
    if basis == "imported_all_in":
        # The price covers the whole line. Parts left on the item are ignored.
        require("imported_amount" in item, "missing_imported_amount")
    else:
        result["resources"] = _read_resources(item.get("resources"), docs)
        options = _read_resources(item.get("supply_options"), docs)
        require(all(r["kind"] in (None, "delivered") for r in options)
                and not {r["id"] for r in options} & {r["id"] for r in result["resources"]},
                "invalid_supply_option")
        result["options"] = options
    # Keep the place of each reference. The same two sources swapped is a change.
    sources = {r["id"]: {role: ref and [ref, *docs[ref]] for role, ref in r["refs"].items()}
               for r in result["resources"] if "refs" in r}
    result["terms"] = digest(dict(words=words, unit=unit, quantity=str(quantity), sources=sources))
    return result


def _read_shared(cost, items, docs):
    _fields(cost, "words covered_by targets targets_checked resources", "days hours_per_day")
    blanks = []
    _words(cost["words"], "words", blanks)
    targets = cost["targets"]
    require(isinstance(targets, list), "expected_list")
    require(targets, "empty_target_list")
    require(all(isinstance(key, str) and key in items for key in targets), "unknown_target")
    require(len(set(targets)) == len(targets), "repeated_target")
    checked = _flag(cost["targets_checked"], "targets_checked") is True
    cover = cost["covered_by"]
    require(cover is None or (isinstance(cover, str) and cover in items), "unknown_covering_item")
    resources = _read_resources(cost["resources"], docs, shared=True)
    days = _columns(cost.get("days"), nonnegative)
    daily = _columns(cost.get("hours_per_day"), positive)
    gaps = []
    _note(gaps, days, "missing_days")
    _note(gaps, daily, "missing_hours_per_day")
    hours = None if gaps else tuple(d * h for d, h in zip(days, daily))
    return dict(targets=targets, checked=checked, covered_by=cover, blanks=blanks,
                resources=resources, work=dict(quantity=None, unit=None, hours=hours, gaps=gaps))


def _read(job):
    canonical(job)
    _fields(job, "id paid markup_rate sources items optional_items buyer_fixed shared_costs "
                 "takes_no_shared_cost")
    text(job["id"], "id")
    _flag(job["paid"], "paid")
    index = _source_index(job["sources"]) if job["sources"] != [] else {}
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
        sums[key] = dict(words=_words(fixed[key]["words"], "words", gaps), gaps=gaps,
                         amount=_note(gaps, _one(fixed[key]["amount"], _whole_cents), "missing_amount"))
    shared = {key: _read_shared(row, items, docs)
              for key, row in sorted(_table(job["shared_costs"]).items())}
    exempt = _table(job["takes_no_shared_cost"])
    require(exempt.keys() <= items.keys(), "unknown_item")
    exempt = {key for key, reason in exempt.items() if not _blank(reason) and text(reason, "reason")}
    require(not any(exempt & set(cost["targets"]) for cost in shared.values()
                    if cost["covered_by"] is None), "target_takes_no_shared_cost")
    return items, sums, shared, exempt, _columns(job["markup_rate"], _portion)


# Arithmetic. Exact dollars inside each step, whole cents where the rules round.

def _number(key):
    """Sort display numbers as people read them, so 2 comes before 10."""
    return [(0, int(part), "") if re.fullmatch("[0-9]+", part) else (1, 0, part)
            for part in re.split("([0-9]+)", key) if part], key


def _hours(quantity, output):
    return tuple(q / p for q, p in zip(quantity, output))


def _unit(written):
    """Read a unit as a person would, so that T, t and t. are the same."""
    return written and written.casefold().rstrip(".")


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
    if resource["gaps"] or resource.get("unsupported"):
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


# Lines, shared costs and totals. A held line keeps any cost that is known.

_HELD = dict(status="held", **dict.fromkeys((
    "direct", "shared", "shared_by_row", "loaded_cost", "markup", "target", "form_rate", "form",
    "variance", "contribution")))


def _build(item):
    """Work out every part that can be known. One gap leaves the direct cost unknown."""
    work, resources = item["work"], item["resources"]
    reasons = ([] if resources else ["missing_build_up"]) + work["gaps"]
    if not work["stated"] and {"hourly", "material"} & {r["kind"] for r in resources}:
        reasons.append("missing_activity")
    kinds = [r["kind"] for r in resources]
    if item["options"] and None not in kinds and kinds.count("delivered") != 1:
        # Another supply is listed, so one supply must be the chosen one. Without it the stone has no price.
        reasons.append("unclear_chosen_supply")
    gaps = [dict(reason=reason) for reason in reasons]
    parts, waits, loads, trials = {}, {}, {}, []
    for r in resources:
        key = r["id"]
        parts[key] = _component(r, work)
        gaps += [dict(reason=reason, resource=key) for reason in r["gaps"] + r.get("unsupported", [])]
        if r["kind"] == "waiting":
            known = r["events"] is not None and r["minutes"] is not None
            waits[key] = [n * m / 60 for n, m in zip(r["events"], r["minutes"])] if known else None
        if r["kind"] == "delivered" and not r["gaps"]:
            if not r["unsupported"]:
                haul = _delivered(r, r["distance"])
                loads[key] = dict(
                    needed_t=_exact(haul["needed"]), bought_t=_exact(haul["bought"]),
                    parts={name: _money(cost) for name, cost in haul["parts"].items()},
                    total=_money(haul["total"]), cost_per_extra_km=_exact(haul["per_km"]),
                    cost_per_needed_t=_exact(Fraction(t, 100) / n
                                             for t, n in zip(haul["total"], haul["needed"])))
            if r["unsupported"] or r["trials"]:
                trials.append(dict(
                    resource=key, chosen=None, cost_per_extra_km=_exact(_delivered(r, 0)["per_km"]),
                    rows=[dict(distance_km=km, total=_money(_delivered(r, distance)["total"]))
                          for km, distance in r["trials"]]))
    direct = _sum(parts.values()) if resources and None not in parts.values() else None
    view = dict(crew_hours=_exact(work["hours"]), waiting_hours={k: _exact(v) for k, v in waits.items()},
                delivered=loads, components={k: _money(v) for k, v in parts.items()},
                direct=_money(direct))
    return direct, gaps, view, trials


def _compare(item):
    """Show other supplies beside the chosen one. Never pick the cheapest."""
    if not item["options"]:
        return []
    supplies = [r for r in item["resources"] if r["kind"] == "delivered"]
    chosen = supplies[0] if len(supplies) == 1 else None
    current = None if chosen is None else _component(chosen, item["work"])
    rows = []
    for option in item["options"]:
        total = _component(option, item["work"])
        reason = next(iter(option["gaps"] + option.get("unsupported", [])), None)
        if reason is None and chosen is None:
            reason = "unclear_chosen_supply"
        elif reason is None and current is None:
            reason = "chosen_supply_not_priced"
        elif reason is None and _delivered(option, 0)["needed"] != _delivered(chosen, 0)["needed"]:
            reason = "needed_tonnes_differ"
        row = dict(id=option["id"], compared=reason is None, total=_money(total),
                   less_than_chosen=_money(_less(current, total)) if reason is None else None)
        rows.append(row if reason is None else dict(row, reason=reason))
    return rows


def _share_out(shared, items, directs, checks):
    """Hold a whole cost when one target has no direct cost. Never move its share."""
    ready, rows = {}, {}
    for name, cost in shared.items():
        parts = {r["id"]: _component(r, cost["work"]) for r in cost["resources"]}
        amount = _sum(parts.values()) if parts and None not in parts.values() else None
        reasons = cost["blanks"] + ([] if parts else ["missing_build_up"])
        for r in cost["resources"]:
            for reason in r["gaps"]:
                _note(reasons, None, reason)
            for reason in cost["work"]["gaps"] if r["kind"] == "hourly" else []:
                _note(reasons, None, reason)
        rows[name] = row = dict(amount=amount, status="held", reasons=reasons, shares=None,
                                components={k: _money(v) for k, v in parts.items()}, targets=[])
        if cost["covered_by"] is not None:
            # This only stops the spreading. It never moves the cost into the item.
            row.update(status="covered", reasons=[], covered_by=cost["covered_by"])
            continue
        targets = row["targets"] = _sharers(cost, items)
        if not checks[name]:
            reasons.append("target_list_not_checked")
        if any(directs[key] is None for key in targets):
            reasons.append("allocation_base_unknown")
        elif not targets or 0 in _sum(directs[key] for key in targets):
            reasons.append("no_positive_base")
        if not reasons:
            ready[name] = amount, {items[key]["id"]: directs[key] for key in targets}
    for name, shares in _spread(ready).items():
        rows[name].update(status="spread", shares={key: shares[items[key]["id"]]
                                                   for key in rows[name]["targets"]})
    return rows


def _offer(line, quantity, reasons):
    """Add the form figures, unless a rate would print as zero."""
    target, cost = line["target"], line["loaded_cost"]
    shown = [_form(t, quantity) for t in target]
    if not all(shown_rate for shown_rate, _ in shown):
        reasons.append("form_rate_rounds_to_zero")
        return
    form = tuple(extension for _, extension in shown)
    line.update(status="priced", form=form, variance=_less(form, target),
                form_rate=tuple(r for r, _ in shown),
                contribution=None if cost is None else _less(form, cost))


def _line(item, direct, rows, markup, blocked):
    """Return the line in cents and any reason of its own for holding it."""
    line = dict(_HELD, direct=direct)
    quantity = item["quantity"]
    reasons = list(item["blanks"])
    _note(reasons, quantity, "missing_pay_quantity")
    if item["basis"] == "imported_all_in":
        _note(reasons, item["amount"], "missing_amount")
        if rows:
            reasons.append("imported_price_on_target_list")
        if not reasons:
            line["target"] = item["amount"]
            _offer(line, quantity, reasons)
        return line, reasons
    if item["basis"] is None:
        return line, reasons
    _note(reasons, markup, "missing_markup")
    work = item["work"]
    same_unit = work["unit"] is not None and _unit(work["unit"]) == _unit(item["unit"])
    if same_unit and quantity is not None and work["quantity"] not in (None, (quantity,) * 3):
        # Dividing by either quantity is a policy. Show the cost and leave the choice open.
        reasons.append("our_quantity_differs")
    if direct is None or any(row["shares"] is None for row in rows.values()):
        return line, reasons
    shares = {name: row["shares"][item["number"]] for name, row in rows.items()}
    share = _sum(shares.values()) or (0, 0, 0)
    loaded = _sum((direct, share))
    line.update(shared=share, shared_by_row=shares, loaded_cost=loaded)
    if markup is None:
        return line, reasons
    charge = tuple(map(_markup, direct, share, markup))
    line.update(markup=charge, target=_sum((loaded, charge)))
    if not reasons and not blocked:
        _offer(line, quantity, reasons)
    return line, reasons


def _show(line, view, waiting_on):
    figures = {name: _money(value) for name, value in line.items() if name not in ("status", "shared_by_row")}
    shares = line["shared_by_row"]
    return dict(view, status=line["status"], waiting_on=waiting_on, **figures,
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
    rows += [dict(item=key, words=row["words"], quantity="1", unit="sum",
                  form_rate=None if row["gaps"] else money(row["amount"]),
                  form=None if row["gaps"] else money(row["amount"]))
             for key, row in sums.items()]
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


def _same_cost_twice(shared, items):
    """Find one cost typed both in an item and in a shared cost, also when covered_by was forgotten.

    The same dollars in all three columns match, however they are split. So do the same
    hours or goods at the same rate, whatever the burden or waste on top."""
    def facts(r, work):
        amount = _component(r, work)
        if amount is None or not any(amount):
            return set()
        found = {("dollars", amount)}
        if r["kind"] == "hourly":
            found.add(("hours", tuple(n * h for n, h in zip(r["count"], work["hours"])), r["rate"]))
        elif r["kind"] in ("unit_cost", "material"):
            found.add(("goods", r["quantity"] if r["kind"] == "unit_cost" else work["quantity"], r["rate"]))
        return found

    return [dict(reason="same_cost_twice", item=key, resource=own["id"], shared_cost=name, shared_resource=r["id"])
            for name, cost in shared.items() if cost["covered_by"] is None
            for r in cost["resources"] if r["kind"] and not r["separate"]
            for key, item in items.items() if item["included"] for own in item["resources"]
            if facts(own, item["work"]) & facts(r, cost["work"])]


def _tonnes_differ(items):
    rows = []
    for key, item in items.items():
        grades = [grade["needed"] for r in item["resources"] if r["kind"] == "delivered" for grade in r["grades"]]
        if (item["included"] and _unit(item["unit"]) in _TONNES and item["quantity"] is not None
                and grades and None not in grades and _sum(grades) != (item["quantity"],) * 3):
            rows.append(dict(reason="delivered_tonnes_differ", item=key, needed_t=_exact(_sum(grades)),
                             pay_quantity=item["printed_quantity"]))
    return rows


def _warnings(paid, items, shared):
    """Point out what this calculator cannot settle. A warning never changes a price."""
    rows = [dict(reason="rate_rights_not_checked")] if paid else []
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

    accepted holds one digest for each price. offer is the digest of the whole job as
    it was accepted. It stays None when anything was held at that moment."""

    job: str
    input_digest: str
    terms: tuple
    accepted: tuple
    lists: tuple
    offer: str | None = None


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

    def words(value):
        return isinstance(value, tuple) and all(map(word, value))

    require(isinstance(state, BuildUpState) and word(state.job) and word(state.input_digest)
            and (state.offer is None or word(state.offer)) and pairs(state.terms, word, word)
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
        items, sums, shared, exempt, markup = _read(job)
    except Hold as exc:
        # The shared helpers call every bad figure a hold. Here it refuses the job.
        raise ValueError(str(exc)) from None
    given = digest(_as_given(job))
    terms, accepted, lists = _prior(job, given, items, sums, shared, previous, reprice, recheck, accept)
    stale = {}
    for key, item in items.items():
        item["number"] = key
        if previous is None or key in reprice:
            terms[item["id"]] = item["terms"]
        elif item["id"] not in terms:
            stale[key] = "new_item_needs_reprice"
        elif terms[item["id"]] != item["terms"]:
            stale[key] = "stale_basis"
    active = {key: item for key, item in items.items() if item["included"]}
    checks = _check_lists(shared, {item["id"] for item in active.values()}, lists, recheck,
                          previous is None)

    holds, directs, views, trials, options, blocked = [], {}, {}, [], [], set()
    if not active:
        holds.append(dict(job=job["id"], reason="nothing_included"))
    if _blank(job["paid"]):
        holds.append(dict(job=job["id"], reason="missing_paid"))
    empty = dict.fromkeys(("crew_hours", "waiting_hours", "delivered", "components"))
    for key, item in active.items():
        directs[key], views[key] = None, dict(empty)
        if key in stale:
            holds.append(dict(item=key, reason=stale[key]))
        elif item["basis"] == "build_up":
            directs[key], gaps, views[key], rows = _build(item)
            holds += [dict(item=key, **gap) for gap in gaps]
            if gaps:
                blocked.add(key)
            if "missing_included" in item["blanks"]:
                directs[key] = None
            trials += [dict(item=key, **row) for row in rows]
            options += [dict(item=key, **row) for row in _compare(item)]

    spread = _share_out(shared, items, directs, checks)
    holds += [dict(shared_cost=name, reason=reason) for name, row in spread.items()
              for reason in row["reasons"]]
    holds += [dict(buyer_fixed=key, reason=reason) for key, row in sums.items() for reason in row["gaps"]]

    lines = {}
    for key, item in active.items():
        if key in stale:
            lines[key] = dict(_HELD)
            continue
        rows = {name: row for name, row in spread.items() if key in row["targets"]}
        if item["basis"] == "build_up" and not rows and key not in exempt:
            holds += [dict(item=key, reason=reason) for reason in (*item["blanks"], "item_on_no_target_list")]
            lines[key] = dict(_HELD, direct=directs[key])
            continue
        lines[key], reasons = _line(item, directs[key], rows, markup, key in blocked)
        holds += [dict(item=key, reason=reason) for reason in reasons]

    shown = {key: _show(line, views[key], [name for name, row in spread.items()
                                           if key in row["targets"] and row["shares"] is None])
             for key, line in lines.items()}
    # A price stays accepted only while its issued terms and every shown figure stay the same.
    pending = []
    offers = {("item", items[key]["id"]): (key, digest(dict(terms=items[key]["terms"], line=shown[key])))
              for key, line in lines.items() if line["status"] == "priced"}
    offers.update({("buyer_fixed", key): (key, digest(row)) for key, row in sums.items()
                   if row["amount"] is not None})
    for name, (key, offer) in offers.items():
        if accept:
            accepted[name] = offer
        elif accepted.get(name) != offer:
            pending.append(key)

    # A line can keep its price while the job around it changes. The whole job is one offer.
    twice = _same_cost_twice(shared, items)
    totals = _totals(lines, sums, holds)
    costs = {name: _show_shared(row) for name, row in spread.items()}
    whole = digest(dict(job=given, lines=shown, shared_costs=costs, totals=totals))
    offer = previous.offer if previous else None
    if accept:
        offer = None if holds or twice else whole
    reasons = ["held_line"] * bool(holds) + ["same_cost_twice"] * bool(twice)
    if pending:
        reasons.append("new_price_not_accepted")
    elif not reasons and offer != whole:
        reasons.append("whole_job_not_accepted")
    totals.update(final=not reasons, not_final=reasons)
    state = BuildUpState(job["id"], given, tuple(terms.items()), tuple(accepted.items()),
                         tuple(lists.items()), offer)
    return dict(
        lines=shown, totals=totals, holds=holds, sensitivity=trials, supply_options=options,
        shared_costs=costs,
        excluded={key: dict(status="excluded", shared=None, form_rate=None, form=None)
                  for key, item in items.items() if not item["included"]},
        held_items=[key for key, line in lines.items() if line["status"] == "held"],
        priced_items=[key for key, line in lines.items() if line["status"] == "priced"],
        buyer_form=_buyer_form(items, lines, sums, totals["form_total"]),
        signoffs=_signoffs(lines), pending=pending,
        warnings=twice + _warnings(job["paid"] is True, items, shared), state=state)
