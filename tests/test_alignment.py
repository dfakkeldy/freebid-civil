"""Expected answers for aligning freebid.pricing and freebid.estimate with buildup.py.

Tests the pay-basis divisor rule and 10% default markup rule against hand-worked
answers written before the implementation changes.
"""

import json
import unittest
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from freebid.codec import decode
from freebid.estimate import calculate
from freebid.pricing import PricingState, _Binding, price


RAW = Path(__file__).with_name("alignment_examples.json").read_bytes()
DATA = decode(RAW)
PRICING_EXAMPLES = {case["id"]: case for case in DATA["pricing_examples"]}
ESTIMATE_EXAMPLES = {case["id"]: case for case in DATA["estimate_examples"]}
DEFAULT_WARNING = dict(reason="default_markup_used", rate="0.10")
PRICING_AMOUNTS = {"cost", "form_rate", "form", "form_less_cost", "our_cost", "known_cost",
                   "form_total", "priced_subtotal", "forecast", "worth", "covered", "eligible",
                   "resting_on_guesses"}

# PricingState produced by pricing.py before this alignment for
# pricing.default_markup_setting_is_ten (quantity 2, rate 10.04, markup null,
# settings.default_markup 0.10). That older code rounded 10.04 * 1.10 = 11.044 -> 11.04
# and showed form 22.08. Under buildup.py rounding, cost 20.08 + 2.01 = 22.09 / 2 -> 11.05
# and form 22.10, which has not been shown yet.
PRE_CHANGE_SHOWN_STATE = dict(
    job="job-align-default-ten-setting",
    client="client-maple",
    input_digest="5d378417813072425912429be71baecea0ac116d103561aadfad1fb2890244e4",
    bindings=(
        ("p1", _Binding(
            issued="b784f449def21ee771b1639eebdc2b2cda995eda343fe24a60fc27600e7c5eed",
            priced="dc1d5311a1d4a76e5bff226bdce13979361020dd98befa4671208278178fe932",
            accepted=None,
            stale=False,
        )),
    ),
)


def reviewed(job):
    draft = price(job)
    return price(job, draft["state"], accept=True)


def pricing_inputs(name):
    return deepcopy(PRICING_EXAMPLES[name]["inputs"])


def estimate_inputs(name):
    return deepcopy(ESTIMATE_EXAMPLES[name]["inputs"])


class Compare(unittest.TestCase):
    def check_pricing(self, actual, expected, field=None):
        if isinstance(expected, dict):
            self.assertIsInstance(actual, dict, field)
            for key, value in expected.items():
                self.assertIn(key, actual, key)
                self.check_pricing(actual[key], value, key)
        elif isinstance(expected, list):
            self.assertIsInstance(actual, list, field)
            if field == "warnings":
                self.assertCountEqual(
                    [json.dumps(row, sort_keys=True) for row in actual],
                    [json.dumps(row, sort_keys=True) for row in expected],
                )
            else:
                self.assertEqual(len(actual), len(expected), field)
                for got, want in zip(actual, expected):
                    self.check_pricing(got, want, field)
        elif expected is None or isinstance(expected, bool):
            self.assertIs(actual, expected, field)
        elif field in PRICING_AMOUNTS:
            self.assertIsInstance(expected, str)
            self.assertRegex(actual, r"^-?[0-9]+\.[0-9]{2}\Z")
            self.assertEqual(Decimal(actual), Decimal(expected), field)
        else:
            self.assertEqual(actual, expected, field)

    def check_estimate(self, actual, expected, path=""):
        if isinstance(expected, dict):
            self.assertIsInstance(actual, dict, path)
            for key, value in expected.items():
                self.assertIn(key, actual, path)
                self.check_estimate(actual[key], value, f"{path}.{key}")
        elif isinstance(expected, list):
            self.assertIsInstance(actual, list, path)
            if path.endswith((".holds", ".signoffs", ".warnings")):
                self.assertCountEqual(
                    [json.dumps(row, sort_keys=True) for row in actual],
                    [json.dumps(row, sort_keys=True) for row in expected],
                )
            else:
                self.assertEqual(len(actual), len(expected), path)
                for idx, (got, want) in enumerate(zip(actual, expected)):
                    self.check_estimate(got, want, f"{path}[{idx}]")
        elif isinstance(actual, Fraction):
            self.assertEqual(actual, Fraction(expected), path)
        elif expected is None or isinstance(expected, bool):
            self.assertIs(actual, expected, path)
        else:
            self.assertEqual(actual, expected, path)


class AlignmentFixtureExamples(Compare):
    def test_fixture_structure(self):
        self.assertEqual(len(PRICING_EXAMPLES), 9)
        self.assertEqual(len(ESTIMATE_EXAMPLES), 12)
        for group in (PRICING_EXAMPLES, ESTIMATE_EXAMPLES):
            for name, case in group.items():
                with self.subTest(case=name):
                    self.assertIsInstance(case.get("working"), str)
                    self.assertTrue(case["working"].strip())

    def test_pricing_examples(self):
        for name, case in PRICING_EXAMPLES.items():
            with self.subTest(example=name):
                job = pricing_inputs(name)
                result = reviewed(job)
                self.assertEqual(job, case["inputs"])
                self.check_pricing(result, case["expected"])
                self.assertEqual(result, price(job, result["state"]))

    def test_estimate_examples(self):
        for name, case in ESTIMATE_EXAMPLES.items():
            with self.subTest(example=name):
                spec = estimate_inputs(name)
                result = calculate(spec)
                self.assertEqual(spec, case["inputs"])
                self.check_estimate(result, case["expected"])


class PricingAlignmentRules(Compare):
    def refuse(self, reason, job):
        with self.assertRaises(ValueError) as err:
            price(job)
        self.assertEqual(str(err.exception), reason)

    def test_default_markup_setting_must_be_absent_or_ten_percent(self):
        for bad in ("0.07", "0.12", "0", "0.099"):
            with self.subTest(default_markup=bad, job_markup=None):
                job = pricing_inputs("pricing.default_ten_percent_markup")
                job["settings"]["default_markup"] = bad
                self.refuse("default_markup_not_ten", job)
            with self.subTest(default_markup=bad, job_markup="client"):
                job = pricing_inputs("pricing.remeasured_341_vs_300")
                job["settings"]["default_markup"] = bad
                self.refuse("default_markup_not_ten", job)
        for ok in ("0.10", "0.1", "0.100"):
            with self.subTest(default_markup=ok):
                job = pricing_inputs("pricing.default_ten_percent_markup")
                job["settings"]["default_markup"] = ok
                result = reviewed(job)
                self.assertEqual(result["totals"]["markup_source"], "default")
                self.assertEqual(result["warnings"], [DEFAULT_WARNING])

    def test_pay_basis_refusals_and_lump_sum_rules(self):
        for bad in ("measured", "fixed", True, "other"):
            with self.subTest(pay_basis=bad):
                job = pricing_inputs("pricing.remeasured_341_vs_300")
                job["items"]["p1"]["pay_basis"] = bad
                self.refuse("unknown_pay_basis", job)

        # Lump sum: remeasured is refused with buildup.py's reason; fixed_quantity is allowed.
        with self.subTest(lump_sum="remeasured"):
            lump = pricing_inputs("pricing.equal_quantity_no_pay_basis")
            lump["items"]["p1"] = dict(
                words="Build model culvert",
                pay="lump_sum",
                quantity="1",
                unit="lump sum",
                pay_basis="remeasured",
                offers=[dict(id="p1-client", kind="client_job", job=lump["id"],
                             client=lump["client"], all_in=False, range=["5000.00"] * 3)],
            )
            self.refuse("lump_sum_cannot_be_remeasured", lump)
        with self.subTest(lump_sum="fixed_quantity"):
            lump = pricing_inputs("pricing.equal_quantity_no_pay_basis")
            lump["items"]["p1"] = dict(
                words="Build model culvert",
                pay="lump_sum",
                quantity="1",
                unit="lump sum",
                pay_basis="fixed_quantity",
                offers=[dict(id="p1-client", kind="client_job", job=lump["id"],
                             client=lump["client"], all_in=False, range=["5000.00"] * 3)],
            )
            result = reviewed(lump)
            self.assertIsNone(result["lines"]["p1"]["held"])
            self.assertEqual(result["lines"]["p1"]["form"], ["5600.00"] * 3)

        # Fixed sum: rejects pay_basis using pricing.py's invalid_fixed_sum guard.
        for basis in ("remeasured", "fixed_quantity"):
            with self.subTest(fixed_sum_pay_basis=basis):
                fixed = pricing_inputs("pricing.equal_quantity_no_pay_basis")
                fixed["items"]["p1"] = dict(
                    words="Buyer allowance",
                    pay="fixed_sum",
                    quantity="1",
                    unit="sum",
                    amount="1000.00",
                    pay_basis=basis,
                )
                self.refuse("invalid_fixed_sum", fixed)

    def test_blank_pay_basis_matches_omitted(self):
        for blank in (None, "", "  "):
            with self.subTest(pay_basis=blank):
                held_job = pricing_inputs("pricing.missing_pay_basis_hold")
                held_job["items"]["p1"]["pay_basis"] = blank
                held_result = price(held_job)
                self.assertEqual(held_result["lines"]["p1"]["held"], "missing_pay_basis")
                self.assertEqual(held_result["lines"]["p1"]["cost"], ["15464.35"] * 3)
                self.assertIsNone(held_result["lines"]["p1"]["form"])

                equal_job = pricing_inputs("pricing.equal_quantity_no_pay_basis")
                equal_job["items"]["p1"]["pay_basis"] = blank
                equal_result = reviewed(equal_job)
                self.assertIsNone(equal_result["lines"]["p1"]["held"])
                self.assertEqual(equal_result["lines"]["p1"]["form"], ["15120.00"] * 3)

    def test_explicit_client_ten_percent_has_no_default_warning(self):
        job = pricing_inputs("pricing.default_ten_percent_markup")
        job["markup"] = ["0.10", "0.10", "0.10"]
        result = reviewed(job)
        self.assertEqual(result["totals"]["markup_source"], "client")
        self.assertEqual(result["warnings"], [])
        self.assertEqual(result["lines"]["p1"]["form"], ["13200.00"] * 3)

    def test_changing_pay_basis_marks_line_stale_until_repriced(self):
        job = pricing_inputs("pricing.fixed_quantity_341_vs_300")
        before = reviewed(job)
        self.assertTrue(before["totals"]["final"])
        job["items"]["p1"]["pay_basis"] = "remeasured"
        stale = price(job, before["state"])
        self.assertEqual(stale["lines"]["p1"]["held"], "stale_price")
        self.assertFalse(stale["totals"]["final"])
        repriced = price(job, stale["state"], reprice=["p1"])
        self.assertIsNone(repriced["lines"]["p1"]["held"])
        self.assertEqual(repriced["lines"]["p1"]["form_rate"], ["50.79"] * 3)
        self.assertFalse(repriced["totals"]["final"])
        self.assertEqual(repriced["pending"], ["p1"])
        accepted = price(job, repriced["state"], accept=True)
        self.assertTrue(accepted["totals"]["final"])

    def test_default_markup_price_must_be_shown_before_acceptance(self):
        # Fresh draft with null markup cannot be accepted without first showing it.
        job = pricing_inputs("pricing.default_ten_percent_markup")
        with self.assertRaisesRegex(ValueError, "review_changed_inputs"):
            price(job, accept=True)
        shown = price(job)
        self.assertFalse(shown["totals"]["final"])
        self.assertEqual(shown["pending"], ["p1"])
        self.assertEqual(shown["totals"]["not_final"], ["new_price_not_accepted"])
        self.assertEqual(shown["totals"]["markup_source"], "default")
        self.assertEqual(shown["warnings"], [DEFAULT_WARNING])
        accepted = price(job, shown["state"], accept=True)
        self.assertTrue(accepted["totals"]["final"])
        self.assertEqual(accepted["pending"], [])

        # Switching an accepted client-markup draft to null markup also requires showing first.
        client_job = deepcopy(job)
        client_job["markup"] = ["0.12", "0.12", "0.12"]
        client_accepted = reviewed(client_job)
        self.assertTrue(client_accepted["totals"]["final"])
        with self.assertRaisesRegex(ValueError, "review_changed_inputs"):
            price(job, client_accepted["state"], accept=True)
        reshown = price(job, client_accepted["state"])
        self.assertFalse(reshown["totals"]["final"])
        self.assertEqual(reshown["pending"], ["p1"])
        self.assertEqual(reshown["totals"]["markup_source"], "default")
        self.assertEqual(reshown["warnings"], [DEFAULT_WARNING])
        reaccepted = price(job, reshown["state"], accept=True)
        self.assertTrue(reaccepted["totals"]["final"])

    def test_pre_change_state_with_moved_default_price_is_shown_before_acceptance(self):
        """A saved state that showed 11.04 / 22.08 cannot accept the moved 11.05 / 22.10 price."""
        job = pricing_inputs("pricing.default_markup_setting_is_ten")
        saved = PricingState(**PRE_CHANGE_SHOWN_STATE)
        first = price(job, saved, accept=True)
        self.assertEqual(first["lines"]["p1"]["form_rate"], ["11.05"] * 3)
        self.assertEqual(first["lines"]["p1"]["form"], ["22.10"] * 3)
        self.assertFalse(first["totals"]["final"])
        self.assertEqual(first["totals"]["not_final"], ["new_price_not_accepted"])
        self.assertEqual(first["pending"], ["p1"])
        self.assertEqual(first["totals"]["markup_source"], "default")
        self.assertEqual(first["warnings"], [DEFAULT_WARNING])
        second = price(job, first["state"], accept=True)
        self.assertTrue(second["totals"]["final"])
        self.assertEqual(second["pending"], [])


class EstimateAlignmentRules(Compare):
    def test_blank_markup_variants_use_ten_percent_and_client_ten_has_no_warning(self):
        for label, value in (("null", None), ("empty", ""), ("spaces", "  ")):
            with self.subTest(markup_rate=label):
                spec = estimate_inputs("estimate.default_markup_null")
                spec["markup_rate"] = value
                result = calculate(spec)
                self.assertEqual(result["markup_on_cost"], Fraction(1, 10))
                self.assertEqual(result["totals"]["markup_source"], "default")
                self.assertEqual(result["warnings"], [DEFAULT_WARNING])
                self.assertEqual(result["totals"]["bid_total"], "2860.00")

        explicit = estimate_inputs("estimate.default_markup_null")
        explicit["markup_rate"] = "0.10"
        result = calculate(explicit)
        self.assertEqual(result["markup_on_cost"], Fraction(1, 10))
        self.assertEqual(result["totals"]["markup_source"], "client")
        self.assertEqual(result["warnings"], [])
        self.assertEqual(result["totals"]["bid_total"], "2860.00")

    def test_blank_and_invalid_pay_basis_in_estimate(self):
        for blank in (None, "", "  "):
            with self.subTest(pay_basis=blank):
                held = estimate_inputs("estimate.missing_pay_basis_hold")
                held["lines"][0]["pay_basis"] = blank
                result = calculate(held)
                self.assertEqual(result["job_status"], "held")
                self.assertEqual(result["reason"], "missing_pay_basis")
                self.assertIsNone(result["totals"]["bid_total"])

                equal = estimate_inputs("estimate.equal_quantity_no_pay_basis")
                equal["lines"][0]["pay_basis"] = blank
                ok = calculate(equal)
                self.assertEqual(ok["job_status"], "priced")
                self.assertEqual(ok["totals"]["bid_total"], "13440.00")

        for bad in ("measured", "fixed", True):
            with self.subTest(unknown_pay_basis=bad):
                spec = estimate_inputs("estimate.remeasured_341_vs_300")
                spec["lines"][0]["pay_basis"] = bad
                result = calculate(spec)
                self.assertEqual(result["job_status"], "held")
                self.assertEqual(result["reason"], "unknown_pay_basis")
                self.assertIsNone(result["totals"]["bid_total"])

    def test_lump_sum_fixed_quantity_allowed_and_unit_spelling_checked(self):
        spec = estimate_inputs("estimate.lump_sum_cannot_be_remeasured")
        spec["lines"][0]["pay_basis"] = "fixed_quantity"
        ok = calculate(spec)
        self.assertEqual(ok["job_status"], "priced")
        self.assertEqual(ok["totals"]["bid_total"], "500.00")

        spelled = estimate_inputs("estimate.lump_sum_cannot_be_remeasured")
        spelled["lines"][0]["unit"] = "Lump Sum."
        held = calculate(spelled)
        self.assertEqual(held["job_status"], "held")
        self.assertEqual(held["reason"], "lump_sum_cannot_be_remeasured")

    def test_nonpositive_measured_quantity_holds(self):
        for bad in ("0", "-5"):
            with self.subTest(measured_quantity=bad):
                spec = estimate_inputs("estimate.remeasured_341_vs_300")
                spec["lines"][0]["measured_quantity"] = bad
                result = calculate(spec)
                self.assertEqual(result["job_status"], "held")
                self.assertEqual(result["reason"], "nonpositive_quantity")
                self.assertIsNone(result["totals"]["bid_total"])


if __name__ == "__main__":
    unittest.main()
