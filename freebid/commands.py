"""The twelve commands an agent uses to price a job. COMMANDS.md is the contract.

    python3 -m freebid.commands --as AGENT COMMAND

The inputs are JSON on standard input and the reply is JSON on standard output. It exits
0 when ok is true and 1 when not. FREEBID_OWNER names the owner's settings file.

A command is one function in COMMANDS. It changes a copy of the record and names the rows
it touched. run() does the rest: it locks the job, makes the shared checks in the
contract's order, prices the new version and saves it whole or not at all.
"""

import argparse
import fcntl
import json
import os
import re
import sys
from contextlib import contextmanager, suppress
from copy import deepcopy
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Callable, NamedTuple
from zoneinfo import ZoneInfo

from . import inputs as shape
from .book import Book
from .buildup import check_parts
from .codec import canonical, decode, digest, nonblank, require
from .history import Head, _read, history, save
from .record import columns, draft_v2, measured_otherwise, validate
from .resources import _same_unit, nonnegative, number
from .view import (Refusal, Version, compare, decimal_text, entry, figure, fingerprint, forms, fresh_price, is_sum,
                   item_basis, lump, moment, plain, price, priced, quote_problems, rated_row, rows, seal_fingerprint,
                   show, stale, states, work)

LEVELS = ("read", "propose", "answer", "seal", "close")
CODES = Path(__file__).resolve().parents[1] / "rules" / "standard_items.json"
SETTINGS = {"owner_name", "zone", "jobs", "heads", "book"}
STARTS = dict(agents={}, small_line="0.00", seal_with_unseen="agreed_small", own_answers="refuse", reopen={})


def now():
    """The program's clock. Closing depends on it, so no option or setting changes it."""
    return datetime.now(timezone.utc)


# The owner's file.

def _settings(path):
    if not path or not Path(path).is_file():
        raise Refusal("no_owner_setting", "FREEBID_OWNER doesn't name a settings file that is there.")
    try:
        owner = decode(Path(path).read_bytes())
        require(isinstance(owner, dict) and SETTINGS <= owner.keys() <= SETTINGS | STARTS.keys(), "its keys are wrong")
        owner = {**STARTS, **owner}
        nonblank(owner["owner_name"])
        ZoneInfo(nonblank(owner["zone"]))
        jobs, heads = (Path(nonblank(owner[key])) for key in ("jobs", "heads"))
        require(jobs.is_dir() and heads.is_dir(), "jobs and heads must be folders that are there")
        require(jobs.resolve() not in (heads.resolve(), *heads.resolve().parents), "heads must be outside jobs")
        require(owner["book"] is None or nonblank(owner["book"]), "book must be a file or null")
        nonnegative(owner["small_line"])
        require(owner["seal_with_unseen"] in ("none", "agreed_small", "any"), "seal_with_unseen")
        require(owner["own_answers"] in ("refuse", "allow"), "own_answers")
        owner["agents"] = {nonblank(name): _agent(row) for name, row in owner["agents"].items()}
        for versions in owner["reopen"].values():
            require(isinstance(versions, list) and all(type(v) is int for v in versions), "reopen")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise Refusal("bad_owner_setting", f"The owner's settings can't be used: {exc}") from None
    return owner


def _agent(row):
    require(isinstance(row, dict) and {"model"} <= row.keys() <= {"model", "level"}, "an agent has a model and a level")
    row = dict(dict(level="propose"), **row)
    nonblank(row["model"])
    require(row["level"] in LEVELS, "level")
    return row


# The job on disk.

@contextmanager
def _locked(path):
    """Lock the heads folder itself, so that a refused call leaves not even a lock file behind.

    Yield the owner's settings as they are once the lock is held."""
    folder = os.open(_settings(path)["heads"], os.O_RDONLY)
    try:
        fcntl.flock(folder, fcntl.LOCK_EX)
        owner = _settings(path)
        if not os.path.samestat(os.fstat(folder), os.stat(owner["heads"])):
            raise Refusal("bad_owner_setting", "The heads folder changed while this call waited. Send it again.")
        yield owner
    finally:
        os.close(folder)


def _places(owner, job):
    return Path(owner["jobs"]) / job, Path(owner["heads"]) / (job + ".json")


def _head(path):
    """Read a head file: the last version and its digest and, during a save, the next digest.

    Before a job's first version it holds only the next digest."""
    require(path.is_file(), "the trusted head is not a file")
    head = decode(path.read_bytes())
    require(isinstance(head, dict) and head.keys() in ({"version", "digest"}, {"version", "digest", "next"}, {"next"})
            and all(re.fullmatch("[0-9a-f]{64}", head[key]) for key in head.keys() - {"version"})
            and type(head.get("version", 1)) is int and head.get("version", 1) > 0, "the trusted head can't be read")
    return head


def _load(owner, job):
    """Return the checked history. After a crash it may end with the one version that the head file noted."""
    folder, trusted = _places(owner, job)
    try:
        require(not folder.is_symlink() and not trusted.is_symlink(), "the job or its trusted head is a link")
        head = _head(trusted) if trusted.exists() else {}
        known = head.get("version", 0)
        found = _read(folder) if known or folder.exists() else []
        if not found and not known:
            return []
        last, ends = [head["digest"]] if known else [], [row["digest"] for row in found[max(known - 1, 0):]]
        require(ends in (last, [*last, head.get("next")]), "the history does not end at the trusted head")
        entries = history(folder, job, Head(len(found), ends[-1]))
        require(all(row["data"]["format"] == "draft-v2" for row in entries), "another kind of record is there")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise Refusal("head_mismatch", f"The history of {job} can't be trusted: {exc}") from None
    return entries


def _sync(folder):
    """Make the names in a folder last through a power cut."""
    opened = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(opened)
    finally:
        os.close(opened)


def _put(path, head):
    """Replace a head file whole."""
    with NamedTemporaryFile(dir=path.parent, prefix=".pending-", delete=False) as pending:
        pending.write(canonical(head) + b"\n")
        pending.flush()
        os.fsync(pending.fileno())
    os.replace(pending.name, path)
    _sync(path.parent)


def _save(owner, job, entries, data):
    """Note the digest of the next version in the head file, save that version, then trust it."""
    folder, trusted = _places(owner, job)
    before = _head(trusted) if trusted.exists() else None
    head = {key: entries[-1][key] for key in ("version", "digest")} if entries else {}
    version, previous = len(entries) + 1, head.get("digest")
    _put(trusted, dict(head, next=digest(dict(job=job, version=version, previous=previous, data=data))))
    try:
        saved = save(folder, job, data, Head(**head) if head else None)
    except Exception:
        # The old head goes back, unless the version did reach the disk and needs its note.
        if not (folder / f"{version:012d}.json").exists():
            _put(trusted, before) if before else trusted.unlink()
        raise
    _sync(folder)
    _sync(folder.parent)
    _put(trusted, saved._asdict())
    # Every save holds the lock on this folder, so any such file is left over from one that was cut off.
    for left in trusted.parent.glob(".pending-*"):
        if left.is_file() and not left.is_symlink():
            with suppress(OSError):
                left.unlink()
    return saved


# One call.

class Call:
    """What a command's function works with. data is the copy of the record that it changes."""

    def __init__(self, owner, agent, name, inputs, clock):
        self.owner, self.agent, self.name, self.inputs, self.clock = owner, agent, name, inputs, clock
        self.model, self.level = (owner["agents"][agent][key] for key in ("model", "level"))
        self.command, self.entries, self.notes = COMMANDS[name], [], shape.Notes()
        self.data = self.before = None

    @property
    def version(self):
        return len(self.entries)

    def local(self, when):
        return when.astimezone(ZoneInfo(self.owner["zone"]))

    def stamp(self):
        return self.local(self.clock).isoformat(timespec="seconds")

    def mine(self):
        return dict(agent=self.agent, model=self.model, at=self.stamp())

    def row(self, *names, **more):
        """A row of these inputs, with its source and who wrote it."""
        return dict(self.given(*names), source=self.cite(self.inputs["source"]), proposed_by=self.mine(), **more)

    def given(self, *names):
        return {name: self.inputs[name] for name in names if name in self.inputs}

    def doc(self, key):
        return next((doc for doc in self.data["sources"] if doc["id"] == key), None)

    def cite(self, source):
        """Return a source as a row keeps it. Save the document the first time it is used."""
        doc = self.doc(source["id"])
        if doc is None:
            full = next(row for row, _ in self.notes.sources if row["id"] == source["id"] and _is_whole(row))
            doc = {key: full[key] for key in ("id", "kind", "revision", "text") if key in full}
            doc["sha256"] = full.get("sha256") or _print_of(full)
            self.data["sources"].append(doc)
        return dict(id=source["id"], revision=doc["revision"], page=source["page"])

    def expect(self, name):
        """Refuse a new row that is there already, and a replacement of one that isn't."""
        there, replace = name in rows(self.data), self.inputs.get("replace") is True
        if there and not replace:
            raise Refusal("row_exists", f"{name} is there already. Send the whole row with replace true to change it.")
        if replace and not there:
            raise Refusal("unknown_row", f"There is no {name} to replace.")

    def changed(self, name):
        """Refuse a row that says just what it said before."""
        was, now_ = rows(self.before).get(name), rows(self.data).get(name)
        if was and now_ and fingerprint(self.before, name, was) == fingerprint(self.data, name, now_):
            raise Refusal("nothing_changed", f"{name} already says this.")
        return [name]

    def put(self, table, row):
        """Save a row as the latest of its table."""
        self.data[table] = [old for old in self.data[table] if old["id"] != row["id"]] + [row]

    def item(self, key):
        return next((item for item in self.data["items"] if item["id"] == key), None)


def _is_whole(source):
    return {"kind", "revision"} <= source.keys() and bool({"text", "sha256"} & source.keys())


def _print_of(source):
    """The fingerprint of a source's text, or None if it has none that can be saved."""
    try:
        return digest(source["text"].encode("utf-8"))
    except (KeyError, AttributeError, UnicodeEncodeError):
        return None


# The owner's answers that let a change through.

def _later(before, after):
    """True when the closing time moved later or was taken away."""
    was, will = (moment(data["settings"].get("closes_at")) for data in (before, after))
    return was is not None and (will is None or will > was)


def _ended(before, after):
    """Name the usable client's prices that a write changed, withdrew or stopped from being usable."""
    if not before["settings"]:
        return []
    (was, _), (will, counts) = quote_problems(before), quote_problems(after)
    old, new = ({row["id"]: row for row in data["quotes"]} for data in (before, after))
    ended = []
    for key, row in old.items():
        if row["from"] != "client" or was[key] is not None:
            continue
        same = plain(new[key]) == plain(row)
        if same and will[key] is None:
            continue
        winner = counts.get(row["answers_for"])
        # A new price of the client's own, under a new ID and given later, replaces the old one by itself.
        if not (same and winner and winner["id"] not in old and winner["given_on"] > row["given_on"]):
            ended.append(key)
    return ended


def _used(entries, answer, kind, key):
    """True when a saved version already relied on this answer for this very thing."""
    for left, right in zip(entries, entries[1:]):
        before, after = left["data"], right["data"]
        if kind == "row":
            if any(rate["source"]["id"] == answer and rated_row(rate) == key for rate in after["rates"]):
                return True
            continue
        change = after["change"]
        if change["command"] not in ("set_conditions", "add_quote"):
            continue
        if rows(after)[change["rows"][0]]["source"]["id"] == answer and (
                _later(before, after) if kind == "closes_at" else key in _ended(before, after)):
            return True
    return False


def _answered(call, source, kind, key):
    """True when source is the owner's latest answer about this very thing, and it still fits and is not used."""
    field = {"row": "rows", "quote": "quotes", "closes_at": "closes_at"}[kind]
    said = [row for row in call.before["answers"] if field in row and (kind == "closes_at" or key in row[field])]
    if not said or said[-1]["id"] != source["id"] or said[-1]["read_as"] != ("no" if kind == "row" else "yes"):
        return False
    answer = said[-1]
    if answer["proposed_by"]["agent"] == call.agent and call.owner["own_answers"] == "refuse":
        return False
    if kind == "closes_at":
        asked = call.entries[answer["asked_version"] - 1]["data"]["settings"]["closes_at"]
        fits = (moment(answer["closes_at"]) == moment(key)
                and moment(asked) == moment(call.before["settings"]["closes_at"]))
    else:
        name = key if kind == "row" else "quote/" + key
        found = rows(call.before).get(name)
        fits = found and fingerprint(call.before, name, found) == answer["fingerprints"][name]
    return bool(fits) and not _used(call.entries, answer["id"], kind, key)


def _keep_client_prices(call, source):
    for key in _ended(call.before, call.data):
        if not _answered(call, source, "quote", key):
            raise Refusal("client_price_needs_answer", f"This would end the client's price {key}. Only the owner can. "
                          "Save their yes with this price in quotes, and give that answer as the source.")


# The book.

def _open_book(path):
    raw = Path(path).read_bytes()
    tables = decode(raw)
    require(isinstance(tables, dict), "table_shape")
    return tables, Book(**tables), digest(raw)


def _ask(book, name, settings):
    """Return the book's cost of one unit under the job's conditions, or its own reason for having none."""
    asked = dict(firm=settings["firm"], place=settings["place"], on=settings["pricing_date"], sector=settings["sector"])
    try:
        found = book[1].cost(name, quantity="1", paid=False, **asked)
    except ValueError as exc:
        return None, str(exc)
    if "unit_cost" not in found:
        return None, found["reason"]
    rights = set(found["rights"].values())
    return dict(found, asked=asked, paid_use=next(word for word in ("no", "unknown", "yes") if word in rights)), None


# The commands. Each returns the names of the rows it touched.

def _agree(call):
    name, kinds = call.inputs["agrees_with"], call.command.agrees
    row, state = rows(call.data).get(name), states(call.data).get(name)
    if not row or name.partition("/")[0] not in kinds or state is None and "fact" not in kinds:
        raise Refusal("unknown_row", f"{name} is not a row that this command can agree with.")
    if row["proposed_by"]["model"] == call.model:
        raise Refusal("same_model", f"{call.model} proposed {name}, so another model must agree with it.")
    if "fact" in kinds:
        row["checker"] = call.agent
        if row["label"] == "CLAIMED":
            row["label"] = "VERIFIED"
    else:
        call.data["agreements"].append(dict(call.mine(), id=str(len(call.data["agreements"]) + 1), row=name,
                                            fingerprint=fingerprint(call.data, name, row)))
    return [name]


def set_conditions(call):
    data = call.data
    data["scope_revision"] = call.inputs["scope_revision"]
    data["settings"] = call.row(*(key for key in shape.CONDITIONS if key != "scope_revision"))
    touched = call.changed("conditions")
    if _later(call.before, data) and not _answered(call, call.inputs["source"], "closes_at", call.inputs["closes_at"]):
        raise Refusal("closing_needs_answer", "This makes the closing time later or takes it away. Save the owner's "
                      "yes with this closes_at, and give that answer as the source.")
    _keep_client_prices(call, call.inputs["source"])
    return touched


def add_fact(call):
    name = "fact/" + call.inputs["id"]
    call.expect(name)
    call.put("facts", call.row("id", "statement", "label", "basis_label", "owner_note", reader=call.agent, checker=None))
    touched = call.changed(name)
    if call.inputs["label"] == "VERIFIED":
        raise Refusal("needs_second_reader", "Save it as CLAIMED. It is VERIFIED when another model agrees with it.")
    for key in call.inputs.get("owner_note", []):
        if not call.item(key):
            raise Refusal("unknown_item", f"{key} is neither a pay item nor a buyer's sum on the form.")
    return touched


def add_quantity(call):
    if call.inputs["kind"] == "ours":
        return _measure(call)
    key, form = call.inputs["item"], call.inputs["kind"] == "form"
    name, old = "item/" + key, call.item(key)
    call.expect(name)
    row = dict(unit=None, quantity=None, lump_sum=False, pay_basis=None, buyer_sum=call.inputs.get("amount"))
    row.update(call.row("included", "unit", "quantity", "lump_sum", "pay_basis", id=key, number=key,
                        description=call.inputs["words"]))
    row.update({kept: old[kept] for kept in ("measurement", "match") if kept in (old or {})})
    call.put("items", row)
    touched = call.changed(name)
    if form and lump(row["unit"]) and not row["lump_sum"]:
        raise Refusal("lump_sum_not_marked", f"The unit {row['unit']} is a lump sum, so lump_sum must be true.")
    if form and row["lump_sum"] and row["quantity"] is not None and number(row["quantity"]) != 1:
        raise Refusal("lump_sum_quantity_must_be_one", "A lump sum has a quantity of 1 or null.")
    if not form and (number(row["buyer_sum"]) * 100).denominator != 1:
        raise Refusal("fractional_cent", f"{row['buyer_sum']} has part of a cent.")
    if old and is_sum(old) == form:
        raise Refusal("item_kind_changed", f"Item {key} is {'a buyer sum' if form else 'a pay item'} and stays one.")
    return touched


def _measure(call):
    key = call.inputs["item"]
    name, item = "quantity/" + key, call.item(key)
    call.expect(name)
    if "dropped" in call.inputs:
        del item["measurement"]
        return [name]
    row = call.row("quantity", "unit", "sheet", "sum", "difference_note")
    if item:
        item["measurement"] = row
    touched = call.changed(name)
    if not item or is_sum(item):
        raise Refusal("unknown_item", f"Item {key} has no row from the form.")
    if measured_otherwise(item) and "difference_note" not in row:
        raise Refusal("missing_text", "difference_note: our quantity or unit differs from the form's, so say why.")
    return touched


def add_quote(call):
    name, settings = "quote/" + call.inputs["id"], call.data["settings"]
    call.expect(name)
    row = call.row("id", "from", "name", "scope", "status", "unit", "range", "given_on", "valid_until", "given_for",
                   "answers_for")
    if row.get("answers_for") is not None and row["status"] == "answered" and call.owner["book"]:
        try:
            found, _ = _ask(_open_book(call.owner["book"]), row["answers_for"], settings)
        except (OSError, ValueError, TypeError):
            found = None
        if found and _same_unit(found["unit"], row["unit"]):
            row.update(client=columns(row["range"]), book=decimal_text(found["unit_cost"]))
    call.put("quotes", row)
    touched = call.changed(name)
    _keep_client_prices(call, call.inputs["source"])
    if row["from"] == "supplier" and row["status"] == "answered" and row["valid_until"] is None:
        raise Refusal("missing_expiry", "A supplier's answered price needs valid_until.")
    if row["from"] == "client" and lump(row["unit"]):
        raise Refusal("typed_total", "A client's price for a lump sum is a typed total. Ask for the rate of a part.")
    return touched


RATE_REASONS = ("unknown_item", "item_not_complete", "lump_sum_needs_parts", "typed_total", "days_only_on_lump_sum",
                "two_kinds_of_hours", "material_needs_work_quantity", "share_of_share", "client_price/", "no_book",
                "book_faulty", "book_", "book_has_rate", "not_cleared_for_paid_use", "quote_not_usable",
                "unit_mismatch", "rate_too_long")


def propose_rate(call):
    shared = "shared" in call.inputs
    key = call.inputs["shared" if shared else "item"]
    name = ("shared/" if shared else "rate/") + key
    call.expect(name)
    table = "shared_costs" if shared else "lines"
    if "dropped" in call.inputs:
        old = rows(call.data)[name]
        call.put(table, dict(id=key, words=old["words"], spread_over=old["spread_over"],
                             dropped=call.inputs["dropped"], proposed_by=call.mine()))
        call.data["rates"] = _other_rates(call.data, name)
        return call.changed(name)
    items, item = forms(call.data), None if shared else forms(call.data).get(key)
    # A typed rate is kept in the rates table, and its part only names it.
    parts = [dict(part, money={"new": f"{name}/{part['id']}"}) if "new" in part.get("money", {}) else part
             for part in call.inputs["parts"]]
    row = call.row("words", "spread_over", "production_per_hour", "shift", "days", "no_shared_cost", "why", id=key,
                   parts=parts)
    if shared:
        row["checked_items"] = sorted(other for other, form in items.items() if form["included"])
    else:
        row.update(item=key, basis=item and item_basis(call.data, item))
    call.put(table, row)
    wrong = _wrong_shape(call, row, item)
    rates = [_rate(call, name, item, part, wrong) for part in call.inputs["parts"]]
    call.data["rates"] = _other_rates(call.data, name) + [rate for rate in rates if rate]
    touched = call.changed(name)
    if wrong:
        raise Refusal(*min(wrong, key=lambda found: _rank(found[0])))
    own = [{word: value for word, value in part.items() if word != "paid_use"} for part in parts
           if part["kind"] in ("waiting", "delivered")]
    check_parts(own, row.get("shift"), {doc["id"] for doc in call.data["sources"]})
    return touched


def _rank(reason):
    return RATE_REASONS.index(reason) if reason in RATE_REASONS else RATE_REASONS.index(
        "client_price/" if reason.startswith("client_price/") else "book_")


def _other_rates(data, name):
    return [rate for rate in data["rates"] if rated_row(rate) != name]


def _wrong_shape(call, row, item):
    """Return every way in which the row as a whole can't be built up."""
    items, parts, given = forms(call.data), row["parts"], call.inputs["parts"]
    built = [*call.data["lines"], *call.data["shared_costs"]]
    shares = {line["id"] for line in call.data["lines"] for part in line["parts"] if part["kind"] == "share_of_cost"}
    of = {other for other_row in built for part in other_row.get("parts", []) for other in part.get("of", [])}
    named = [*([row["id"]] if "item" in row else []), *row.get("spread_over", []),
             *(other for part in parts for other in part.get("of", []))]
    typed = [part["id"] for part in given if lump(part.get("money", {}).get("new", {}).get("unit"))
             or part["kind"] == "unit_cost" and "quote" not in part["money"] and lump(part["unit"])]
    return [(reason, words) for reason, yes, words in (
        *(("unknown_item", other not in items, f"{other} is not a pay item on the form.") for other in named),
        *(("typed_total", True, f"Part {key} is a typed lump sum. Build it from its own parts.") for key in typed),
        ("material_needs_work_quantity", "days" in row and any(part["kind"] == "material" for part in parts),
         "A material part needs a quantity of work, and days give none."),
        ("two_kinds_of_hours", "days" in row and "production_per_hour" in row,
         "Give days or production_per_hour, and not both."),
        ("item_not_complete", item and None in (item["unit"], item["quantity"]),
         f"Item {row['id']} has no unit or no quantity on the form."),
        ("lump_sum_needs_parts",
         item and item["lump_sum"] and (not parts or len(parts) == 1 and _whole_typed(given[0])),
         "Build a lump sum from its parts, days or a named percentage."),
        ("days_only_on_lump_sum", item and "days" in row and (not item["lump_sum"] or "measurement" in item),
         "days is only for a lump sum that has no quantity of our own."),
        *(("share_of_share", True, f"Item {other} is itself a share of other items.") for other in sorted(shares & of)),
    ) if yes]


def _whole_typed(part):
    """True for one typed figure standing for a whole lump sum."""
    if part["kind"] != "unit_cost" or "new" not in part["money"]:
        return False
    return all(number(value) == 1 for value in columns(part["quantity"]))


def _rate(call, name, item, part, wrong):
    """Work out where a part's money comes from. Return its rates row, and note every refusal in wrong."""
    money, settings, key = part.get("money", {}), call.data["settings"], part["id"]
    paid = settings["paid"]
    if part.get("paid_use") == "no" and paid:
        wrong.append(("not_cleared_for_paid_use", f"Part {key} may not be used on a paid job."))
    if not money:
        return None
    unit = "h" if part["kind"] == "hourly" else part["unit"] if part["kind"] == "unit_cost" else \
        work(item)[1] if item else None
    problems, counts = quote_problems(call.data)
    if "quote" in money:
        quote = next((row for row in call.data["quotes"] if row["id"] == money["quote"]), None)
        why = problems[quote["id"]] if quote else "there is no such quote"
        if why:
            wrong.append(("quote_not_usable", f"Part {key} can't use {money['quote']}: {why}."))
        elif not _same_unit(unit, quote["unit"]):
            wrong.append(_unit_wrong(key, quote["unit"], unit))
        return None
    new = money.get("new")
    wanted = new["looked_for"] if new else money["book"]
    if wanted in counts:
        wrong.append(("client_price/" + counts[wanted]["id"],
                      f"The client gave a price for {wanted}. Use the quote {counts[wanted]['id']}."))
    book = found = None
    if call.owner["book"]:
        try:
            book = _open_book(call.owner["book"])
        except (OSError, ValueError, TypeError) as exc:
            wrong.append(("book_faulty", f"The book won't load: {exc}"))
    elif not new:
        wrong.append(("no_book", "The owner's settings name no book."))
    if book:
        found, reason = _ask(book, wanted, settings)
        if not new and not found:
            wrong.append(("book_" + reason, f"The book gives no cost for {wanted}: {reason}."))
    if new:
        rate = dict(id=f"{name}/{key}", kind="new", name=new["looked_for"], unit=new["unit"], place=new["place"],
                    date=new["date"], source_text=new["why"], range=new["amount"], includes=new["includes"],
                    paid_use=new["paid_use"], label=new["label"], source=call.cite(new["source"]),
                    proposed_by=call.mine())
        usable = found and _same_unit(found["unit"], new["unit"]) and not (paid and found["paid_use"] == "no")
        if usable and not _let_in(call, name, rate) and not _answered(call, new["source"], "row", name):
            wrong.append(("book_has_rate", f"The book has {wanted} at {decimal_text(found['unit_cost'])} per "
                          f"{found['unit']}. Use it, or give the owner's no to {name} as the source of this rate."))
    elif found:
        rate = _book_rate(call, f"{name}/{key}", wanted, book, found)
        if rate is None:
            wrong.append(("rate_too_long", f"The book's cost of {wanted} needs more than 12 decimals."))
            return None
    else:
        return None
    if paid and rate["paid_use"] == "no":
        wrong.append(("not_cleared_for_paid_use", f"The rate of part {key} may not be used on a paid job."))
    if unit is not None and not _same_unit(unit, rate["unit"]):
        wrong.append(_unit_wrong(key, rate["unit"], unit))
    return rate


def _unit_wrong(key, given, needed):
    return "unit_mismatch", f"Part {key} is priced per {given}, and it needs a price per {needed}."


def _let_in(call, name, rate):
    """True when the owner's no to this row already let in this same money."""
    said = {row["id"] for row in call.before["answers"] if row["read_as"] == "no" and name in row["rows"]}

    def bare(row):
        return {key: value for key, value in plain(row).items() if key != "id"}
    return rate["source"]["id"] in said and any(
        rated_row(old) == name and bare(old) == bare(rate)
        for saved in call.entries for old in saved["data"]["rates"])


def _book_rate(call, key, name, book, found):
    amount = decimal_text(found["unit_cost"])
    if len(amount.partition(".")[2]) > 12:
        return None
    mark, copied = book[2], _copied(book, found)
    source = dict(id="book-" + mark[:12], kind="book", revision=mark, sha256=mark)
    if not call.doc(source["id"]):
        call.data["sources"].append(source)
    return dict(copied, id=key, kind="book", name=name, range=amount, asked=found["asked"], proposed_by=call.mine(),
                source=dict(id=source["id"], revision=mark, page=", ".join(found["rows"])))


def _copied(book, found):
    """What a rate row keeps of a book cost, beside its amount."""
    root = book[0]["rows"][found["rows"][0]]
    return dict(unit=found["unit"], place=root["place"], date=root["date"], source_text=root["source_text"],
                includes=sorted({*root["includes"], *found["added"]}), paid_use=found["paid_use"],
                sector_unconfirmed=found["status"] == "needs_confirmation",
                union_unknown="union_status_unknown" in found["warnings"])


def _codes():
    return json.loads(CODES.read_text("utf-8"))["items"]


def look_up(entries, owner, name=None, **given):
    """Show what a match or a book rate can name. It reads the files as they are now."""
    found = (_standard if given["in"] == "standard_items" else _in_book)(entries[-1]["data"], owner, name)
    return dict(ok=True, job=entries[-1]["data"]["job"], found=found, **given)


def _standard(_, owner, name):
    found = [{key: row[key] for key in ("code", "words", "unit", "how")} for row in _codes()
             if name in (None, row["code"])]
    if not found:
        raise Refusal("unknown_standard_item", f"{name} is not a code in rules/standard_items.json.")
    return found


def _in_book(data, owner, name):
    if not owner["book"]:
        raise Refusal("no_book", "The owner's settings name no book.")
    try:
        book = _open_book(owner["book"])
    except (OSError, ValueError, TypeError) as exc:
        raise Refusal("book_faulty", f"The book won't load: {exc}") from None
    if name is None:
        return [dict(name=key, unit=unit) for key, unit in sorted(book[1].units().items())]
    found, reason = _ask(book, name, data["settings"])
    if not found:
        raise Refusal("book_" + reason, f"The book gives no cost for {name}: {reason}.")
    amount = decimal_text(found["unit_cost"])
    if len(amount.partition(".")[2]) > 12:
        raise Refusal("rate_too_long", f"The book's cost of {name} needs more than 12 decimals.")
    copied = _copied(book, found)
    del copied["source_text"]
    return [dict(copied, name=name, unit_cost=amount, rows=found["rows"])]


def propose_match(call):
    key = call.inputs["item"]
    name, item = "match/" + key, call.item(key)
    call.expect(name)
    if "dropped" in call.inputs:
        del item["match"]
        return [name]
    code = call.inputs["standard_item"]
    if item:
        item["match"] = call.row("why", scope=code, model=call.model)
    touched = call.changed(name)
    if not item or is_sum(item):
        raise Refusal("unknown_item", f"Item {key} is not a pay item on the form.")
    units = {row["code"]: row["unit"] for row in _codes()}
    if code not in units:
        raise Refusal("unknown_standard_item", f"{code} is not a code in rules/standard_items.json.")
    unit = "lump sum" if item["lump_sum"] else item["unit"]
    if not _same_unit(unit, units[code]):
        raise Refusal("unit_mismatch", f"Item {key} is per {figure(unit)}, and {code} is per {units[code]}.")
    return touched


def save_answer(call):
    given = call.inputs
    if len(given["words"]) > 4000:
        raise Refusal("text_too_long", "words may hold 4,000 characters.")
    asked = entry(call.entries, given["asked_version"])["data"]
    said, made = date.fromisoformat(given["said_on"]), datetime.fromisoformat(asked["change"]["at"])
    if not call.local(made).date() <= said <= call.local(call.clock).date():
        raise Refusal("impossible_date", "said_on is after today, or before the day asked_version was made.")
    marks, questions = _asked(call, asked)
    _unchanged(call, asked, marks)
    about = [*given["rows"], *("quote/" + key for key in given.get("quotes", [])),
             *(["conditions"] if "closes_at" in given and _later(call.before, dict(settings=given)) else [])]
    mine = [name for name in about
            if rows(call.before).get(name, {}).get("proposed_by", {}).get("agent") == call.agent]
    if mine and call.owner["own_answers"] == "refuse":
        raise Refusal("own_proposal", f"{call.agent} wrote {mine[0]}, so another agent must save its answer.")
    key = f"answer-{len(call.data['answers']) + 1}"
    call.data["sources"].append(dict(id=key, kind="owner_answer", revision="1", text=given["words"],
                                     sha256=digest(given["words"].encode("utf-8"))))
    call.data["answers"].append(dict(
        call.given(*(name.rstrip("?") for name in shape.ANSWER)), id=key,
        fingerprints=marks, questions=questions, source=dict(id=key, revision="1", page=given["where"]),
        proposed_by=call.mine()))
    return ["answer/" + key]


def _asked(call, asked):
    """Return the fingerprint of each thing the owner was asked about, and the questions as they were put."""
    given, seen = call.inputs, Version(asked)
    try:
        reply, worked = priced(call.entries, given["asked_version"], call.owner)
    except Refusal:
        raise Refusal("not_asked", f"Version {given['asked_version']} has no price, so nothing in it was asked."
                      ) from None
    marks, questions = {}, []
    for name in given["rows"]:
        if name == "seal" and reply["seal_question"] is not None:
            marks[name] = seal_fingerprint(reply, worked)
            questions.append(reply["seal_question"])
        elif name in seen.states:
            marks[name] = fingerprint(asked, name, seen.rows[name])
            questions.append(seen.question(name, call.owner))
        else:
            raise Refusal("not_asked", f"{name} was not a question in version {given['asked_version']}.")
    if "closes_at" in given:
        questions.append(f"Closing time: {asked['settings']['closes_at'] or 'none'}, changed to "
                         f"{given['closes_at'] or 'none'}.")
    for key in given.get("quotes", []):
        quote = seen.quotes.get(key)
        if not quote or quote["from"] != "client" or seen.problems[key] is not None:
            raise Refusal("not_asked", f"{key} was not a usable client's price in version {given['asked_version']}.")
        marks["quote/" + key] = fingerprint(asked, "quote/" + key, quote)
        questions.append(f"quote/{key}: {quote['name']} gave ${figure(quote['range'])} per {quote['unit']} on "
                         f"{quote['given_on']} for {quote['scope']}.")
    return marks, questions


def _unchanged(call, asked, marks):
    found = rows(call.before)
    for name, mark in marks.items():
        if name == "seal":
            try:
                current = seal_fingerprint(*priced(call.entries, call.version, call.owner))
            except Refusal:
                current = None
        else:
            current = name in found and fingerprint(call.before, name, found[name])
        if current != mark:
            raise Refusal("row_changed_since_asked", f"{name} is not what the owner was asked about. Ask again.")
    if "closes_at" in call.inputs and moment(asked["settings"]["closes_at"]) != moment(
            call.before["settings"]["closes_at"]):
        raise Refusal("row_changed_since_asked", "The closing time has changed since the owner was asked. Ask again.")


def seal(call):
    reply, worked = fresh_price(call.entries, call.version, call.data, call.owner)
    closes = reply["closes_at"]
    if closes is not None and call.clock >= moment(closes):
        raise Refusal("tender_closed", f"The tender closed at {closes}.")
    if reply["blocks_seal"]:
        raise Refusal(reply["blocks_seal"][0], _WHY_BLOCKED[reply["blocks_seal"][0]])
    mark, past = seal_fingerprint(reply, worked), [row["data"]["seal"] for row in call.entries if row["data"]["seal"]]
    used = {old["answer"] for old in past}
    said = [row for row in call.data["answers"] if "seal" in row["rows"]][-1:]
    answer = next((row for row in said if row["fingerprints"]["seal"] == mark and row["id"] not in used), None)
    read_as = answer and answer["read_as"]
    if call.level == "close" and read_as != "yes" and any(
            row["type"] == "loss_acknowledgement" for row in reply["signoffs"]):
        raise Refusal("owner_must_sign", "A line is below cost, so only the owner's yes to seal can close this.")
    if read_as == "no" or call.level == "seal" and read_as != "yes":
        raise Refusal("no_seal_answer", "The owner has not said yes to seal_question as it stands now.")
    call.data["seal"] = dict(
        number=len(past) + 1, sealed_at=call.stamp(), closes_at=closes, priced_version=call.version, fingerprint=mark,
        answer=answer["id"] if read_as == "yes" else None, price=reply, calculator_input=worked,
        input_digest=digest(worked))
    return ["seal"]


_WHY_BLOCKED = dict(
    held_lines="Something is held. See held in the price.",
    same_cost_twice="One cost may be in a pay item and in a shared cost. See the warnings.",
    rate_rights_unknown="Nobody knows whether a rate in use may be used on a paid job. See the warnings.",
    row_refused="The owner said no to a row. Propose it again.",
    rows_not_answered="The owner has rows still to answer. See to_ask.")


# The one table. The command line and the MCP server both read it.

class Command(NamedTuple):
    level: str
    run: Callable
    ways: tuple               # every set of fields it takes
    about: str
    choose: Callable = None   # choose(inputs) gives the set for this call, where there are several
    agrees: tuple = ()        # the kinds of row that agrees_with may name

    @property
    def writes(self):
        return self.level != "read"


COMMANDS = {
    "set_conditions": Command("propose", set_conditions, (shape.CONDITIONS,),
                              "Set the whole set of conditions of a job. base_version 0 makes the job."),
    "add_fact": Command("propose", add_fact, shape.FACT_WAYS,
                        "Save a fact, or agree with one that another model read. A fact moves no money.",
                        shape.choose_fact, ("fact",)),
    "add_quantity": Command("propose", add_quantity, shape.QUANTITY_WAYS,
                            "Save a pay item as the buyer printed it (form), the work we measured (ours) or a sum "
                            "the buyer set (buyer_sum).", shape.choose_quantity, ("quantity", "item")),
    "add_quote": Command("propose", add_quote, shape.QUOTE_WAYS,
                         "Save a price that a supplier or the client gave us. A part uses it later.",
                         shape.choose_quote),
    "propose_rate": Command("propose", propose_rate, shape.RATE_WAYS,
                            "Propose how one pay item (item) or one shared cost (shared) is built up from parts. "
                            "The calculator works out the rate. No total is an input.",
                            shape.choose_rate, ("rate", "shared")),
    "propose_match": Command("propose", propose_match, shape.MATCH_WAYS,
                             "Say that a pay item is the same work as one standard item. It moves no money.",
                             shape.choose_match, ("match",)),
    "price": Command("read", price, (shape.PRICE,),
                     "Price a version: each line, the totals, what is held, what to ask the owner and what blocks "
                     "the seal."),
    "compare": Command("read", compare, (shape.COMPARE,),
                       "Show what changed between two versions, in rows and in dollars."),
    "show": Command("read", show, (shape.SHOW,),
                    "Show the rows, rates and changes of a version, or only those behind one item."),
    "look_up": Command("read", look_up, (shape.LOOK_UP,),
                       "List the standard item codes or the book's names, or show what one book cost covers before "
                       "it is used."),
    "save_answer": Command("answer", save_answer, (shape.ANSWER,),
                           "Save what the owner said, in their own words, about the rows it lists."),
    "seal": Command("seal", seal, ({},),
                    "Close the job inside FreeBid at its price now. It sends nothing to anyone."),
}


def _fields(call):
    command, inputs = call.command, call.inputs
    if command.agrees and "agrees_with" in inputs:
        own = shape.AGREE
    else:
        own = command.choose(inputs) if command.choose else command.ways[0]
    return {**(shape.WRITES if command.writes else shape.COMMON), **own}


def _check_sources(call, known):
    """Check each cited source against the record, and against the others in this call."""
    for source, path in call.notes.sources:
        key = source["id"]
        doc = known.get(key)
        if doc is None and key.startswith(("book-", "answer-")):
            call.notes.add("bad_id", path, f"{key} is an ID that only the program makes")
            continue
        doc = doc or next((row for row, _ in call.notes.sources if row["id"] == key and _is_whole(row)), None)
        if doc is None:
            call.notes.add("missing_field", path, f"{key} is new, so it needs kind, revision and either text or sha256")
            continue
        mark = doc.get("sha256") or _print_of(doc)
        pairs = ((mark, _print_of(source)), (mark, source.get("sha256")),
                 *((doc.get(name), source.get(name)) for name in ("kind", "revision")))
        if source is not doc and any(new is not None and new != old for old, new in pairs):
            call.notes.add("source_id_used", path, f"{key} already means another document or revision")


def _check_inputs(call):
    """Read the job, and make every shared check up to head_mismatch."""
    inputs, notes, broken = call.inputs, call.notes, None
    if type(inputs) is not dict:
        raise Refusal("bad_value", "The inputs must be one JSON object.")
    if type(inputs.get("job")) is str and shape.is_job(inputs["job"]):
        try:
            call.entries = _load(call.owner, inputs["job"])
        except Refusal as found:
            broken = found
    shape.floats(inputs, "", notes)
    shape.check_fields(_fields(call), inputs, "", notes)
    if not broken:
        _check_sources(call, {doc["id"]: doc for doc in call.entries[-1]["data"]["sources"]} if call.entries else {})
    notes.refuse(shape.SHAPE)
    if LEVELS.index(call.level) < LEVELS.index(call.command.level):
        raise Refusal("not_allowed", f"{call.name} needs level {call.command.level}, and {call.agent} has "
                      f"{call.level}.")
    if broken:
        raise broken
    if not call.entries and not (call.name == "set_conditions" and inputs["base_version"] == 0):
        raise Refusal("no_such_job", f"There is no job {inputs['job']}. set_conditions with base_version 0 makes it.")


def _request(call):
    return digest(dict(command=call.name, inputs={k: v for k, v in call.inputs.items() if k != "base_version"}))


def _repeated(call):
    """Return the first answer again if this agent already sent this very request."""
    for saved in call.entries:
        change = saved["data"]["change"]
        if (change["agent"], change["request_id"]) == (call.agent, call.inputs["request_id"]):
            if change["request"] != _request(call):
                raise Refusal("request_id_used", "This request_id was used with other inputs. Make a new one.")
            return dict(_written(saved, call.entries[saved["version"] - 2]["data"] if saved["version"] > 1 else None),
                        repeated=True)
    return None


def _written(saved, before):
    """The reply to a write. before is the record as it was, or None for a new job."""
    data, change, state = saved["data"], saved["data"]["change"], states(saved["data"])
    return dict(ok=True, command=change["command"], job=data["job"], version=saved["version"], digest=saved["digest"],
                rows=[dict(row=name, state=state.get(name)) for name in change["rows"]], warnings=change["warnings"],
                stale=[name for name in stale(data) if not before or name not in stale(before)])


def _check_version(call):
    reopened = call.owner["reopen"].get(call.inputs["job"], [])
    if call.entries and call.entries[-1]["data"]["seal"] and call.version not in reopened:
        raise Refusal("sealed", "The job is sealed. Only the owner can reopen it, in their settings.")
    base = call.inputs["base_version"]
    if base != call.version:
        moved = {name for saved in call.entries[max(base, 0):] for name in saved["data"]["change"]["rows"]}
        raise Refusal("version_moved", f"The job is at version {call.version}, and not {base}. Look, then send "
                      "it again.", changed_rows=sorted(moved))


def _write(call):
    job = call.inputs["job"]
    call.before = call.entries[-1]["data"] if call.entries else draft_v2(job, call.inputs["scope_revision"])
    call.data = dict(deepcopy(call.before), seal=None)
    try:
        touched = _agree(call) if "agrees_with" in call.inputs else call.command.run(call)
        validate(job, call.data)
        warnings = call.data["seal"]["price"]["warnings"] if call.data["seal"] else Version(call.data).warnings()
        call.data["change"] = dict(
            call.mine(), level=call.level, command=call.name, request_id=call.inputs["request_id"],
            request=_request(call), rows=touched, warnings=warnings, **call.given("dropped"))
        head = _save(call.owner, job, call.entries, call.data)
    except Refusal:
        raise
    except ValueError as exc:
        raise Refusal(str(exc), f"The record or the calculator refuses this: {exc}.") from None
    return _written(dict(head._asdict(), data=call.data), call.before)


def _answer(call):
    if call.command.writes:
        repeated = _repeated(call)
        if repeated:
            return repeated
        _check_version(call)
    call.notes.refuse(shape.VALUES)
    if call.command.writes:
        return _write(call)
    return call.command.run(call.entries, call.owner, **{k: v for k, v in call.inputs.items() if k != "job"})


def run(agent, command, inputs, owner=None, clock=None):
    """Answer one call. owner is the path of the owner's file. clock is for tests and gives an aware time."""
    version = None
    try:
        with _locked(owner) as settings:
            if agent not in settings["agents"]:
                raise Refusal("unknown_agent", f"{agent} is not in the owner's settings.")
            if command not in COMMANDS:
                raise Refusal("unknown_command", f"There is no command {command}. There are: {', '.join(COMMANDS)}.")
            call = Call(settings, agent, command, inputs, (clock or now)())
            _check_inputs(call)
            version = call.version or None
            return _answer(call)
    except Refusal as no:
        return dict(ok=False, command=command, reason=no.reason, detail=no.detail, version=version, **no.more)
    except Exception as exc:  # The outer edge. No input may end the program or print a traceback.
        print(f"freebid: {type(exc).__name__}: {exc}", file=sys.stderr)
        return dict(ok=False, command=command, reason="program_fault", version=version,
                    detail="The program failed on this call. Send it again with the same request_id.")


def parse(raw):
    """Read JSON. A number with a point stays a number, so that the checks can refuse it by name."""
    return decode(raw, legacy=True)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m freebid.commands", description="Run one FreeBid command.")
    parser.add_argument("--as", dest="agent", required=True, help="the agent's name in the owner's file")
    parser.add_argument("command", help=", ".join(COMMANDS))
    chosen = parser.parse_args(argv)
    try:
        inputs = parse(sys.stdin.buffer.read())
    except ValueError:
        inputs = None
    reply = run(chosen.agent, chosen.command, inputs, os.environ.get("FREEBID_OWNER"))
    print(json.dumps(reply))
    return 0 if reply["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
