"""Price a draft from saved choices. No clock or release authority.

Use price(job) for an initial draft. Pass the returned state to every subsequent
call for that job. Use reprice=[item_id] to confirm the offers for revised terms.
Only after a separate review of the displayed inputs use accept=True to record
that event. Neither acceptance nor totals.final grants permission to submit.

Use bind_issued(job, draft) to match a schedule against a validated record
and include each source revision in pricing. Offers and policy remain explicit
inputs. This calculator never rewrites saved rows.

A job with no markup of the client's own (markup null) takes 10 percent and says so
in its warnings. settings.default_markup may be left out. If it is given it must be
0.10. A client's markup, even 0, wins. A blank markup column holds a line that needs
markup with missing_markup. Acceptance covers only a price the last call showed, so a
price that moves must be shown again before it is accepted.

A measured item the buyer pays by the quantity actually laid (pay_basis "remeasured")
divides its marked-up cost by our own measured quantity. Any other item divides by
the form's quantity. An item measured in its own unit whose quantity differs from ours
and that gives no pay basis is held with missing_pay_basis, still showing its cost. A
blank measurement column holds with missing_quantity. A lump sum is never remeasured, and
an item whose unit is a lump sum has a quantity of 1 however it is paid.
Units compare as freebid.buildup spells them, so m2 and m² are one unit. A rate that
rounds to $0.00 in any column holds with form_rate_rounds_to_zero. The form always
prints and extends its own quantity.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from itertools import groupby

from .codec import digest, require
from .estimate import text
from .record import LABELS, basis as issued_basis, validate
from .resources import (_DEFAULT_MARKUP, _blank, _markup, _pay_basis_form, _portion, _read_columns,
                        _read_pay_basis, _same_unit, cents, money, nonnegative, positive)


_PRIORITY = ("client_job", "quote", "client_past", "book", "guess")
_OFFER_FIELDS = {
    "client_job": "job client all_in",
    "quote": "job valid_until",
    "client_past": "client saved_on all_in",
    "book": "paid_use",
    "guess": "",
}


def _fields(row, required, optional=""):
    need = set(required.split())
    require(isinstance(row, dict) and need <= row.keys() <= need.union(optional.split()),
            "invalid_fields_" + required.split()[0])


def _day(value):
    require(isinstance(value, str), "date_format")
    day = date.fromisoformat(value)
    require(day.isoformat() == value, "date_format")
    return day


def _triple(values, field, parse, *, blanks=False):
    """Read [low, likely, high]. With blanks, a blank column stays None and the line holds."""
    require(isinstance(values, list) and len(values) == 3, "invalid_" + field + "_range")
    if blanks:
        return _read_columns(values, parse, inverted="inverted_" + field)
    low, likely, high = map(parse, values)
    require(low <= likely <= high, "inverted_" + field)
    return low, likely, high


@dataclass(frozen=True)
class _Policy:
    markup: tuple
    rate: Fraction
    coverage: Fraction
    low: Fraction
    high: Fraction
    in_force: bool
    client: bool


def _policy(settings, markup, today):
    _fields(settings, "low_bid_line range_limits", "default_markup")
    default = Fraction(_DEFAULT_MARKUP)
    if "default_markup" in settings:
        # The setting may only repeat the default. Anything else, even a blank, is refused.
        try:
            given = _portion(settings["default_markup"])
        except ValueError:
            given = None
        require(given == default, "default_markup_not_ten")
    client = markup is not None
    factors = _triple(markup, "markup", _portion, blanks=True) if client else (default,) * 3
    rule = settings["low_bid_line"]
    _fields(rule, "rate in_force_from in_force_until cover_must_exceed")
    start = _day(rule["in_force_from"])
    end = date.max if rule["in_force_until"] is None else _day(rule["in_force_until"])
    require(start <= end, "inverted_dates")
    limits = settings["range_limits"]
    _fields(limits, "low_at_most high_at_least")
    low, high = nonnegative(limits["low_at_most"]), nonnegative(limits["high_at_least"])
    require(0 < low < 1 < high, "invalid_range_limits")
    return _Policy(factors, _portion(rule["rate"]), _portion(rule["cover_must_exceed"]),
                   low, high, start <= today <= end, client)


def _job(job):
    _fields(job, "id client paid kind whole_job pricing_date saved_rate_max_age_days "
                 "markup settings items", "scope_revision")
    for key in ("id", "client"):
        text(job[key], key)
    if "scope_revision" in job:
        text(job["scope_revision"], "scope revision")
    require(type(job["paid"]) is bool and type(job["whole_job"]) is bool, "invalid_flags")
    require(job["kind"] in ("civil", "marine", "supply", "sub"), "invalid_job_kind")
    require(isinstance(job["items"], dict) and job["items"], "empty_schedule")
    for key in job["items"]:
        text(key, "item id")
    days = job["saved_rate_max_age_days"]
    if days is not None:
        days = nonnegative(days)
        require(days.denominator == 1, "invalid_age_limit")
    today = _day(job["pricing_date"])
    return today, days, _policy(job["settings"], job["markup"], today)


def bind_issued(job, draft):
    """Check issued terms and item coverage. Return a new, source-bound input.

    Retain the unbound job for later revisions. A recorded measurement must
    match the likely quantity. The caller supplies the remaining scenarios,
    offers, their revisions and rights, and the policy for the pricing date.
    """
    _job(job)
    validate(job["id"], draft)
    require(draft["format"] == "draft-v1", "draft_required")
    scope = draft["scope_revision"]
    require(job.get("scope_revision", scope) == scope, "scope_mismatch")
    items = {}
    for row in draft["items"]:
        key = row["id"]
        item = job["items"].get(key)
        require(isinstance(item, dict), "missing_item")
        require(item.get("words") == row["description"] and item.get("unit") == row["unit"]
                and positive(item.get("quantity")) == positive(row["quantity"]), "issued_mismatch")
        measurement = row.get("measurement")
        if measurement is not None:
            supplied = item.get("our_quantity")
            require(item.get("pay") in ("measured", "lump_sum") and isinstance(supplied, dict),
                    "measurement_mismatch")
            likely = _measurement(item, positive(row["quantity"]))[1]
            unit = supplied.get("unit", item["unit"])
            require(likely is not None and likely == positive(measurement["quantity"]) and
                    _same_unit(measurement.get("unit", unit), unit), "measurement_mismatch")
        revision = issued_basis(job["id"], scope, row, draft["sources"])
        require(item.get("source_revision", revision) == revision, "source_mismatch")
        items[key] = dict(item, source_revision=revision)
    require(items.keys() == job["items"].keys(), "unexpected_item")
    return dict(job, items=items, scope_revision=scope)


def _measurement(item, quantity):
    if "our_quantity" not in item:
        return (quantity,) * 3
    measure = item["our_quantity"]
    _fields(measure, "range label", "unit note")
    require(text(measure["label"], "label") in LABELS, "invalid_label")
    values = _triple(measure["range"], "quantity", positive, blanks=True)
    if "unit" in measure:
        text(measure["unit"], "measurement unit")
    note = measure.get("note")
    if item["pay"] == "measured":
        require(_same_unit(measure.get("unit", item["unit"]), item["unit"]), "unit_mismatch")
        # A blank column is not a difference: it holds later with missing_quantity.
        require(all(value in (None, quantity) for value in values)
                or (isinstance(note, str) and note.strip()), "difference_note_missing")
    if note is not None:
        text(note, "difference note")
    return values


def _offer(offer, job, today, days):
    """Validate even lower-ranked rows. Return the reason to pass over a valid row."""
    require(isinstance(offer, dict) and offer.get("kind") in _PRIORITY, "invalid_offer_kind")
    kind = offer["kind"]
    _fields(offer, "id kind range " + _OFFER_FIELDS[kind], "source_revision")
    name = text(offer["id"], "offer id")
    if "source_revision" in offer:
        text(offer["source_revision"], "offer revision")
    reason = None
    if kind in ("client_job", "client_past"):
        require(offer["all_in"] is None or type(offer["all_in"]) is bool, "invalid_all_in")
        if text(offer["client"], "client") != job["client"]:
            reason = "other_client"
    if kind in ("client_job", "quote") and text(offer["job"], "job") != job["id"]:
        reason = "other_job"
    if kind == "quote" and _day(offer["valid_until"]) < today:
        reason = reason or "quote_expired"
    if kind == "client_past":
        age = (today - _day(offer["saved_on"])).days
        if age < 0:
            reason = reason or "future_rate"
        elif days is not None and age > days:
            reason = reason or "saved_rate_too_old"
    if kind == "book":
        require(offer["paid_use"] in ("yes", "no", "unknown"), "invalid_paid_use")
        if job["paid"] and offer["paid_use"] != "yes":
            reason = "not_cleared_for_paid_use"
    if kind == "guess" and job["paid"]:
        reason = "guess_on_paid_job"
    rates = None
    if offer["range"] is None:
        reason = "blank"
    else:
        rates = _triple(offer["range"], "rate", nonnegative)
        require(rates[0] > 0, "zero_rate")
    return name, rates, reason


def _winner(offers, job, today, days):
    require(isinstance(offers, list), "invalid_offers")
    rows = {}
    for offer in offers:
        key, rates, reason = _offer(offer, job, today, days)
        require(key not in rows, "duplicate_offer")
        rows[key] = (offer, rates, reason)

    def rank(key):
        return _PRIORITY.index(rows[key][0]["kind"])

    passed = {}
    for _, group in groupby(sorted(rows, key=lambda k: (rank(k), k)), key=rank):
        current = []
        for key in group:
            offer, rates, reason = rows[key]
            if reason:
                passed[key] = reason
            else:
                current.append((offer, rates))
        if len(current) > 1:
            return None, None, passed, "two_current_offers"
        if current:
            offer, rates = current[0]
            if offer.get("all_in", False) is None:
                return None, None, passed, "markup_basis_unknown"
            return offer, rates, passed, None
    reasons = {"not_cleared_for_paid_use", "guess_on_paid_job"}
    hold = next((reason for reason in passed.values() if reason in reasons), "missing_price")
    return None, None, passed, hold


def _money(values):
    return None if values is None else list(map(money, values))


@dataclass(frozen=True)
class _Line:
    offer: str | None
    kind: str | None
    passed: dict
    held: str | None = None
    cost: tuple | None = None
    rate: tuple | None = None
    form: tuple | None = None
    paid: tuple | None = None

    def display(self):
        difference = None
        if self.cost is not None and self.form is not None:
            difference = tuple(f - c for f, c in zip(self.form, self.cost))
        return dict(offer=self.offer, kind=self.kind, passed_over=self.passed, held=self.held,
                    cost=_money(self.cost), form_rate=_money(self.rate), form=_money(self.form),
                    form_less_cost=_money(difference))


def _line(item, job, today, days, policy):
    _fields(item, "words pay quantity unit", "source_revision our_quantity offers amount pay_basis")
    text(item["words"], "words")
    text(item["unit"], "unit")
    if "source_revision" in item:
        text(item["source_revision"], "source revision")
    pay = item["pay"]
    require(pay in ("measured", "lump_sum", "fixed_sum"), "invalid_payment")
    quantity = positive(item["quantity"])
    require(pay == "measured" or quantity == 1, "sum_quantity_must_be_one")
    require(quantity == 1 or not _same_unit(item["unit"], "lump sum"), "lump_sum_quantity_must_be_one")
    if pay == "fixed_sum":
        require("amount" in item and "offers" not in item and "our_quantity" not in item
                and "pay_basis" not in item, "invalid_fixed_sum")
        amount = positive(item["amount"]) * 100
        require(amount.denominator == 1, "fractional_cent")
        fixed = (int(amount),) * 3
        return _Line(None, pay, {}, cost=fixed, rate=fixed, form=fixed, paid=fixed)
    require("offers" in item and "amount" not in item, "invalid_price_basis")
    basis = _read_pay_basis(item.get("pay_basis"), item["unit"], lump=pay == "lump_sum")
    ours = _measurement(item, quantity)
    offer, rates, passed, hold = _winner(item["offers"], job, today, days)
    if hold:
        return _Line(None, None, passed, hold)

    chosen = dict(offer=offer["id"], kind=offer["kind"], passed=passed)
    all_in = bool(offer.get("all_in"))
    if None in ours and not (all_in and basis == "fixed_quantity"):
        # A blank measurement column: the cost, or what the buyer pays for, is unknown.
        return _Line(**chosen, held="missing_quantity")
    cost = None if all_in else tuple(cents(q * r) for q, r in zip(ours, rates))
    if cost is not None and None in policy.markup:
        return _Line(**chosen, held="missing_markup", cost=cost)
    # Our measurement counts only in the form's own unit, as in freebid.buildup.
    measured_in = item.get("our_quantity", {}).get("unit", item["unit"])
    if basis is None and ours != (quantity,) * 3 and _same_unit(measured_in, item["unit"]):
        # Nobody can tell which quantity the buyer pays for. Show the cost and hold.
        return _Line(**chosen, held="missing_pay_basis", cost=cost)
    if cost is None:
        # An all-in offer is already the price of one issued unit. Its cost is unknown, so it is never below cost.
        paid, rate = None, tuple(map(cents, rates))
        form = tuple(cents(quantity * Fraction(r, 100)) for r in rate)
    else:
        target = tuple(c + _markup(c, 0, m) for c, m in zip(cost, policy.markup))
        divisor = ours if basis == "remeasured" else (quantity,) * 3
        shown = [_pay_basis_form(t, quantity, d) for t, d in zip(target, divisor)]
        rate, form, paid = zip(*shown)
    if not all(rate):
        # A rate the form shows as $0.00 in any column would give the work away.
        return _Line(**chosen, held="form_rate_rounds_to_zero", cost=cost)
    return _Line(**chosen, cost=cost, rate=rate, form=form, paid=paid)


def _sum(values):
    rows = list(values)
    return tuple(map(sum, zip(*rows))) if rows else (0, 0, 0)


def _widen_order(items, lines):
    order = []
    for key, line in lines.items():
        item = items[key]
        guess = line.kind == "guess"
        inferred = (item["pay"] == "lump_sum" and line.cost is not None
                    and item.get("our_quantity", {}).get("label") == "INFERRED")
        if guess or inferred:
            order.append((not guess, -line.form[1], key))
    return [key for _, _, key in sorted(order)]


def _totals(job, policy, lines, pending):
    """An all-in offer contributes to coverage at form value, with its cost unknown."""
    holds = {line.held for line in lines.values() if line.held}
    reasons = []
    if "stale_price" in holds:
        reasons.append("stale_price")
    if holds - {"stale_price"}:
        reasons.append("held_line")
    if pending:
        reasons.append("new_price_not_accepted")

    costs = [line.cost for line in lines.values() if line.cost is not None]
    known = _sum(costs) if costs else None
    subtotal = _sum(line.form for line in lines.values() if line.form is not None)
    complete_cost = all(line.cost is not None for line in lines.values())
    # A loss is judged on what we expect to be paid, as in freebid.estimate. On a
    # remeasured line that is our quantity at the form's rate, not the form's amount.
    below = [key for key, line in lines.items()
             if None not in (line.cost, line.paid) and line.paid[1] < line.cost[1]]
    result = dict(known_cost=_money(known), our_cost=_money(known) if complete_cost else None,
                  priced_subtotal=_money(subtotal), form_total=None, forecast=None,
                  covered=None, eligible=None, resting_on_guesses=None, below_cost=below,
                  low_bid_line=dict(applied=None, worth=None), widen_order=[],
                  final=False, not_final=reasons)
    if holds:
        return result

    fixed = _sum(line.form for line in lines.values() if line.kind == "fixed_sum")
    covered = eligible = guesses = 0
    for line in lines.values():
        if line.kind == "fixed_sum":
            continue
        weight = line.form[1] if line.cost is None else line.cost[1]
        eligible += weight
        if line.kind in ("client_job", "quote", "client_past"):
            covered += weight
        if line.kind == "guess":
            guesses += weight

    enough = covered > eligible * policy.coverage
    whole = job["kind"] == "civil" and job["whole_job"]
    worth = None
    if whole and policy.in_force and eligible:
        worth = tuple(cents(Fraction(total - allowance, 100) * policy.rate)
                      for total, allowance in zip(subtotal, fixed))
    applied = worth is not None and not enough
    forecast = _sum((subtotal, worth)) if applied else subtotal
    low, likely, high = forecast
    if whole and not enough and (low == high or low > likely * policy.low or high < likely * policy.high):
        reasons.append("range_too_narrow")
        result["widen_order"] = _widen_order(job["items"], lines)
    result.update(form_total=_money(subtotal), forecast=_money(forecast),
                  covered=money(covered), eligible=money(eligible), resting_on_guesses=money(guesses),
                  low_bid_line=dict(applied=applied, worth=_money(worth)), final=not reasons)
    return result


@dataclass(frozen=True)
class _Binding:
    issued: str | None
    priced: str | None
    accepted: str | None
    stale: bool = False


@dataclass(frozen=True)
class PricingState:
    """Local comparison state from a previous calculation, separate from the draft."""

    job: str
    client: str
    input_digest: str
    bindings: tuple


def _binding(shared, scope, key, item, line, old, fresh, accept):
    """Refresh offers automatically. Issued terms and measurements require repricing.

    The priced digest covers the figures shown. Acceptance takes only what the last call showed."""
    terms = {k: v for k, v in item.items() if k != "offers"}
    if _blank(terms.get("pay_basis")):
        # A blank pay basis is the same as none, so an item written before it keeps its terms.
        terms.pop("pay_basis", None)
    terms["quantity"] = str(positive(item["quantity"]))
    if "amount" in terms:
        terms["amount"] = str(positive(item["amount"]))
    if "our_quantity" in terms:
        measure = item["our_quantity"]
        terms["our_quantity"] = dict(measure, range=[None if _blank(v) else str(positive(v))
                                                     for v in measure["range"]])
    issued = digest(dict(scope=scope, terms=terms))
    offers = sorted(item.get("offers", []), key=lambda row: row["id"])
    basis = digest(dict(shared=shared, item=key, issued=issued, offers=offers, line=line.display()))
    accepted = old.accepted if old else None
    if not fresh and basis != accepted:
        if old is None:
            return _Binding(None, None, None, stale=True)
        if old.issued != issued or (old.stale and old.priced != basis):
            return _Binding(old.issued, old.priced, accepted, stale=True)
    if accept and line.held is None and old is not None and old.priced == basis:
        accepted = basis
    return _Binding(issued, basis, accepted)


def price(job, previous=None, *, reprice=(), accept=False):
    """Calculate all columns. Malformed inputs raise ValueError before returning any prices.

    A fresh draft starts unaccepted. For a changed draft supply its PricingState.
    Acceptance applies only to current, visible prices from the last calculation.
    """
    today, days, policy = _job(job)
    items = job["items"]
    require(type(accept) is bool, "invalid_accept")
    require(isinstance(reprice, (list, tuple)) and all(isinstance(k, str) for k in reprice)
            and len(set(reprice)) == len(reprice) and set(reprice) <= items.keys(), "invalid_reprice")
    require(previous is None or isinstance(previous, PricingState), "invalid_state")
    input_digest = digest(job)
    prior = {}
    if previous is not None:
        require((previous.job, previous.client) == (job["id"], job["client"]), "wrong_job")
        prior = dict(previous.bindings)
    if accept:
        require(previous is not None and not reprice and previous.input_digest == input_digest,
                "review_changed_inputs")

    shared = digest(dict(job, items=sorted(items)))
    lines, bindings, pending = {}, {}, []
    for key in sorted(items):
        item = items[key]
        line = _line(item, job, today, days, policy)
        binding = _binding(shared, job.get("scope_revision"), key, item, line, prior.get(key),
                           previous is None or key in reprice, accept)
        bindings[key] = binding
        if binding.stale:
            line = _Line(None, None, {}, "stale_price")
        elif line.held is None and binding.accepted != binding.priced:
            pending.append(key)
        lines[key] = line

    state = PricingState(job["id"], job["client"], input_digest, tuple(bindings.items()))
    totals = _totals(job, policy, lines, pending)
    totals["markup_source"] = "client" if policy.client else "default"
    warnings = [] if policy.client else [dict(reason="default_markup_used", rate=_DEFAULT_MARKUP)]
    return dict(lines={k: v.display() for k, v in lines.items()},
                totals=totals, pending=pending, warnings=warnings, state=state)
