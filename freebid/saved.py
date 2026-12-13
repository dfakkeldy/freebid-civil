"""Rebuild an imported estimate from its own cost lines and compare the dollars.

job_from(record) makes input for buildup.price. check(record) prices that job and
compares it with what was saved. Nothing is adjusted to agree.

The import has no unit or quantity, so every item becomes one lump sum. The check
lists those items. The engine needs a person to review a zero charge. Name those
lines in zeros_reviewed, or their items stay held. Tax is not rebuilt.
"""

from decimal import Decimal, Inexact, localcontext

from .buildup import price
from .codec import require
from .legacy import FRACTION_DIGITS, SCENARIOS, WHOLE_DIGITS, export_estimate
from .resources import Hold, number


_HALF_CENT = Decimal("0.005")
_ZERO = Decimal(0)


def _fits(values, name):
    """Name a number with more digits than the engine takes. Never round it to fit."""
    try:
        for value in values:
            number(value)
    except Hold:
        raise ValueError(f"saved_number_too_long/{name}") from None
    return values


def _zero_lines(record):
    return {line["id"]: line["item"] for line in record["lines"] if 0 in map(Decimal, line["range"])}


def job_from(record, *, zeros_reviewed=()):
    """Turn each saved line into one direct cost and the saved rate into the markup."""
    export_estimate(record)
    zeros = _zero_lines(record)
    require(isinstance(zeros_reviewed, (list, tuple)) and all(key in zeros for key in zeros_reviewed)
            and len(set(zeros_reviewed)) == len(zeros_reviewed), "invalid_zeros_reviewed")
    resources = {item["id"]: [] for item in record["items"]}
    for line in record["lines"]:
        row = dict(id=line["id"], kind="unit_cost", quantity="1", rate=_fits(line["range"], line["id"]))
        if line["id"] in zeros_reviewed:
            row.update(zero_rate_reason=line["working"], zero_rate_reviewed=True)
        resources[line["item"]].append(row)
    source = record["sources"][0]
    return dict(
        id=record["job"], paid=True, markup_rate=_fits(record["totals"]["op"], "op"),
        sources=[{key: source[key] for key in ("id", "revision", "sha256")}],
        items={item["id"]: dict(allocation_id=item["id"], words=item["description"], pay_quantity="1",
                                unit="lump sum", included=True, price_basis="build_up",
                                resources=resources[item["id"]]) for item in record["items"]},
        optional_items={}, buyer_fixed={}, shared_costs={},
        takes_no_shared_cost={item["id"]: "The saved estimate has no shared cost" for item in record["items"]})


def _rounded(exact, shown):
    """The part lost to one rounding. Anything larger stays unexplained."""
    lost = exact - Decimal(shown)
    return lost if abs(lost) <= _HALF_CENT else _ZERO


def _row(field, scenario, saved, rebuilt, causes):
    """Split saved minus rebuilt by cause. What no cause covers is unexplained."""
    row = dict(field=field, scenario=scenario, saved=saved, rebuilt=rebuilt,
               saved_minus_rebuilt=None, known=None, new=None, causes={})
    if rebuilt is None:
        return row
    delta = Decimal(saved) - Decimal(rebuilt)
    causes = dict(causes, unexplained=delta - sum(causes.values()))
    known = causes["at_import"]
    return dict(row, saved_minus_rebuilt=format(delta, "f"), known=format(known, "f"),
                new=format(delta - known, "f"),
                causes={name: format(part, "f") for name, part in causes.items() if part})


def _column(record, result, c):
    """Compare one column. A held item leaves its own row and the totals without a figure."""
    scenario, lines = SCENARIOS[c], result["lines"]
    saved = {name: values[c] for name, values in record["totals"].items()}
    found = {row["field"]: Decimal(row["saved_minus_sum"]) for row in record["differences"]
             if row["scenario"] == scenario}
    rate = Decimal(saved["op"])
    rows, lost, lost_markup = [], {}, _ZERO
    for item in record["items"]:
        key, line = item["id"], lines[item["id"]]
        field = f"item/{key}"
        shown = line["direct"] and line["direct"][c]
        if shown is not None:
            lost[key] = sum((_rounded(Decimal(cost["range"][c]), line["components"][cost["id"]][c])
                             for cost in record["lines"] if cost["item"] == key), _ZERO)
            lost_markup += _rounded(rate * Decimal(shown), line["markup"][c])
        rows.append(_row(field, scenario, item["range"][c], shown,
                         dict(at_import=found.get(field, _ZERO), rounding=lost.get(key))))

    def total(name, field, causes):
        values = result["totals"][field]
        rows.append(_row(name, scenario, saved[name], values and values[c], causes))

    # Each total inherits the causes below it, so a known difference is never counted as new.
    direct = dict(at_import=sum((part for field, part in found.items() if field.startswith("item")), _ZERO),
                  rounding=sum(lost.values(), _ZERO))
    markup = dict(at_import=rate * direct["at_import"], rounding=rate * direct["rounding"] + lost_markup,
                  overhead_not_at_saved_rate=Decimal(saved["op_amt"]) - rate * Decimal(saved["direct"]))
    before_tax = dict(markup, rounding=direct["rounding"] + markup["rounding"],
                      at_import=found.get("ecp", _ZERO) + direct["at_import"] + markup["at_import"])
    total("direct", "direct", direct)
    total("op_amt", "markup", markup)
    total("ecp", "form_total", before_tax)
    return rows


def check(record, *, zeros_reviewed=()):
    """Compare each item, direct cost, overhead and profit, and price before tax.

    A row's known part follows from the import's own differences. The rest is new.
    Rows keep causes that cancel. A row the engine held has no rebuilt figure.
    """
    result = price(job_from(record, zeros_reviewed=zeros_reviewed))
    with localcontext() as context:
        context.prec = 3 * (WHOLE_DIGITS + FRACTION_DIGITS)
        context.traps[Inexact] = True
        rows = [row for c in range(3) for row in _column(record, result, c)]
        differences = [row for row in rows if row["saved_minus_rebuilt"] is None
                       or Decimal(row["saved_minus_rebuilt"])]
    return dict(agrees=not differences, rows=rows, differences=differences,
                import_differences=record["differences"], holds=result["holds"],
                lump_sums=[item["id"] for item in record["items"]],
                zero_lines=[dict(line=line, item=item, reviewed=line in zeros_reviewed)
                            for line, item in _zero_lines(record).items()])
