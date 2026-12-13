"""Read the original estimate export as evidence. Never infer a missing pay rate."""

from decimal import Decimal, localcontext

from .codec import canonical, decode, digest, nonblank, require

# Bound expansion while admitting the full decimal expansion of a finite binary64.
WHOLE_DIGITS = 309
FRACTION_DIGITS = 1074

SCENARIOS = ("low", "likely", "high")
TOTALS = ("direct", "op", "op_amt", "ecp", "hst", "tap", "security")


def _decimal(value):
    require(type(value) in (int, Decimal), "invalid_legacy_number")
    value = Decimal(value)
    require(value.is_finite() and value >= 0 and value.adjusted() < WHOLE_DIGITS
            and value.as_tuple().exponent >= -FRACTION_DIGITS, "legacy_number_range")
    return format(value, "f")


def _range(row, keys=SCENARIOS):
    values = [_decimal(row.get(key)) for key in keys]
    require(list(map(Decimal, values)) == sorted(map(Decimal, values)), "inverted_range")
    return values


def _ref(pointer):
    return dict(id="estimate", revision="1", page=pointer)


def _differences(items, lines, totals):
    """Report residuals without recalculating historical prices."""
    differences = []

    def compare(name, actual, parts):
        delta = Decimal(actual) - sum(map(Decimal, parts))
        if delta:
            differences.append(dict(field=name, scenario=scenario, saved_minus_sum=format(delta, "f")))

    by_item = {item["id"]: [] for item in items}
    for line in lines:
        by_item[line["item"]].append(line["range"])
    with localcontext() as context:
        context.prec = WHOLE_DIGITS + FRACTION_DIGITS + len(str(len(items) + len(lines))) + 1
        for i, scenario in enumerate(SCENARIOS):
            compare("items", totals["direct"][i], (r["range"][i] for r in items))
            compare("ecp", totals["ecp"][i], (totals["direct"][i], totals["op_amt"][i]))
            compare("tap", totals["tap"][i], (totals["ecp"][i], totals["hst"][i]))
            for item in items:
                compare(f"item/{item['id']}", item["range"][i], (r[i] for r in by_item[item["id"]]))
    return differences


def import_estimate(job, raw):
    """Project original UTF-8 bytes into identified, read-only rows with source locations."""
    nonblank(job)
    require(isinstance(raw, bytes), "expected_bytes")
    old = decode(raw, legacy=True)
    require(isinstance(old, dict) and isinstance(old.get("items"), dict) and old["items"]
            and isinstance(old.get("lines"), list) and isinstance(old.get("rates"), list),
            "estimate_shape")
    source = dict(id="estimate", revision="1", kind="estimate", text=raw.decode("utf-8"),
                  sha256=digest(raw))
    items, lines, rates = [], [], []
    for key in old["items"]:
        require(key.isascii() and key.isdecimal() and str(int(key)) == key, "item_number")
    for key in sorted(old["items"], key=int):
        row = old["items"][key]
        require(isinstance(row, dict), "item_shape")
        items.append(dict(id=key, number=key, description=nonblank(row.get("name")), unit=None,
                          quantity=None, range=_range(row), source=_ref(f"/items/{key}")))
    for index, row in enumerate(old["lines"]):
        require(isinstance(row, dict) and type(row.get("item")) is int
                and str(row["item"]) in old["items"], "unknown_item")
        lines.append(dict(id=f"line-{index + 1}", item=str(row["item"]), name=nonblank(row.get("name")),
                          range=_range(row), rate_text=nonblank(row.get("rate")), rate_id=None,
                          working=nonblank(row.get("basis")), source=_ref(f"/lines/{index}")))
    seen = set()
    for index, row in enumerate(old["rates"]):
        require(isinstance(row, dict), "rate_shape")
        key = nonblank(row.get("id"))
        require(key not in seen, "duplicate_rate")
        seen.add(key)
        rates.append(dict(id=key, name=nonblank(row.get("name")), unit=nonblank(row.get("unit")),
                          range=_range(row, ("lo", "li", "hi")), date=nonblank(row.get("date")),
                          source_text=nonblank(row.get("src")), label_text=nonblank(row.get("label")),
                          paid_use="unknown", source=_ref(f"/rates/{index}")))
    totals = {}
    for name in TOTALS:
        require(isinstance(old.get(name), list) and len(old[name]) == 3, "summary_shape")
        totals[name] = [_decimal(value) for value in old[name]]
    text = {key: old.get(key) for key in ("in_estimate", "left_out")}
    require(all(isinstance(v, str) for v in text.values()), "scope_text")
    return dict(format="estimate-v1", job=job, sources=[source], items=items, lines=lines,
                rates=rates, totals=totals, text=text, differences=_differences(items, lines, totals))


def export_estimate(data):
    """Refuse a detached projection. Never silently discard edits to normalized fields."""
    sources = data.get("sources")
    require(isinstance(sources, list) and len(sources) == 1 and isinstance(sources[0], dict),
            "missing_source")
    raw = nonblank(sources[0].get("text")).encode("utf-8")
    require(canonical(import_estimate(data.get("job"), raw)) == canonical(data), "changed_import")
    return raw
