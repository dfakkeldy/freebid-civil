"""Check every held job in full, against answers written before the rework."""

import json
import unittest
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

from freebid.buildup import price
from freebid.codec import decode
from test_build_up import EXACT, NAMES, NUMBER, change


RAW = Path(__file__).with_name("held_examples.json").read_bytes()
DATA = decode(RAW)
# The file compares these as sets. Counting the rows as well finds a reason given twice.
SETS = {"waiting_on", "holds", "pending", "held_items", "priced_items", "not_final", "signoffs"}
# Figures that the result shows and the file never mentions. Anything else it leaves out must be empty.
UNPINNED = {"state", "warnings", "shared_costs/*/components", "supply_options/*/item", "sensitivity/*/item",
            "lines/*/delivered/*/cost_per_extra_km"}


def fresh():
    return deepcopy(DATA["job"]["inputs"])


def plain(row):
    return json.dumps(row, sort_keys=True)


def differences(actual, expected, path=()):
    """List every field that differs. A field that the file leaves out must be absent or empty."""
    where = "/".join(map(str, path))
    field = path[-1] if path else None
    if isinstance(expected, dict) and isinstance(actual, dict):
        found = []
        for key in expected.keys() | actual.keys():
            if key in expected:
                found += differences(actual.get(key, "absent"), expected[key], (*path, key))
            elif actual[key] not in (None, {}, []) and pattern((*path, key)) not in UNPINNED:
                found.append(f"{where}/{key}: {actual[key]!r} is not in the file")
        return found
    if field in SETS and isinstance(expected, list) and isinstance(actual, list):
        return [] if sorted(map(plain, actual)) == sorted(map(plain, expected)) else [
            f"{where}: {actual!r} is not {expected!r}"]
    if isinstance(expected, list) and isinstance(actual, list) and len(actual) == len(expected):
        return [row for index, pair in enumerate(zip(actual, expected)) for row in differences(*pair, (*path, index))]
    if isinstance(expected, str) and isinstance(actual, str) and NUMBER.fullmatch(expected) \
            and NUMBER.fullmatch(actual) and not NAMES & set(path[-2:]):
        # Dollars always print two decimals. Hours and tonnes may be spelled another way.
        if Fraction(actual) == Fraction(expected) and (actual == expected or EXACT & set(path)):
            return []
    return [] if type(actual) is type(expected) and actual == expected else [
        f"{where}: {actual!r} is not {expected!r}"]


def pattern(path):
    """Write a path with a star for each name or place, so one entry covers every row."""
    return "/".join("*" if index % 2 else str(part) for index, part in enumerate(path))


class HeldExamples(unittest.TestCase):
    maxDiff = None

    def check(self, result, expected):
        expected = deepcopy(expected)
        for words in expected["buyer_form"].pop("must_not_appear", []):
            self.assertNotIn(words, json.dumps(result["buyer_form"], ensure_ascii=False))
        if "sensitivity" in expected:
            expected["sensitivity"] = [expected["sensitivity"]]
        self.assertEqual(sorted(differences(result, expected)), [])

    def refuse(self, job):
        with self.assertRaises(ValueError) as refusal:
            price(job)
        self.assertIs(type(refusal.exception), ValueError)

    def test_fixture_is_untouched(self):
        self.assertEqual(sha256(RAW).hexdigest(), "44c7c4d4b4c1e50d01fc68d9df391b6d18bb719fcda5f20675fd9bc91079ae39")
        self.assertEqual((len(DATA["cases"]), len(DATA["refused"])), (56, 17))
        self.assertEqual([len(row["steps"]) for row in DATA["sequences"]], [4, 4, 4, 5, 4, 4])

    def test_job(self):
        self.check(price(fresh()), DATA["job"]["expected"])

    def test_every_case(self):
        for case in DATA["cases"]:
            with self.subTest(case=case["id"]):
                self.check(price(change(fresh(), case["set"])), case["expect"])

    def test_every_refusal(self):
        for case in DATA["refused"]:
            with self.subTest(case=case["id"]):
                self.assertIsNotNone(case["expect"]["rejected"])
                self.refuse(change(fresh(), case["set"]))

    def test_every_sequence(self):
        for case in DATA["sequences"]:
            job = fresh()
            state = price(job)["state"]
            for number, step in enumerate(case["steps"]):
                with self.subTest(sequence=case["id"], step=number):
                    self.assertIn(step["do"], ("edit", "addendum", "reprice", "accept"))
                    change(job, step.get("set", {}))
                    # An edit is our own reviewed change, so it makes a fresh basis for the items it touches.
                    # An addendum is the buyer's change, so it does not.
                    fresh_basis = {"reprice": [step.get("item")], "edit": sorted(
                        {path.split("/")[2] for path in step.get("set", {}) if path.startswith("/items/")})}
                    result = price(job, state, accept=step["do"] == "accept", reprice=fresh_basis.get(step["do"], ()))
                    state = result["state"]
                    self.check(result, step["expect"])

    def test_the_comparison_notices_every_kind_of_difference(self):
        """A comparer that is too kind would pass anything, so break a good answer a few ways."""
        good = price(fresh())
        for field, value in (("totals/margin", "known"), ("lines/1/form/1", "3014.41"), ("lines/1/form/1", "3014.4"),
                             ("lines/6/direct", ["0.00"] * 3), ("lines/6/components", {"kit": None}),
                             ("holds/-", {"item": "1", "reason": "missing_unit"}), ("pending", ["1"]),
                             ("buyer_form/rows/0/form", None), ("totals/extra", "1.00"),
                             ("shared_costs/foreman/shares/1/1", None), ("excluded", {})):
            with self.subTest(field=field), self.assertRaises(self.failureException):
                self.check(change(dict(deepcopy({k: v for k, v in good.items() if k != "state"})),
                                  {"/" + field: value}), DATA["job"]["expected"])


if __name__ == "__main__":
    unittest.main()
