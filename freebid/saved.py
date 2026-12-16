"""Rebuild an imported estimate from its own cost lines and compare the dollars.

job_from(record) makes input for buildup.price. check(record) prices that job and
compares it with what was saved. Nothing is adjusted to agree.

The import has no unit or quantity, so every item becomes one lump sum. The check
lists those items. A line with a zero in it is held until the caller gives a reason
in zero_reasons, as {line ID: words}. The old note is shown but is never the reason.
Tax is not rebuilt.
"""

from copy import deepcopy
from decimal import Decimal, Inexact, localcontext

from .buildup import price
from .codec import require
from .legacy import SCENARIOS, export_estimate
from .resources import Hold, number


_COMPARED = ("direct", "op", "op_amt", "ecp")


def _check_digits(record):
    """Name a compared number with more digits than the engine takes. Never round it to fit."""
    amounts = {line["id"]: line["range"] for line in record["lines"]}
    amounts.update({f"item/{item['id']}": item["range"] for item in record["items"]})
    amounts.update({name: record["totals"][name] for name in _COMPARED})
    for name, values in amounts.items():
        try:
            for value in values:
                number(value)
        except Hold:
            raise ValueError(f"saved_number_too_long/{name}") from None


def _zero_lines(record):
    return {line["id"]: line for line in record["lines"] if 0 in map(Decimal, line["range"])}


def job_from(record, *, zero_reasons=None):
    """Turn each saved line into one direct cost and the saved rate into the markup."""
    require(isinstance(record, dict), "invalid_record")
    export_estimate(record)
    _check_digits(record)
    reasons = {} if zero_reasons is None else zero_reasons
    require(isinstance(reasons, dict) and reasons.keys() <= _zero_lines(record).keys(), "invalid_zero_reasons")
    require(all(isinstance(words, str) and any(map(str.isalpha, words)) for words in reasons.values()),
            "zero_reason_needs_words")
    resources = {item["id"]: [] for item in record["items"]}
    for line in record["lines"]:
        row = dict(id=line["id"], kind="unit_cost", quantity="1", rate=list(line["range"]))
        if line["id"] in reasons:
            row.update(zero_rate_reason=reasons[line["id"]], zero_rate_reviewed=True)
        resources[line["item"]].append(row)
    source = record["sources"][0]
    return dict(
        id=record["job"], paid=True, markup_rate=list(record["totals"]["op"]),
        sources=[{key: source[key] for key in ("id", "revision", "sha256")}],
        items={item["id"]: dict(allocation_id=item["id"], words=item["description"], pay_quantity="1",
                                unit="lump sum", included=True, price_basis="build_up",
                                resources=resources[item["id"]]) for item in record["items"]},
        optional_items={}, buyer_fixed={}, shared_costs={},
        takes_no_shared_cost={item["id"]: "The saved estimate has no shared cost" for item in record["items"]})


def _lost(exact):
    """What rounding half up to a cent takes off. Never ask the engine, which is under test."""
    return exact - (exact * 100 + Decimal("0.5")) // 1 / 100


def _row(field, scenario, saved, rebuilt, causes, derived=False):
    """Split saved minus rebuilt by cause. What no cause covers is unexplained."""
    row = dict(field=field, scenario=scenario, derived=derived, saved=format(saved, "f"), rebuilt=rebuilt,
               saved_minus_rebuilt=None, known=None, new=None, causes={})
    if rebuilt is None:
        return row
    delta = saved - Decimal(rebuilt)
    causes = dict(causes, unexplained=delta - sum(causes.values()))
    known = sum(part for name, part in causes.items() if name.startswith("import/"))
    return dict(row, saved_minus_rebuilt=format(delta, "f"), known=format(known, "f"),
                new=format(delta - known, "f"),
                causes={name: format(part, "f") for name, part in causes.items() if part})


def _column(record, result, c):
    """Compare one column. Every cause comes from the saved record and none from the engine."""
    scenario, rows = SCENARIOS[c], []
    saved = {name: Decimal(record["totals"][name][c]) for name in _COMPARED}
    found = {f"import/{row['field']}": Decimal(row["saved_minus_sum"]) for row in record["differences"]
             if row["scenario"] == scenario}

    def add(field, amount, shown, causes, derived=False):
        rows.append(_row(field, scenario, amount, shown and shown[c], causes, derived))

    lost_direct = lost_markup = Decimal(0)
    for item in record["items"]:
        field, built = f"item/{item['id']}", result["lines"][item["id"]]
        direct = lost = Decimal(0)
        for line in record["lines"]:
            if line["item"] == item["id"]:
                amount = Decimal(line["range"][c])
                add(line["id"], amount, built["components"][line["id"]], dict(rounding=_lost(amount)))
                direct += amount
                lost += _lost(amount)
        known = {name: part for name, part in found.items() if name == f"import/{field}"}
        add(field, Decimal(item["range"][c]), built["direct"], dict(known, rounding=lost))
        # The file has no overhead or price for one item, so work both out at the saved rate.
        cost = direct - lost
        markup = saved["op"] * cost
        rounding = dict(rounding=_lost(markup))
        add(f"{field}/op_amt", markup, built["markup"], rounding, True)
        add(f"{field}/ecp", cost + markup, built["form"], rounding, True)
        lost_direct += lost
        lost_markup += _lost(markup)

    # Each total inherits the causes below it, so a known difference is never counted as new.
    def total(name, shown, share, **causes):
        known = {key: part * share for key, part in found.items() if key.startswith("import/item")}
        add(name, saved[name], result["totals"][shown], known | causes)

    rate = saved["op"]
    overhead = saved["op_amt"] - rate * saved["direct"]
    lost_markup += rate * lost_direct
    total("direct", "direct", 1, rounding=lost_direct)
    total("op_amt", "markup", rate, overhead_not_at_saved_rate=overhead, rounding=lost_markup)
    total("ecp", "form_total", 1 + rate, overhead_not_at_saved_rate=overhead,
          rounding=lost_direct + lost_markup, **{"import/ecp": found.get("import/ecp", Decimal(0))})
    return rows


def check(record, *, zero_reasons=None):
    """Compare each cost line, item, direct cost, overhead and profit, and price before tax.

    A row is in differences when any cause is not zero, even if its causes cancel,
    or when the engine held it. The known part follows from the import's own
    differences. A derived row is worked out because the file has no such figure.
    """
    result = price(job_from(record, zero_reasons=zero_reasons))
    with localcontext() as context:
        context.prec = 200
        context.traps[Inexact] = True
        rows = [row for c in range(3) for row in _column(record, result, c)]
    differences = [row for row in rows if row["causes"] or row["rebuilt"] is None]
    return dict(agrees=not differences, rows=rows, differences=differences,
                import_differences=deepcopy(record["differences"]), holds=result["holds"],
                lump_sums=[item["id"] for item in record["items"]],
                zero_lines=[dict(line=key, item=line["item"], reason=(zero_reasons or {}).get(key),
                                 old_note=line["working"]) for key, line in _zero_lines(record).items()])
