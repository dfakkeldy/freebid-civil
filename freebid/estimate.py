"""Local section P arithmetic. These calculations do not grant release authority.

A spec with no markup_rate of the client's own (left out, null or blank) takes 10 percent
and says so in its warnings. A client's markup, even 0, wins.

A line the buyer pays by the quantity actually laid (pay_basis "remeasured") divides its
pricing target by its measured_quantity. Any other line divides by pay_quantity. A line
whose measured_quantity differs from pay_quantity and that gives no pay basis is held with
missing_pay_basis, still showing its costs. Variance, contribution and margin_on_sale use
what we expect to be paid. The form always prints and extends pay_quantity.

An override's review stands only for what its bound_to names: pay_quantity, unit, loaded_cost,
any pay_basis and measured_quantity and, on a built-up line, allocated_indirect and the
markup_rate used (0.10 when the client gave none). An imported line names its source_revision
instead of those two, as markup never touches it. A review from before unit and markup_rate
were recorded can't show what it covered, so it is withdrawn with stale_override, and its
offer is still shown, until someone reviews it again.

A rate that rounds to $0.00 holds with form_rate_rounds_to_zero, unless the line's target
is $0.00 and every resource on it is a reviewed zero with its reason. A markup_rate above
1 is refused with not_a_fraction.
"""

import hashlib
import json
from fractions import Fraction

from .resources import (Hold, _DEFAULT_MARKUP, _blank, _pay_basis_form, _portion, _read_pay_basis,
                        _same_unit, _spelling, _zero_reviewed, cents, component, money, nonnegative,
                        number, positive)


_RATE_FIELDS = ("rate", "rate_per_load", "rate_per_hour")


def _require(condition, reason):
    if not condition:
        raise Hold(reason)


def text(value, field):
    _require(isinstance(value, str) and value.strip() == value and 0 < len(value) <= 300
             and value.isprintable() and not value.startswith(("=", "+", "-", "@", "#"))
             and "<" not in value and ">" not in value, "invalid text " + field)
    return value


def _fingerprint(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def display(value):
    if value is None:
        return "Unknown"
    return "-$" + value[1:] if value.startswith("-") else "$" + value


def _cash(value):
    exact = nonnegative(value)
    _require((exact * 100).denominator == 1, "fractional_cent")
    return int(exact * 100)


def _allocate(pool, costs):
    """Distribute whole cents only, with ties decided by stable UTF-8 IDs."""
    total = sum(costs.values())
    _require(not pool or total, "indirect_pool_without_positive_base")
    exact = {key: Fraction(pool * cost, total or 1) for key, cost in costs.items()}
    shares = {key: int(value) for key, value in exact.items()}
    order = sorted(costs, key=lambda key: (shares[key] - exact[key], key.encode()))
    for key in order[:pool - sum(shares.values())]:
        shares[key] += 1
    return exact, shares


def _direct(line, row, confirmed):
    quantity = number(line.get("pay_quantity"))
    _require(quantity > 0, "nonpositive_pay_quantity")
    _require(not _blank(line.get("unit")), "missing_unit")
    # Units are read as freebid.buildup reads them, so "Lump Sum." is a lump sum.
    _require(not _same_unit(text(line["unit"], "unit"), "lump sum") or quantity == 1,
             "lump_sum_quantity_must_be_one")
    if "basis_quantity" in line and quantity != number(line["basis_quantity"]):
        row.update(original_quantity=line["basis_quantity"], proposed_quantity=line["pay_quantity"],
                   history_amount=line.get("imported_amount"))
        raise Hold("quantity_changed_since_basis")
    if line["price_basis"] == "imported_all_in":
        _require("resources" not in line, "mixed_price_basis")
        amount = _cash(line.get("imported_amount"))
        if "imported_buckets" in line:
            _require(sum(map(_cash, line["imported_buckets"])) == amount, "import_mismatch")
        _require(amount > 0, "zero_rate_needs_reason_and_review")
        row["pricing_target"] = money(amount)
        if "loaded_cost" in line:
            row["loaded_cost"] = money(_cash(line["loaded_cost"]))
        return
    _require(line["price_basis"] == "build_up" and "imported_amount" not in line, "unknown_price_basis")
    _require(line.get("resources"), "missing_resources")
    parts = row["components"] = {}
    for resource in line["resources"]:
        key = text(resource.get("id"), "resource")
        _require(key not in parts, "duplicate_resource")
        try:
            result = component(line, resource, confirmed)
        except Hold:
            parts[key] = None
            row["failed_resource"] = key
            raise
        parts[key] = result.pop("component_cost")
        if "hours" in result:
            row["crew_hours"] = result["crew_hours"]
        if "haul_timing" in result:
            _require("haul_timing" not in row, "multiple_fleet_quotes")
            row.update(result)
    row["direct_cost"] = money(sum(map(_cash, parts.values())))


def _divisor(line, quantity):
    """Return the quantity we expect to be paid for and the pay terms that decided it.

    Only a remeasured line uses its own measurement. A blank term is left out of the terms."""
    basis = _read_pay_basis(line.get("pay_basis"), line["unit"])
    measured = None if _blank(line.get("measured_quantity")) else positive(line["measured_quantity"])
    if basis is None and measured is not None and measured != quantity:
        # Nobody can tell which quantity the buyer pays for.
        raise Hold("missing_pay_basis")
    terms = {k: v for k, v in (("pay_basis", basis), ("measured_quantity", measured)) if v is not None}
    return (measured if basis == "remeasured" and measured is not None else quantity), terms


def _bound_terms(previous):
    """Read a saved bound_to as the terms it was reviewed under. A blank term counts as none."""
    if not isinstance(previous, dict):
        return previous
    previous = {k: v for k, v in previous.items()
                if k not in ("pay_basis", "measured_quantity", "unit", "markup_rate") or not _blank(v)}
    for key in ("pay_quantity", "measured_quantity"):
        if key in previous:
            previous[key] = number(previous[key])
    if isinstance(previous.get("unit"), str):
        previous["unit"] = _spelling(previous["unit"])
    if "markup_rate" in previous:
        try:
            previous["markup_rate"] = number(previous["markup_rate"])
        except Hold:  # Nobody can tell which markup it was, so it matches none.
            previous["markup_rate"] = None
    return previous


def _override(line, row, quantity, divisor, terms, markup, holds, signoffs):
    key = row["allocation_id"]
    edit = line["override"]
    text(edit.get("reason"), "override reason")
    offer = _cash(edit.get("offered_rate"))
    _require(offer > 0, "zero_rate_needs_reason_and_review")
    # The review covers what the buyer pays for and the price it was weighed against. A change withdraws it,
    # and so does a term it never recorded.
    bound = dict(pay_quantity=quantity, unit=_spelling(line["unit"]), loaded_cost=row["loaded_cost"], **terms)
    if line["price_basis"] == "imported_all_in":
        bound["source_revision"] = text(line.get("source_revision"), "import revision")
    else:
        bound.update(allocated_indirect=row["allocated_indirect"], markup_rate=markup)
    if _bound_terms(edit.get("bound_to")) != bound:
        extension = cents(quantity * Fraction(offer, 100))
        hold = dict(line=key, reason="stale_override")
        contribution = None
        if row["loaded_cost"] is not None:
            contribution = cents(divisor * Fraction(offer, 100)) - _cash(row["loaded_cost"])
            if contribution < 0:
                hold["loss_if_kept"] = money(-contribution)
        row["withdrawn_offer"] = dict(offered_rate=money(offer), extension=money(extension),
                                      contribution_at_new_cost=money(contribution))
        holds.append(hold)
        return None
    unknown = row["loaded_cost"] is None
    needs_ack = unknown and edit.get("unknown_cost_acknowledged") is not True
    if needs_ack:
        holds.append(dict(line=key, reason="unknown_cost_not_acknowledged"))
    if edit.get("reviewed") is not True:
        holds.append(dict(line=key, reason="override_not_reviewed"))
        return None
    if needs_ack:
        return None
    if unknown:
        signoffs.append(dict(type="unknown_cost_acknowledgement", line=key))
    signoffs.append(dict(type="override_review", line=key))
    return offer


def _offer(line, row, share, markup, holds, signoffs):
    quantity = positive(line["pay_quantity"])
    key = row["allocation_id"]
    if share is not None:
        loaded = _cash(row["direct_cost"]) + share
        charge = cents(Fraction(loaded, 100) * markup)
        row.update(allocated_indirect=money(share), loaded_cost=money(loaded),
                   markup=money(charge), pricing_target=money(loaded + charge))
    target = _cash(row["pricing_target"])
    divisor, terms = _divisor(line, quantity)
    rate, extension, paid = _pay_basis_form(target, quantity, divisor)
    row.update(rate_before_rounding=Fraction(target, 100) / divisor, computed_rate=money(rate),
               computed_extension=money(extension))
    if "override" in line:
        rate = _override(line, row, quantity, divisor, terms, markup, holds, signoffs)
        if rate is None:
            row["status"] = "held"
            return
        extension, paid = (cents(q * Fraction(rate, 100)) for q in (quantity, divisor))
    if not rate:
        # A rate the form shows as $0.00 holds, as in freebid.buildup. Only a line whose
        # every resource is a reviewed zero, with its reason, may go at $0.00.
        # A reviewed zero must also be a zero: a tiny rate that rounds away is not one.
        reviewed = line["price_basis"] == "build_up" and all(
            _zero_reviewed(resource) and not any(
                nonnegative(resource[field]) for field in _RATE_FIELDS if field in resource)
            for resource in line["resources"])
        _require(target == 0 and reviewed, "form_rate_rounds_to_zero")
    # Rounding and margin are judged on what we expect to be paid, which is the form
    # unless the line is remeasured.
    variance = paid - target
    row.update(status="priced", offered_rate=money(rate), extension=money(extension),
               variance=money(variance))
    if variance:
        signoffs.append(dict(type="variance_signature", line=key, amount=money(variance)))
    if row["loaded_cost"] is not None:
        contribution = paid - _cash(row["loaded_cost"])
        row["contribution"] = money(contribution)
        if contribution < 0:
            signoffs.append(dict(type="loss_acknowledgement", line=key, amount=money(-contribution)))


def _totals(rows, held, base):
    included = [r for r in rows if r["status"] != "excluded"]
    priced = [r for r in included if r["status"] == "priced"]
    subtotal = sum(_cash(r["extension"]) for r in priced)
    contributions = [number(r["contribution"]) for r in priced if r["contribution"] is not None]
    known = sum(contributions) if contributions else None
    margin = None
    if not held and len(contributions) == len(priced):
        # Margin is on what we expect to be paid, which differs from the form on a remeasured line.
        paid = sum(number(r["contribution"]) + number(r["loaded_cost"]) for r in priced)
        if paid:
            margin = known / paid
    direct = None
    if included and all(r["direct_cost"] is not None for r in included):
        direct = money(sum(_cash(r["direct_cost"]) for r in included))
    base_rows = [r for r in included if r["allocation_id"] in base]
    base_ok = base_rows and all(r["status"] == "priced" for r in base_rows)
    return dict(priced_subtotal=money(subtotal), bid_total=None if held else money(subtotal),
                base_total=money(sum(_cash(r["extension"]) for r in base_rows)) if base_ok else None,
                direct_cost=direct, known_contribution=None if known is None else money(int(known * 100)),
                margin_on_sale=margin,
                margin_label="unknown" if margin is None else "margin on sale")


def calculate(spec, selected_alternates=()):
    """Recompute a draft from decimal strings. No live data, clocks or approval effects."""
    pool = _cash(spec.get("indirect_pool"))
    # A markup left out, null or blank means the client gave none.
    client = not _blank(spec.get("markup_rate"))
    markup = _portion(spec["markup_rate"]) if client else Fraction(_DEFAULT_MARKUP)
    lines = spec["lines"]
    _require(isinstance(lines, list) and lines, "empty_schedule")
    ids = [text(line.get("allocation_id"), "allocation ID") for line in lines]
    duplicates = len(set(ids)) != len(lines)
    alternates = {key for key, line in zip(ids, lines) if line.get("schedule") == "alternate"}
    _require(set(selected_alternates) <= alternates, "unknown_alternate")
    rows, holds, rejected, signoffs = [], [], [], []

    def problem(row, reason):
        reject = reason in ("negative_charge", "duplicate_allocation_id")
        row["status"] = "rejected" if reject else "held"
        issue = dict(line=row["allocation_id"], reason=reason)
        if "failed_resource" in row:
            issue["resource"] = row.pop("failed_resource")
        holds.append(issue)
        if reject:
            rejected.append(issue)

    costs = {}
    incomplete_base = False
    for key, line in zip(ids, lines):
        row = dict(allocation_id=key, status="excluded", direct_cost=None, allocated_indirect=None,
                   loaded_cost=None, markup=None, offered_rate=None, extension=None, contribution=None)
        rows.append(row)
        if duplicates:
            problem(row, "duplicate_allocation_id")
            continue
        if "schedule" in line:
            _require(line["schedule"] in ("base", "alternate") and "included" not in line,
                     "ambiguous_selection")
            included = key not in alternates or key in selected_alternates
        else:
            included = line["included"]
            _require(type(included) is bool, "missing_selection")
        if not included:
            continue
        row["status"] = "pending"
        try:
            _direct(line, row, spec.get("billing_terms_confirmed"))
        except Hold as exc:
            problem(row, str(exc))
            if line.get("price_basis") != "imported_all_in":
                incomplete_base = True
        if row["direct_cost"] is not None:
            costs[key] = _cash(row["direct_cost"])

    exact = shares = None
    try:
        if not duplicates:
            _require(not (pool and incomplete_base), "incomplete_allocation_base")
            exact, shares = _allocate(pool, costs)
    except Hold as exc:
        holds.append(dict(line=None, reason=str(exc)))
    for line, row in zip(lines, rows):
        if row["status"] != "pending":
            continue
        if shares is None:
            row["status"] = "held"
            continue
        try:
            _offer(line, row, shares.get(row["allocation_id"]), markup, holds, signoffs)
        except Hold as exc:
            problem(row, str(exc))
    if not holds and all(r["status"] == "excluded" for r in rows):
        holds.append(dict(line=None, reason="nothing_selected"))
    status = "rejected" if rejected else "held" if holds else "priced"
    totals = _totals(rows, bool(holds), set(ids) - alternates)
    totals["markup_source"] = "client" if client else "default"
    warnings = [] if client else [dict(reason="default_markup_used", rate=_DEFAULT_MARKUP)]
    return dict(lines=rows, totals=totals, warnings=warnings,
                holds=holds, signoffs=signoffs, rejected=rejected, job_status=status,
                reason=holds[0]["reason"] if holds else None, held_line=holds[0]["line"] if holds else None,
                exact_share_cents=exact, allocation=shares, markup_on_cost=markup,
                input_digest=_fingerprint(dict(estimate=spec, selected=sorted(selected_alternates))))


def review_items(result):
    """Return a draft checklist tied to the inputs, never a grant of authority."""
    digest = result["input_digest"]
    items = {(digest, "approval", None, result["totals"]["bid_total"])}
    for item in result["signoffs"]:
        items.add((digest, item["type"], item["line"], item.get("amount")))
    return items
