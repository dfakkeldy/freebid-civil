"""Check the pay basis and the default markup against answers written before any code."""

import json
import unittest
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

from freebid.buildup import price
from freebid.codec import decode
from test_build_up import DATA as BUILD_UP, Compare, change, fresh


RAW = Path(__file__).with_name("pay_basis_examples.json").read_bytes()
DATA = decode(RAW)
EXAMPLES = {example["id"]: example for example in DATA["examples"]}
DEFAULT = dict(reason="default_markup_used", rate="0.10")


def accepted(job):
    return price(job, price(job)["state"], accept=True)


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

    def test_a_job_without_pay_basis_keeps_its_terms(self):
        """An old job priced before pay_basis existed is not stale because of it."""
        job = fresh()
        result = accepted(job)
        change(job, {"/items/9/pay_basis": None})
        self.assertEqual(price(job, result["state"])["holds"], [])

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
