"""Round 2 expected answers pinning Astra's seven fault-hunt findings against buildup.py.

Covers:
1. Zero rates: any column whose form rate rounds to $0.00 holds with form_rate_rounds_to_zero.
2. Estimate margin: margin_on_sale and known_contribution use expected paid revenue.
3. Override review: estimate.py binds overrides to pay_basis and measured_quantity.
4. Lump-sum units: text/unit validation and spelling in estimate.py; lump sum measured at 12
   in the same unit with no pay_basis holds with missing_pay_basis in pricing.py.
5. Pricing units and blank columns: m2/m² equality; blank measurement -> missing_quantity;
   blank markup -> missing_markup.
6. Estimate markup over 100%: markup_rate above 1 refused with not_a_fraction.
7. Stale fault_checks prose in tests/pricing_examples.json.
"""

import json
import unittest
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from freebid.codec import decode
from freebid.estimate import calculate
from freebid.pricing import price


RAW = Path(__file__).with_name("alignment_round2_examples.json").read_bytes()
DATA = decode(RAW)
PRICING_EXAMPLES = {case["id"]: case for case in DATA["pricing_examples"]}
ESTIMATE_EXAMPLES = {case["id"]: case for case in DATA["estimate_examples"]}
ESTIMATE_REFUSALS = {case["id"]: case for case in DATA["estimate_refusals"]}
# These approvals are from before a review recorded a unit or a markup. Each gets the ones its own case gives.
EARLIER = deepcopy(ESTIMATE_EXAMPLES["estimate.reviewed_override_bound_to_pay_basis_and_measured"]["inputs"])
for _case in ESTIMATE_EXAMPLES.values():
    for _line in _case["inputs"]["lines"]:
        if "override" in _line:
            _line["override"]["bound_to"].update(unit=_line["unit"], markup_rate=_case["inputs"]["markup_rate"])
PRICING_FIXTURE = decode(Path(__file__).with_name("pricing_examples.json").read_bytes())

PRICING_AMOUNTS = {"cost", "form_rate", "form", "form_less_cost", "our_cost", "known_cost",
                   "form_total", "priced_subtotal", "forecast", "worth", "covered", "eligible",
                   "resting_on_guesses"}


def reviewed(job):
    draft = price(job)
    return price(job, draft["state"], accept=True)


def pricing_inputs(name):
    return deepcopy(PRICING_EXAMPLES[name]["inputs"])


def estimate_inputs(name):
    return deepcopy(ESTIMATE_EXAMPLES[name]["inputs"])


def refusal_inputs(name):
    return deepcopy(ESTIMATE_REFUSALS[name]["inputs"])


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


class Round2FixtureExamples(Compare):
    def test_fixture_structure(self):
        self.assertEqual(len(PRICING_EXAMPLES), 6)
        self.assertEqual(len(ESTIMATE_EXAMPLES), 10)
        self.assertEqual(len(ESTIMATE_REFUSALS), 1)
        for group in (PRICING_EXAMPLES, ESTIMATE_EXAMPLES, ESTIMATE_REFUSALS):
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

    def test_estimate_refusals(self):
        for name, case in ESTIMATE_REFUSALS.items():
            with self.subTest(example=name):
                spec = refusal_inputs(name)
                with self.assertRaises(ValueError) as err:
                    calculate(spec)
                self.assertEqual(str(err.exception), case["expected"]["rejected"])


class Round2PricingRules(Compare):
    def test_all_in_offer_rounding_to_zero_holds_in_any_column(self):
        job = pricing_inputs("pricing.form_rate_rounds_to_zero_all_columns")
        job["items"]["p1"]["offers"][0].update(all_in=True, range=["0.003", "0.005", "0.01"])
        result = reviewed(job)
        self.assertEqual(result["lines"]["p1"]["held"], "form_rate_rounds_to_zero")
        self.assertIsNone(result["lines"]["p1"]["form_rate"])
        self.assertIsNone(result["lines"]["p1"]["form"])
        self.assertFalse(result["totals"]["final"])
        self.assertEqual(result["totals"]["not_final"], ["held_line"])

    def test_lump_sum_same_unit_spelling_holds_and_other_unit_prices(self):
        # Same unit via _same_unit ("Lump Sum.") holds with missing_pay_basis.
        spelled = pricing_inputs("pricing.lump_sum_measured_12_no_pay_basis")
        spelled["items"]["p1"]["our_quantity"]["unit"] = "Lump Sum."
        held = reviewed(spelled)
        self.assertEqual(held["lines"]["p1"]["held"], "missing_pay_basis")
        self.assertEqual(held["lines"]["p1"]["cost"], ["1200.00"] * 3)
        self.assertIsNone(held["lines"]["p1"]["form"])

        # Explicit fixed_quantity settles the same-unit lump sum.
        fixed = pricing_inputs("pricing.lump_sum_measured_12_no_pay_basis")
        fixed["items"]["p1"]["pay_basis"] = "fixed_quantity"
        ok = reviewed(fixed)
        self.assertIsNone(ok["lines"]["p1"]["held"])
        self.assertEqual(ok["lines"]["p1"]["form_rate"], ["1320.00"] * 3)
        self.assertEqual(ok["lines"]["p1"]["form"], ["1320.00"] * 3)
        self.assertTrue(ok["totals"]["final"])

        # A measurement in another unit (m2 vs lump sum) still prices, matching buildup.py.
        other_unit = pricing_inputs("pricing.lump_sum_measured_12_no_pay_basis")
        other_unit["items"]["p1"]["our_quantity"]["unit"] = "m2"
        priced = reviewed(other_unit)
        self.assertIsNone(priced["lines"]["p1"]["held"])
        self.assertEqual(priced["lines"]["p1"]["form_rate"], ["1320.00"] * 3)
        self.assertEqual(priced["lines"]["p1"]["form"], ["1320.00"] * 3)
        self.assertTrue(priced["totals"]["final"])

    def test_unit_spelling_variants_in_pricing(self):
        for item_unit, meas_unit in (
            ("m2", "M2."),
            ("m2", "M²."),
            ("m3", "m³"),
            ("m3 loose", "M³ loose."),
        ):
            with self.subTest(item_unit=item_unit, meas_unit=meas_unit):
                job = pricing_inputs("pricing.unit_m2_matches_superscript")
                job["items"]["p1"]["unit"] = item_unit
                job["items"]["p1"]["our_quantity"]["unit"] = meas_unit
                result = reviewed(job)
                self.assertIsNone(result["lines"]["p1"]["held"])
                self.assertEqual(result["lines"]["p1"]["form_rate"], ["11.00"] * 3)
                self.assertEqual(result["lines"]["p1"]["form"], ["1100.00"] * 3)

        # Without pay_basis, m2 vs m² holds with missing_pay_basis (not unit_mismatch).
        no_basis = pricing_inputs("pricing.unit_m2_matches_superscript")
        del no_basis["items"]["p1"]["pay_basis"]
        held = reviewed(no_basis)
        self.assertEqual(held["lines"]["p1"]["held"], "missing_pay_basis")
        self.assertEqual(held["lines"]["p1"]["cost"], ["1200.00"] * 3)

        # A figure inside a compound unit is not stripped: 103 m3 != 10³ m³ (matching buildup.py).
        mismatch = pricing_inputs("pricing.unit_m2_matches_superscript")
        mismatch["items"]["p1"]["unit"] = "103 m3"
        mismatch["items"]["p1"]["our_quantity"]["unit"] = "10³ m³"
        with self.assertRaises(ValueError) as err:
            price(mismatch)
        self.assertEqual(str(err.exception), "unit_mismatch")

    def test_blank_measurement_variants_and_inversion(self):
        for values in (["80", "", "120"], ["80", "  ", "120"], [None, None, None]):
            with self.subTest(our_quantity=values):
                job = pricing_inputs("pricing.blank_measurement_column_holds")
                job["items"]["p1"]["our_quantity"]["range"] = values
                result = reviewed(job)
                self.assertEqual(result["lines"]["p1"]["held"], "missing_quantity")
                self.assertIsNone(result["lines"]["p1"]["cost"])
                self.assertEqual(result["lines"]["p2"]["form"], ["220.00"] * 3)

        # Fixed-quantity with blank measurement column still holds missing_quantity (cost is unknown).
        fixed = pricing_inputs("pricing.blank_measurement_column_holds")
        fixed["items"]["p1"]["pay_basis"] = "fixed_quantity"
        result = reviewed(fixed)
        self.assertEqual(result["lines"]["p1"]["held"], "missing_quantity")
        self.assertIsNone(result["lines"]["p1"]["cost"])

        # Non-blank columns out of order still refuse as inverted_quantity.
        inverted = pricing_inputs("pricing.blank_measurement_column_holds")
        inverted["items"]["p1"]["our_quantity"]["range"] = ["120", None, "80"]
        with self.assertRaises(ValueError) as err:
            price(inverted)
        self.assertEqual(str(err.exception), "inverted_quantity")

    def test_blank_markup_variants_all_in_and_inversion(self):
        for values in (["0.05", "", "0.15"], ["0.05", "  ", "0.15"], [None, None, None]):
            with self.subTest(markup=values):
                job = pricing_inputs("pricing.blank_markup_column_holds")
                job["markup"] = values
                result = reviewed(job)
                self.assertEqual(result["lines"]["p1"]["held"], "missing_markup")
                self.assertEqual(result["lines"]["p1"]["cost"], ["1000.00"] * 3)
                self.assertEqual(result["totals"]["markup_source"], "client")
                self.assertEqual(result["warnings"], [])

        # An all-in offer needs no markup and still prices when markup has a blank column.
        all_in = pricing_inputs("pricing.blank_markup_column_holds")
        all_in["items"]["p1"]["offers"][0]["all_in"] = True
        priced = reviewed(all_in)
        self.assertIsNone(priced["lines"]["p1"]["held"])
        self.assertEqual(priced["lines"]["p1"]["form"], ["1000.00"] * 3)
        self.assertEqual(priced["totals"]["form_total"], ["1500.00"] * 3)
        self.assertTrue(priced["totals"]["final"])

        # Non-blank columns out of order still refuse as inverted_markup.
        inverted = pricing_inputs("pricing.blank_markup_column_holds")
        inverted["markup"] = ["0.15", None, "0.05"]
        with self.assertRaises(ValueError) as err:
            price(inverted)
        self.assertEqual(str(err.exception), "inverted_markup")


class Round2EstimateRules(Compare):
    def test_remeasured_margin_when_measured_is_less_than_printed(self):
        # $100 cost, 10% markup, 100 printed, 10 measured -> rate $11.00,
        # extension $1,100.00, expected paid $110.00, contribution $10.00, margin 1/11 (not 1/110).
        spec = estimate_inputs("estimate.remeasured_margin_on_paid_revenue")
        spec["lines"][0]["pay_quantity"] = "100"
        spec["lines"][0]["measured_quantity"] = "10"
        result = calculate(spec)
        self.assertEqual(result["job_status"], "priced")
        self.assertEqual(result["lines"][0]["offered_rate"], "11.00")
        self.assertEqual(result["lines"][0]["extension"], "1100.00")
        self.assertEqual(result["lines"][0]["contribution"], "10.00")
        self.assertEqual(result["totals"]["bid_total"], "1100.00")
        self.assertEqual(result["totals"]["known_contribution"], "10.00")
        self.assertEqual(result["totals"]["margin_on_sale"], Fraction(1, 11))

    def test_override_binding_edge_cases(self):
        # An old bound_to that omits pay_basis and measured_quantity must be stale on a remeasured line.
        unbound = estimate_inputs("estimate.stale_override_pay_basis_changed")
        unbound["lines"][0]["override"]["bound_to"] = dict(
            pay_quantity="100", loaded_cost="100.00", allocated_indirect="0.00", unit="m", markup_rate="0.10",
        )
        result = calculate(unbound)
        self.assertEqual(result["job_status"], "held")
        self.assertEqual(result["reason"], "stale_override")
        self.assertIsNone(result["lines"][0]["offered_rate"])
        self.assertEqual(result["holds"], [dict(line="ov-1", reason="stale_override", loss_if_kept="89.00")])

        # Equivalent decimal spelling for measured_quantity ("10.0" vs "10") stays bound.
        spelling = estimate_inputs("estimate.reviewed_override_bound_to_pay_basis_and_measured")
        spelling["lines"][0]["override"]["bound_to"]["measured_quantity"] = "10.0"
        ok = calculate(spelling)
        self.assertEqual(ok["job_status"], "priced")
        self.assertEqual(ok["lines"][0]["offered_rate"], "11.50")

        # The same approval as first saved names no unit or markup, so it waits for a new review.
        old = calculate(EARLIER)
        self.assertEqual(old["holds"], [dict(line="ov-3", reason="stale_override")])
        self.assertEqual(old["lines"][0]["withdrawn_offer"],
                         dict(offered_rate="11.50", extension="1150.00", contribution_at_new_cost="15.00"))
        self.assertIsNone(old["totals"]["bid_total"])

    def test_lump_sum_unit_spelling_and_whitespace_in_estimate(self):
        # Outer spaces hold with invalid text unit even with pay_quantity 2 and no pay_basis.
        spaced_qty = estimate_inputs("estimate.lump_sum_spelled_quantity_two")
        spaced_qty["lines"][0]["unit"] = " lump sum "
        held = calculate(spaced_qty)
        self.assertEqual(held["job_status"], "held")
        self.assertEqual(held["reason"], "invalid text unit")

        # Valid case/period variants match lump sum as in buildup.py.
        for unit in ("LUMP SUM", "Lump Sum", "lump sum."):
            with self.subTest(unit=unit):
                qty2 = estimate_inputs("estimate.lump_sum_spelled_quantity_two")
                qty2["lines"][0]["unit"] = unit
                res_qty = calculate(qty2)
                self.assertEqual(res_qty["job_status"], "held")
                self.assertEqual(res_qty["reason"], "lump_sum_quantity_must_be_one")

                rem = estimate_inputs("estimate.lump_sum_outer_spaces_rejected")
                rem["lines"][0]["unit"] = unit
                res_rem = calculate(rem)
                self.assertEqual(res_rem["job_status"], "held")
                self.assertEqual(res_rem["reason"], "lump_sum_cannot_be_remeasured")

        # Blank units still hold with missing_unit (matching buildup.py and section_p.json).
        for blank in (None, "", "   "):
            with self.subTest(blank_unit=blank):
                spec = estimate_inputs("estimate.lump_sum_spelled_quantity_two")
                spec["lines"][0]["unit"] = blank
                res = calculate(spec)
                self.assertEqual(res["job_status"], "held")
                self.assertEqual(res["reason"], "missing_unit")

    def test_markup_fraction_boundaries(self):
        for over in ("1.01", "1.5", "2"):
            with self.subTest(markup_rate=over):
                spec = refusal_inputs("estimate.markup_over_one_hundred_percent")
                spec["markup_rate"] = over
                with self.assertRaises(ValueError) as err:
                    calculate(spec)
                self.assertEqual(str(err.exception), "not_a_fraction")

        # Exactly 100% ("1" / "1.00") is a valid fraction, matching buildup.py and pricing.py.
        for hundred in ("1", "1.00"):
            with self.subTest(markup_rate=hundred):
                spec = refusal_inputs("estimate.markup_over_one_hundred_percent")
                spec["markup_rate"] = hundred
                result = calculate(spec)
                self.assertEqual(result["job_status"], "priced")
                self.assertEqual(result["totals"]["bid_total"], "200.00")


class Round2FixtureProse(unittest.TestCase):
    def test_pricing_fault_check_matches_revised_markup_rule(self):
        entry = next(
            row for row in PRICING_FIXTURE["fault_checks"]
            if "markup.on_unit_price" in row["caught_by"]
        )
        self.assertNotEqual(entry["fault"], "Work the form price back from a rounded line cost")
        self.assertIn("unit price", entry["fault"].lower())
        self.assertIn("line cost", entry["fault"].lower())


if __name__ == "__main__":
    unittest.main()
