"""Plain words for the owner. No field name and no reason code reaches a question.

view.py decides what a question holds. This file only says it. Row names stay, as an answer names them.
"""

from .resources import number


def decimal_text(value):
    """Write an exact fraction as decimal text. Its denominator must divide a power of ten."""
    places = 0
    while (value * 10 ** places).denominator != 1:
        places += 1
    digits = str(int(value * 10 ** places)).rjust(places + 1, "0")
    return digits[:-places] + "." + digits[-places:] if places else digits


def figure(value):
    if isinstance(value, list):
        return " / ".join(value)
    return {None: "none", True: "yes", False: "no"}.get(value, value)


def percent(value):
    """Write a fraction, or three, as a percent: 0.035 is 3.5%."""
    if isinstance(value, list):
        return " / ".join(map(percent, value))
    return decimal_text(number(value) * 100) + "%"


def _is_zero(value):
    return all(number(one) == 0 for one in (value if isinstance(value, list) else [value]))


def burden(value):
    return "no payroll burden added" if _is_zero(value) else f"{percent(value)} payroll burden added"


def waste(value):
    return "no waste" if _is_zero(value) else f"{percent(value)} waste"


def _given(row, key, say=figure, before="", after=""):
    value = (row or {}).get(key)
    return "not given" if value in (None, "") else f"{before}{say(value)}{after}"


def waiting(part):
    terms = part.get("terms") or {}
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
    for grade in part.get("grades") or []:
        sorting = ", sorting included" if grade.get("premium_includes") else ""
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
    "client_price_age": "{where} uses a price the client gave {days} days before our pricing date, on a past job",
    "book_differs": "The client's price in {where} is ${client}, and our book says ${book}",
    "paid_on_our_quantity": "The form shows ${form} for {where}. The buyer pays for what is laid, so we expect to be "
                            "paid ${paid}. That difference is not a loss by itself"}


def warning(row):
    said = {key: percent(value) if key == "rate" else figure(value) for key, value in row.items()}
    said["where"] = f"{row.get('row')}, part {row['part']}," if row.get("part") else row.get("row")
    return _WARNINGS.get(row["reason"], row["reason"].replace("_", " ")).format_map(
        {key: str(value) for key, value in said.items()})
