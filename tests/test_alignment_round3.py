"""Round 3: the two gaps Astra's re-check found on PR 21 (lead's fixes)."""

import unittest

from freebid.estimate import calculate
from tests.test_alignment_round2 import estimate_inputs, pricing_inputs, reviewed


class RoundThree(unittest.TestCase):
    def test_a_blank_column_is_not_a_difference_that_needs_a_note(self):
        # Printed 100, measured 100 and 100 with the middle column blank, no note:
        # the line holds with missing_quantity and its sibling keeps its price.
        job = pricing_inputs("pricing.blank_measurement_column_holds")
        line = job["items"]["p1"]
        line["quantity"] = "100"
        line["our_quantity"]["range"] = ["100", None, "100"]
        line["our_quantity"].pop("note", None)
        result = reviewed(job)
        self.assertEqual(result["lines"]["p1"]["held"], "missing_quantity")
        self.assertEqual(result["lines"]["p2"]["form"], ["220.00"] * 3)

    def test_a_reviewed_zero_must_be_a_zero(self):
        # 3 x $0.001 rounds to a $0.00 cost, but it is not a zero rate: the review
        # flags do not let it through.
        spec = estimate_inputs("estimate.form_rate_rounds_to_zero_tiny_cost")
        spec["lines"][0]["resources"][0].update(
            zero_rate_reason="Owner supplies it", zero_rate_reviewed=True)
        result = calculate(spec)
        self.assertEqual(result["holds"], [{"line": "tiny-1", "reason": "form_rate_rounds_to_zero"}])

    def test_a_true_reviewed_zero_still_prices(self):
        spec = estimate_inputs("estimate.form_rate_rounds_to_zero_tiny_cost")
        spec["lines"][0]["resources"][0].update(
            rate="0.00", zero_rate_reason="Owner supplies it", zero_rate_reviewed=True)
        result = calculate(spec)
        self.assertEqual(result["holds"], [])
        self.assertEqual(result["lines"][0]["extension"], "0.00")


if __name__ == "__main__":
    unittest.main()
