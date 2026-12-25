"""Compare hand-worked alignment answers for pricing and estimates."""

import json
import unittest
from decimal import Decimal
from fractions import Fraction

from freebid.pricing import price

PRICING_AMOUNTS = {"cost", "form_rate", "form", "form_less_cost", "our_cost", "known_cost",
                   "form_total", "priced_subtotal", "forecast", "worth", "covered", "eligible",
                   "resting_on_guesses"}


def reviewed(job):
    draft = price(job)
    return price(job, draft["state"], accept=True)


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
