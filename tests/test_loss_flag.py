"""Check which lines are below cost, against answers written before the code changed.

A loss is judged on what we expect to be paid, never on the form's own amount."""

import unittest
from copy import deepcopy
from fractions import Fraction
from itertools import product
from pathlib import Path

from freebid.buildup import price as build_up
from freebid.codec import decode
from freebid.estimate import calculate
from freebid.pricing import price


CASES = decode(Path(__file__).with_name("loss_examples.json").read_bytes())
SETTINGS = {"low_bid_line": {"rate": "0.08", "in_force_from": "2034-01-01", "in_force_until": None,
                             "cover_must_exceed": "0.6"},
            "range_limits": {"low_at_most": "0.90", "high_at_least": "1.15"}}


def job(case):
    item = dict(words="Lay painted curb blocks", pay="measured", quantity=case["form_quantity"], unit="m2")
    if case["kind"] == "fixed_sum":
        item.update(pay="fixed_sum", unit="sum", amount=case["unit_cost"][1])
    else:
        item["offers"] = [dict(id="p1-client", kind="client_job", job="job-loss", client="client-maple",
                               all_in=case["kind"] == "all_in", range=list(case["unit_cost"]))]
        if case["our_quantity"]:
            item["our_quantity"] = dict(range=list(case["our_quantity"]), label="VERIFIED", note="Ours is measured.")
        if case["pay_basis"]:
            item["pay_basis"] = case["pay_basis"]
    return dict(id="job-loss", client="client-maple", paid=False, kind="civil", whole_job=False,
                pricing_date="2034-06-15", saved_rate_max_age_days=None, markup=[case["markup"]] * 3,
                settings=deepcopy(SETTINGS), items=dict(p1=item))


def in_estimate(form, ours, cost, markup, basis):
    line = dict(allocation_id="p1", pay_quantity=form, measured_quantity=ours, unit="m2", pay_basis=basis,
                included=True, price_basis="build_up",
                resources=[dict(id="work", kind="unit_cost", quantity=ours, rate=cost)])
    return calculate(dict(indirect_pool="0", markup_rate=markup, lines=[line]))


def in_build_up(form, ours, cost, markup, basis):
    item = dict(allocation_id="p1", words="Lay painted curb blocks", pay_quantity=form, unit="m2", pay_basis=basis,
                included=True, price_basis="build_up",
                activity=dict(quantity=ours, unit="m2", production_per_hour="1"),
                resources=[dict(id="blocks", kind="material", rate=cost, waste_rate="0")])
    return build_up(dict(id="job-loss", paid=False, markup_rate=markup, sources=[], items={"1": item},
                         optional_items={}, buyer_fixed={}, shared_costs={},
                         takes_no_shared_cost={"1": "A single line with no shared cost."}))


def loses(result):
    return any(row["type"] == "loss_acknowledgement" for row in result["signoffs"])


class LossFlag(unittest.TestCase):
    def test_examples(self):
        self.assertEqual(len(CASES), 20)
        self.assertEqual({case["expected"]["below_cost"] for case in CASES}, {True, False})
        for case in CASES:
            with self.subTest(case=case["id"]):
                result, expected = price(job(case)), case["expected"]
                line = result["lines"]["p1"]
                self.assertIsNone(line["held"])
                for field, name in (("cost", "cost"), ("form_rate", "rate"), ("form", "form"),
                                    ("form_less_cost", "form_less_cost")):
                    self.assertEqual(line[field], expected[name], field)
                self.assertEqual(result["totals"]["below_cost"], ["p1"] if expected["below_cost"] else [])
                # A loss is a warning. It never stops or changes the total.
                self.assertEqual(result["totals"]["form_total"], expected["form"])

    def test_a_held_line_is_never_below_cost(self):
        case = next(case for case in CASES if case["expected"]["below_cost"] and case["our_quantity"])
        held = job(case)
        del held["items"]["p1"]["pay_basis"]
        result = price(held)
        self.assertEqual(result["lines"]["p1"]["held"], "missing_pay_basis")
        self.assertEqual(result["totals"]["below_cost"], [])

    def test_the_three_calculators_agree(self):
        seen = {True: 0, False: 0}
        grid = product(("3", "5", "100", "300"), ("3", "5", "100", "341"), ("0.334", "10.04", "45.35"),
                       ("0", "0.10", "0.12"), ("remeasured", "fixed_quantity"))
        for form, ours, cost, markup, basis in grid:
            with self.subTest(form=form, ours=ours, cost=cost, markup=markup, basis=basis):
                case = dict(kind="measured", form_quantity=form, our_quantity=[ours] * 3, unit_cost=[cost] * 3,
                            markup=markup, pay_basis=basis)
                result = price(job(case))
                flagged, held = bool(result["totals"]["below_cost"]), result["lines"]["p1"]["held"]
                estimate, built = (calculator(form, ours, cost, markup, basis) for calculator in (in_estimate, in_build_up))
                for other in (estimate, built):
                    self.assertEqual([row["reason"] for row in other["holds"]], [held] if held else [])
                if held:
                    self.assertEqual((held, flagged), ("form_rate_rounds_to_zero", False))
                    continue
                line = estimate["lines"][0]
                self.assertEqual(result["lines"]["p1"]["form_rate"][1], line["offered_rate"])
                self.assertEqual(flagged, loses(estimate))
                self.assertEqual(flagged, loses(built))
                self.assertEqual(flagged, Fraction(line["contribution"]) < 0)
                seen[flagged] += 1
        self.assertTrue(all(seen.values()), seen)


if __name__ == "__main__":
    unittest.main()
