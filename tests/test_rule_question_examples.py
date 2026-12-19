"""The invented cases for the rule questions add up and use real codes.

Another model wrote `rule_question_examples.json` from the rulings, not from the writer's sums. These
tests check the file itself: every sum, code, unit and wrong reading. Whether
the rules lead a reader to the same answers is tried by fresh readers, not here.
"""

import ast
import json
import math
import operator
import unittest
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from freebid.measure import PI

ROOT = Path(__file__).resolve().parent.parent
CASES = json.loads((ROOT / "tests/rule_question_examples.json").read_text("utf-8"))["cases"]
QUESTIONS = {str(n) for n in range(1, 15)} | {f"{k}{n}" for k in "Ur" for n in range(1, 10)} | \
    {f"s{n}" for n in range(1, 6)} | {f"t{n}" for n in range(1, 15)} | \
    {f"v{n}" for n in range(1, 6)} | {"w1"}
OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
             ast.Div: operator.truediv, ast.Pow: operator.pow}


def codes(name, rows):
    data = json.loads((ROOT / "rules" / name).read_text("utf-8"))
    return {row["code"]: row["unit"] for row in data[rows]}


PARTS = codes("lump_sum_parts.json", "parts")
ITEMS = codes("standard_items.json", "items")


def work(node):
    """Work a sum of plain numbers, math.floor, math.ceil and math.pi only."""
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return Decimal(str(node.value))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -work(node.operand)
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](work(node.left), work(node.right))
    if isinstance(node, ast.Attribute) and ast.unparse(node) == "math.pi":
        return PI
    if isinstance(node, ast.Call) and len(node.args) == 1 and not node.keywords:
        rounding = {"math.floor": math.floor, "math.ceil": math.ceil}[ast.unparse(node.func)]
        return Decimal(rounding(work(node.args[0])))
    raise ValueError(ast.unparse(node))


def text(sum_):
    value = work(ast.parse(sum_, mode="eval").body)
    return str(value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


class RuleQuestionExamples(unittest.TestCase):
    def test_every_question_has_cases(self):
        self.assertEqual(len({case["id"] for case in CASES}), len(CASES))
        self.assertEqual({case["question"] for case in CASES}, QUESTIONS)

    def test_every_figure_is_its_sum(self):
        for case in CASES:
            for rows, sums in (("expect", "working"), ("wrong", "wrong_working")):
                for key, row in case[rows].items():
                    with self.subTest(case=case["id"], row=key, side=rows):
                        if row["quantity"] is None:
                            self.assertEqual(row["kind"], "unresolved")
                            self.assertNotIn(key, case[sums])
                        else:
                            self.assertEqual(text(case[sums][key]), row["quantity"])

    def test_codes_units_and_kinds_are_real(self):
        for case in CASES:
            for side, key, row in ((side, key, row) for side in ("expect", "wrong")
                                   for key, row in case[side].items()):
                with self.subTest(case=case["id"], row=key, side=side):
                    self.assertIn(row["kind"], {"drawing", "measured", "unresolved"})
                    line, _, part = key.partition("/")
                    if part and part != "open":
                        self.assertEqual(row["unit"], PARTS[part])
                    elif line in ITEMS:
                        self.assertEqual(row["unit"], ITEMS[line])

    def test_the_wrong_reading_gives_another_answer(self):
        for case in CASES:
            with self.subTest(case=case["id"]):
                right, wrong = case["expect"], case["wrong"]
                differs = right.keys() != wrong.keys()
                for key in right.keys() & wrong.keys():
                    a, b = right[key], wrong[key]
                    if (a["kind"] == "unresolved") != (b["kind"] == "unresolved"):
                        differs = True
                    elif a["quantity"] is not None and b["quantity"] is not None:
                        high, low = sorted((Decimal(a["quantity"]), Decimal(b["quantity"])))[::-1]
                        differs |= high > 0 and (high - low) / high > Decimal("0.02")
                self.assertTrue(differs)


if __name__ == "__main__":
    unittest.main()
