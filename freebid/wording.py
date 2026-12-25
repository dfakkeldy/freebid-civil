"""Plain words for the owner. No field name and no reason code reaches a question.

view.py decides what a question holds. This file only says it. Row names stay, as an answer names them.
A held row can have any of its fields blank, so everything here takes a blank and says that it is not given.
"""

from fractions import Fraction

from .resources import _blank, number

MISSING = "not given"


def decimal_text(value):
    """Write an exact fraction as decimal text. Its denominator must divide a power of ten."""
    places = 0
    while (value * 10 ** places).denominator != 1:
        places += 1
    digits = str(int(value * 10 ** places)).rjust(places + 1, "0")
    return digits[:-places] + "." + digits[-places:] if places else digits


def _each(value, say):
    """Say one value, or each of three, or that it is not given."""
    if isinstance(value, list) and any(not _blank(one) for one in value):
        return " / ".join(_each(one, say) for one in value)
    return MISSING if _blank(value) or isinstance(value, list) else say(value)


def figure(value):
    # 1 equals True, so only a real yes or no may be said as one.
    return _each(value, lambda one: ("no", "yes")[one] if type(one) is bool else str(one))


def percent(value):
    """Write a fraction, or three, as a percent: 0.035 is 3.5%."""
    return _each(value, lambda one: decimal_text(number(one) * 100) + "%")


def amount(quantity, unit):
    """A quantity with its unit, where a form may leave either blank."""
    if _blank(quantity) and _blank(unit):
        return "no quantity"
    return f"{'an unknown number of' if _blank(quantity) else figure(quantity)} " \
           f"{'(unit not given)' if _blank(unit) else unit}"


def price(value, unit):
    return "a price not given" if _blank(value) else f"${figure(value)} per {'unit' if _blank(unit) else unit}"


def other_unit(given, needed):
    needs = "the unit this part needs is not given" if _blank(needed) else f"this part needs a price per {needed}"
    return f"The price is per {given}, and {needs}, so it can't be used."


def _is_zero(value):
    return all(not _blank(one) and number(one) == 0 for one in (value if isinstance(value, list) else [value]))


def burden(value):
    return "no payroll burden added" if _is_zero(value) else f"{percent(value)} payroll burden added"


def waste(value):
    return "no waste" if _is_zero(value) else f"{percent(value)} waste"


def _given(row, key, say=figure, before="", after=""):
    """Say a field. `before` goes on the first figure that is given, as a range may start with a blank."""
    said = say((row or {}).get(key)).split(" / ")
    first = next((place for place, one in enumerate(said) if one != MISSING), None)
    if first is None:
        return MISSING
    said[first] = before + said[first]
    return " / ".join(said) + after


def waiting(part):
    terms = {} if _blank(part.get("terms")) else part["terms"]
    charge = {"started_block": f"charged by each started block of {_given(terms, 'block_minutes')} minutes",
              "exact_minutes": "charged by the exact minute"}.get(terms.get("charge"), "how it is charged is not given")
    return (f"waiting time, {_given(part, 'events')} visits of {_given(part, 'minutes_each')} minutes each. "
            f"Free minutes: {_given(terms, 'free_minutes')}. Price an hour: {_given(terms, 'rate_per_hour', before='$')}, "
            f"{charge}. The terms are from source {_given(part, 'terms_ref')}")


def delivered(part):
    each = [f"{word} {_given(part, key, before='$')}" for word, key in (
        ("stone", "stone_per_t"), ("sorting", "selection_per_t"), ("loading", "loading_per_t"),
        ("hauling each kilometre", "transport_per_t_km"))]
    words = [f"delivered material. Prices for each tonne: {', '.join(each)}",
             f"Distance: {_given(part, 'distance_km', after=' km')}, from source {_given(part, 'distance_ref')}"]
    grades = part.get("grades")
    if _blank(grades):
        words.append("The tonnes needed and the grades are not given")
    for grade in [] if _blank(grades) else grades:
        inside = grade.get("premium_includes")
        sorting = ", and whether that covers sorting is not given" if _blank(inside) else \
            ", sorting included" if inside else ""
        words.append(f"Grade {grade['id']}: {_given(grade, 'needed_t', after=' tonnes')} needed, "
                     f"{_given(grade, 'loss_rate', percent)} lost, "
                     f"{_given(grade, 'premium_per_t', before='$')} a tonne extra for the grade{sorting}")
    return ". ".join([*words, f"The supply is from source {_given(part, 'source_ref')}"])


# One plain sentence for each warning. Any other reason is shown with its name in plain spacing.
_WARNINGS = {
    "rate_rights_not_checked": "This is a paid job, and nobody has checked that every rate may be used on one",
    "default_markup_used": "No markup was given, so {rate} is used",
    "same_cost_twice": "One cost may be in twice: part {resource} of item {item} and part {shared_resource} of shared "
                       "cost {shared_cost}",
    "delivered_tonnes_differ": "Item {item} needs {needed_t} tonnes delivered, and the form pays for {pay_quantity}",
    "cost_not_seen_in_covering_item": "Item {item} is said to cover shared cost {shared_cost}, and its parts don't "
                                      "show it",
    "sector_unconfirmed": "{where} uses a wage from the book, and nobody has confirmed which sector's wages apply",
    "union_status_unknown": "{where} uses the book's non-union wage, as we don't know if the firm is union in that trade",
    "rate_rights_unknown": "{where} uses a rate, and nobody knows if it may be used on a paid job",
    "mostly_typed": "More than half of the cost in {where} rests on rates that nobody quoted us",
    "client_price_age": "{where} uses a price the client gave {days} before our pricing date, on a past job",
    "book_differs": "The client's price in {where} is ${client}, and our book says ${book}",
    "paid_on_our_quantity": "The form shows ${form} for {where}. The buyer pays for what is laid, so we expect to be "
                            "paid ${paid}. That difference is not a loss by itself"}


def _tonnes(value):
    """The calculator gives exact tonnes, which may be a fraction such as 105/2."""
    return _each(value, lambda one: decimal_text(Fraction(one)))


def warning(row):
    said = {key: percent(value) if key == "rate" else _tonnes(value) if key == "needed_t" else figure(value)
            for key, value in row.items()}
    if "days" in row:
        said["days"] = f"{row['days']} day{'' if row['days'] == 1 else 's'}"
    said["where"] = f"{row.get('row')}, part {row['part']}," if row.get("part") else row.get("row")
    return _WARNINGS.get(row["reason"], row["reason"].replace("_", " ")).format_map(
        {key: str(value) for key, value in said.items()})
