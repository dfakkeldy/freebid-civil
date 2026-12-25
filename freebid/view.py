"""Read saved versions of a job. COMMANDS.md is the contract. Nothing here writes a file.

A version's rows, states and price are worked out afresh from its record each time.
A state is never stored. A sealed version gives back the price it was sealed with.
"""

from datetime import date, datetime
from fractions import Fraction

from . import buildup, wording
from .codec import digest
from .record import basis
from .resources import _same_unit, cents, money, number
from .wording import amount, decimal_text, figure, percent

LUMP_SUM = ("ls", "l.s.", "lump", "lump sum", "sum")
OPEN = ("proposed", "agreed")


class Refusal(ValueError):
    """A reason from the contract and plain words for the agent."""

    def __init__(self, reason, detail, **more):
        super().__init__(reason)
        self.reason, self.detail, self.more = reason, detail, more


# Rows. A row is named by its kind and ID, and its content is what the record holds.

def plain(row):
    return {key: value for key, value in row.items() if key != "proposed_by"}


def rows(data):
    """Return every row of a record as {name: content}, in order of name."""
    found = {}
    if data["settings"]:
        found["conditions"] = dict(data["settings"], scope_revision=data["scope_revision"])
    for item in data["items"]:
        found["item/" + item["id"]] = {k: v for k, v in item.items() if k not in ("measurement", "match")}
        for key, kind in (("measurement", "quantity/"), ("match", "match/")):
            if key in item:
                found[kind + item["id"]] = item[key]
    for table, kind in (("facts", "fact/"), ("quotes", "quote/"), ("lines", "rate/"),
                        ("shared_costs", "shared/"), ("answers", "answer/")):
        found.update({kind + row["id"]: row for row in data[table]})
    if data["seal"]:
        found["seal"] = data["seal"]
    return {name: found[name] for name in sorted(found)}


def quote_ids(row):
    return {part["money"]["quote"] for part in row.get("parts", []) if "quote" in part.get("money", {})}


def rated_row(rate):
    """The row that a rate is written under. Its ID is that row's name, a slash and the part's ID."""
    return rate["id"].rpartition("/")[0]


def written(data, name, row):
    """What one row says, with the rates written under it."""
    rates = sorted((rate for rate in data["rates"] if rated_row(rate) == name), key=lambda rate: rate["id"])
    return dict(name=name, content=plain(row), rates=[plain(rate) for rate in rates])


def fingerprint(data, name, row):
    quotes = sorted((quote for quote in data["quotes"] if quote["id"] in quote_ids(row)), key=lambda quote: quote["id"])
    return digest(dict(written(data, name, row), quotes=[plain(quote) for quote in quotes]))


def is_sum(item):
    return item["buyer_sum"] is not None


def forms(data):
    """The pay items the buyer printed, by number. A sum the buyer set is not one."""
    return {item["id"]: item for item in data["items"] if not is_sum(item)}


def lump(unit):
    return _same_unit((unit or "").strip(), *LUMP_SUM)


def item_basis(data, item):
    """The record's own basis of a pay item, or None while it has no unit or quantity."""
    if item["unit"] is None or item["quantity"] is None:
        return None
    bare = plain({k: plain(v) if k in ("measurement", "match") else v for k, v in item.items()})
    return basis(data["job"], data["scope_revision"], bare, data["sources"])


def work(item):
    """The quantity of work and its unit: ours if we measured it, and the form's if not."""
    ours = item.get("measurement")
    return (ours["quantity"], ours["unit"]) if ours else (item["quantity"], _unit(item))


def _unit(item):
    return "lump sum" if item["lump_sum"] and item["unit"] is not None else item["unit"]


# Prices someone gave us.

def stale(data):
    """Name the rate rows in the price whose basis is not the present one, in order of name."""
    items = {key: item for key, item in forms(data).items() if item["included"]}
    return sorted("rate/" + line["id"] for line in data["lines"]
                  if line["id"] in items and line["basis"] != item_basis(data, items[line["id"]]))


def moment(closes_at):
    return None if closes_at is None else datetime.fromisoformat(closes_at)


def quote_problems(data):
    """Say why each quote is not usable, or None. Also return the client's price that counts for each name."""
    on, firm = data["settings"]["pricing_date"], data["settings"]["firm"]
    problems, counts = {}, {}
    for row in data["quotes"]:
        why, client, name = None, row["from"] == "client", row.get("answers_for")
        if row["status"] != "answered":
            why = f"its status is {row['status']}, not answered"
        elif row["given_on"] > on:
            why = f"its given_on, {row['given_on']}, is after the pricing_date, {on}"
        elif row["valid_until"] is not None and row["valid_until"] < on:
            why = f"its valid_until, {row['valid_until']}, is before the pricing_date, {on}"
        elif client and row["name"] != firm:
            why = f"its name, {row['name']}, is not the job's firm, {firm}"
        elif client and name is not None:
            # The quotes are in the order they were saved, so the later one wins an equal day.
            other = counts.get(name)
            if other and other["given_on"] > row["given_on"]:
                why = f"the client's later price, {other['id']}, counts for {name}"
            else:
                if other:
                    problems[other["id"]] = f"the client's later price, {row['id']}, counts for {name}"
                counts[name] = row
        problems[row["id"]] = why
    return problems, counts


# States.

def states(data):
    """Work out the state of every row that can have one, from the answers and agreements."""
    latest = {name: answer for answer in data["answers"] for name in answer["rows"]}
    sums = {"item/" + item["id"] for item in data["items"] if is_sum(item) or not item["included"]}
    found = {}
    for name, row in rows(data).items():
        kind = name.partition("/")[0]
        if kind not in ("conditions", "quantity", "match", "rate", "shared") and name not in sums:
            continue
        mark, answer = fingerprint(data, name, row), latest.get(name)
        said = answer["read_as"] if answer and answer["fingerprints"][name] == mark else None
        agreed = any(a["row"] == name and a["fingerprint"] == mark and a["model"] != row["proposed_by"]["model"]
                     for a in data["agreements"])
        found[name] = {"yes": "accepted", "no": "refused"}.get(said, "agreed" if agreed else "proposed")
    return found


def rests_on(data, name):
    """Name the rows a line, a shared cost or a buyer's sum rests on, in order of name."""
    kind, _, key = name.partition("/")
    if kind == "item":
        return [name]
    found = rows(data)
    names = {name, "conditions"}
    if kind == "rate":
        names |= {"quantity/" + key, "match/" + key}
        names |= {"shared/" + row["id"] for row in data["shared_costs"] if key in row["spread_over"]}
    for row in [found[n] for n in names if n in found]:
        for part in row.get("parts", []):
            names |= {kind + other for other in part.get("of", []) for kind in ("quantity/", "match/", "rate/")}
    return [n for n in found if n in names]


# The calculator.

def _sum_of(first, others, lines):
    """Add up the direct cost of other items, for each column. None if any is unknown or the sum is not above zero."""
    directs = [first["lines"][key]["direct"] if key in lines else None for key in others]
    if None in directs:
        return None
    totals = [sum(Fraction(values[c]) for values in directs) for c in range(3)]
    return [money(cents(total)) for total in totals] if min(totals) > 0 else None


def _times(days, hours):
    """Days times hours as exact decimal text, for one figure or three."""
    if isinstance(days, list):
        return [_times(day, hours) for day in days]
    return decimal_text(number(days) * number(hours))


class Version:
    """One record worked out: what is withheld, the calculator's input and result, and the states."""

    def __init__(self, data):
        self.data, self.set = data, data["settings"]
        self.rows, self.states = rows(data), states(data)
        self.items, self.forms = {item["id"]: item for item in data["items"]}, forms(data)
        self.rates = {row["id"]: row for row in data["rates"]}
        self.quotes = {row["id"]: row for row in data["quotes"]}
        self.problems, self.counts = quote_problems(data)
        self.lines = {"rate/" + key: self.rows.get("rate/" + key) for key, item in self.forms.items()
                      if item["included"]}
        self.shared = {"shared/" + row["id"]: row for row in data["shared_costs"] if "dropped" not in row}
        self.sums = {"item/" + item["id"]: item for item in data["items"] if is_sum(item) and item["included"]}
        self.built = {**{name: row for name, row in self.lines.items() if row}, **self.shared}
        self.withheld, self.bases, self.input, self.out = {}, {}, None, None
        if self.forms:
            self._price()

    def _price(self):
        for name in (*self.lines, *self.shared, *self.sums):
            found = self._trouble(name)
            if found:
                self.withheld[name] = found
        shares = {name: [part for part in row["parts"] if part["kind"] == "share_of_cost"]
                  for name, row in self.built.items() if name not in self.withheld}
        shares = {name: parts for name, parts in shares.items() if parts}
        if shares:
            first = buildup.price(self._input(self.withheld.keys() | shares.keys()))
            for name, parts in shares.items():
                for part in parts:
                    self.bases[name, part["id"]] = _sum_of(first, part["of"], first["lines"])
                unknown = [part["id"] for part in parts if self.bases[name, part["id"]] is None]
                if unknown:
                    self.withheld[name] = _cause("share_base_unknown", unknown)
        self.input = self._input(self.withheld.keys())
        self.out = buildup.price(self.input)

    def try_in_use(self, name):
        """Price the job once with this row in use, though it is withheld or its item is left out.

        The calculator passes over such a row, so a fault in it would be saved and stop a later call."""
        if name in self.built and name not in self.withheld:
            return
        for part in self.rows[name]["parts"]:
            self.bases.setdefault((name, part["id"]), None)
        buildup.price(self._input(self.withheld.keys() - {name}, name))

    def rate_of(self, name, part):
        """The rates row behind a part's money, or None for a quote or a part that has no money."""
        return self.rates.get(f"{name}/{part['id']}")

    def _trouble(self, name):
        """The first reason that a line, shared cost or buyer's sum can't be used, with the part behind it."""
        row = self.rows.get(name)
        if row is None:
            return "no_rate_yet", None
        if name in self.lines:
            item = self.items[row["id"]]
            if row["basis"] != item_basis(self.data, item):
                return "stale_basis", None
        if any(self.states[other] == "refused" for other in rests_on(self.data, name) if other in self.states):
            return "owner_said_no", None
        parts = [(part["id"], part, self.rate_of(name, part)) for part in row.get("parts", [])]
        replaced = [(key, self.counts[rate["name"]]["id"]) for key, _, rate in parts
                    if rate and rate["name"] in self.counts]
        if replaced:
            return "client_price/" + replaced[0][1], replaced[0][0] if len(replaced) == 1 else None
        asked = {key: self.set[key] for key in ("firm", "place", "sector")}
        for reason, keys in (
                ("quote_not_usable", [key for key, part, _ in parts if self._bad_quote(name, part)]),
                ("not_cleared_for_paid_use", [key for key, part, rate in parts if self._rights(part, rate) == "no"]),
                ("conditions_changed", [key for key, _, rate in parts if rate and "asked" in rate
                                        and rate["asked"] != dict(asked, on=self.set["pricing_date"])])):
            if keys:
                return _cause(reason, keys)
        return None

    def part_unit(self, name, part):
        if part["kind"] == "hourly":
            return "h"
        return part["unit"] if part["kind"] == "unit_cost" else work(self.items[name.partition("/")[2]])[1]

    def _bad_quote(self, name, part):
        key = part.get("money", {}).get("quote")
        return key is not None and (self.problems[key] is not None
                                    or not _same_unit(self.part_unit(name, part), self.quotes[key]["unit"]))

    def _rights(self, part, rate):
        """Whether a part may be used on this job. An unpaid job never asks."""
        return (rate or part).get("paid_use") if self.set["paid"] else None

    # The calculator's input.

    def _input(self, blank, in_use=None):
        items = {key: self._item(name, dict(item, included=True) if name == in_use else item, blank)
                 for key, item in self.forms.items() for name in ["rate/" + key]}
        shared = {row["id"]: self._shared(name, row, blank) for name, row in self.shared.items()}
        fixed = {item["id"]: dict(words=item["description"], amount=None if name in blank else item["buyer_sum"])
                 for name, item in self.sums.items()}
        cited = {value for cost in (*items.values(), *shared.values()) for part in cost["resources"]
                 for key, value in part.items() if key.endswith("_ref") and isinstance(value, str)}
        sources = [{k: v for k, v in doc.items() if k != "kind"} for doc in self.data["sources"] if doc["id"] in cited]
        return dict(id=self.data["job"], paid=self.set["paid"], markup_rate=self.set["markup"], sources=sources,
                    items=items, optional_items={}, buyer_fixed=fixed, shared_costs=shared,
                    takes_no_shared_cost={row["id"]: row["no_shared_cost"] for row in self.data["lines"]
                                          if "no_shared_cost" in row})

    def _item(self, name, item, blank):
        given = dict(allocation_id=item["id"], words=item["description"], pay_quantity=item["quantity"],
                     unit=_unit(item), pay_basis=item["pay_basis"], included=item["included"], price_basis=None,
                     resources=[])
        row = self.rows.get(name)
        if name in blank or not row or not item["included"]:
            return given
        given.update(price_basis="build_up", resources=self._resources(name, row))
        if "days" in row:
            given["activity"] = dict(quantity=_times(self._days(row), self.set["hours_per_day"]), unit="h",
                                     production_per_hour="1")
        else:
            quantity, unit = work(item)
            given["activity"] = dict(quantity=quantity, unit=unit)
            if "production_per_hour" in row:
                given["activity"]["production_per_hour"] = row["production_per_hour"]
        if "shift" in row:
            given["shift"] = row["shift"]
        return given

    def _days(self, row):
        return self.set["days"] if row["days"] == "job" else row["days"]

    def _shared(self, name, row, blank):
        now = {key for key, item in self.forms.items() if item["included"]}
        given = dict(words=row["words"], covered_by=None, targets=row["spread_over"],
                     targets_checked=now <= set(row["checked_items"]), resources=[])
        if name not in blank:
            given["resources"] = self._resources(name, row)
            if "days" in row:
                given.update(days=self._days(row), hours_per_day=self.set["hours_per_day"])
        return given

    def _resources(self, name, row):
        return [self._resource(name, part, self.states[name] == "accepted") for part in row["parts"]]

    def _resource(self, name, part, reviewed):
        kind = part["kind"]
        if kind in ("waiting", "delivered"):
            given = {key: value for key, value in part.items() if key != "paid_use"}
        elif kind == "share_of_cost":
            given = dict(id=part["id"], kind="unit_cost", quantity=self.bases[name, part["id"]], rate=part["fraction"])
        else:
            rate = (self.rate_of(name, part) or self.quotes.get(part["money"].get("quote")))["range"]
            given = dict(id=part["id"], kind=kind)
            if kind == "hourly":
                # A book rate already holds payroll, so its part has no burden of its own.
                given.update(count=part["count"], rate_per_hour=rate, burden_rate=part.get("burden_rate", "0"))
            elif kind == "material":
                given.update(rate=rate, waste_rate=part["waste_rate"])
            else:
                given.update(quantity=part["quantity"], rate=rate)
        for word in ("zero_rate", "same_cost"):
            if word + "_reason" in part:
                given.update({word + "_reason": part[word + "_reason"], word + "_reviewed": reviewed})
        return given

    # What the result means for each row.

    def held(self):
        found, done = [], set()
        for hold in self.out["holds"]:
            name = next((kind + hold[key] for key, kind in (("item", "rate/"), ("shared_cost", "shared/"),
                                                            ("buyer_fixed", "item/")) if key in hold), "conditions")
            reason, part = self.withheld.get(name, (hold["reason"], hold.get("resource")))
            if name not in done:
                found.append(dict(row=name, part=part, reason=reason))
            if name in self.withheld:
                done.add(name)
        return found

    def mostly_typed(self, name):
        """True when typed money is more than half of a lump sum's direct cost or of a shared cost."""
        if not self.out or name not in self.built or name in self.withheld:
            return False
        key, line = name.partition("/")[2], name in self.lines
        if line and not self.items[key]["lump_sum"]:
            return False
        cost = self.out["lines" if line else "shared_costs"][key]
        whole = cost["direct" if line else "amount"]
        typed = [cost["components"][part["id"]] for part in self.built[name]["parts"]
                 if part["kind"] in ("waiting", "delivered") or "new" in part.get("money", {})]
        return whole is not None and 2 * sum(Fraction(value[1]) for value in typed) > Fraction(whole[1])

    def warnings(self):
        used = [(name, part, self.rate_of(name, part)) for name in sorted(self.built) if name not in self.withheld
                for part in self.built[name]["parts"]] if self.out else []
        found = [dict(reason="sector_unconfirmed", row=name, part=part["id"]) for name, part, rate in used
                 if rate and rate.get("sector_unconfirmed")]
        found += [dict(reason="union_status_unknown", row=name, part=part["id"]) for name, part, rate in used
                  if rate and rate.get("union_unknown")]
        found += [dict(reason="rate_rights_unknown", row=name, part=part["id"]) for name, part, rate in used
                  if self._rights(part, rate) == "unknown"]
        found += [dict(reason="mostly_typed", row=name, part=None) for name in sorted(self.built)
                  if self.mostly_typed(name)]
        for name, part, _ in used:
            quote = self.quotes.get(part.get("money", {}).get("quote"), {})
            if quote.get("given_for", "this_job") != "this_job":
                days = date.fromisoformat(self.set["pricing_date"]) - date.fromisoformat(quote["given_on"])
                found.append(dict(reason="client_price_age", row=name, part=part["id"], days=days.days))
        for quote in sorted(self.counts.values(), key=lambda row: row["id"]):
            if differs(quote):
                found.append(dict(reason="book_differs", row="quote/" + quote["id"], part=None,
                                  client=quote["client"], book=quote["book"]))
        for name in sorted(self.lines) if self.out else []:
            line = self.out["lines"][name.partition("/")[2]]
            if line["status"] == "priced":
                form, paid = line["form"][1], money(cents(Fraction(line["target"][1]) + Fraction(line["variance"][1])))
                if form != paid:
                    found.append(dict(reason="paid_on_our_quantity", row=name, part=None, form=form, paid=paid))
        return (self.out["warnings"] if self.out else []) + found

    def dollars(self, name):
        """The likely dollars a row is ranked by, or None when nobody knows them yet."""
        kind, _, key = name.partition("/")
        if kind == "item":
            return next((row["form"] for row in self.out["buyer_form"]["rows"]
                         if name in self.sums and row["item"] == key), None)
        if kind == "conditions":
            values = self.out["totals"]["priced_subtotal"]
        elif kind == "shared":
            values = self.out["shared_costs"].get(key, {}).get("amount")
        else:
            values = self.out["lines"].get(key, {}).get("form")
        return values and values[1]

    def seen(self, owner):
        found = {True: [], False: []}
        for name in (*self.lines, *self.sums):
            form = self.dollars(name)
            if form is not None:
                yes = all(self.states.get(other) == "accepted" for other in rests_on(self.data, name))
                found[yes].append(cents(Fraction(form)))
        shown = {key: dict(lines=len(rows_), form=money(sum(rows_)))
                 for key, rows_ in (("accepted", found[True]), ("not_seen", found[False]))}
        return dict(shown, label="not seen by " + owner["owner_name"])

    def counting(self):
        """The states that the owner and the seal look at. The rows under a left-out item wait in history."""
        out = {key for key, item in self.items.items() if not item["included"]}
        return {name: state for name, state in self.states.items()
                if not (name.startswith(("quantity/", "match/", "rate/")) and name.partition("/")[2] in out)}

    def to_ask(self, owner):
        small, found = number(owner["small_line"]), []
        for name, state in self.counting().items():
            kind = name.partition("/")[0]
            dollars = self.dollars(name)
            always = (kind == "conditions" or name in self.rows and "dropped" in self.rows[name]
                      or kind == "item" and name not in self.sums or self.mostly_typed(name))
            small_enough = dollars is not None and Fraction(dollars) <= small
            if state in OPEN and (always or state == "proposed" or not small_enough):
                found.append(dict(row=name, state=state, dollars=dollars, question=self.question(name, owner)))
        # rows() is in order of name, so equal amounts keep that order.
        return sorted(found, key=lambda row: (row["dollars"] is None, -Fraction(row["dollars"] or 0)))

    def blocks(self, owner, warnings, asked):
        counting = self.counting()
        rule = owner["seal_with_unseen"]
        waiting = dict(none=any(state != "accepted" for state in counting.values()), agreed_small=bool(asked),
                       any=any(self.mostly_typed(row["row"]) for row in asked))[rule]
        reasons = {row["reason"] for row in warnings}
        return [reason for reason, yes in (
            ("held_lines", bool(self.out["holds"])), ("same_cost_twice", "same_cost_twice" in reasons),
            ("rate_rights_unknown", "rate_rights_unknown" in reasons),
            ("row_refused", "refused" in counting.values()), ("rows_not_answered", waiting)) if yes]

    # The words put to the owner.

    def question(self, name, owner):
        row, (kind, _, key) = self.rows[name], name.partition("/")
        state = {"accepted": "accepted", "refused": "refused by " + owner["owner_name"]}.get(
            self.states[name], "not seen by " + owner["owner_name"])
        dollars = self.dollars(name) if self.out else None
        item = self.items.get(key) if kind != "shared" else None
        whole = {"item": "", "conditions": " for the whole job", "shared": " for this shared cost"}.get(
            kind, " for the whole item")
        words = [f"{name}: {item['description'] if item else row.get('words', 'the conditions of the job')}.",
                 f"Likely ${dollars}{whole}." if dollars else "No price yet."]
        words += getattr(self, "_ask_" + kind)(row, item)
        for warning in self.warnings():
            quoted = warning["reason"] == "book_differs" and warning["row"].partition("/")[2] in quote_ids(row)
            if warning.get("row") == name or quoted:
                words.append("Warning: " + wording.warning(warning) + ".")
        words.append(f"State: {state}.")
        if kind == "rate" or item and is_sum(item):
            words += [f"Before anyone asked, {owner['owner_name']} said: {fact['statement']}"
                      for fact in self.notes() if key in fact["owner_note"]]
        return " ".join(words)

    def notes(self):
        """The facts that hold the owner's own words, given before anyone asked."""
        return [row for name, row in self.rows.items() if name.startswith("fact/") and "owner_note" in row]

    def _ask_conditions(self, row, _):
        words = [f"Scope revision {row['scope_revision']}.", f"Priced for {row['firm']}, in {row['place']}, "
                 f"sector {figure(row['sector'])}, on {row['pricing_date']}.",
                 "It is a paid job." if row["paid"] else "It is not a paid job.",
                 f"It closes at {row['closes_at']}." if row["closes_at"] else "It has no closing time.",
                 f"{figure(row['days'])} working days of {row['hours_per_day']} hours.",
                 "No markup was given, so 10% is used." if row["markup"] is None else f"{percent(row['markup'])} markup."]
        return words + [f"{line['id']}: {line['statement']}" for line in row["conditions"]]

    def _ask_quantity(self, row, item):
        note = f" Why it differs: {row['difference_note']}" if "difference_note" in row else ""
        return [f"We measured {amount(row['quantity'], row['unit'])}. The form says "
                f"{amount(item['quantity'], item['unit'])}. Sheet {row['sheet']}. Sum: {row['sum']}.{note} {self._where(row)}"]

    def _ask_match(self, row, _):
        return [f"The same work as the standard item {row['scope']}. {row['why']} {self._where(row)}"]

    def _ask_item(self, row, item):
        what = f"The buyer's sum of ${item['buyer_sum']}" if is_sum(item) else \
            f"{amount(item['quantity'], item['unit'])} on the form"
        return [what + (", in the price." if item["included"] else ", left out of the price."), self._where(row)]

    def _ask_rate(self, row, item):
        quantity, unit = work(item)
        words = [f"{amount(quantity, unit)} of work."]
        if "production_per_hour" in row:
            words.append(f"{amount(row['production_per_hour'], unit)} an hour.")
        return words + self._ask_parts("rate/" + row["id"], row)

    def _ask_shared(self, row, _):
        words = [f"Spread over items {', '.join(row['spread_over'])}."]
        if "dropped" in row:
            return [*words, f"Dropped: {row['dropped']}"]
        return words + self._ask_parts("shared/" + row["id"], row)

    def _ask_parts(self, name, row):
        words = []
        if "days" in row:
            words.append(f"{figure(self._days(row))} days of {self.set['hours_per_day']} hours.")
        if "no_shared_cost" in row:
            words.append(f"It takes no shared cost: {row['no_shared_cost']}")
        words += [f"Part {part['id']}: {self._ask_part(name, part)}" for part in row["parts"]]
        return [*words, f"Why: {row['why']} {self._where(row)}"]

    def _ask_part(self, name, part):
        kind = part["kind"]
        reasons = "".join(f" {part[key]}" for key in ("zero_rate_reason", "same_cost_reason") if key in part)
        if kind in ("waiting", "delivered"):
            rights = {"yes": "It may", "no": "It may not"}.get(part["paid_use"], "Nobody knows if it may")
            return f"{getattr(wording, kind)(part)}. {rights} be used on a paid job.{reasons}"
        if kind == "share_of_cost":
            return (f"{part['name']}, {percent(part['fraction'])} of the direct cost of items "
                    f"{', '.join(part['of'])}.{reasons}")
        rate, quote = self.rate_of(name, part), self.quotes.get(part["money"].get("quote"))
        unit, given = self.part_unit(name, part), rate or quote
        cost = wording.price(given["range"], unit)
        if given["range"] is not None and not _same_unit(unit, given["unit"]):
            # The quote or the work changed after the part was built. Say the price as it was given.
            cost = wording.price(given["range"], given["unit"])
            reasons = f" {wording.other_unit(given['unit'], unit)}{reasons}"
        if quote:
            origin = (f"from {quote['from']} {quote['name']}, quote/{quote['id']}, given on {figure(quote['given_on'])}. "
                      + self._where(quote))
        elif "asked" in rate:
            origin = f"from the book, {rate['name']}, dated {rate['date']}: {rate['source_text']}."
        else:
            origin = (f"a new rate, {rate['label']}, dated {rate['date']}, as the book was tried for {rate['name']}. "
                      f"{rate['source_text']} {self._where(rate)}")
        payroll = wording.burden(part.get("burden_rate", "0"))
        if rate and "asked" in rate:
            payroll += ", as the book's cost already holds it"
        counted = {"hourly": lambda: f"{figure(part['count'])} at {cost}, {payroll}",
                   "material": lambda: f"{cost}, {wording.waste(part['waste_rate'])}",
                   "unit_cost": lambda: f"{amount(part['quantity'], unit)} at {cost}, counted as {part['sum']}"}
        return f"{counted[kind]()}, {origin}{reasons}"

    def _where(self, row):
        return f"(Source {row['source']['id']}, {row['source']['page']}.)"

    def seal_question(self, owner, warnings, seen):
        data, out = self.data, self.out
        left = [f"{key} ({item['description']})" for key, item in self.items.items() if not item["included"]]
        words = [f"Seal {data['job']} for {self.set['firm']}?", f"Scope revision {data['scope_revision']}.",
                 f"Pricing date {self.set['pricing_date']}.",
                 f"Closes at {self.set['closes_at']}." if self.set["closes_at"] else "It has no closing time.",
                 f"Likely total ${out['totals']['form_total'][1]}.",
                 f"Accepted: ${seen['accepted']['form']} on {seen['accepted']['lines']} lines.",
                 f"Not seen by {owner['owner_name']}: ${seen['not_seen']['form']} on "
                 f"{seen['not_seen']['lines']} lines.",
                 "Left out: " + ("; ".join(left) if left else "nothing") + "."]
        words += ["Warning: " + wording.warning(warning) + "." for warning in warnings]
        for row in out["signoffs"]:
            what = "Rounding difference" if row["type"] == "variance_signature" else "Loss"
            words.append(f"{what} on item {row['line']}: ${row['amount']}.")
        return " ".join(words)


def _cause(reason, parts):
    """Name the part only when one part is the cause."""
    return reason, parts[0] if len(parts) == 1 else None


def differs(quote):
    return "book" in quote and any(number(value) != Fraction(quote["book"]) for value in quote["client"])


# Replies. entries is the checked history of the job, oldest first.

def seals(entries):
    return [dict(number=row["data"]["seal"]["number"], version=row["version"],
                 sealed_at=row["data"]["seal"]["sealed_at"],
                 form_total=row["data"]["seal"]["price"]["totals"]["form_total"])
            for row in entries if row["data"]["seal"]]


def entry(entries, version):
    if not 0 < version <= len(entries):
        raise Refusal("unknown_version", f"The job has versions 1 to {len(entries)}, and not {version}.")
    return entries[version - 1]


def fresh_price(entries, version, data, owner):
    """Price one record. Return the reply and the calculator's exact input."""
    seen = Version(data)
    if seen.out is None:
        raise Refusal("empty_schedule", "The job has no pay item from the form yet, so there is nothing to price.")
    out, warnings, accepted = seen.out, seen.warnings(), seen.seen(owner)
    printed = {key: item["unit"] for key, item in seen.forms.items()}
    form = dict(out["buyer_form"], rows=[dict(row, unit=printed.get(row["item"], row["unit"]))
                                         for row in out["buyer_form"]["rows"]])
    left = {item["id"]: dict(status="excluded", shared=None, form_rate=None, form=None)
            for item in data["items"] if is_sum(item) and not item["included"]}
    asked = seen.to_ask(owner)
    blocks = seen.blocks(owner, warnings, asked)
    totals = {key: value for key, value in out["totals"].items() if key not in ("final", "not_final")}
    return dict(
        ok=True, job=data["job"], version=version, sealed=False, seals=seals(entries),
        closes_at=data["settings"]["closes_at"], lines=out["lines"], shared_costs=out["shared_costs"],
        excluded={**out["excluded"], **left}, totals=totals, seen=accepted, held=seen.held(), warnings=warnings,
        buyer_form=form, signoffs=out["signoffs"],
        answers=[dict({key: row[key] for key in ("id", "rows", "words", "read_as", "said_on", "where")},
                      agent=row["proposed_by"]["agent"], at=row["proposed_by"]["at"]) for row in data["answers"]],
        owner_notes=[dict(row="fact/" + row["id"], about=row["owner_note"], words=row["statement"],
                          where=row["source"]["page"], agent=row["proposed_by"]["agent"], at=row["proposed_by"]["at"])
                     for row in seen.notes()],
        to_ask=asked, seal_question=None if blocks else seen.seal_question(owner, warnings, accepted),
        blocks_seal=blocks), seen.input


def priced(entries, version, owner):
    """Price a saved version, or give back the stored price of a sealed one."""
    data = entry(entries, version)["data"]
    if not data["seal"]:
        return fresh_price(entries, version, data, owner)
    stored = data["seal"]
    return dict(stored["price"], version=version, sealed=True, seals=seals(entries)), stored["calculator_input"]


def seal_fingerprint(reply, calculator_input):
    """What a yes to the row seal covers, or None while there is no question."""
    if reply["seal_question"] is None:
        return None
    return digest(dict(seal_question=reply["seal_question"], input_digest=digest(calculator_input)))


def price(entries, owner, version=None, with_input=False):
    reply, given = priced(entries, len(entries) if version is None else version, owner)
    return dict(reply, calculator_input=given, input_digest=digest(given)) if with_input else reply


def show(entries, owner, version=None, item=None):
    version = len(entries) if version is None else version
    data = entry(entries, version)["data"]
    found, state, rates = rows(data), states(data), sorted(data["rates"], key=lambda row: row["id"])
    if item is not None:
        if "item/" + item not in found:
            raise Refusal("unknown_item", f"Item {item} is not in version {version}.")
        line = ("item/" if is_sum(next(i for i in data["items"] if i["id"] == item)) else "rate/") + item
        names = {"item/" + item, *rests_on(data, line)}
        names |= {"quote/" + key for name in names for key in quote_ids(found[name])}
        found = {name: row for name, row in found.items() if name in names}
        rates = [row for row in rates if rated_row(row) in names]
    return dict(ok=True, job=data["job"], version=version,
                rows=[dict(row=name, state=state.get(name), content=row) for name, row in found.items()],
                rates=[dict(id=row["id"], content=row) for row in rates],
                changes=[dict(version=row["version"], change=row["data"]["change"]) for row in entries],
                seals=seals(entries))


def _side(entries, version, owner):
    """The likely dollars of one version by row name. All are unknown if it can't be priced."""
    data = entry(entries, version)["data"]
    names = [("item/" if is_sum(item) else "rate/") + item["id"] for item in data["items"]]
    try:
        reply, _ = priced(entries, version, owner)
    except Refusal:
        return dict(lines=dict.fromkeys(names), total=None, seen=None)
    form = {row["item"]: row["form"] for row in reply["buyer_form"]["rows"]}
    return dict(lines={name: form.get(name.partition("/")[2]) for name in names},
                total=reply["buyer_form"]["total"], seen=reply["seen"])


def _difference(left, right):
    """Right less left as money text, or None while either is unknown."""
    return None if None in (left, right) else money(int((Fraction(right) - Fraction(left)) * 100))


def _last_changed(entries, name):
    """Return the agent of the last version in which what the row says is not what it said before."""
    agent, before = None, None
    for saved in entries:
        row = rows(saved["data"]).get(name)
        now = row and written(saved["data"], name, row)
        if now != before:
            agent, before = saved["data"]["change"]["agent"], now
    return agent


def compare(entries, owner, from_version, to_version):
    ends = [entry(entries, version)["data"] for version in (from_version, to_version)]
    left, right = map(rows, ends)
    changes = []
    for name in sorted({*left, *right}):
        was, now = left.get(name), right.get(name)
        if was and now and written(ends[0], name, was) == written(ends[1], name, now):
            continue
        changes.append(dict(row=name, change="changed" if was and now else "added" if now else "removed",
                            **{"from": was, "to": now},
                            by=_last_changed(entries[:max(from_version, to_version)], name)))
    before, after = (_side(entries, version, owner) for version in (from_version, to_version))
    lines = [dict(row=name, **{"from": before["lines"].get(name), "to": after["lines"].get(name)},
                  difference=_difference(before["lines"].get(name), after["lines"].get(name)))
             for name in sorted({*before["lines"], *after["lines"]})]
    lines.sort(key=lambda row: (row["difference"] is None, -abs(Fraction(row["difference"] or 0))))
    return dict(ok=True, job=ends[0]["job"], from_version=from_version, to_version=to_version, rows=changes,
                lines=lines, form_total=dict({"from": before["total"], "to": after["total"]},
                                             difference=_difference(before["total"], after["total"])),
                seen={"from": before["seen"], "to": after["seen"]})
