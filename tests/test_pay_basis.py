"""Check the pay basis and the default markup against answers written before any code."""

import json
import unittest
from copy import deepcopy
from dataclasses import replace
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

from freebid.buildup import BuildUpState, price
from freebid.codec import decode
from saved_88c397e import ACCEPTED, BLANK_MARKUP
from saved_984a1dd import IMPORTED, IMPORTED_JOB, SPELLING, SPELLING_JOB
from test_build_up import DATA as BUILD_UP, Compare, change, fresh


RAW = Path(__file__).with_name("pay_basis_examples.json").read_bytes()
DATA = decode(RAW)
EXAMPLES = {example["id"]: example for example in DATA["examples"]}
DEFAULT = dict(reason="default_markup_used", rate="0.10")


def accepted(job):
    return price(job, price(job)["state"], accept=True)


def three(value):
    return [value] * 3


def inputs(name):
    return deepcopy(EXAMPLES[name]["inputs"])


class SavedExamples(Compare):
    def test_fixture_is_untouched(self):
        self.assertEqual(sha256(RAW).hexdigest(),
                         "9434c81ebde06d57821385f27932fc355ac4d8c3cf3b0f776a9f822c92e85189")
        self.assertEqual(list(EXAMPLES), [
            "remeasured.larger_measurement", "remeasured.smaller_measurement",
            "fixed_quantity.with_measurement", "remeasured.no_measurement",
            "markup.default_ten_percent", "markup.client_fifteen_percent", "markup.client_zero_wins",
            "mixed.default_markup_job", "mixed.client_fifteen_percent_job", "hold.missing_pay_basis"])
        self.assertEqual([q["id"] for q in DATA["open_questions"]], ["OQ1", "OQ2", "OQ3", "OQ4", "OQ5", "OQ6"])

    def test_examples(self):
        for name, example in EXAMPLES.items():
            with self.subTest(example=name):
                job = inputs(name)
                result = accepted(job)
                self.assertEqual(job, example["inputs"])
                expected = dict(example["expected"])
                # Holds, warnings and signoffs are rows, so their order means nothing.
                for rows in ("holds", "warnings", "signoffs"):
                    self.assertCountEqual([json.dumps(row, sort_keys=True) for row in result[rows]],
                                          [json.dumps(row, sort_keys=True) for row in expected.pop(rows)])
                for part in ("lines", "shared_costs", "excluded"):
                    self.assertEqual(set(result[part]), set(expected[part]), part)
                self.check(result, expected)
                self.assertEqual(result, price(job, result["state"]))

    def test_no_wrong_answer_is_given(self):
        wrong = 0
        for name, example in EXAMPLES.items():
            line = accepted(inputs(name))["lines"]["1"]
            for mistake in example.get("wrong_answers", []):
                with self.subTest(example=name, mistake=mistake["mistake"]):
                    for field in ("form_rate", "form", "markup", "target"):
                        if field in mistake:
                            given = mistake[field]
                            self.assertIsNotNone(line[field])
                            self.assertNotEqual(Fraction(line[field][1]), given and Fraction(given))
                    wrong += 1
        self.assertEqual(wrong, 8)


class TheFrozenChoiceIsMade(Compare):
    """build_up_examples.json left item 9 open. Each pay basis now gives one of its two answers."""

    def test_each_pay_basis_gives_its_answer(self):
        case = BUILD_UP["needs_a_choice"][0]
        for basis, choice in (("fixed_quantity", case["choices"][0]), ("remeasured", case["choices"][1])):
            with self.subTest(pay_basis=basis):
                job = change(fresh(), dict(case["set"], **{"/items/9/pay_basis": basis}))
                result = accepted(job)
                self.assertEqual(result["holds"], [])
                self.check(result["lines"]["9"], dict(case["same_either_way"], status="priced",
                                                      form_rate=choice["form_rate"], form=choice["form"]))
                self.check(result["totals"]["form_total"], choice["form_total"])
                self.assertTrue(result["totals"]["final"])


class RulesTheFileLeavesThin(Compare):
    """Small cases of our own. They add no answer to the saved file."""

    def refuse(self, reason, job):
        with self.assertRaises(ValueError) as refusal:
            price(job)
        self.assertEqual(str(refusal.exception), reason)

    def test_bad_pay_basis_is_refused(self):
        self.refuse("unknown_pay_basis", change(fresh(), {"/items/9/pay_basis": "measured"}))
        self.refuse("unknown_pay_basis", change(fresh(), {"/items/9/pay_basis": True}))
        # Item 1 is a lump sum. Nobody lays a lump sum by the metre.
        self.refuse("lump_sum_cannot_be_remeasured", change(fresh(), {"/items/1/pay_basis": "remeasured"}))
        self.assertEqual(accepted(change(fresh(), {"/items/1/pay_basis": "fixed_quantity"}))["holds"], [])

    def test_a_blank_pay_basis_is_the_same_as_none(self):
        for blank in (None, "", "  "):
            with self.subTest(pay_basis=blank):
                job = change(fresh(), {"/items/9/activity/quantity": "341", "/items/9/pay_basis": blank})
                self.assertEqual(price(job)["holds"], [dict(item="9", reason="missing_pay_basis")])
                # The same quantity on both sides needs no choice.
                self.assertEqual(price(change(fresh(), {"/items/9/pay_basis": blank}))["holds"], [])

    def test_a_measurement_in_another_unit_divides_by_the_form(self):
        job = change(fresh(), {"/items/9/activity/quantity": "341", "/items/9/activity/unit": "m3",
                               "/items/9/pay_basis": "remeasured"})
        line = accepted(job)["lines"]["9"]
        self.assertEqual(line["status"], "priced")
        self.check(line["form"], ["20145.30", "23716.44", "29946.06"])

    def test_changing_the_pay_basis_is_an_addendum(self):
        job = change(fresh(), {"/items/9/pay_basis": "fixed_quantity"})
        result = accepted(job)
        self.assertTrue(result["totals"]["final"])
        change(job, {"/items/9/pay_basis": "remeasured"})
        result = price(job, result["state"])
        self.assertIn(dict(item="9", reason="stale_basis"), result["holds"])
        result = price(job, result["state"], reprice=["9"])
        self.assertEqual(result["holds"], [])

    def test_units_are_compared_as_measuring_spells_them(self):
        for written in ("M2.", "m²", "M²."):
            with self.subTest(unit=written):
                job = change(inputs("remeasured.larger_measurement"), {"/items/1/activity/unit": written})
                line = accepted(job)["lines"]["1"]
                self.check(line["form_rate"], three("52.49"))
                self.check(line["form"], three("10498.00"))
                job = change(inputs("hold.missing_pay_basis"), {"/items/1/unit": written})
                self.assertEqual(price(job)["holds"], [dict(item="1", reason="missing_pay_basis")])

    def test_a_figure_in_a_unit_is_read_only_in_a_whole_unit(self):
        """10³ m³ is not 103 m3, so the measurement is in another unit and the form's quantity divides."""
        for pay, measured, rate, form in (("103 m3", "10³ m³", "62.99", "12598.00"),
                                          ("m3 loose", "M³ loose.", "52.49", "10498.00")):
            with self.subTest(pay=pay, measured=measured):
                job = change(inputs("remeasured.larger_measurement"),
                             {"/items/1/unit": pay, "/items/1/activity/unit": measured})
                line = accepted(job)["lines"]["1"]
                self.check(line["form_rate"], three(rate))
                self.check(line["form"], three(form))

    def test_a_cent_lost_on_the_measured_quantity_needs_both_signatures(self):
        """$10.00 over 3 measured is $3.33. The form shows 5 x $3.33, but 3 x $3.33 is paid."""
        job = dict(id="job-cent", paid=False, markup_rate="0", sources=[], optional_items={},
                   buyer_fixed={}, shared_costs={}, takes_no_shared_cost={"1": "One line."},
                   items={"1": dict(allocation_id="r1", words="Paint short kerb", pay_quantity="5", unit="m",
                                    pay_basis="remeasured", included=True, price_basis="build_up",
                                    activity=dict(quantity="3", unit="m"),
                                    resources=[dict(id="paint", kind="unit_cost", quantity="1", rate="10.00")])})
        result = accepted(job)
        self.check(result["lines"]["1"], dict(
            status="priced", loaded_cost=three("10.00"), target=three("10.00"), form_rate=three("3.33"),
            form=three("16.65"), variance=three("-0.01"), contribution=three("-0.01")))
        self.assertCountEqual(result["signoffs"], [
            dict(type="variance_signature", line="1", amount="-0.01"),
            dict(type="loss_acknowledgement", line="1", amount="0.01")])


class ImportedLines(Compare):
    """The pay basis divides an imported selling amount too. Worked by the lead, not the builder."""

    @staticmethod
    def job(pay_basis, measured="240"):
        return dict(id="job-imported", paid=False, markup_rate="0", sources=[], optional_items={},
                    buyer_fixed={}, shared_costs={}, takes_no_shared_cost={},
                    items={"1": dict(allocation_id="i1", words="Lay bought footpath slabs", pay_quantity="200",
                                     unit="m2", pay_basis=pay_basis, included=True,
                                     price_basis="imported_all_in", imported_amount="12000.00",
                                     activity=dict(quantity=measured, unit="m2"))})

    def test_the_job_matches_the_saved_draft(self):
        self.assertEqual(self.job("remeasured"), IMPORTED_JOB)

    def test_a_measurement_with_a_blank_column(self):
        """Some columns measured and one blank: only a fixed quantity can still be priced."""
        partly = [None, "240", "260"]
        for basis, reason in (("remeasured", "missing_quantity"), (None, "missing_pay_basis")):
            with self.subTest(pay_basis=basis):
                result = accepted(self.job(basis, partly))
                self.assertEqual(result["holds"], [dict(item="1", reason=reason)])
                self.assertIsNone(result["lines"]["1"]["form"])
                self.assertFalse(result["totals"]["final"])
        result = accepted(self.job("fixed_quantity", partly))
        self.assertEqual(result["holds"], [])
        self.check(result["lines"]["1"]["form"], three("12000.00"))
        self.assertTrue(result["totals"]["final"])

    def test_each_pay_basis(self):
        for basis, rate, form in (("remeasured", "50.00", "10000.00"), ("fixed_quantity", "60.00", "12000.00")):
            with self.subTest(pay_basis=basis):
                result = accepted(self.job(basis))
                self.check(result["lines"]["1"], dict(status="priced", target=three("12000.00"),
                                                      form_rate=three(rate), form=three(form),
                                                      variance=three("0.00"), contribution=None))
                self.check(result["totals"]["form_total"], three(form))
                self.assertTrue(result["totals"]["final"])

    def test_no_pay_basis_holds(self):
        result = price(self.job(None))
        self.assertEqual(result["holds"], [dict(item="1", reason="missing_pay_basis")])
        self.assertIsNone(result["lines"]["1"]["form"])
        self.assertIsNone(result["totals"]["form_total"])


class StatesSavedBeforeTheChange(Compare):
    """States made by the build-up code of commit 88c397e, saved in tests/saved_88c397e.py."""

    def test_a_held_draft_shows_its_default_prices_before_acceptance(self):
        """The old draft held every line for its blank markup. Nobody has seen the 10% prices yet."""
        job = dict(fresh(), markup_rate=None)
        built = [key for key, item in job["items"].items() if item["price_basis"] == "build_up"]
        result = price(job, BuildUpState(**BLANK_MARKUP), accept=True)
        self.assertEqual(result["holds"], [])
        self.check(result["totals"]["form_total"], ["117906.64", "134655.74", "165043.06"])
        self.assertFalse(result["totals"]["final"])
        self.assertEqual(result["totals"]["not_final"], ["new_price_not_accepted"])
        # The old draft recorded no price as shown, so nothing in it is accepted yet.
        self.assertLessEqual(set(built), set(result["pending"]))
        self.assertIsNone(result["state"].offer)
        # The prices have now been shown, so the next acceptance covers them.
        result = price(job, result["state"], accept=True)
        self.assertTrue(result["totals"]["final"])
        self.assertEqual(result["pending"], [])

    def test_an_unchanged_accepted_job_stays_final(self):
        saved = BuildUpState(**ACCEPTED)
        result = price(fresh(), saved)
        self.assertTrue(result["totals"]["final"])
        self.assertEqual(result["totals"]["markup_source"], "client")
        # Only the new record of what was shown is added. It shows the prices that were accepted.
        self.assertEqual(replace(result["state"], shown=None), saved)
        self.assertEqual(dict(result["state"].shown), dict(saved.accepted))
        result = price(fresh(), saved, accept=True)
        self.assertTrue(result["totals"]["final"])
        self.assertEqual(result["state"].offer, ACCEPTED["offer"])

    def test_a_flag_flipped_by_hand_shows_no_price(self):
        """Saying the default was shown does not show it. The record of shown prices decides."""
        job = dict(fresh(), markup_rate=None)
        result = price(job, BuildUpState(**dict(BLANK_MARKUP, markup_default=True)), accept=True)
        self.assertFalse(result["totals"]["final"])
        self.assertEqual(result["totals"]["not_final"], ["new_price_not_accepted"])
        self.assertIsNone(result["state"].offer)


class AcceptOnlyWhatWasShown(Compare):
    """Drafts shown by the build-up code of commit 984a1dd, saved in tests/saved_984a1dd.py."""

    def test_a_price_that_moved_is_shown_before_it_is_accepted(self):
        for name, job, saved, shown, now in (("import", IMPORTED_JOB, IMPORTED, "12000.00", "10000.00"),
                                             ("m²", SPELLING_JOB, SPELLING, "12598.00", "10498.00")):
            with self.subTest(draft=name):
                result = price(deepcopy(job), BuildUpState(**saved), accept=True)
                self.check(result["lines"]["1"]["form"], three(now))
                self.assertNotEqual(result["lines"]["1"]["form"], three(shown))
                self.assertFalse(result["totals"]["final"])
                self.assertEqual(result["totals"]["not_final"], ["new_price_not_accepted"])
                self.assertEqual(result["pending"], ["1"])
                self.assertIsNone(result["state"].offer)
                result = price(deepcopy(job), result["state"], accept=True)
                self.assertTrue(result["totals"]["final"])
                self.assertEqual(result["pending"], [])

    def test_no_client_markup_uses_ten_percent(self):
        def omitted(job):
            del job["markup_rate"]
            return job

        for name, job in (("null", change(fresh(), {"/markup_rate": None})),
                          ("empty", change(fresh(), {"/markup_rate": ""})),
                          ("spaces", change(fresh(), {"/markup_rate": "  "})),
                          ("omitted", omitted(fresh()))):
            with self.subTest(markup_rate=name):
                result = accepted(job)
                self.assertEqual(result["holds"], [])
                self.assertEqual(result["totals"]["markup_source"], "default")
                self.assertIn(DEFAULT, result["warnings"])
                self.assertTrue(result["totals"]["final"])
                tenth = accepted(change(fresh(), {"/markup_rate": "0.10"}))
                self.assertEqual(result["lines"], tenth["lines"])
                self.assertEqual(tenth["totals"]["markup_source"], "client")
                self.assertNotIn(DEFAULT, tenth["warnings"])

    def test_a_client_markup_always_wins(self):
        for rate in ("0", ["0", "0", "0"], ["0.05", "0.09", "0.14"]):
            with self.subTest(markup_rate=rate):
                result = accepted(change(fresh(), {"/markup_rate": rate}))
                self.assertEqual(result["totals"]["markup_source"], "client")
                self.assertNotIn(DEFAULT, result["warnings"])

    def test_a_partly_blank_markup_still_holds(self):
        for rate in (["0.05", None, "0.14"], ["0.05", "", "0.14"], [None, None, None]):
            with self.subTest(markup_rate=rate):
                result = price(change(fresh(), {"/markup_rate": rate}))
                self.assertIn(dict(item="12", reason="missing_markup"), result["holds"])
                self.assertNotIn(DEFAULT, result["warnings"])
                self.assertEqual(result["totals"]["markup_source"], "client")


if __name__ == "__main__":
    unittest.main()
