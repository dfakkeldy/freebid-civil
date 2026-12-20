"""The shapes of the commands' inputs, and the checks every command shares.

Each shape checks a value and notes every problem it finds, and carries the JSON
Schema that the MCP server shows. The caller raises the first problem in the order
COMMANDS.md gives. A field name that ends in ? may be left out.
"""

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Callable, NamedTuple

from .buildup import _RESOURCE_FIELDS
from .record import LABELS
from .resources import number
from .view import Refusal

SHAPE = ("unknown_field", "missing_field", "bad_value", "missing_text", "bad_id")
VALUES = ("missing_amount", "invalid_decimal", "nonpositive_quantity", "negative_charge", "not_a_fraction",
          "range_shape", "range_inverted", "date_format", "source_id_used")


class Shape(NamedTuple):
    check: Callable  # check(value, path, notes)
    schema: dict


class Notes:
    """Every problem found, and every source cited, in one call's inputs."""

    def __init__(self):
        self.problems, self.sources = [], []

    def add(self, reason, path, words):
        self.problems.append((reason, f"{path}: {words}" if path else words))

    def refuse(self, reasons):
        found = [row for row in self.problems if row[0] in reasons]
        if found:
            raise Refusal(*min(found, key=lambda row: reasons.index(row[0])))


def _typed(kind, words, schema, then=None):
    def check(value, path, notes):
        if type(value) is not kind:
            notes.add("bad_value", path, words)
        elif then:
            then(value, path, notes)
    return Shape(check, schema)


def text(about="Text.", then=None):
    def check(value, path, notes):
        if not value.strip():
            notes.add("missing_text", path, "this text is blank")
        elif then:
            then(value, path, notes)
    return _typed(str, "this must be text", dict(type="string", description=about), check)


def flag(about):
    return _typed(bool, "this must be true or false", dict(type="boolean", description=about))


def count(about):
    return _typed(int, "this must be a whole number", dict(type="integer", description=about))


def choice(*words, about="One of these words."):
    def check(value, path, notes):
        if type(value) is not str or value not in words:
            notes.add("bad_value", path, f"this must be one of {', '.join(words)}")
    return Shape(check, dict(type="string", enum=list(words), description=about))


def maybe(shape):
    """Allow null, a stated blank."""
    def check(value, path, notes):
        if value is not None:
            shape.check(value, path, notes)
    schema = dict(shape.schema)
    if "type" in schema:
        schema["type"] = [schema["type"], "null"]
    if "enum" in schema:
        schema["enum"] = [*schema["enum"], None]
    if "anyOf" in schema:
        schema["anyOf"] = [*schema["anyOf"], {"type": "null"}]
    return Shape(check, schema)


def _id_rule(value, path, notes):
    if value != value.strip() or len(value) > 64 or "/" in value:
        notes.add("bad_id", path, "an ID is trimmed text of 1 to 64 characters with no slash")


def is_job(value):
    return re.fullmatch("[A-Za-z0-9_-]{1,64}", value) is not None


def _job_rule(value, path, notes):
    if not is_job(value):
        notes.add("bad_id", path, "a job name is 1 to 64 ASCII letters, digits, - or _")


def _request_rule(value, path, notes):
    if len(value) > 64:
        notes.add("bad_id", path, "a request_id is 1 to 64 characters")


def row_id(about="An ID of 1 to 64 characters with no slash."):
    return text(about, _id_rule)


JOB = text("The job: 1 to 64 ASCII letters, digits, - or _.", _job_rule)
REQUEST = text("A new ID of 1 to 64 characters for each new piece of work. Send the same one to retry.",
                  _request_rule)


def _day_rule(value, path, notes):
    try:
        good = date.fromisoformat(value).isoformat() == value
    except ValueError:
        good = False
    if not good:
        notes.add("date_format", path, f"{value} is not a real day written YYYY-MM-DD")


def _moment_rule(value, path, notes):
    try:
        good = re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}[+-][0-9]{2}:[0-5][0-9]", value)
        good = good and datetime.fromisoformat(value)
    except ValueError:
        good = None
    if not good:
        notes.add("date_format", path, f"{value} is not a real YYYY-MM-DDTHH:MM:SS with an offset such as -04:00")


def day(about):
    return text(about + " Written YYYY-MM-DD.", _day_rule)


def closing(about):
    return text(about + " Written YYYY-MM-DDTHH:MM:SS with an offset such as -04:00.", _moment_rule)


# Figures.

def _read(value, rule, path, notes):
    """Return the figure, or None after noting what is wrong with it."""
    if value is None or type(value) is str and not value.strip():
        return notes.add("missing_amount", path, "this figure is blank")
    if type(value) is not str:
        return notes.add("bad_value", path, "a figure is decimal text in quotes")
    try:
        amount = number(value)
    except ValueError:
        return notes.add("invalid_decimal", path, f"{value} is not plain decimal text")
    if rule in ("above_zero", "share") and amount <= 0:
        return notes.add("nonpositive_quantity", path, f"{value} must be more than zero")
    if amount < 0:
        return notes.add("negative_charge", path, f"{value} is below zero")
    if rule in ("fraction", "share") and amount > 1:
        return notes.add("not_a_fraction", path, f"{value} is above 1. Write 5 percent as 0.05")
    return amount


_FIGURE = {"type": "string"}


def figure(about, rule="zero_up", blank=False):
    def check(value, path, notes):
        if not (blank and value is None):
            _read(value, rule, path, notes)
    return Shape(check, dict(type=["string", "null"] if blank else "string", description=about + " Decimal text."))


def span(about, rule="zero_up", falling=False):
    """One figure or [low, likely, high] in cost order."""
    def check(value, path, notes):
        if not isinstance(value, list):
            _read(value, rule, path, notes)
            return
        read = [_read(one, rule, path, notes) for one in value]
        if len(value) != 3:
            notes.add("range_shape", path, "a range is one figure or [low, likely, high]")
        elif None not in read and read != sorted(read, reverse=falling):
            notes.add("range_inverted", path, "a range goes from the lowest cost to the highest"
                      + (", so production runs from fast to slow" if falling else ""))
    return Shape(check, dict(description=about + " One figure, or [low, likely, high] in cost order. Decimal text.",
                             anyOf=[_FIGURE, dict(type="array", items=_FIGURE, minItems=3, maxItems=3)]))


def _days():
    days = span('Working days, or "job" for the days in the conditions.')

    def check(value, path, notes):
        if value != "job":
            days.check(value, path, notes)
    return Shape(check, days.schema)


# Lists and objects.

def listed(shape, about, key=None, empty=True):
    """A list that repeats nothing. key names the field that must not repeat in a list of objects."""
    def check(value, path, notes):
        names = [row.get(key) if key and isinstance(row, dict) else row for row in value]
        names = [name for name in names if type(name) is str]
        if len(set(names)) != len(names):
            notes.add("bad_value", path, "this list repeats a name")
        if not value and not empty:
            notes.add("bad_value", path, "this list is empty")
        for index, row in enumerate(value):
            shape.check(row, f"{path}[{index}]", notes)
    return _typed(list, "this must be a list", dict(type="array", items=shape.schema, description=about), check)


def check_fields(fields, value, path, notes):
    """Check an object against {name: shape}."""
    prefix = path + "." if path else ""
    names = {name.rstrip("?"): name for name in fields}
    for name in value:
        if name not in names:
            notes.add("unknown_field", prefix + name, "this is not an input here")
    for name, marked in names.items():
        if name in value:
            fields[marked].check(value[name], prefix + name, notes)
        elif not marked.endswith("?"):
            notes.add("missing_field", prefix + name, "this is required")


def schema(*variants, about=""):
    """One flat JSON Schema for every way to send an object. Only what they all need is required."""
    seen = {}
    for fields in variants:
        for name, shape in fields.items():
            ways = seen.setdefault(name.rstrip("?"), [])
            if shape.schema not in ways:
                ways.append(shape.schema)
    properties = {name: ways[0] if len(ways) == 1 else dict(anyOf=ways) for name, ways in seen.items()}
    always = [name for name in variants[0] if all(name in fields for fields in variants)]
    return dict(dict(type="object", properties=properties, required=[n for n in always if not n.endswith("?")],
                     additionalProperties=False), **({"description": about} if about else {}))


def record(fields, about="", then=None):
    """An object that always takes the same fields. then makes any further check."""
    def check(value, path, notes):
        check_fields(fields, value, path, notes)
        if then:
            then(value, path, notes)
    return _typed(dict, "this must be an object", schema(fields, about=about), check)


def floats(value, path, notes):
    """Note any number with a point in it, and any text that can't be saved."""
    if isinstance(value, (float, Decimal)):
        notes.add("bad_value", path, "send a figure as decimal text in quotes")
    elif isinstance(value, str) and any("\ud800" <= letter <= "\udfff" for letter in value):
        notes.add("bad_value", path, "this text has half a character in it")
    elif isinstance(value, (dict, list)):
        for key, child in value.items() if isinstance(value, dict) else enumerate(value):
            floats(key, path, notes)
            floats(child, f"{path}.{key}" if path else str(key), notes)


def _cited(value, path, notes):
    if type(value.get("id")) is str:
        notes.sources.append((value, path))


SOURCE = record({"id": text("The source's ID. One ID means one revision for good."),
                 "page": text("The page or place."),
                 "kind?": text("The kind of document, in any words. Needed the first time an ID is used."),
                 "revision?": text("Its revision. Needed the first time an ID is used."),
                 "text?": text("Its words. The first time, send this or sha256."),
                 "sha256?": text("Its SHA-256 fingerprint. The first time, send this or text.")},
                "Where this came from.", _cited)
LABEL = choice(*sorted(LABELS), about="How sure the evidence is.")
RIGHTS = choice("yes", "no", "unknown", about="May this rate be used on a paid job?")
REPLACE = flag("True to send the whole row again in place of the one that is there.")

_NEW = {"amount": span("The rate."), "unit": text("What the rate is per."), "place": text("Where it applies."),
        "date": day("The rate's date."), "label": LABEL,
        "includes": listed(text(), "What the rate already covers, as a list of words. It may be empty."), "paid_use": RIGHTS,
        "looked_for": text("The book name that was tried."), "why": text("Why this rate."), "source": SOURCE}


def _one_money(value, path, notes):
    known = value.keys() & {"book", "quote", "new"}
    if not known:
        notes.add("missing_field", path, "give one of book, quote or new")
    if len(known) > 1:
        notes.add("bad_value", path, "give only one of book, quote or new")


MONEY = record({"book?": text("A name in the rate book."), "quote?": row_id("The ID of a saved quote."),
                "new?": record(_NEW, "A rate the book doesn't have.")},
               "Exactly one of book, quote or new.", _one_money)

_PARTS = {
    "hourly": {"count": span("How many.", "above_zero"), "burden_rate": span("Payroll on top.", "fraction"),
               "money": MONEY},
    "material": {"waste_rate": span("Waste.", "fraction"), "money": MONEY},
    "unit_cost": {"quantity": span("How much.", "above_zero"), "unit": text("The unit of quantity."),
                  "sum": text("How the quantity was found."), "money": MONEY},
    "share_of_cost": {"name": text("What the percentage is for."), "fraction": span("The fraction.", "share"),
                      "of": listed(row_id(), "The pay items it is a share of.", empty=False)},
}
# The calculator reads its own fields, and says what is wrong in them.
_OWN = Shape(lambda value, path, notes: None, dict(description="The calculator's own field."))
for _kind in ("waiting", "delivered"):
    _PARTS[_kind] = {"paid_use": RIGHTS, **{name + "?": _OWN for name in _RESOURCE_FIELDS[_kind]}}
_PARTS["delivered"]["sensitivity_km?"] = _OWN


def _optional(*variants):
    """Every field of every variant, required only where all of them need it. Used while the choice is unclear."""
    required = [name for name in variants[0] if all(name in fields for fields in variants)]
    return {name if name in required else name.rstrip("?") + "?": shape
            for fields in variants for name, shape in fields.items()}


def _part(shared):
    kinds = ("hourly", "unit_cost", "share_of_cost") if shared else tuple(_PARTS)
    base = {"id": row_id(), "kind": choice(*kinds), "zero_rate_reason?": text("Why a figure is zero.")}
    if shared:
        base["same_cost_reason?"] = text("Why this is not the same cost as one in a pay item.")
    variants = {kind: {**base, **_PARTS[kind]} for kind in kinds}
    anywhere = _optional(*({**base, **fields} for fields in _PARTS.values()))

    def check(value, path, notes):
        kind, money = value.get("kind"), value.get("money")
        fields = variants.get(kind if type(kind) is str else None, anywhere)
        if isinstance(money, dict) and "book" in money:  # The book's cost already holds payroll.
            fields = {name: shape for name, shape in fields.items() if name != "burden_rate"}
        check_fields(fields, value, path, notes)

    about = "One part of the build-up. Its fields depend on kind."
    if not shared:
        about += " waiting and delivered take the calculator's own fields, plus paid_use."
    return _typed(dict, "this must be an object", schema(*variants.values(), about=about), check)


# Each command's fields. Where there is more than one way to call it, choose(inputs) says which applies.

COMMON = {"job": JOB}
WRITES = {"job": JOB, "base_version": count("The version you last saw. 0 makes a new job."), "request_id": REQUEST}
_WHY, _ITEM = {"why": text("Why.")}, {"item": row_id("The pay item's number on the form.")}
_SENT = {"source": SOURCE, "replace?": REPLACE}


def _true(value, path, notes):
    if value is not True:
        notes.add("bad_value", path, "this must be true here")


_DROP = {"replace": Shape(_true, dict(type="boolean", description="True.")),
         "dropped": text("The reason for dropping the row.")}
AGREE = {"agrees_with": text("A row name to agree with, such as rate/2, in place of every other input.")}

CONDITIONS = {
    "scope_revision": text("The revision of the scope."), "paid": flag("Is this a paid job?"),
    "pricing_date": day("The day it is priced for."),
    "closes_at": maybe(closing("When the tender closes, or null if it has no closing.")),
    "firm": text("The client: the firm whose bid this is."), "place": text("The book's name for the place."),
    "sector": maybe(text("The sector, or null.")), "days": span("Working days."),
    "hours_per_day": figure("Hours in a day.", "above_zero"),
    "markup": maybe(span("The client's markup as a fraction, or null for the calculator's 10 percent.", "fraction")),
    "conditions": listed(record({"id": row_id(), "statement": text()}), "Conditions as {id, statement}.", key="id"),
    "source": SOURCE}

FACT = {"id": row_id(), "statement": text("The fact, in words."), "label": LABEL, **_SENT,
        "owner_note?": listed(row_id(), "Only for the owner's own words, given before anyone asked: the pay items and "
                              "buyer's sums they are about, or empty.")}
PLACEHOLDER = {**FACT, "basis_label?": choice(*sorted(LABELS - {"PLACEHOLDER"}))}

_KIND = {"kind": choice("form", "ours", "buyer_sum")}
FORM = {**_KIND, **_ITEM, "words": text("The item's words on the form."),
        "unit": maybe(text("The unit as printed, or null.")),
        "quantity": figure("The quantity as printed, or null.", "above_zero", blank=True),
        "lump_sum": flag("Is it a lump sum?"), "pay_basis": maybe(choice("remeasured", "fixed_quantity")),
        "included": flag("Is it in the price?"), **_SENT}
OURS = {**_KIND, **_ITEM, "quantity": span("The work we measured.", "above_zero"), "unit": text("Its own unit."),
        "sheet": text("The drawing sheet."), "sum": text("How the quantity was worked out."),
        "difference_note?": text("Why it differs from the form. Required if it does."), **_SENT}
SUM = {**_KIND, **_ITEM, "words": text("The item's words on the form."),
       "amount": figure("The buyer's amount.", "above_zero"), "included": flag("Is it in the price?"), **_SENT}

_PRICE = span("The price.")
QUOTE = {"id": row_id(), "from": choice("supplier", "client"), "name": text("Who gave it."),
         "scope": text("What it covers."), "status": choice("asked", "answered", "left_out"),
         "unit": text("What the price is per."), **_SENT}
_DAY = day("The day.")


def _quote_days(status):
    """With asked, the price and its days are null. With left_out they may be. valid_until is judged later."""
    def null(value, path, notes):
        if value is not None:
            notes.add("bad_value", path, "this is null while the price is only asked for")
    asked = {name: Shape(null, {}) for name in ("range", "given_on", "valid_until")}
    blank = {"range": maybe(_PRICE), "given_on": maybe(_DAY), "valid_until": maybe(_DAY)}
    return {"asked": asked, "left_out": blank}.get(status, dict(blank, range=_PRICE, given_on=_DAY))


_FROM_CLIENT = {"given_for": text("this_job, or the past job's name. For a client only."),
                "answers_for": maybe(text("The book name it answers for, or null. For a client only."))}

_SHIFT = Shape(lambda value, path, notes: None,
               dict(description="The calculator's own shift: hours and round_up_to_shifts."))
_BUILD = {**_WHY, **_SENT, "days?": _days()}
LINE = {**_ITEM, "production_per_hour?": span("Work done in an hour.", falling=True),
        "shift?": _SHIFT,
        "no_shared_cost?": text("The reason it takes no shared cost."),
        "parts": listed(_part(False), "The parts.", key="id"), **_BUILD}
SHARED = {"shared": row_id("The shared cost's ID."), "words": text("What it is."),
          "spread_over": listed(row_id(), "The pay items that share it.", empty=False),
          "parts": listed(_part(True), "The parts.", key="id"), **_BUILD}
DROP_SHARED = {"shared": SHARED["shared"], **_DROP}
MATCH = {**_ITEM, "standard_item": text("A code in rules/standard_items.json."), **_WHY, **_SENT}
DROP_MATCH, DROP_OURS = {**_ITEM, **_DROP}, {**_KIND, **_ITEM, **_DROP}

ANSWER = {"rows": listed(text(), "The rows the owner answered about, or empty."),
          "asked_version": count("The version the owner was asked about."),
          "words": text("The owner's words exactly as typed."), "read_as": choice("yes", "no", "unclear"),
          "said_on": day("The day they said it."), "where": text("Where the original message is."),
          "closes_at?": maybe(closing("The new closing time the owner named, or null for none.")),
          "quotes?": listed(row_id(), "Client's prices the owner said to change or withdraw.")}
PRICE = {"version?": count("The version. The current one if left out."),
         "with_input?": flag("True to add the calculator's exact input.")}
SHOW = {"version?": count("The version. The current one if left out."), "item?": row_id("Only this pay item.")}
COMPARE = {"from_version": count("The earlier version."), "to_version": count("The later version.")}
LOOK_UP = {"in": choice("standard_items", "book", about="Where to look."),
           "name?": text("One code or one book name. Left out, every one is listed.")}


def choose_fact(inputs):
    return PLACEHOLDER if inputs.get("label") == "PLACEHOLDER" else FACT


def choose_quantity(inputs):
    kind = inputs.get("kind")
    if kind == "ours":
        return DROP_OURS if "dropped" in inputs else OURS
    return {"form": FORM, "buyer_sum": SUM}.get(kind if type(kind) is str else None) or _optional(FORM, OURS, SUM)


def choose_quote(inputs):
    status = inputs.get("status")
    extra = _quote_days(status if type(status) is str else None)
    return {**QUOTE, **extra, **(_FROM_CLIENT if inputs.get("from") == "client" else {})}


def choose_rate(inputs):
    if "shared" in inputs:
        return DROP_SHARED if "dropped" in inputs else SHARED
    return LINE


def choose_match(inputs):
    return DROP_MATCH if "dropped" in inputs else MATCH


_QUOTE_ALL = {**QUOTE, **_quote_days("left_out"), **{name + "?": shape for name, shape in _FROM_CLIENT.items()}}
FACT_WAYS, QUANTITY_WAYS = (PLACEHOLDER, AGREE), (FORM, OURS, SUM, DROP_OURS, AGREE)
RATE_WAYS, MATCH_WAYS = (LINE, SHARED, DROP_SHARED, AGREE), (MATCH, DROP_MATCH, AGREE)
QUOTE_WAYS = (_QUOTE_ALL,)
