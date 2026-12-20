"""Dated unit rates. Book inputs are JSON values with amounts in decimal text.

The caller supplies place-to-parent and sector-to-clarity maps, firm evidence
by trade and required components by kind. Each item identifies one kind, unit
and trade. A known firm with no trade evidence has an empty mapping.

A payroll row can cover several parts of a wage at one percentage. It lists
them in covers. The wage row names that item in supplied_by for exactly those
parts. It is charged once and shown in added under its item name. A row that
includes that item already holds every part it covers.

Use pick for the quoted row and cost for the full line. Exact amounts are
Fractions and the rounded total is decimal text. Only a priced result is
complete. A needs_confirmation total is provisional. Malformed inputs raise
ValueError. Missing coverage and denied use return a status and reason.
"""

from collections import Counter
from copy import deepcopy
from datetime import date, timedelta
from graphlib import CycleError, TopologicalSorter

from .codec import canonical, nonblank, require
from .resources import cents, money, positive, rate


class BookError(ValueError):
    """A faulty row or an ambiguous interval prevents the book from loading."""

    def __init__(self, reason, *rows, **details):
        super().__init__(reason)
        self.details = dict(status="refused", reason=reason, rows=list(rows), **details)


def _name(value):
    require(nonblank(value).strip() == value, "invalid_name")
    return value


def _day(value):
    try:
        parsed = date.fromisoformat(nonblank(value))
    except ValueError:
        raise ValueError("date_format") from None
    require(parsed.isoformat() == value, "date_format")
    return value


def _names(values):
    require(isinstance(values, list), "expected_list")
    names = {_name(value) for value in values}
    require(len(names) == len(values), "duplicate_name")
    return names


def _statement(record, field, allowed):
    require(isinstance(record, dict) and set(record) == {field, "said_by", "said_on"},
            "incomplete_statement")
    nonblank(record["said_by"])
    _day(record["said_on"])
    require(_name(record[field]) in allowed, "unknown_answer")


def _coverage(places):
    """Each place covers itself and its descendants, never its ancestors."""
    covers = {_name(place): [] for place in places}
    for place in places:
        parent = place
        seen = set()
        while parent is not None:
            require(_name(parent) in places and parent not in seen, "invalid_hierarchy")
            seen.add(parent)
            covers[parent].append(place)
            parent = places[parent]
    return covers


def _validate_row(key, row, places, sectors, must_state):
    require(isinstance(row, dict), "row_shape")
    for field in ("item", "kind", "place", "unit"):
        _name(row.get(field))
    nonblank(row.get("source_text"))
    _day(row.get("date"))
    require(row.get("valid_until") is not None, "missing_expiry")
    require(_day(row.get("starts")) <= _day(row["valid_until"]), "end_before_start")
    require(row.get("paid_use") in ("yes", "no", "unknown"), "paid_use_not_stated")
    require(row["place"] in places, "unknown_place")
    kind = row["kind"]
    require(kind in must_state, "unknown_kind")
    fields = {"item", "kind", "place", "unit", "source_text", "date", "starts", "valid_until",
              "paid_use", "includes", "missing", "supplied_by", "zero_rate_reason",
              "zero_rate_reviewed"}

    inside = _names(row.get("includes"))
    missing = _names(row.get("missing"))
    required = must_state[kind]
    if inside & missing:
        raise BookError("component_stated_twice", key, components=sorted(inside & missing))
    if required - inside - missing:
        raise BookError("component_not_stated", key, components=sorted(required - inside - missing))
    require(inside | missing == required, "unknown_component")
    suppliers = row.get("supplied_by", {})
    require(isinstance(suppliers, dict) and suppliers.keys() <= missing, "invalid_supplier")
    targets = {_name(suppliers.get(name, name)) for name in missing}
    included = inside | {"base"} if kind == "wage" else inside
    require(targets.isdisjoint(included), "duplicate_component")

    if "covers" in row:
        parts = must_state.get("wage", set())
        covers = _names(row["covers"])
        # A different part's name would hide one of two charges in the result.
        require(kind == "payroll" and "percent" in row and not required
                and len(covers) > 1 and covers <= parts
                and row["item"] not in (parts | {"base"}) - covers, "invalid_covers")
        fields.add("covers")

    if "percent" in row:
        require(kind == "payroll" and "amount" not in row and not required, "invalid_percentage")
        basis = _names(row.get("of"))
        require(basis and basis <= must_state.get("wage", set()) | {"base"}, "invalid_basis")
        require(basis.isdisjoint(row.get("covers", [])), "invalid_basis")
        row["percent"] = rate(row, "percent")
        fields.update(("percent", "of"))
    else:
        row["amount"] = rate(row, "amount")
        fields.add("amount")
    if kind == "wage":
        _name(row.get("trade"))
        require(row.get("wage_set") in ("union", "nonunion"), "unknown_wage_set")
        scope = _names(row.get("sectors"))
        require(scope and scope <= sectors.keys(), "invalid_sectors")
        parts = row.get("parts")
        require(isinstance(parts, dict) and parts.keys() == inside | {"base"}, "invalid_parts")
        blank = sorted(name for name, value in parts.items() if value is None or value == "")
        if blank:
            raise BookError("component_amount_blank", key, components=blank)
        # A review of the package cannot explain a missing payroll charge.
        reviews = row.get("zero_parts", {})
        require(isinstance(reviews, dict), "invalid_zero_reviews")
        for evidence in reviews.values():
            require(isinstance(evidence, dict) and
                    evidence.keys() <= {"zero_rate_reason", "zero_rate_reviewed"},
                    "invalid_zero_reviews")
        row["parts"] = {name: rate(dict(reviews.get(name, {}), amount=value), "amount")
                        for name, value in parts.items()}
        require(reviews.keys() == {name for name, amount in row["parts"].items() if amount == 0},
                "unexpected_zero_review")
        fields.add("zero_parts")
        require(sum(row["parts"].values()) == row["amount"], "parts_do_not_add_up")
        fields.update(("trade", "wage_set", "sectors", "parts"))
    require(row.keys() <= fields, "unexpected_row_field")


def _supply(row):
    """Group the missing parts by the item that supplies them."""
    groups = {}
    for name in row["missing"]:
        groups.setdefault(row.get("supplied_by", {}).get(name, name), []).append(name)
    return groups


def _check_supply(rows, items):
    """One item supplies one part, or exactly the parts it covers."""
    for key, row in rows.items():
        for target, names in _supply(row).items():
            covers = items[target][-1] if target in items else None
            if set(names) != set(covers or names[:1]):
                raise BookError("duplicate_component", key, components=sorted(names))


def _check_dates(rows, series):
    """Check the same coverage used by pick, before filtering by rights."""
    gaps = {}
    one_day = timedelta(days=1)
    for keys in series:
        keys.sort(key=lambda key: (rows[key]["starts"], key))
        for left, right in zip(keys, keys[1:]):
            a, b = rows[left], rows[right]
            if b["starts"] <= a["valid_until"]:
                raise BookError("overlap", left, right, first_day=b["starts"],
                                last_day=min(a["valid_until"], b["valid_until"]))
            start = date.fromisoformat(a["valid_until"]) + one_day
            end = date.fromisoformat(b["starts"]) - one_day
            if start <= end:
                gaps[left, right] = dict(rows=[left, right], first_day=start.isoformat(),
                                         last_day=end.isoformat())
    return [gaps[pair] for pair in sorted(gaps)]


def _compatible(row, name, component):
    if row["unit"] != component["unit"]:
        return False
    if row["kind"] == "wage":
        return component["kind"] == "payroll"
    if row["kind"] == "machine" and name == "operator":
        return component["kind"] == "wage"
    return component["kind"] == name and "percent" not in component


class Book:
    """Validate a snapshot of rows keyed by ID, with inclusive start and end days."""

    def __init__(self, rows, *, places, sectors, firms, must_state):
        tables = (rows, places, sectors, firms, must_state)
        for table in tables:
            require(isinstance(table, dict), "table_shape")
            canonical(table)
            for key in table:
                _name(key)
        covers = _coverage(places)
        require(all(value in ("clear", "unclear") for value in sectors.values()), "sector_status")
        for trades in firms.values():
            require(isinstance(trades, dict), "firm_shape")
            for trade, statement in trades.items():
                _name(trade)
                _statement(statement, "union", ("yes", "no"))
        required = {kind: _names(names) for kind, names in must_state.items()}
        if "wage" in required:
            require(required["wage"] and "base" not in required["wage"], "invalid_wage_components")
        for kind, name in (("machine", "operator"), ("material", "freight")):
            if kind in required:
                require(name in required[kind], "missing_required_component")
        self._firms = deepcopy(firms)
        self._sectors = dict(sectors)
        self._rows = {key: deepcopy(row) for key, row in rows.items()}
        self._items = {}
        self._series = {}
        for key, row in self._rows.items():
            try:
                _validate_row(key, row, places, sectors, required)
                item = row["item"]
                covered = tuple(sorted(row["covers"])) if "covers" in row else None
                identity = row["kind"], row["unit"], row.get("trade"), covered
                require(self._items.setdefault(item, identity) == identity, "inconsistent_item")
            except BookError:
                raise
            except ValueError as exc:
                raise BookError(str(exc), key) from exc
            for place in covers[row["place"]]:
                sets = self._series.setdefault((item, place), {})
                by_sector = sets.setdefault(row.get("wage_set"), {})
                for sector in row.get("sectors", [None]):
                    by_sector.setdefault(sector, []).append(key)
        _check_supply(self._rows, self._items)
        streams = (keys for sets in self._series.values()
                   for by_sector in sets.values() for keys in by_sector.values())
        self._gaps = _check_dates(self._rows, streams)

    def summary(self):
        counts = Counter(row["kind"] for row in self._rows.values())
        return dict(status="accepted", row_count=len(self._rows), by_kind=dict(counts),
                    overlaps=[], gaps=deepcopy(self._gaps))

    def units(self):
        """Name everything in the book, with what each is sold by."""
        return {name: row[1] for name, row in self._items.items()}

    def pick(self, item, *, firm, place, on, sector, paid, asked_row=None, sector_answer=None):
        """Select one in-force row. A named row can only narrow the selection."""
        require(type(paid) is bool, "paid_flag")
        require(_name(firm) in self._firms, "unknown_firm")
        _day(on)
        _name(place)
        if sector is not None:
            _name(sector)
        if sector_answer is not None:
            _statement(sector_answer, "sector", self._sectors)
            require(sector_answer["said_on"] <= on, "future_answer")
            sector = sector_answer["sector"]
        if _name(item) not in self._items:
            return dict(status="missing", row=None, reason="item_not_in_book")
        sets = self._series.get((item, place))
        if not sets:
            return dict(status="missing", row=None, reason="place_not_covered")
        kind, unit, trade, _ = self._items[item]
        warnings = []
        wage_set = None
        provisional = False
        if kind == "wage":
            statement = self._firms[firm].get(trade)
            if statement is None:
                warnings.append("union_status_unknown")
            else:
                require(statement["said_on"] <= on, "future_statement")
            wage_set = "union" if statement and statement["union"] == "yes" else "nonunion"
            provisional = sector_answer is None and (
                sector is None or self._sectors.get(sector) == "unclear")
        else:
            sector = None
        if asked_row is not None:
            asked = self._rows.get(_name(asked_row))
            if not asked or asked["item"] != item:
                return dict(status="refused", row=None, reason="wrong_row")
            if asked.get("wage_set") == "union" and wage_set != "union":
                return dict(status="refused", row=None, reason="firm_not_union_in_trade")
        if wage_set not in sets:
            return dict(status="missing", row=None, reason="wage_set_not_covered")
        series = sets[wage_set].get(sector)
        if not series:
            if provisional:
                return dict(status="needs_confirmation", row=None, reason="sector_unconfirmed")
            return dict(status="missing", row=None, reason="sector_not_covered")
        for key in series:
            row = self._rows[key]
            if row["starts"] <= on <= row["valid_until"]:
                break
        else:
            reason = "gap"
            if on < self._rows[series[0]]["starts"]:
                reason = "before_first_row"
            elif on > self._rows[series[-1]]["valid_until"]:
                reason = "expired"
            return dict(status="missing", row=None, reason=reason)
        if asked_row is not None and asked_row != key:
            return dict(status="refused", row=None, reason="wrong_row")
        if row["paid_use"] != "yes":
            if paid:
                return dict(status="refused", row=None, reason="not_cleared_for_paid_use",
                            blocked_rows=[key])
            warnings.append("not_cleared_for_paid_use")
        result = dict(status="selected", row=key, unit=unit, warnings=warnings,
                      paid_use=row["paid_use"])
        if provisional:
            result.update(status="needs_confirmation", reason="sector_unconfirmed")
        if "percent" in row:
            return dict(result, percent=row["percent"], of=list(row["of"]))
        return dict(result, amount=row["amount"])

    def cost(self, item, *, quantity, asked_row=None, **query):
        """Extend exact unit costs once. Use the same query for every contributor."""
        quantity = positive(quantity)
        choice = self.pick(item, asked_row=asked_row, **query)
        root = choice["row"]
        if root is None:
            return dict(choice, total=None)
        if "percent" in choice:
            return dict(status="refused", reason="wage_basis_required", total=None)

        # Resolve the whole tree before pricing. A child cannot reuse its parent
        # or supply two different additions, including through another branch.
        pending = [root]
        children = {root: {}}
        warnings = set(choice["warnings"])
        provisional = choice["status"] == "needs_confirmation"
        missing, blocked, unconfirmed = set(), set(), set()
        charges = {self._rows[root]["kind"]}
        while pending:
            key = pending.pop()
            row = self._rows[key]
            # Each component is declared once, at the row that either includes
            # it or requests it. Two different suppliers can cover the same cost.
            # A supplier's own name counts too, with every part it covers, even
            # when its rate turns out to be missing or blocked.
            supply = _supply(row)
            inside, needed = self._charges(row["includes"]), self._charges(row["missing"])
            declared = inside | needed | {name for name in supply if name not in supply[name]}
            if not inside.isdisjoint(needed) or not charges.isdisjoint(declared):
                return dict(status="refused", reason="duplicate_component", total=None)
            charges.update(declared)
            for target, names in supply.items():
                part = self.pick(target, **query)
                child = part["row"]
                if child is None:
                    if part["status"] == "refused":
                        blocked.update(part["blocked_rows"])
                    elif part["status"] == "needs_confirmation":
                        unconfirmed.update(names)
                    elif part["status"] == "missing":
                        missing.update(names)
                    continue
                provisional |= part["status"] == "needs_confirmation"
                if child in children:
                    return dict(status="refused", reason="duplicate_component", total=None)
                # A combined charge has no separate amount for any one part.
                name = target if len(names) > 1 else names[0]
                if not _compatible(row, name, self._rows[child]):
                    return dict(status="refused", reason="incompatible_component", total=None)
                warnings.update(part["warnings"])
                children[key][name] = child
                children[child] = {}
                pending.append(child)

        if blocked:
            return dict(status="refused", reason="not_cleared_for_paid_use", total=None,
                        blocked_rows=sorted(blocked))
        if missing:
            return dict(status="missing", reason="component_not_covered", total=None,
                        components=sorted(missing))
        if unconfirmed:
            return dict(status="needs_confirmation", reason="sector_unconfirmed", total=None,
                        components=sorted(unconfirmed))

        # Parents were inserted before their children. Each operator therefore
        # already includes its payroll when the machine is extended.
        prices, additions = {}, {}
        for key in children:
            combined = {part for child in children[key].values()
                        for part in self._rows[child].get("covers", [])}
            if any(combined.intersection(self._rows[child].get("of", []))
                   for child in children[key].values()):
                return dict(status="refused", reason="combined_basis", total=None)
        try:
            for key in reversed(children):
                row = self._rows[key]
                if "amount" in row:
                    additions[key] = self._additions(row, children[key], prices)
                    prices[key] = row["amount"] + sum(additions[key].values())
        except CycleError:
            return dict(status="refused", reason="circular_basis", total=None)
        result = dict(status="priced", rows=list(children), added=additions[root], unit=choice["unit"],
                      rights={key: self._rows[key]["paid_use"] for key in children},
                      unit_cost=prices[root], total=money(cents(quantity * prices[root])),
                      warnings=sorted(warnings))
        if provisional:
            result.update(status="needs_confirmation", reason="sector_unconfirmed")
        return result

    def _charges(self, names):
        """Each name, with the parts behind the name of a combined charge."""
        result = set(names)
        for name in names:
            covers = self._items[name][-1] if name in self._items else None
            # An item can share the name of one part. Then the name means the part.
            if covers and name not in covers:
                result.update(covers)
        return result

    def _additions(self, row, children, prices):
        if not children:
            return {}
        # A percentage can use a part inside the wage or another addition.
        # Order by those dependencies, never the order in the input file.
        parts = dict(row.get("parts", {}))
        dependencies = {name: self._rows[key].get("of", []) for name, key in children.items()}
        for name in TopologicalSorter(dependencies).static_order():
            if name in parts:
                continue
            key = children[name]
            component = self._rows[key]
            if "percent" in component:
                base = sum(parts[part] for part in component["of"])
                parts[name] = base * component["percent"] / 100
            else:
                parts[name] = prices[key]
        return {name: parts[name] for name in children}
