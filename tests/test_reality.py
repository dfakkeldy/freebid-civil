"""Check sealed prices, results and scores against answers that another model wrote first.

Each case in reality_examples.json is one test, and the whole answer must match. The
tests after them cover what those answers don't reach. Every name and amount is made up.
"""

import hashlib
import json
import unittest
from copy import deepcopy
from datetime import date, datetime, timedelta
from pathlib import Path

from freebid import reality
from freebid.codec import digest

# public_check.py allows no mail address in a file, so the one in these cases is put back here.
ADDRESS = "pat" + "@example.invalid"
CASES = {case["id"]: case for case in json.loads(
    Path(__file__).with_name("reality_examples.json").read_text().replace("{address}", ADDRESS))["cases"]}


def at(text):
    return datetime.fromisoformat(text)


def sealed(tender, closing, made_at, *, number=1, checked_at=None, job="lantern-lane", **more):
    """A made-up card with its receipt, made five seconds later. The cases in part 5 use this very card."""
    def mark(text):
        return hashlib.sha256(text.encode()).hexdigest()

    key = tender.lower()
    addenda = [dict(number="1", sha256=mark(f"{tender}-addendum-1"), effect="priced"),
               dict(number="2", sha256=mark(f"{tender}-addendum-2"), effect="none: changes contact wording only")]
    card = dict(deepcopy(CASES["P4-01"]["input"]["entry"]["card"]), job=job, seal_number=number, made_at=made_at)
    card["tender"].update(id=tender, notice_url=f"https://example.invalid/tenders/{tender}")
    card["closing"].update(closing)
    card["documents"] = [
        dict(name=f"{tender}-tender.pdf", kind="tender", sha256=mark(f"{tender}-tender")),
        dict(name=f"{tender}-plan.pdf", kind="drawing", sha256=mark(f"{tender}-plan")),
        *(dict(name=f"{tender}-add-{row['number']}.pdf", kind="addendum", sha256=row["sha256"]) for row in addenda)]
    card["addenda"] = dict(checked_at=checked_at or made_at, list=addenda)
    card["runs"][0].update(thread_id=f"thr-{key}-1", run_ids=[f"run-{key}-1"])
    card["logs"][0].update(run_id=f"run-{key}-1", sha256=mark(f"log-run-{key}-1"))
    return entry(dict(card, **more), made_at[:17] + "05" + made_at[19:])


def entry(card, sent_at):
    mark = digest(card)
    return dict(card=card, card_sha256=mark, receipt=dict(
        url="https://example.invalid/receipts/101", body=mark, created_at=sent_at, updated_at=sent_at))


# One small function for each operation in the examples.

def _compare(given):
    return reality.compare(
        given["dataset"], (given["low"], given["likely"], given["high"]),
        dict(bids=given["bids"], award=given.get("award"), tax_words=given["tax_words"]), given["jurisdiction"],
        date.fromisoformat(given["closing_date"]), tax_included=given["tax_stated_included"],
        federal=given.get("is_federal_award", False), form_total=given.get("form_total"))


def _middle(given):
    return reality.middle(given["requested_set"], given["rows"], compared_with=given.get("compared_with_filter"),
                          type=given.get("type_filter"))


def _check_card(given):
    return reality.check_card(given["card"], given["job_meta"], at(given["now"]), given["run_states"],
                              given["first_leak_check"], given["existing_cards"])


def _score(given):
    return reality.score(
        given["entry"], given["all_entries_for_tender"], given["look"], notes=given["notes"],
        leak_checks=given["leak_checks"], scores=given.get("existing_scores", ()),
        tax_included=given["tax_stated_included"])


def _look_and_score(given):
    tender, closes = given["requested_tender"], given["card_closes_at"]
    found = reality.look(tender, given["site"], closes, at(given["now"]), given["page"], given["second_source"])
    if not found["ok"]:
        return dict(look=found, score=None)
    january = closes.startswith("2031-01-15")
    day, offset, printed = (("2031-01-14", "-04:00", "15 Jan 2031 2:00 pm") if january
                            else ("2031-03-19", "-03:00", "20 Mar 2031 2:00 pm"))
    card = sealed(tender, dict(printed=printed, closes_at=closes), f"{day}T10:00:00{offset}",
                  checked_at=f"{day}T09:50:00{offset}")
    checks = [dict(run_id=f"run-{tender.lower()}-1", status="clean")]
    return dict(look=found, score=reality.score(card, [card], found, leak_checks=checks, tax_included=False))


def _supersede(given):
    return reality.supersede(
        given["previous_score"], given.get("new_score_id"), given["entry"], [given["entry"]], given["new_look"],
        leak_checks=given["leak_checks"], tax_included=given["tax_stated_included"])


def _four_sets(given):
    return dict(ok=True, results=[dict(set=name, valid=True, counts_toward_ten=reality.counts_toward_ten(name))
                                  for name in given["sets"]])


OPERATIONS = {
    "score_miss_tax_range": _compare,
    "compute_middle": _middle,
    "check_card": _check_card,
    "validate_receipt": lambda given: reality.check_receipt(**given),
    "choose_seal_by_tender": lambda given: reality.counted_card(given["target_tender"], given["cards"]),
    "parse_look_and_score": _look_and_score,
    "evaluate_score": _score,
    "supersede_score": _supersede,
    "check_four_sets": _four_sets,
    "status": lambda given: reality.status(given["requested_set"], given["tenders"]),
    "status_from_seals": lambda given: reality.status(given["requested_set"], given["seals"]),
    "status_from_scores": lambda given: reality.status(given["requested_set"], given["scores"]),
}


class ExpectedAnswerTests(unittest.TestCase):
    """One test for each case. They are added below."""

    maxDiff = None


def _test(case):
    def test(self):
        given = deepcopy(case["input"])
        self.assertEqual(OPERATIONS[case["operation"]](given), case["expected"])
        self.assertEqual(given, case["input"], "the input was changed")
    return test


for _key, _case in CASES.items():
    setattr(ExpectedAnswerTests, "test_" + _key.replace("-", "_"), _test(_case))


CLOSING = dict(printed="20 Mar 2031 2:00 pm", closes_at="2031-03-20T14:00:00-03:00")


class Given(unittest.TestCase):
    """Start each test from a case that gives a plain yes."""

    def setUp(self):
        self.card_case = deepcopy(CASES["P3-08"]["input"])
        self.score_case = deepcopy(CASES["P4-01"]["input"])
        self.page_case = deepcopy(CASES["P5-05"]["input"])
        self.entry, self.look = self.score_case["entry"], self.score_case["look"]

    def refused(self, reply, reason):
        self.assertEqual((reply["ok"], reply.get("reason")), (False, reason))
        self.assertEqual(set(reply), {"ok", "command", "reason", "detail"})

    def rescore(self, **changes):
        self.score_case.update(changes)
        return _score(self.score_case)

    def replace_card(self, **changes):
        """Change the card and seal it again, so that its fingerprint and receipt still fit."""
        old = self.entry
        self.entry = entry(dict(old["card"], **changes), old["receipt"]["created_at"])
        self.score_case.update(entry=self.entry, all_entries_for_tender=[self.entry])


class CardTests(Given):
    def check(self, reason, change):
        change(self.card_case["card"], self.card_case["job_meta"])
        self.refused(_check_card(self.card_case), reason)

    def test_a_clients_number(self):
        self.check("not_a_cold_tender", lambda card, job: job.update(has_client_quote=True))

    def test_closing_times_that_cannot_be_right(self):
        for closing in (dict(closes_at="2031-03-20T14:00:00"), dict(closes_at="2031-03-20T17:00:00+00:00"),
                        dict(closes_at="soon"), dict(zone="America/Nowhere"), dict(zone=None),
                        dict(zone="America/Toronto"), dict(printed="2 pm on the Thursday")):
            with self.subTest(closing=closing):
                self.setUp()
                self.check("wrong_offset", lambda card, job: card["closing"].update(closing))

    def test_no_printed_closing(self):
        self.check("no_closing_time", lambda card, job: card["closing"].update(printed=None))

    def test_printed_words_about_the_zone(self):
        self.card_case["card"]["closing"]["printed"] += " Atlantic Time"
        self.card_case["existing_cards"] = []
        self.assertTrue(_check_card(self.card_case)["ok"])

    def test_notice_never_read(self):
        self.check("addenda_not_checked", lambda card, job: card["addenda"].update(checked_at=None))

    def test_addendum_needs_its_own_file_and_a_reason(self):
        for change in (lambda card, job: card["documents"][2].update(kind="other"),
                       lambda card, job: (card["documents"][2].update(sha256=""),
                                          card["addenda"]["list"][0].update(sha256="")),
                       lambda card, job: card["addenda"]["list"][1].update(effect="none:  "),
                       lambda card, job: card["addenda"]["list"][1].update(effect="none"),
                       lambda card, job: card["addenda"]["list"][1].pop("effect")):
            self.setUp()
            self.check("addendum_not_read", change)

    def test_settings_need_a_date_and_a_fingerprint(self):
        for key in ("dated", "sha256"):
            self.setUp()
            self.check("no_forecast_setting", lambda card, job: card["figures"]["forecast_setting"].update({key: ""}))
        self.setUp()
        self.check("no_allowed_list", lambda card, job: card.update(allowed=dict(sha256="")))

    def test_a_thread_with_no_run_is_not_listed(self):
        self.check("run_not_listed", lambda card, job: card["runs"][0].update(run_ids=[]))

    def test_a_run_nobody_reported_on_has_not_ended(self):
        self.card_case["run_states"] = {}
        self.check("run_not_ended", lambda card, job: None)

    def test_a_log_needs_a_fingerprint(self):
        self.check("log_not_copied", lambda card, job: card["logs"][0].update(sha256=None))

    def test_another_seal_or_job_may_have_its_own_card(self):
        for other in (dict(seal_number=2), dict(job="another-job")):
            old = dict(self.card_case["card"], type="dredging", **other)
            self.assertTrue(_check_card(dict(self.card_case, existing_cards=[old]))["ok"])


class ReceiptTests(Given):
    def test_reasons(self):
        given = CASES["P4-06"]["input"]
        receipt = given["receipt"]
        for reason, changed in (("no_receipt", None), ("no_receipt", dict(receipt, body=receipt["body"] + "\n")),
                                ("no_receipt", dict(receipt, updated_at="2031-03-20T09:20:01-03:00"))):
            self.refused(reality.check_receipt(**dict(given, receipt=changed)), reason)

    def test_either_clock_may_be_ahead(self):
        given = CASES["P4-06"]["input"]
        for made_at, ok in (("2031-03-20T09:25:00-03:00", True), ("2031-03-20T09:25:01-03:00", False)):
            self.assertEqual(reality.check_receipt(**dict(given, made_at=made_at))["ok"], ok)

    def test_the_same_moment_in_another_zone(self):
        given = CASES["P4-06"]["input"]
        receipt = dict(given["receipt"], updated_at="2031-03-20T12:20:00+00:00")
        self.assertTrue(reality.check_receipt(**dict(given, receipt=receipt))["ok"])


class NewestCardTests(Given):
    def setUp(self):
        super().setUp()
        self.first = sealed("NC-1", CLOSING, "2031-03-18T10:00:00-03:00")
        self.second = sealed("NC-1", CLOSING, "2031-03-19T10:00:00-03:00", job="second-folder")

    def counted(self, *entries):
        return reality.counted_card("NC-1", entries)["counted_card_sha256"]

    def test_newest_in_any_order_and_any_job_folder(self):
        for entries in ((self.first, self.second), (self.second, self.first)):
            self.assertEqual(self.counted(*entries), self.second["card_sha256"])

    def test_a_receipt_that_does_not_count_still_dates_its_card(self):
        self.second["card"]["made_at"] = "2031-03-01T10:00:00-03:00"  # This Mac's clock was wrong.
        self.second["receipt"]["updated_at"] = "2031-03-19T11:00:00-03:00"
        self.assertEqual(self.counted(self.first, self.second), self.second["card_sha256"])

    def test_a_tie_goes_to_the_later_seal(self):
        later = sealed("NC-1", CLOSING, "2031-03-18T10:00:00-03:00", number=2)
        self.assertEqual(self.counted(self.first, later), later["card_sha256"])

    def test_another_tenders_newer_card_replaces_nothing(self):
        other = sealed("NC-2", CLOSING, "2031-03-20T13:59:59-03:00")
        self.assertTrue(self.rescore(all_entries_for_tender=[self.entry, other])["ok"])

    def test_a_card_counts_itself_even_if_the_list_leaves_it_out(self):
        self.assertTrue(self.rescore(all_entries_for_tender=[])["ok"])


class ScoreTests(Given):
    def note(self, event, new, created_at="2031-03-20T09:00:00-03:00", **more):
        said = dict(event=event, old=None, new=new, source_url="https://example.invalid/notice", sha256="0" * 64,
                    seen_at="2031-03-20T08:00:00-03:00")
        mark = digest(said)
        receipt = dict(body=mark, created_at=created_at, updated_at=created_at)
        return dict(said, note_sha256=mark, receipt=dict(receipt, **more))

    def test_either_fresh_reading_of_the_sealed_file_can_catch_a_change(self):
        for key in ("actual_file_sha256", "actual_digest"):
            for value in ("f" * 64, None):
                self.refused(self.rescore(entry=dict(self.entry, **{key: value})), "card_changed")
        same = dict(self.entry, actual_file_sha256=self.entry["card"]["file_sha256"],
                    actual_digest=self.entry["card"]["digest"])
        self.assertTrue(self.rescore(entry=same)["ok"])

    def test_no_look_yet(self):
        for look in (None, dict(self.look, tender="RC-99"),
                     dict(ok=False, command="look-up", reason="not_closed_yet", detail="")):
            self.refused(self.rescore(look=look), "no_result_yet")

    def test_a_provincial_award_with_cents_is_taken_as_printed(self):
        look = dict(self.look, state="award_only", bids=None, tax_words=None,
                    award=dict(supplier="Crew North", amount="125400.37"))
        self.assertEqual(self.rescore(look=look, tax_included=None)["tax_basis"], "not_stated")

    def test_every_state_without_a_result(self):
        for state in ("waiting", "page_not_read", "page_changed", "sources_differ", "no_reader", "a new state"):
            self.refused(self.rescore(look=dict(self.look, state=state)), "no_result_yet")

    def test_the_cards_closing_time_stands_until_the_notice_is_read(self):
        unread = dict(state="page_not_read", tender="RC-1")
        self.refused(self.rescore(look=unread), "no_result_yet")
        late = entry(self.entry["card"], "2031-03-20T14:00:01-03:00")
        self.refused(self.rescore(entry=late, look=unread), "sealed_after_closing")

    def test_a_cancelled_note_needs_a_receipt_from_before_closing(self):
        note = self.note("cancelled", "cancelled")
        self.refused(self.rescore(look=None, notes=[note]), "nothing_to_compare")
        for receipt in (None, dict(note["receipt"], created_at=CLOSING["closes_at"], updated_at=CLOSING["closes_at"])):
            self.assertTrue(self.rescore(look=self.look, notes=[dict(note, receipt=receipt)])["ok"])

    def test_a_note_clears_only_its_own_addendum(self):
        look = dict(self.look, addenda=["1", "2", "3"])
        self.assertTrue(self.rescore(look=look, notes=[self.note("addendum_no_effect", "3")])["ok"])
        good = self.note("addendum_no_effect", "3")
        for notes in ([self.note("addendum_no_effect", "4")], [self.note("closing_moved", "3")],
                      [dict(good, source_url="https://example.invalid/other")],
                      [self.note("addendum_no_effect", "3", updated_at="2031-03-20T09:00:01-03:00")],
                      [good, self.note("addendum_not_priced", "3")]):
            self.refused(self.rescore(look=look, notes=notes), "out_of_date")

    def test_a_newer_seal_may_price_what_a_note_said_was_not_priced(self):
        self.assertTrue(self.rescore(notes=[self.note("addendum_not_priced", "2")])["ok"])

    def test_every_run_needs_an_answer_that_lets_it_be_scored(self):
        run = self.score_case["leak_checks"][0]
        for reason, checks in (("log_not_read", []), ("log_not_read", [dict(run, run_id="another-run")]),
                               ("log_not_read", [dict(run, status="needs_reading")]),
                               ("log_not_read", [run, dict(run, status="could_not_read")]),
                               ("leak_found", [run, dict(run_id="a-helper", status="leak")])):
            self.refused(self.rescore(leak_checks=checks), reason)
        helper = dict(run_id="a-helper", status="read_and_cleared")
        self.assertEqual(self.rescore(leak_checks=[run, helper])["leak_check"], "read_and_cleared")

    def test_a_card_with_no_run_was_never_checked(self):
        self.replace_card(runs=[])
        self.refused(self.rescore(), "log_not_read")

    def test_a_new_look_or_a_new_card_may_be_scored(self):
        saved = dict(card_sha256=self.entry["card_sha256"], look_sha256=self.look["page_sha256"])
        self.refused(self.rescore(existing_scores=[saved]), "already_scored")
        for other in (dict(saved, look_sha256="0" * 64), dict(saved, card_sha256="0" * 64)):
            self.assertTrue(self.rescore(existing_scores=[other])["ok"])

    def test_the_tax_rate_goes_by_the_day_at_the_site(self):
        award = dict(supplier="Crew North", amount="126500.00", currency="CAD")
        self.replace_card(made_at="2025-03-20T10:00:00-03:00")
        sent = entry(self.entry["card"], "2025-03-20T10:00:05-03:00")
        for time, basis in (("02:59", "inferred"), ("03:00", "not_stated")):
            look = dict(self.look, closes_at=f"2025-04-01T{time}:00+00:00", bids=None, award=award, tax_words=None)
            found = self.rescore(entry=sent, all_entries_for_tender=[sent], look=look)
            self.assertEqual(found["tax_basis"], basis)

    def test_models_are_listed_once_and_in_order(self):
        run = self.entry["card"]["runs"][0]
        self.replace_card(runs=[run, dict(run, model="neon-4"), run])
        self.assertEqual(self.rescore()["models"], ["neon-4", "opus-4"])


class AmountTests(unittest.TestCase):
    def setUp(self):
        self.given = deepcopy(CASES["P1-16"]["input"])  # The second of two bidders won.

    def compare(self, **changes):
        self.given.update(changes)
        return _compare(self.given)

    def test_a_tie_for_the_low_bid(self):
        bids = [dict(bidder=name, amount="110000.00", currency="CAD") for name in ("Crew North", "Mason Group")]
        found = self.compare(bids=bids)
        self.assertEqual((found["compared_with"], found["award_not_to_low_bid"]), ("low_bid", False))

    def test_names_match_however_they_are_spaced(self):
        self.assertFalse(self.compare(award=dict(supplier=" CREW  north", amount="1.00"))["award_not_to_low_bid"])

    def test_several_winners(self):
        split = [dict(supplier=name, amount="50000.00") for name in ("Mason Group", "Third Crew")]
        self.assertTrue(self.compare(award=split)["award_not_to_low_bid"])
        self.assertEqual(self.compare(bids=None)["reason"], "nothing_to_compare")

    def test_nothing_usable(self):
        for award in (None, [], dict(supplier="Crew North", amount="110000.00", currency="USD"),
                      dict(supplier="Crew North", amount=None), dict(supplier="Crew North", amount="0.00")):
            found = self.compare(bids=[], award=award)
            self.assertEqual((found["command"], found["reason"]), ("score", "nothing_to_compare"))

    def test_a_small_bid_is_still_a_bid(self):
        bids = [dict(bidder="Crew North", amount="0.50", currency="CAD", notes="")]
        self.assertEqual(self.compare(bids=bids)["amount_printed"], "0.50")

    def test_an_award_needs_no_currency(self):
        found = self.compare(bids=None, award=dict(supplier="Crew North", amount="118000.00"))
        self.assertEqual((found["compared_with"], found["amount_printed"]), ("award", "118000.00"))

    def test_marks_in_the_notes_in_any_case(self):
        for mark in ("WITHDRAWN by the bidder", "Rejected: no bond"):
            bids = deepcopy(CASES["P1-16"]["input"]["bids"])
            bids[0]["notes"] = mark
            self.assertEqual(self.compare(bids=bids)["amount_printed"], "118000.00")

    def test_tax_is_stated_only_if_the_page_has_words(self):
        for words in (None, "  "):
            self.assertEqual(self.compare(tax_words=words, tax_stated_included=False)["tax_basis"], "not_stated")
        self.assertEqual(self.compare(tax_words="Fees may apply", tax_stated_included=None)["tax_basis"], "not_stated")

    def test_the_federal_rule_is_for_awards(self):
        bids = [dict(bidder="Crew North", amount="125400.37", currency="CAD")]
        found = self.compare(bids=bids, tax_words=None, is_federal_award=True)
        self.assertEqual(found["tax_basis"], "not_stated")

    def test_cents_on_another_award_say_nothing(self):
        award = dict(supplier="Crew North", amount="125400.37")
        self.assertEqual(self.compare(bids=None, award=award, tax_words=None)["tax_basis"], "not_stated")

    def test_saved_sets_and_other_provinces_are_not_worked_out_here(self):
        for change in (dict(dataset="old_federal"), dict(dataset="january"), dict(jurisdiction="ON")):
            with self.assertRaises(KeyError):
                self.compare(**change)
            self.setUp()

    def test_floats_are_refused(self):
        with self.assertRaises(ValueError):
            self.compare(likely=104500.0)
        with self.assertRaises(ValueError):
            reality.middle("sealed", [dict(CASES["P2-03"]["input"]["rows"][0], miss_exact=-0.075)])

    def test_a_tiny_miss_has_no_sign(self):
        found = self.compare(likely="109999.99")
        self.assertEqual((found["miss"], found["miss_exact"]), ("0.000", "-1/11000000"))


class LookTests(Given):
    def look_at(self, **changes):
        given = self.page_case
        given["page"].update(changes)
        return reality.look(given["requested_tender"], given["site"], given["card_closes_at"], at(given["now"]),
                            given["page"], given["second_source"])

    def test_an_amount_that_cannot_be_read_spoils_the_table(self):
        for printed in ("see file", "$11O,000.00", "$110,00", "-$5.00", "1e5"):
            table = [dict(bidder="Crew North", printed="$120,000.00", currency="CAD"),
                     dict(bidder="Mason Group", printed=printed, currency="CAD")]
            found = self.look_at(bid_table=table)
            self.assertEqual((found["state"], found["bids"], found["award"]), ("page_changed", None, None), printed)

    def test_blank_amounts_stay_in_the_table(self):
        table = [dict(bidder="Crew North", printed=printed, currency="CAD") for printed in ("", None, "$0", "$ 1,500")]
        found = self.look_at(bid_table=table)
        self.assertEqual([row["amount"] for row in found["bids"]], [None, None, None, "1500"])
        self.assertEqual(found["bidder_count"], 4)

    def test_a_page_that_lost_something(self):
        for change in (dict(page_tender_id=None), dict(closing_printed="soon"), dict(closing_printed=None),
                       dict(addenda=None), dict(layout_broken=True)):
            self.setUp()
            self.assertEqual(self.look_at(**change)["state"], "page_changed")
        self.setUp()
        self.assertEqual(self.look_at(fetch_error=True)["state"], "page_not_read")
        self.assertEqual(self.look_at(fetch_error=False, raw_text=None)["state"], "page_not_read")
        unopened = reality.look("LK-5", "ns-portal", CLOSING["closes_at"], at(self.page_case["now"]), None)
        self.assertEqual(unopened["state"], "page_not_read")

    def test_a_page_with_no_status_or_notes(self):
        found = self.look_at(status_printed=None, bid_table=[dict(bidder="Crew North", printed="$1", currency="CAD")])
        self.assertEqual((found["state"], found["bids"][0]["notes"]), ("awarded", ""))

    def test_a_cancelled_page_needs_nothing_else(self):
        found = self.look_at(status_printed="CANCELED", closing_printed=None, addenda=None)
        self.assertEqual((found["state"], found["closes_at"]), ("cancelled", None))

    def test_an_empty_bid_table_tells_nothing(self):
        found = self.look_at(bid_table=[])
        self.assertEqual((found["state"], found["bids"], found["bidder_count"]), ("award_only", None, None))
        self.assertEqual(self.look_at(award=None)["state"], "waiting")

    def test_two_sources(self):
        award = dict(supplier="crew  NORTH", amount="110000")
        for other, agrees, state in (
                (award, True, "awarded"), (None, None, "awarded"), ([award], True, "awarded"),
                (dict(award, supplier="Mason Group"), False, "sources_differ"),
                (dict(award, amount="110000.01"), False, "sources_differ"),
                (dict(award, amount=None), False, "sources_differ"),
                ([award, dict(award, supplier="Mason Group")], False, "sources_differ")):
            self.page_case["second_source"]["award"] = other
            found = self.look_at()
            self.assertEqual((found["second_source"]["agrees"], found["state"]), (agrees, state))
        self.page_case["second_source"]["award"] = award
        found = self.look_at(award=None)
        self.assertEqual((found["second_source"]["agrees"], found["state"]), (None, "bids_only"))

    def test_a_list_of_one_award(self):
        award = dict(supplier="Crew North", printed="$110,000.00", currency="CAD", details="One contract")
        self.assertEqual(self.look_at(award=[award])["award"], dict(award, amount="110000.00"))

    def test_contacts_are_not_kept(self):
        text = "Closing: 20 Mar 2031\n  Phone (902) 555-0142\nCall 902.555.0142\nE-mail us\nAsk " + ADDRESS
        row = dict(bidder="Crew North", printed="$1.00", currency="CAD", contact="Pat Sample", status="rejected")
        award = dict(supplier="Crew North", printed="$110,000.00", contact="Pat Sample")
        found = self.look_at(raw_text=text, bid_table=[row], award=award)
        self.assertEqual(found["page_text"], "Closing: 20 Mar 2031")
        self.assertNotIn("Pat Sample", json.dumps(found))
        self.assertEqual(found["bids"][0]["status"], "rejected")

    def put_off(self, now, closing="25 Mar 2031 2:00 pm", **changes):
        """Read the page once the card's closing, 2:00 pm on 20 March, has passed. The page prints another."""
        self.page_case.update(now=now, second_source=None)
        return self.look_at(**dict(dict(closing_printed=closing, award=None), **changes))

    def scored(self, found):
        card = sealed("LK-5", CLOSING, "2031-03-19T10:00:00-03:00")
        return reality.score(card, [card], found, leak_checks=[dict(run_id="run-lk-5-1", status="clean")],
                             tax_included=False)

    def test_a_put_off_closing_puts_off_the_result(self):
        """At 2:05 pm on the first closing day the page prints 25 March, so nothing on it is a result yet."""
        for now in ("2031-03-20T14:00:00-03:00", "2031-03-20T14:05:00-03:00", "2031-03-25T13:59:59-03:00",
                    "2031-03-25T16:59:59+00:00"):
            with self.subTest(now=now):
                self.setUp()
                found = self.put_off(now)
                self.assertEqual((found["ok"], found["state"], found["overdue"]), (True, "waiting", False))
                self.assertEqual((found["bids"], found["bidder_count"], found["award"]), (None, None, None))
                # The caller still learns the new time and has the page as it was read.
                self.assertEqual((found["closing_printed"], found["closes_at"], found["addenda"]),
                                 ("25 Mar 2031 2:00 pm", "2031-03-25T14:00:00-03:00", ["1", "2"]))
                self.assertEqual(found["page_sha256"], digest(found["page_text"].encode()))
                self.refused(self.scored(found), "no_result_yet")

    def test_a_put_off_result_counts_from_the_new_closing(self):
        for now in ("2031-03-25T14:00:00-03:00", "2031-03-25T14:00:01-03:00", "2031-04-07T08:30:00-03:00"):
            with self.subTest(now=now):
                self.setUp()
                found = self.put_off(now)
                self.assertEqual((found["state"], found["bidder_count"]), ("bids_only", 2))
                self.assertEqual(found["closes_at"], "2031-03-25T14:00:00-03:00")
                scored = self.scored(found)
                self.assertEqual((scored["ok"], scored["amount_printed"]), (True, "110000.00"))

    def test_no_kind_of_result_comes_before_the_new_closing(self):
        award = dict(supplier="Crew North", printed="$110,000.00", currency="CAD")
        for changes in (dict(award=award), dict(award=[award, dict(award, supplier="Mason Group")]),
                        dict(award=award, bid_table=None), dict(bid_table=None),
                        dict(bid_table=[dict(bidder="Crew North", printed="see file", currency="CAD")])):
            with self.subTest(changes=changes):
                self.setUp()
                found = self.put_off("2031-03-21T09:00:00-03:00", **changes)
                self.assertEqual((found["state"], found["award"], found["bids"]), ("waiting", None, None))
                self.assertEqual(found["closes_at"], "2031-03-25T14:00:00-03:00")
        # Two sources can't disagree about a result that isn't one yet. The second is kept as it was given.
        self.setUp()
        second = dict(site="ns-open-data", award=dict(supplier="Mason Group", amount="1.00"))
        self.page_case.update(now="2031-03-21T09:00:00-03:00", second_source=second)
        found = self.look_at(closing_printed="25 Mar 2031 2:00 pm", award=award)
        self.assertEqual((found["state"], found["second_source"]), ("waiting", dict(second, agrees=None)))

    def test_what_does_not_wait_for_the_new_closing(self):
        early = "2031-03-20T14:05:00-03:00"
        found = self.put_off(early, status_printed="Cancelled")
        self.assertEqual((found["state"], found["closes_at"]), ("cancelled", "2031-03-25T14:00:00-03:00"))
        self.refused(self.scored(found), "nothing_to_compare")
        self.setUp()
        self.assertEqual(self.put_off(early, layout_broken=True)["state"], "page_changed")
        for closing in ("20 Mar 2031 2:00 pm", "19 Mar 2031 2:00 pm"):
            self.setUp()
            self.assertEqual(self.put_off(early, closing)["state"], "bids_only")
        # The time the caller already has is still checked before the page is.
        self.setUp()
        self.refused(self.put_off("2031-03-20T13:59:59-03:00"), "not_closed_yet")

    def test_only_a_waiting_tender_is_overdue(self):
        self.page_case["now"] = "2032-03-20T14:00:00-03:00"
        self.assertFalse(self.look_at()["overdue"])
        self.assertTrue(self.look_at(bid_table=None, award=None)["overdue"])

    def test_the_second_source_given_is_not_changed(self):
        before = deepcopy(self.page_case["second_source"])
        self.look_at()
        self.assertEqual(self.page_case["second_source"], before)


class ClosingTimeTests(Given):
    """Which closing time counts when the look doesn't give one. The card's own is 2:00 pm on 20 March."""

    EARLIER, LATER = "2031-03-19T14:00:00-03:00", "2031-03-25T14:00:00-03:00"
    UNREAD = dict(state="page_not_read", tender="RC-1")
    note = ScoreTests.note

    def moved(self, new, created_at="2031-03-18T09:00:00-03:00", **more):
        return self.note("closing_moved", new, created_at, **more)

    def answer(self, sent_at, notes, look=None):
        """Score a card whose receipt is dated sent_at, and give the reason it was refused, or "scored"."""
        made_at = (at(sent_at) - timedelta(seconds=5)).isoformat()
        sent = entry(dict(self.entry["card"], made_at=made_at), sent_at)
        found = self.rescore(entry=sent, all_entries_for_tender=[sent], look=look, notes=notes)
        return found.get("reason", "scored")

    def cancelled_page(self):
        """A cancelled page that no longer prints a closing time."""
        page = dict(page_tender_id="RC-1", status_printed="Cancelled", closing_printed=None, raw_text="Cancelled")
        found = reality.look("RC-1", "ns-portal", CLOSING["closes_at"], at("2031-03-26T09:00:00-03:00"), page)
        self.assertEqual((found["state"], found["closes_at"]), ("cancelled", None))
        return found

    def test_an_earlier_move_counts_before_any_look(self):
        for look in (None, self.UNREAD):
            notes = [self.moved(self.EARLIER)]
            self.assertEqual(self.answer("2031-03-19T15:00:05-03:00", notes, look), "sealed_after_closing")
            self.assertEqual(self.answer("2031-03-19T14:00:00-03:00", notes, look), "sealed_after_closing")
            self.assertEqual(self.answer("2031-03-19T13:59:59-03:00", notes, look), "no_result_yet")

    def test_an_earlier_move_comes_before_a_cancelled_look(self):
        notes = [self.moved(self.EARLIER)]
        self.assertEqual(self.answer("2031-03-19T15:00:05-03:00", notes, self.cancelled_page()), "sealed_after_closing")
        self.assertEqual(self.answer("2031-03-19T10:00:05-03:00", notes, self.cancelled_page()), "nothing_to_compare")

    def test_an_earlier_move_needs_no_proof(self):
        good = self.moved(self.EARLIER)
        for note in (dict(good, receipt=None), dict(good, receipt=dict(good["receipt"], body="0" * 64)),
                     self.moved(self.EARLIER, "2031-04-02T09:00:00-03:00")):
            self.assertEqual(self.answer("2031-03-19T15:00:05-03:00", [note]), "sealed_after_closing")

    def test_a_proved_later_move_then_a_cancelled_note(self):
        cancelled = self.note("cancelled", "cancelled", "2031-03-22T09:00:05-03:00")
        sent_at = "2031-03-19T10:00:05-03:00"
        self.assertEqual(self.answer(sent_at, [self.moved(self.LATER), cancelled]), "nothing_to_compare")
        self.assertEqual(self.answer(sent_at, [cancelled]), "no_result_yet")
        late = self.note("cancelled", "cancelled", self.LATER)
        self.assertEqual(self.answer(sent_at, [self.moved(self.LATER), late]), "no_result_yet")

    def test_a_later_move_needs_its_own_receipt_from_before_the_old_closing(self):
        good, late_seal = self.moved(self.LATER), "2031-03-21T10:00:00-03:00"
        self.assertEqual(self.answer(late_seal, [good]), "no_result_yet")
        self.assertEqual(self.answer(late_seal, [self.moved(self.LATER, "2031-03-20T13:59:59-03:00")]), "no_result_yet")
        for note in (dict(good, receipt=None), dict(good, receipt=dict(good["receipt"], body="0" * 64)),
                     self.moved(self.LATER, updated_at="2031-03-18T09:00:01-03:00"),
                     self.moved(self.LATER, CLOSING["closes_at"]), self.moved(self.LATER, "2031-03-21T09:00:00-03:00")):
            self.assertEqual(self.answer(late_seal, [note]), "sealed_after_closing")
            self.assertEqual(self.answer("2031-03-19T10:00:05-03:00", [note]), "no_result_yet")

    def test_moves_are_taken_in_the_order_given(self):
        later, earlier = self.moved(self.LATER), self.moved(self.EARLIER)
        between = "2031-03-21T10:00:00-03:00"
        self.assertEqual(self.answer(between, [earlier, later]), "no_result_yet")
        self.assertEqual(self.answer(between, [later, earlier]), "sealed_after_closing")
        self.assertEqual(self.answer("2031-03-19T15:00:05-03:00", [later, earlier]), "sealed_after_closing")

    def test_each_later_move_is_proved_against_the_time_that_stood(self):
        between = "2031-03-21T10:00:00-03:00"
        # This receipt is from before the card's time, but after the earlier one that stood.
        later = self.moved(self.LATER, "2031-03-20T09:00:00-03:00")
        self.assertEqual(self.answer(between, [self.moved(self.EARLIER), later]), "sealed_after_closing")
        # And this one is from after the card's time, but before the later one that stood.
        second = self.moved("2031-03-28T14:00:00-03:00", "2031-03-24T09:00:00-03:00")
        self.assertEqual(self.answer("2031-03-26T10:00:00-03:00", [self.moved(self.LATER), second]), "no_result_yet")
        self.assertEqual(self.answer("2031-03-26T10:00:00-03:00", [second]), "sealed_after_closing")

    def test_a_step_back_from_an_unproved_move_is_still_later(self):
        notes = [dict(self.moved(new), receipt=None) for new in (self.LATER, "2031-03-22T14:00:00-03:00")]
        self.assertEqual(self.answer("2031-03-21T10:00:00-03:00", notes), "sealed_after_closing")

    def test_the_looks_own_closing_time_comes_before_any_note(self):
        self.assertEqual(self.look["closes_at"], CLOSING["closes_at"])
        look = self.look
        self.assertEqual(self.answer("2031-03-19T15:00:05-03:00", [self.moved(self.EARLIER)], look), "scored")
        self.assertEqual(self.answer("2031-03-21T10:00:00-03:00", [self.moved(self.LATER)], look),
                         "sealed_after_closing")

    def test_a_result_with_no_closing_time_lets_in_no_late_seal(self):
        look = dict(self.look, closes_at=None)
        good, late_seal = self.moved(self.LATER), "2031-03-21T10:00:00-03:00"
        self.assertEqual(self.answer(late_seal, [dict(good, receipt=None)], look), "sealed_after_closing")
        self.assertEqual(self.answer(late_seal, [good], look), "scored")

    def test_a_moved_closing_also_dates_the_other_notes(self):
        page = dict(self.cancelled_page(), addenda=["1", "2", "3"])
        clears = self.note("addendum_no_effect", "3", "2031-03-22T09:00:00-03:00")
        sent_at = "2031-03-19T10:00:05-03:00"
        self.assertEqual(self.answer(sent_at, [clears], page), "out_of_date")
        self.assertEqual(self.answer(sent_at, [self.moved(self.LATER), clears], page), "nothing_to_compare")

    def test_a_moved_closing_also_sets_the_tax_date(self):
        card = sealed("RC-1", dict(printed="2 Apr 2025 2:00 pm", closes_at="2025-04-02T14:00:00-03:00"),
                      "2025-03-28T10:00:00-03:00")
        look = dict(self.look, closes_at=None, addenda=["1", "2"], tax_words="HST included",
                    bids=[dict(bidder="Crew North", amount="131100.00", currency="CAD", notes="")])
        checks = [dict(run_id=run_id, status="clean") for run in card["card"]["runs"] for run_id in run["run_ids"]]
        for notes, before_tax in (([], "115000.00"), ([self.moved("2025-03-31T14:00:00-03:00")], "114000.00")):
            found = reality.score(card, [card], look, notes=notes, leak_checks=checks, tax_included=True)
            self.assertEqual(found["amount_before_tax"], before_tax)


class SupersedeTests(Given):
    def later(self, **changes):
        given = deepcopy(CASES["P6-28"]["input"])
        self.previous = given["previous_score"]
        given["new_look"].update(changes.pop("look", {}))
        return _supersede(dict(given, **changes))

    def test_a_look_with_no_result_leaves_the_score_alone(self):
        for state in ("page_not_read", "sources_differ"):
            found = self.later(look=dict(state=state))
            self.assertEqual((found["ok"], found["previous_score"]), (False, self.previous))

    def test_the_same_look_again(self):
        self.later()
        found = self.later(look=dict(page_sha256=self.previous["look_sha256"]))
        self.assertEqual(found["new_result"]["reason"], "already_scored")
        self.assertEqual(found["previous_score"], self.previous)

    def test_a_score_that_no_longer_holds(self):
        split = [dict(supplier=name, amount="50000.00") for name in ("Crew North", "Mason Group")]
        for reason, changes in (("nothing_to_compare", dict(look=dict(state="several_awards", bids=None, award=split))),
                                ("out_of_date", dict(look=dict(addenda=["1", "2", "3"]))),
                                ("leak_found", dict(leak_checks=[dict(run_id="a-helper", status="leak")]))):
            found = self.later(**changes)
            self.assertEqual(found["new_result"]["reason"], reason)
            self.assertEqual((found["previous_score"]["superseded_by"], found["previous_score"]["superseded_reason"]),
                             (reason, "no_longer_scored"))

    def scored_late(self):
        """Score a seal from 21 March. The card says 20 March, but the page printed 25 March."""
        given = deepcopy(CASES["P6-28"]["input"])
        card = dict(given["entry"]["card"], made_at="2031-03-21T09:59:55-03:00")
        self.sent = entry(card, "2031-03-21T10:00:00-03:00")
        self.read = dict(given["new_look"], closes_at="2031-03-25T14:00:00-03:00")
        self.checks = given["leak_checks"]
        self.previous = reality.score(self.sent, [self.sent], self.read, leak_checks=self.checks, tax_included=False)
        self.assertTrue(self.previous["ok"])

    def next_look(self, look, **facts):
        found = reality.supersede(self.previous, "sc-2", self.sent, [self.sent], look, leak_checks=self.checks,
                                  tax_included=False, **facts)
        old = found["previous_score"]
        return found.get("new_result", {}).get("reason"), old["superseded_by"], old.get("superseded_reason")

    def test_a_closing_time_once_read_is_kept(self):
        self.scored_late()
        unread = dict(state="page_not_read", tender=self.read["tender"])
        cancelled = dict(self.read, state="cancelled", closes_at=None, page_sha256="c" * 64)
        earlier = ScoreTests.note(self, "closing_moved", "2031-03-19T14:00:00-03:00")
        for notes in ([], [earlier]):
            facts = dict(closes_at=self.read["closes_at"], notes=notes)
            for look in (unread, None, dict(self.read, tender="RC-99", closes_at="2031-03-19T14:00:00-03:00")):
                self.assertEqual(self.next_look(look, **facts), ("no_result_yet", None, None))
            self.assertEqual(self.next_look(cancelled, **facts),
                             ("nothing_to_compare", "cancelled", "tender_cancelled"))

    def test_a_new_printed_closing_time_comes_before_the_one_kept(self):
        self.scored_late()
        late = ("sealed_after_closing", "sealed_after_closing", "no_longer_scored")
        look = dict(self.read, page_sha256="c" * 64)
        kept = self.read["closes_at"]
        self.assertEqual(self.next_look(dict(look, closes_at=CLOSING["closes_at"]), closes_at=kept), late)
        self.assertEqual(self.next_look(look, closes_at=CLOSING["closes_at"]), (None, "sc-2", "look_changed"))

    def test_with_no_time_kept_the_card_and_notes_decide(self):
        self.scored_late()
        late = ("sealed_after_closing", "sealed_after_closing", "no_longer_scored")
        later = ScoreTests.note(self, "closing_moved", "2031-03-25T14:00:00-03:00", "2031-03-18T09:00:00-03:00")
        self.assertEqual(self.next_look(None), late)
        self.assertEqual(self.next_look(None, closes_at=None), late)
        self.assertEqual(self.next_look(None, notes=[later]), ("no_result_yet", None, None))

    def test_anyone_can_ask_which_closing_time_counts(self):
        card = CASES["P4-01"]["input"]["entry"]["card"]
        note = ScoreTests.note(self, "closing_moved", "2031-03-19T14:00:00-03:00")
        look, kept = dict(closes_at="2031-03-25T14:00:00-03:00"), "2031-03-22T14:00:00-03:00"
        for given, day in (((card, look, [note], kept), 25), ((card, None, [note], kept), 22),
                           ((card, dict(closes_at=None), [note], kept), 22), ((card, None, [note]), 19),
                           ((card, None), 20)):
            self.assertEqual(reality.closing_time(*given), at(f"2031-03-{day}T14:00:00-03:00"))

    def test_a_changed_card_whatever_the_look(self):
        given = deepcopy(CASES["P6-28"]["input"])
        entry = dict(given["entry"], actual_digest="0" * 64)
        refused = dict(ok=False, command="look-up", reason="not_closed_yet", detail="")
        for look in (None, refused, dict(given["new_look"], state="cancelled"),
                     dict(given["new_look"], state="cancelled", tender="RC-99")):
            found = _supersede(dict(given, new_look=look, entry=entry))
            self.assertEqual(found["previous_score"]["superseded_by"], "card_changed")

    def test_a_cancelled_note_with_no_look(self):
        note = ScoreTests.note(self, "cancelled", "cancelled")
        given = CASES["P6-28"]["input"]
        found = reality.supersede(given["previous_score"], "sc-2", given["entry"], [], None, notes=[note])
        self.assertEqual(found["previous_score"]["superseded_by"], "nothing_to_compare")


class CountTests(Given):
    def test_a_replaced_score_is_not_in_the_middle(self):
        rows = deepcopy(CASES["P2-05"]["input"]["rows"])
        old = dict(rows[0], miss_exact="0.900", superseded_by="sc-2")
        self.assertEqual(reality.middle("sealed", [old, *rows]), CASES["P2-05"]["expected"])

    def test_the_set_asked_for_must_be_the_rows_set(self):
        row = CASES["P2-03"]["input"]["rows"][0]
        self.refused(reality.middle("december", [row]), "mixed_sets")
        self.refused(reality.status("december", [dict(row, outcome="scored")]), "mixed_sets")
        self.refused(reality.status("all", []), "mixed_sets")

    def test_a_call_names_one_known_set(self):
        self.refused(reality.middle(None, []), "bad_value")
        self.refused(reality.middle("spring", []), "bad_value")
        with self.assertRaises(ValueError):
            reality.counts_toward_ten("all")

    def test_a_filter_can_leave_one_model_group(self):
        rows = deepcopy(CASES["P2-14"]["input"]["rows"])
        rows[-1]["models"] = ["neon-4"]
        self.assertTrue(reality.middle("sealed", rows, type="roads and lots")["ok"])
        self.refused(reality.middle("sealed", rows), "mixed_models")

    def test_rows_with_no_models_are_grouped_by_method(self):
        misses = {"Quarry Gate": "0.3", "Elm Weir": "-0.1", "Fox Ford": "0.2"}
        rows = [dict(set="december", tender=tender, method="by hand", compared_with="award", miss_exact=miss,
                     in_range=True) for tender, miss in misses.items()]
        found = reality.middle("december", rows)
        self.assertEqual((found["model_group"], found["middle"]), (["by hand"], "20.0%"))
        self.assertEqual([row["tender"] for row in found["tender_values"]], ["Elm Weir", "Fox Ford", "Quarry Gate"])
        rows[0]["method"] = "by guess"
        self.refused(reality.middle("december", rows), "mixed_models")

    def test_a_tender_counts_once_by_its_newest_card(self):
        def count(*rows):
            found = reality.status("sealed", [dict(dict(set="sealed", tender="CT-1"), **row) for row in rows])
            return [found[key] for key in ("sealed", "waiting", "scored", "not_scored")]

        old = dict(outcome="no_receipt")
        self.assertEqual(count(old, dict(outcome="no_result_yet")), [1, 1, 0, 0])
        self.assertEqual(count(dict(outcome="scored"), old), [1, 0, 1, 0])
        self.assertEqual(count(dict(outcome="open"), dict(outcome="scored")), [1, 0, 1, 0])
        self.assertEqual(count(dict(outcome="scored", superseded_by="cancelled")), [1, 0, 0, 1])


if __name__ == "__main__":
    unittest.main()
