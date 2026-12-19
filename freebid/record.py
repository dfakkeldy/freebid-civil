"""Validate draft evidence and bindings independently of the pricing engine."""

import re
from datetime import date

from .codec import canonical, digest, nonblank, require
from .legacy import export_estimate
from .resources import _portion, _read_columns, _same_unit, nonnegative, positive

LABELS = {"VERIFIED", "CLAIMED", "INFERRED", "ASSUMPTION", "NOT FOUND", "PLACEHOLDER"}
DUTIES = {"site_visit", "question_cutoff", "bond", "insurance", "safety", "licences",
          "completion", "late_penalties"}
TABLES = ("sources", "notices", "facts", "items", "lines", "rates", "crews", "shared_costs",
          "conflicts", "requirements", "quotes")
UNUSED = ("crews", "notices", "conflicts", "requirements")


def draft(job, scope_revision):
    return dict(format="draft-v1", job=nonblank(job), scope_revision=nonblank(scope_revision),
                settings={}, **{key: [] for key in TABLES})


def draft_v2(job, scope_revision):
    """The record the agent commands write. A stale line stays in it and is held when priced."""
    return dict(draft(job, scope_revision), format="draft-v2", answers=[], agreements=[], change=None, seal=None)


def _texts(row, *fields):
    require(isinstance(row, dict), "row_shape")
    for key in fields:
        nonblank(row.get(key))


def _source_index(sources):
    require(isinstance(sources, list) and sources, "missing_source")
    docs = {}
    for src in sources:
        _texts(src, "id", "revision", "sha256")
        key = src["id"], src["revision"]
        require(key not in docs, "duplicate_source")
        require(re.fullmatch("[0-9a-f]{64}", src["sha256"]), "invalid_fingerprint")
        if "text" in src:
            require(digest(nonblank(src["text"]).encode("utf-8")) == src["sha256"],
                    "source_digest_mismatch")
        docs[key] = src
    return docs


def _resolve(ref, docs, *, page=True):
    require(isinstance(ref, dict), "missing_source")
    _texts(ref, "id", "revision")
    key = ref["id"], ref["revision"]
    require(key in docs, "missing_source")
    if page:
        nonblank(ref.get("page"))
    return docs[key]


def basis(job, scope_revision, pay_item, sources):
    """Fingerprint an issued item and the actual content of its cited revision."""
    return _issued(job, scope_revision, pay_item, _source_index(sources))


def _issued(job, scope_revision, pay_item, docs):
    _texts(pay_item, "id", "description", "unit")
    doc = _resolve(pay_item.get("source"), docs, page=False)
    item = dict(pay_item, quantity=str(positive(pay_item.get("quantity"))))
    return digest(dict(job=nonblank(job), scope_revision=nonblank(scope_revision),
                       pay_item=item, content=doc["sha256"]))


def check_basis(derivation, job, scope_revision, pay_item, sources):
    require(derivation.get("job") == job, "wrong_job")
    require(derivation.get("item") == pay_item.get("id"), "wrong_item")
    return nonblank(derivation.get("basis")) == basis(job, scope_revision, pay_item, sources)


def _rows(data, key):
    require(isinstance(data.get(key), list), "missing_table")
    rows = {}
    for row in data[key]:
        _texts(row, "id")
        require(row["id"] not in rows, "duplicate_id")
        rows[row["id"]] = row
    return rows


def _amounts(row):
    values = row.get("range")
    require(isinstance(values, list) and len(values) == 3, "range_shape")
    low, likely, high = map(nonnegative, values)
    require(low <= likely <= high, "inverted_range")


def _day(value):
    require(date.fromisoformat(nonblank(value)).isoformat() == value, "date_format")


def _review(data, docs):
    for row in data["notices"]:
        require(row.get("relation") in ("same", "possible", "different"), "notice_relation")
        _texts(row, "identifier", "stage")
    for row in data["facts"]:
        _texts(row, "statement", "reader", "label")
        require(row["label"] in LABELS, "unknown_label")
        require("checker" in row, "missing_checker_field")
        if row["label"] == "VERIFIED" or row["checker"] is not None:
            checker = nonblank(row["checker"])
            require(checker.strip().casefold() != row["reader"].strip().casefold(), "self_check")
        if row["label"] == "PLACEHOLDER":
            _texts(row, "basis_label")
            require(row["basis_label"] in LABELS - {"PLACEHOLDER"}, "placeholder_basis")
    for row in data["requirements"]:
        require(row["id"] in DUTIES and row.get("status") in ("yes", "no", "unknown"),
                "requirement_status")
    for row in data["conflicts"]:
        _texts(row, "statement", "other_statement", "price_effect", "question")
        _resolve(row.get("other_source"), docs)
        require("answer" in row, "missing_answer_field")
        if row["answer"] is not None:
            nonblank(row["answer"])
    for row in data["quotes"]:
        require(row.get("status") in ("asked", "answered", "included", "left_out"), "quote_status")
        _texts(row, "scope")
        if row.get("valid_until") is not None:
            _day(row["valid_until"])
        if row["status"] == "included":
            require(row.get("valid_until") is not None, "missing_expiry")
        if row["status"] == "included" or row.get("range") is not None:
            _amounts(row)


def _book(data, rates):
    for row in data["rates"]:
        _texts(row, "name", "unit", "place", "kind", "source_text")
        _day(row.get("date"))
        _amounts(row)
        require(row.get("paid_use") in ("yes", "no", "unknown"), "paid_use")
        require(isinstance(row.get("includes"), list), "missing_inclusions")
        for part in row["includes"]:
            nonblank(part)
    for crew in data["crews"]:
        _texts(crew, "name", "unit")
        positive(crew.get("shift_hours"))
        positive(crew.get("output_per_shift"))
        members = crew.get("members")
        require(isinstance(members, list) and members, "empty_crew")
        for part in members:
            _texts(part, "rate_id")
            require(part["rate_id"] in rates, "unknown_rate")
            positive(part.get("count"))


def _dependencies(data):
    # A draft is small. Conservatively reopen prices on any change in shared inputs.
    return digest({k: data[k] for k in ("settings", "sources", "rates", "crews", "quotes", "facts", "conflicts")})


def _inputs(data, items, docs):
    issued = {}
    for key, item in items.items():
        _texts(item, "number", "description")
        require("quantity" in item and "unit" in item, "missing_dimension_field")
        if item["quantity"] is not None:
            positive(item["quantity"])
        if item["unit"] is not None:
            nonblank(item["unit"])
        if item["quantity"] is None or item["unit"] is None:
            issued[key] = None
        else:
            issued[key] = _issued(data["job"], data["scope_revision"], item, docs)
    return dict(issued=issued, dependencies=_dependencies(data))


def _binding(inputs, table, row):
    if table == "shared_costs":
        require("item" not in row, "ambiguous_shared_cost")
        _texts(row, "allocation")
        targets = row.get("items")
        require(isinstance(targets, list) and targets, "missing_allocations")
    else:
        require(table == "lines" and "items" not in row and "allocation" not in row, "line_shape")
        targets = [row.get("item")]
    for key in targets:
        require(nonblank(key) in inputs["issued"], "unknown_item")
        require(inputs["issued"][key] is not None, "unpriced_item")
    require(len(set(targets)) == len(targets), "duplicate_allocation")
    return digest(dict(inputs=inputs, table=table, line={k: v for k, v in row.items() if k != "basis"}))


def price_basis(data, table, row):
    """Bind an explicitly reviewed cost row to its table and complete pricing inputs."""
    inputs = _inputs(data, _rows(data, "items"), _source_index(data["sources"]))
    return _binding(inputs, table, row)


def _pricing(data, tables, docs):
    inputs = _inputs(data, tables["items"], docs)
    for item in data["items"]:
        measure = item.get("measurement")
        if measure is not None:
            _texts(measure, "sheet", "sum")
            _resolve(measure.get("source"), docs)
            measured = positive(measure.get("quantity"))
            if item["quantity"] is not None and measured != positive(item["quantity"]):
                _texts(measure, "difference_note")
        match = item.get("match")
        if match is not None:
            _texts(match, "scope", "model")
            _resolve(match.get("source"), docs)
    for key in ("lines", "shared_costs"):
        for row in data[key]:
            _texts(row, "name", "working", "basis")
            _amounts(row)
            require(row["basis"] == _binding(inputs, key, row), "stale_basis")
            for field, table in (("rate_id", "rates"), ("crew_id", "crews"), ("quote_id", "quotes")):
                if field in row:
                    require(nonblank(row[field]) in tables[table], "unknown_reference")
            if "quote_id" in row:
                require(tables["quotes"][row["quote_id"]]["status"] == "included", "inactive_quote")


def columns(value):
    """One figure stands for all of low, likely and high."""
    return value if isinstance(value, list) else [value] * 3


def _figures(value, parse):
    """Read one figure or [low, likely, high] in order. None may be blank."""
    require(len(columns(value)) == 3, "range_shape")
    parsed = _read_columns(columns(value), parse)
    require(None not in parsed, "missing_amount")
    return parsed


def _conditions_v2(row, docs):
    _resolve(row.get("source"), docs)
    _texts(row, "firm", "place")
    _day(row.get("pricing_date"))
    require(type(row.get("paid")) is bool, "paid_flag")
    require({"closes_at", "sector"} <= row.keys() and isinstance(row.get("conditions"), list), "settings_shape")
    _figures(row.get("days"), nonnegative)
    positive(row.get("hours_per_day"))
    if row.get("markup") is not None:
        _figures(row["markup"], _portion)


def measured_otherwise(item):
    """True when our own unit or any of our figures differs from one the form gives."""
    ours, unit, quantity = item["measurement"], item["unit"], item["quantity"]
    return (unit is not None and not _same_unit(ours["unit"], unit)
            or quantity is not None and _figures(ours["quantity"], positive) != (positive(quantity),) * 3)


def _items_v2(rows, docs):
    for item in rows.values():
        _texts(item, "number", "description")
        require({"quantity", "unit", "pay_basis", "buyer_sum"} <= item.keys(), "missing_dimension_field")
        require(type(item.get("included")) is bool and type(item.get("lump_sum")) is bool, "item_flags")
        for key in ("quantity", "buyer_sum"):
            if item[key] is not None:
                positive(item[key])
        if item["unit"] is not None:
            nonblank(item["unit"])
        if "measurement" in item:
            ours = item["measurement"]
            _texts(ours, "sheet", "sum", "unit")
            _resolve(ours.get("source"), docs)
            _figures(ours.get("quantity"), positive)
            if measured_otherwise(item):
                _texts(ours, "difference_note")
        if "match" in item:
            _texts(item["match"], "scope", "model")
            _resolve(item["match"].get("source"), docs)


def _built_v2(name, row, tables):
    """Check the parts of one line or shared cost, and that each rate it names is in the record."""
    parts = _rows(row, "parts")
    for key, part in parts.items():
        money = part.get("money", {})
        require(isinstance(money, dict), "row_shape")
        if "quote" in money:
            require(money["quote"] in tables["quotes"], "unknown_reference")
        elif money:
            require(f"{name}/{key}" in tables["rates"], "unknown_reference")
        for other in part.get("of", []):
            require(other in tables["items"], "unknown_item")
    require("range" not in row, "line_shape")
    _texts(row, "why")


def _validate_v2(data):
    tables = {key: _rows(data, key) for key in (*TABLES, "answers", "agreements") if key != "sources"}
    require(not any(tables[key] for key in UNUSED), "unused_table")
    docs = _source_index(data["sources"])
    for doc in docs.values():
        _texts(doc, "kind")
    for key, rows in tables.items():
        for row in rows.values():
            if key != "agreements" and "dropped" not in row:
                _resolve(row.get("source"), docs)
    _conditions_v2(data["settings"], docs)
    spread = {key: [dict(row, range=row.get("range") and columns(row["range"])) for row in data[key]]
              for key in ("quotes", "rates")}
    _review(dict(data, **spread), docs)
    _book(dict(data, **spread), tables["rates"])
    for row in data["quotes"]:
        _texts(row, "name", "unit")
        require(row.get("from") in ("supplier", "client"), "quote_from")
        require(row["status"] != "included", "quote_status")
        if row.get("given_on") is not None:
            _day(row["given_on"])
    _items_v2(tables["items"], docs)
    for key, row in tables["lines"].items():
        require(row.get("item") == key and key in tables["items"], "unknown_item")
        _texts(row, "basis")
        _built_v2("rate/" + key, row, tables)
    for key, row in tables["shared_costs"].items():
        _texts(row, "words")
        targets = row.get("spread_over")
        require(isinstance(targets, list) and targets and set(targets) <= tables["items"].keys(), "unknown_item")
        if "dropped" in row:
            _texts(row, "dropped")
        else:
            require(isinstance(row.get("checked_items"), list), "missing_checked_items")
            _built_v2("shared/" + key, row, tables)
    for row in data["answers"]:
        _texts(row, "words", "read_as", "where")
        require(isinstance(row.get("rows"), list) and isinstance(row.get("fingerprints"), dict), "row_shape")
    for row in data["agreements"]:
        _texts(row, "row", "fingerprint", "model")
    for key in ("change", "seal"):
        require(data[key] is None or isinstance(data[key], dict), "row_shape")


def validate(job, data):
    """Accept a historical projection or a sourced draft. Neither is a final bid."""
    nonblank(job)
    require(isinstance(data, dict) and data.get("job") == job, "wrong_job")
    canonical(data)
    if data.get("format") == "estimate-v1":
        export_estimate(data)
        return
    if data.get("format") == "draft-v2":
        require(set(data) == set(draft_v2(job, "initial")), "record_shape")
        nonblank(data.get("scope_revision"))
        require(isinstance(data["settings"], dict), "settings_shape")
        _validate_v2(data)
        return
    require(data.get("format") == "draft-v1" and set(data) == set(draft(job, "initial")), "record_shape")
    nonblank(data.get("scope_revision"))
    require(isinstance(data["settings"], dict), "settings_shape")
    docs = _source_index(data["sources"])
    for doc in docs.values():
        _texts(doc, "kind")
    tables = {key: _rows(data, key) for key in TABLES if key != "sources"}
    for rows in tables.values():
        for row in rows.values():
            _resolve(row.get("source"), docs)
    _review(data, docs)
    _book(data, tables["rates"])
    _pricing(data, tables, docs)
