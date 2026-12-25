"""Compare a price sealed before a tender closed with the result posted afterwards.

Every function here works only on what it is given, the clock included. Nothing reads a
file, a page or a log, and nothing is saved. A refusal comes back as the agent commands
give theirs: ok, command, reason and detail. Input of the wrong shape raises an error.

An entry is one sealed price: its card, card_sha256 (the fingerprint of the card as
canonical JSON) and its receipt, or None. A receipt is a comment that an outside service
dated: body, created_at and updated_at.
"""

import re
from datetime import date, datetime, timedelta
from fractions import Fraction
from functools import wraps
from zoneinfo import ZoneInfo

from .codec import digest, require
from .resources import number
from .view import Refusal, moment

FIRM = "No client, cold test"
TYPES = ("water, sewer and street", "roads and lots", "wharves and other marine", "dredging",
         "culverts and short bridges", "steel and other bridges", "other civil")
SETS = ("sealed", "december", "old_federal", "january")
# The figure a set is scored on. The other two sets bring misses that were worked out elsewhere.
FIGURE = {"sealed": "forecast", "december": "likely"}
# The sites with a reader: the province the work is in, and the zone its notices are printed in.
SITES = {"ns-portal": ("NS", "America/Halifax")}
TAX = {"NS": "0.14", "NB": "0.15", "PE": "0.15", "NL": "0.15"}
NS_TAX_FELL, TAX_BEFORE = date(2025, 4, 1), "0.15"
# The look states that can settle a tender. Any other state means no result yet.
SETTLED = ("bids_only", "awarded", "award_only", "several_awards", "cancelled")
CLOCKS_APART = timedelta(minutes=5)
NOTICE_AGE = timedelta(hours=24)
OVERDUE = timedelta(days=120)
POSTED = re.compile(r"\$?\s*((?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?)")
CONTACT = re.compile(r"^\s*(?:contact|phone|telephone|tel|fax|e-?mail)\b|\S@\S"
                     r"|\(?\b[0-9]{3}\)?[-. ][0-9]{3}[-. ][0-9]{4}\b", re.IGNORECASE)


def _answers(command):
    """Give a refusal back as a reply instead of an error."""
    def wrap(work):
        @wraps(work)
        def call(*args, **more):
            try:
                return work(*args, **more)
            except Refusal as no:
                return dict(ok=False, command=command, reason=no.reason, detail=no.detail)
        return call
    return wrap


# Numbers and words.

def _shown(value, places=3):
    """Round an exact number for show. A half goes away from zero."""
    whole = int(abs(value) * 10 ** places + Fraction(1, 2))
    digits = str(whole).rjust(places + 1, "0")
    return ("-" if value < 0 and whole else "") + digits[:-places] + "." + digits[-places:]


def _exact(value):
    return f"{value.numerator}/{value.denominator}"


def _both(name, value, places=3):
    """One number twice: rounded for show, and exact."""
    blank = value is None
    return {name: None if blank else _shown(value, places), name + "_exact": None if blank else _exact(value)}


def _saved(text):
    """Read a saved miss, written as a fraction or a decimal."""
    require(isinstance(text, str), "a saved miss must be text")
    return Fraction(text)


def _name(text):
    return " ".join(text.split()).casefold()


def _printed(text):
    """Read a printed closing time such as 20 Mar 2031 2:00 pm. None if it is written another way."""
    try:
        return datetime.strptime(text.strip().removesuffix("Atlantic Time").strip(), "%d %b %Y %I:%M %p")
    except (AttributeError, ValueError):
        return None


# The seal card.

def _right_closing(closing):
    """True when closes_at is the printed time, with the offset its zone has at that moment."""
    try:
        closes = moment(closing["closes_at"])
        local = closes.astimezone(ZoneInfo(closing["zone"]))
    except (KeyError, TypeError, ValueError):  # ZoneInfo gives a KeyError for a zone it doesn't know.
        return False
    return (closes.utcoffset() == local.utcoffset()
            and local.replace(tzinfo=None) == _printed(closing["printed"]))


def _read_addendum(row, files):
    effect = row.get("effect") or ""
    return row.get("sha256") in files and (
        effect == "priced" or effect.startswith("none: ") and bool(effect.removeprefix("none: ").strip()))


@_answers("seal-card")
def check_card(card, job, now, run_states, first_leak_check, existing_cards=()):
    """Make every check on a new card that needs no network and no file, in the contract's order.

    job says how the job stands: paid, firm, has_client_quote, and writer_threads, the threads that
    wrote a row. run_states maps each run to whether it has ended. Asking again about the same card is allowed."""
    if job["paid"]:
        raise Refusal("not_a_cold_tender", "Job is marked paid.")
    if job["firm"] != FIRM:
        raise Refusal("not_a_cold_tender", f"Firm must be '{FIRM}', got '{job['firm']}'.")
    if job["has_client_quote"]:
        raise Refusal("not_a_cold_tender", "Job uses a client's number.")

    closing = card["closing"]
    if closing["closes_at"] is None or not (closing["printed"] or "").strip():
        raise Refusal("no_closing_time", "Closing time or printed closing text is missing.")
    if not _right_closing(closing):
        raise Refusal("wrong_offset", "Closing offset does not match the IANA zone on that date or does not "
                      "match the printed time.")
    if now >= moment(closing["closes_at"]):
        raise Refusal("tender_closed", "Clock is at or past the tender closing time.")

    checked = moment(card["addenda"]["checked_at"])
    if checked is None or now - checked > NOTICE_AGE:
        raise Refusal("addenda_not_checked", "Notice was last checked more than 24 hours ago.")
    files = {doc["sha256"] for doc in card["documents"] if doc["kind"] == "addendum" and doc["sha256"]}
    for row in card["addenda"]["list"]:
        if not _read_addendum(row, files):
            raise Refusal("addendum_not_read",
                          f"Addendum {row['number']} lacks a file in documents, sha256, or valid effect.")

    if card["type"] not in TYPES:
        raise Refusal("unknown_type", f"Job type '{card['type']}' is not on the allowed list.")
    setting = card["figures"].get("forecast_setting") or {}
    if not (setting.get("dated") and setting.get("sha256")):
        raise Refusal("no_forecast_setting", "Dated low-bid forecast setting and fingerprint are required.")
    if not (card.get("allowed") or {}).get("sha256"):
        raise Refusal("no_allowed_list", "Allowed-tools list fingerprint is required.")

    listed = {run["thread_id"] for run in card["runs"] if run["run_ids"]}
    for thread in job["writer_threads"]:
        if thread not in listed:
            raise Refusal("run_not_listed", f"Writer thread '{thread}' is missing from card runs.")
    run_ids = _run_ids(card)
    for run in run_ids:
        if not run_states.get(run, {}).get("ended"):
            raise Refusal("run_not_ended", f"Run '{run}' has not ended.")
    copied = {log["run_id"] for log in card["logs"] if log["sha256"] and log["events"]}
    for run in run_ids:
        if run not in copied:
            raise Refusal("log_not_copied", f"Log for run '{run}' is missing or empty.")
    if first_leak_check == "leak":
        raise Refusal("leak_found", "First leak check reported a leak.")

    mark = digest(card)
    for old in existing_cards:
        if (old["job"], old["seal_number"]) == (card["job"], card["seal_number"]) and digest(old) != mark:
            raise Refusal("card_exists", "A different card already exists for this job and seal number.")
    return dict(ok=True, command="seal-card", card_sha256=mark, first_leak_check=first_leak_check)


def _run_ids(card):
    return [run_id for run in card["runs"] for run_id in run["run_ids"]]


# The receipt, and which seal counts.

def _unproved(sha256, receipt):
    """Say why a receipt doesn't prove that this fingerprint existed when it was made, or None."""
    if receipt is None:
        return "No receipt present."
    if receipt["body"] != sha256:
        return "Receipt comment body does not match the card SHA-256 exactly."
    if moment(receipt["updated_at"]) != moment(receipt["created_at"]):
        return "Receipt comment was edited after creation."
    return None


@_answers("receipt")
def check_receipt(card_sha256, made_at, receipt):
    """Say whether a card's receipt counts. Whether it came before closing is for score to say."""
    why = _unproved(card_sha256, receipt)
    if why:
        raise Refusal("no_receipt", why)
    if abs(moment(receipt["created_at"]) - moment(made_at)) > CLOCKS_APART:
        raise Refusal("clock_wrong", "Receipt timestamp and card made_at differ by more than five minutes.")
    return dict(ok=True, created_at=receipt["created_at"])


def _sealed_when(entry):
    """The outside service's time if it gave one, even on a receipt that doesn't count. Otherwise our own."""
    receipt, card = entry["receipt"], entry["card"]
    return moment(receipt["created_at"] if receipt else card["made_at"]), card["seal_number"]


def counted_card(tender, entries):
    """Name the one card that counts for a tender: the newest, whether or not it can be scored."""
    own = [entry for entry in entries if entry["card"]["tender"]["id"] == tender]
    newest = max(own, key=_sealed_when, default=None)
    return dict(ok=True, tender=tender, counted_card_sha256=newest and newest["card_sha256"],
                counted_seal_number=newest and newest["card"]["seal_number"],
                ignored_other_tender_cards=[entry["card_sha256"] for entry in entries if entry not in own])


# A look at the posted result.

def _posted(text):
    """Read a posted amount as plain decimal text. A blank or a zero is None: nobody works for nothing."""
    text = (text or "").strip()
    if not text:
        return None
    found = POSTED.fullmatch(text)
    require(found, "unreadable amount")
    amount = found[1].replace(",", "")
    return amount if number(amount) else None


def _rows(table, *keys):
    """Keep the named columns of each row, so that a contact never comes along."""
    return [dict({key: row[key] for key in keys if key in row}, amount=_posted(row.get("amount") or row.get("printed")))
            for row in table]


def _listed(award):
    return award if isinstance(award, list) else [award] if award else []


def _agree(award, other):
    """Say whether two sources give the same award, or None when either gives none."""
    sides = [sorted((_name(row["supplier"]), number(row["amount"]) if row["amount"] else 0) for row in _listed(side))
             for side in (award, other)]
    return sides[0] == sides[1] if all(sides) else None


@_answers("look-up")
def look(tender, site, closes_at, now, page, second_source=None):
    """Turn one reading of a tender's own page into a look.

    page holds what the reader found under the page's own headings: page_tender_id, status_printed,
    closing_printed, addenda, bid_table, award, tax_words and raw_text. The reader sets layout_broken
    when a heading isn't where it should be, and fetch_error when the page didn't open.

    closes_at is the closing time known before this reading. If the page prints a later one that hasn't come
    yet, the look is waiting: it gives the new closing time and takes no amount from the page."""
    if now < moment(closes_at):
        raise Refusal("not_closed_yet", "Closing time has not passed.")
    second = second_source and dict(second_source, agrees=None)
    found = dict(ok=True, tender=tender, site=site, bids=None, bidder_count=None, award=None, overdue=False,
                 second_source=second)
    if site not in SITES:
        return dict(found, state="no_reader")
    if page is None or page.get("fetch_error") or not (page.get("raw_text") or "").strip():
        return dict(found, state="page_not_read")
    shown = page.get("page_tender_id")
    if shown and shown != tender:
        raise Refusal("wrong_tender", f"Page Tender ID '{shown}' does not match '{tender}'.")
    text = "\n".join(line for line in page["raw_text"].splitlines() if not CONTACT.search(line))
    found.update(page_text=text, page_sha256=digest(text.encode("utf-8")))

    status, closes = page.get("status_printed"), _printed(page.get("closing_printed"))
    cancelled = "cancel" in (status or "").casefold()
    if not shown or page.get("layout_broken") or not cancelled and (closes is None or page.get("addenda") is None):
        return dict(found, state="page_changed")
    closes = closes and closes.replace(tzinfo=ZoneInfo(SITES[site][1]))
    read = dict(found, status_printed=status, closing_printed=page.get("closing_printed"),
                closes_at=closes and closes.isoformat(), addenda=page.get("addenda"), tax_words=page.get("tax_words"))
    if not cancelled and now < closes:
        return dict(read, state="waiting")
    try:
        bids = _rows(page.get("bid_table") or [], "bidder", "printed", "currency", "notes", "status", "whole_job")
        awards = _rows(_listed(page.get("award")), "supplier", "printed", "currency", "date", "details")
    except ValueError:  # An amount that can't be read may be the low bid, so take none of them.
        return dict(found, state="page_changed")
    award = awards if len(awards) > 1 else awards[0] if awards else None
    if second:
        second["agrees"] = _agree(award, second["award"])

    if cancelled:
        state = "cancelled"
    elif second and second["agrees"] is False:
        state = "sources_differ"
    elif len(awards) > 1:
        state = "several_awards"
    elif awards:
        state = "awarded" if bids else "award_only"
    else:
        state = "bids_only" if bids else "waiting"
    return dict(
        read, state=state, award=award, bidder_count=len(bids) or None,
        bids=[dict(dict(notes="", whole_job=True), **row) for row in bids] or None,
        overdue=state == "waiting" and now - closes > OVERDUE)


# The miss.

def _usable(row):
    return row["amount"] is not None and number(row["amount"]) > 0 and row.get("currency", "CAD") == "CAD"


def _whole_bid(row):
    marks = f"{row.get('status')} {row.get('notes')}"
    return (_usable(row) and row.get("whole_job", True)
            and not re.search(r"\b(?:withdrawn|rejected)\b", marks, re.IGNORECASE))


def _their_amount(result):
    """Pick the amount to compare with: the low bid, or the award when no bid can be used."""
    bids, awards = [row for row in result["bids"] or [] if _whole_bid(row)], _listed(result["award"])
    if bids:
        lowest = min(number(row["amount"]) for row in bids)
        low = [row for row in bids if number(row["amount"]) == lowest]
        winners, bidders = {_name(row["supplier"]) for row in awards}, {_name(row["bidder"]) for row in low}
        return dict(compared_with="low_bid", amount=low[0]["amount"],
                    award_not_to_low_bid=bool(winners) and not winners & bidders)
    if len(awards) > 1:
        raise Refusal("nothing_to_compare", "Several awards with no whole-job bids.")
    if not awards or not _usable(awards[0]):
        raise Refusal("nothing_to_compare", "No bid and no award has an amount to compare with.")
    return dict(compared_with="award", amount=awards[0]["amount"], award_not_to_low_bid=False)


def _before_tax(amount, rate, stated_included, federal_award):
    """Return the basis, the amount before tax, and the amount if the other reading were right."""
    without = amount / (1 + Fraction(rate))
    if stated_included is not None:
        return "stated", without if stated_included else amount, None
    if without.denominator == 1:
        return "inferred", without, amount
    if federal_award and amount.denominator != 1:
        return "unclear", without, amount
    return "not_stated", amount, without


def _measured(figures, posted, province, closed_on, stated_included=None, federal_award=False, form_total=None):
    """Work out the misses of one price against one posted amount."""
    rate = TAX_BEFORE if province == "NS" and closed_on < NS_TAX_FELL else TAX[province]
    basis, amount, other = _before_tax(number(posted), rate, stated_included, federal_award)
    low, likely, high = map(number, figures)
    return dict(
        _both("amount_before_tax", amount, 2), amount_printed=posted, tax_basis=basis, tax_rate=rate,
        **_both("miss", likely / amount - 1), **_both("miss_other_reading", other and likely / other - 1),
        **_both("miss_form_total", form_total and number(form_total[1]) / amount - 1),
        in_range=low <= amount <= high)


def _compared(name, figures, result, province, closed_on, *, tax_included=None, federal=False, form_total=None):
    theirs = _their_amount(result)
    posted, words = theirs.pop("amount"), (result.get("tax_words") or "").strip()
    return dict(
        theirs, ok=True, set=name, figure=FIGURE[name],
        bidder_count=None if result["bids"] is None else len(result["bids"]),
        **_measured(figures, posted, province, closed_on, tax_included if words else None,
                    federal and theirs["compared_with"] == "award", form_total))


# Compare low, likely and high with a result, which holds bids, award and tax_words. tax_included says
# what the page's own words say about tax, and counts only if there are words.
compare = _answers("score")(_compared)


# The score of one sealed price.

def closing_time(card, look, notes=(), closes_at=None):
    """Return the closing time that counts: the one look gives or, without one, closes_at, the newest time
    printed on the page when it was read before. With neither, it is the card's, as the notes moved it.

    Bringing it nearer needs no proof, since that never helps a seal. Putting it off might rescue a late one,
    so that note must be receipted before the closing time it replaces."""
    read = (look or {}).get("closes_at") or closes_at
    if read:
        return moment(read)
    closing = moment(card["closing"]["closes_at"])
    for note in notes:
        if note["event"] == "closing_moved":
            new = moment(note["new"])
            if new < closing or _in_time(note, closing):
                closing = new
    return closing


def _missing_addenda(card, look, notes, closing):
    """Say why a card is out of date, or None. Only a note proved to be from before closing can clear an addendum."""
    priced = {row["number"] for row in card["addenda"]["list"]}
    if any(note["event"] == "addendum_not_priced" and note["new"] not in priced for note in notes):
        return "An addendum_not_priced note was recorded."
    cleared = {note["new"] for note in notes if note["event"] == "addendum_no_effect" and _in_time(note, closing)}
    missing = [key for key in look.get("addenda") or [] if key not in priced | cleared]
    return f"Addendum(s) {missing} not in card and not covered by a before-closing note." if missing else None


def _in_time(note, closing):
    """True when a note's own receipt proves that it was made before closing."""
    receipt = note["receipt"]
    said = {key: value for key, value in note.items() if key not in ("note_sha256", "receipt")}
    return not _unproved(digest(said), receipt) and moment(receipt["created_at"]) < closing


def _leak_answer(card, checks):
    """Return clean or read_and_cleared. Every run on the card needs one of the two."""
    answers = {row["status"] for row in checks}
    if "leak" in answers:
        raise Refusal("leak_found", "Leak check reported a leak.")
    for answer in sorted(answers - {"clean", "read_and_cleared"}):
        raise Refusal("log_not_read", f"Leak check reported {answer}.")
    runs = _run_ids(card)
    if not runs or set(runs) - {row["run_id"] for row in checks}:
        raise Refusal("log_not_read", "A run on the card has no leak check, or the card names no run.")
    return max(answers)  # read_and_cleared, if any run needed it.


@_answers("score")
def score(entry, entries, look, *, notes=(), leak_checks=(), scores=(), tax_included=None, closes_at=None):
    """Score one sealed price against the latest look, or say why it can't be scored.

    entries are all the cards for the tender, notes are its notes in order, and scores the ones saved
    before. An entry should also carry actual_file_sha256 and actual_digest, read afresh from the sealed
    version. Without them, a change to that version isn't noticed here. closes_at is for closing_time."""
    card, mark = entry["card"], entry["card_sha256"]
    tender = card["tender"]["id"]
    look = look if look and look.get("tender") == tender else {}
    if (digest(card), entry.get("actual_file_sha256", card["file_sha256"]), entry.get("actual_digest", card["digest"])
            ) != (mark, card["file_sha256"], card["digest"]):
        raise Refusal("card_changed", "Card, sealed file, or version digest does not match its fingerprint.")
    proof = check_receipt(mark, card["made_at"], entry["receipt"])
    if not proof["ok"]:
        raise Refusal("no_receipt", proof["detail"])
    closing = closing_time(card, look, notes, closes_at)
    if moment(proof["created_at"]) >= closing:
        raise Refusal("sealed_after_closing", "Receipt timestamp is at or after the notice's closing time.")
    if counted_card(tender, [entry, *entries])["counted_card_sha256"] != mark:
        raise Refusal("replaced", "A newer card for the same tender exists.")
    old = _missing_addenda(card, look, notes, closing)
    if old:
        raise Refusal("out_of_date", old)
    if any(note["event"] == "cancelled" and _in_time(note, closing) for note in notes):
        raise Refusal("nothing_to_compare", "Tender was cancelled before closing.")
    if not look:
        raise Refusal("no_result_yet", "There is no look at this tender yet.")
    if look["state"] not in SETTLED:
        raise Refusal("no_result_yet", f"Look state is '{look['state']}'.")
    if look["state"] == "cancelled":
        raise Refusal("nothing_to_compare", "Tender was cancelled.")

    province, zone = SITES[look["site"]]
    figures = card["figures"]
    found = _compared("sealed", figures["forecast"], look, province, closing.astimezone(ZoneInfo(zone)).date(),
                      tax_included=tax_included, form_total=figures["form_total"])
    leak = _leak_answer(card, leak_checks)
    if any((row["card_sha256"], row["look_sha256"]) == (mark, look["page_sha256"]) for row in scores):
        raise Refusal("already_scored", "This card and look were already scored.")
    for name in ("amount_before_tax_exact", "tax_rate", "miss_other_reading_exact", "miss_form_total_exact"):
        del found[name]  # Each follows from the card, the printed amount, its basis and miss_exact.
    low, likely, high = figures["forecast"]
    return dict(
        found, tender=tender, job=card["job"], seal_number=card["seal_number"], card_sha256=mark,
        look_sha256=look["page_sha256"], models=sorted({run["model"] for run in card["runs"]}), type=card["type"],
        award_rule=card["award_rule"], low=low, likely=likely, high=high, buyer_fixed=card["buyer_fixed"],
        leak_check=leak, superseded_by=None)


def supersede(previous, score_id, entry, entries, look, **facts):
    """Score a later look and mark the score before it. Both are given back, and neither is written over.

    A look with no result in it says nothing new, so the earlier score still stands. Nothing here shows
    what earlier looks read, so the caller has to pass closes_at, as for closing_time. If it doesn't, a look
    that gives no closing time falls back on the card and its notes, and that can retire a good score."""
    new = score(entry, entries, look, scores=[previous], **facts)
    if new["ok"]:
        found = (previous["compared_with"], new["compared_with"]) == ("award", "low_bid")
        old = dict(previous, superseded_by=score_id, superseded_reason="bid_table_found" if found else "look_changed")
        return dict(ok=True, previous_score=old, new_score=dict(new, score_id=score_id))
    if new["reason"] in ("no_result_yet", "already_scored"):
        old = dict(previous)
    elif new["reason"] == "nothing_to_compare" and (look or {}).get("state") == "cancelled":
        old = dict(previous, superseded_by="cancelled", superseded_reason="tender_cancelled")
    else:
        old = dict(previous, superseded_by=new["reason"], superseded_reason="no_longer_scored")
    return dict(ok=False, previous_score=old, new_result=new)


# The four sets, and what is counted in one of them.

def _one_set(name, rows, mixed="Rows from more than one set cannot be combined."):
    """Return the one set that a call is about. Two sets never share a number."""
    if name == "all":
        raise Refusal("mixed_sets", "Every score command takes exactly one set; 'all' is not allowed.")
    names = {row["set"] for row in rows} | ({name} - {None})
    if len(names) > 1:
        raise Refusal("mixed_sets", mixed)
    if not names or not names <= set(SETS):
        raise Refusal("bad_value", f"Name one set: {', '.join(SETS)}.")
    return names.pop()


def counts_toward_ten(name):
    """Say whether a set's scores count toward the ten sealed tenders wanted for each type of job."""
    require(name in SETS, "unknown set")
    return name == "sealed"


def _models(row):
    """The group a row belongs to: its sorted models or, in the December set, its method."""
    return sorted(set(row["models"] if "models" in row else [row["method"]]))


@_answers("middle")
def middle(name, rows, *, compared_with=None, type=None):
    """Find the middle size of miss in one group of scores, with one value for each tender.

    The counts beside it are by run. A score that a later one replaced is left out."""
    name = _one_set(name, rows)
    rows = [row for row in rows if not row.get("superseded_by") and compared_with in (None, row["compared_with"])
            and (type is None or row["type"] == type)]
    groups = {tuple(_models(row)) for row in rows}
    if len(groups) > 1:
        raise Refusal("mixed_models", "Misses from different model groups cannot share one middle.")
    misses = {}
    for row in rows:
        misses.setdefault(row["tender"], []).append(_saved(row["miss_exact"]))
    means = {tender: sum(found) / len(found) for tender, found in sorted(misses.items())}
    sizes = sorted(map(abs, means.values()))
    half = len(sizes) // 2
    centre = (sizes[half] + sizes[-half - 1]) / 2 if len(sizes) >= 3 else None
    return dict(
        ok=True, set=name, model_group=list(*groups), tender_count=len(means), run_count=len(rows),
        low_bid_count=sum(row["compared_with"] == "low_bid" for row in rows),
        low_count=sum(miss < 0 for found in misses.values() for miss in found),
        in_range_count=sum(row["in_range"] for row in rows),
        middle=None if centre is None else _shown(centre * 100, 1) + "%",
        middle_exact=None if centre is None else _exact(centre),
        tender_values=[dict(tender=tender, **_both("signed_mean", mean), **_both("abs_value", abs(mean)))
                       for tender, mean in means.items()])


@_answers("status")
def status(name, rows):
    """Count a set's tenders, and say nothing else about them.

    A row is one card or one score: its set, tender and outcome, which is open, scored or the reason it was
    refused. An older card is never scored or waiting, so those two outcomes speak for the whole tender."""
    name = _one_set(name, rows, "Status cannot mix rows from different sets.")
    tenders = {}
    for row in rows:
        outcome = "superseded" if row.get("superseded_by") else row["outcome"]
        tenders.setdefault(row["tender"], set()).add(outcome)
    scored = sum("scored" in found for found in tenders.values())
    waiting = sum("scored" not in found and bool(found & {"open", "no_result_yet"}) for found in tenders.values())
    return dict(ok=True, set=name, sealed=len(tenders), waiting=waiting, scored=scored,
                not_scored=len(tenders) - waiting - scored)
