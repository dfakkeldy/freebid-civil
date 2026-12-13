"""Validate draft evidence and bindings independently of the pricing engine."""

import re
from datetime import date

from .codec import canonical, digest, nonblank, require
from .legacy import export_estimate
from .resources import nonnegative, positive

LABELS = {"VERIFIED", "CLAIMED", "INFERRED", "ASSUMPTION", "NOT FOUND", "PLACEHOLDER"}
DUTIES = {"site_visit", "question_cutoff", "bond", "insurance", "safety", "licences",
          "completion", "late_penalties"}
TABLES = ("sources", "notices", "facts", "items", "lines", "rates", "crews", "shared_costs",
          "conflicts", "requirements", "quotes")


def draft(job, scope_revision):
    return dict(format="draft-v1", job=nonblank(job), scope_revision=nonblank(scope_revision),
                settings={}, **{key: [] for key in TABLES})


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


def validate(job, data):
    """Accept a historical projection or a sourced draft. Neither is a final bid."""
    nonblank(job)
    require(isinstance(data, dict) and data.get("job") == job, "wrong_job")
    canonical(data)
    if data.get("format") == "estimate-v1":
        export_estimate(data)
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
