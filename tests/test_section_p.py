"""Run the independent examples without using expected values as inputs."""

import json
import unittest
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

from freebid import estimate, resources
from freebid.resources import cents, money, number

DATA = json.loads(Path(__file__).with_name("section_p.json").read_text(encoding="utf-8"))
CASES = {case["id"]: case for case in DATA["worked_examples"]}
BOUNDARY = DATA["boundary_cases"]
HOLDS = DATA["hold_cases"]


def single(line):
    return dict(indirect_pool="0", markup_rate="0", lines=[line])


def run(inputs):
    if "source_case" in inputs:
        job = deepcopy(CASES[inputs["source_case"]]["inputs"])
        change = inputs["change"]
        if "line" in change:
            row = next(x for x in job["lines"] if x["allocation_id"] == change["line"])
            row["loaded_cost"] = change["loaded_cost_to"]
        else:
            job.update(change)
        inputs = job
    return estimate.calculate(inputs)


class Examples(unittest.TestCase):
    def compare(self, actual, expected, path=""):
        """Fields absent from an answer are unspecified. Arrays must be complete."""
        if isinstance(expected, dict):
            for key, value in expected.items():
                self.assertIn(key, actual, path)
                self.compare(actual[key], value, path + "." + key)
        elif isinstance(expected, list):
            self.assertEqual(len(actual), len(expected), path)
            for i, (a, e) in enumerate(zip(actual, expected)):
                self.compare(a, e, f"{path}[{i}]")
        elif isinstance(actual, Fraction):
            self.assertEqual(actual, Fraction(expected), path)
        else:
            self.assertEqual(actual, expected, path)

    def check_job(self, case):
        spec = deepcopy(case["inputs"])
        answer = case["expected"].copy()
        result = run(spec)
        self.assertEqual(spec, case["inputs"])
        self.assertEqual(result, run(json.loads(json.dumps(spec))))
        if "change_in_bid_from" in answer:
            previous = answer.pop("change_in_bid_from")
            old = run(CASES[previous["case"]]["inputs"])["totals"]["bid_total"]
            self.assertEqual(Fraction(result["totals"]["bid_total"]) - Fraction(old),
                             Fraction(previous["amount"]))
        if "label_check" in answer:
            answer.pop("label_check")
            self.assertEqual(result["markup_on_cost"], number(spec["markup_rate"]))
            self.assertNotEqual(result["markup_on_cost"], result["totals"]["margin_on_sale"])
        for forbidden in answer.pop("must_not_display", []):
            self.assertNotEqual(estimate.display(result["lines"][0]["offered_rate"]), forbidden)
        for key in ("crew_hours", "haul_timing", "trucks", "overtime_total"):
            if key in answer:
                self.compare(next(row[key] for row in result["lines"] if key in row), answer.pop(key))
        self.compare(result, answer)
        if "lines" in spec:
            spec["lines"].reverse()
            other = run(spec)
            self.assertEqual(other["lines"][::-1], result["lines"])
            self.assertEqual(other["totals"], result["totals"])

    def test_worked_examples(self):
        self.assertEqual(len(CASES), 24)
        for key, case in CASES.items():
            with self.subTest(case=key):
                inputs = case["inputs"]
                if "haul_quantity" in inputs:
                    self.compare(resources.disposal(inputs["haul_quantity"]["quantity"],
                                                     inputs["haul"], inputs["resource"]), case["expected"])
                elif "database_keys" in inputs:
                    source = CASES[inputs["source_case"]]["inputs"]
                    copies = []
                    for db in inputs["database_keys"].values():
                        lines = sorted(source["lines"], key=lambda r: db[r["allocation_id"]])
                        copies.append(run(dict(source, lines=lines)))
                    self.assertEqual(copies[0]["lines"], copies[1]["lines"][::-1])
                    self.compare(copies[1]["lines"][::-1], case["expected"]["team_rows"])
                    self.assertEqual(copies[1]["totals"]["bid_total"], case["expected"]["bid_total"])
                else:
                    self.check_job(case)

    def test_lines_and_selection(self):
        for case in BOUNDARY["full_lines"]:
            with self.subTest(case=case["id"]):
                self.check_job(case)
        case = DATA["alternate_selections"]
        for choice in case["expected"]["selections"]:
            selected = choice["selected_alternates"]
            result = estimate.calculate(case["inputs"], selected)
            self.assertEqual(result["totals"]["bid_total"], choice["bid_total"])
            self.assertEqual(result["totals"]["base_total"], choice["base_total"])
            self.assertEqual(result["signoffs"], choice["signoffs"])
            priced = [x for x in result["lines"] if x["status"] == "priced"]
            self.assertEqual([x["allocation_id"] for x in priced], choice["frozen_lines"])
            self.compare(priced, [x for x in case["expected"]["lines"]
                                  if x["allocation_id"] in choice["frozen_lines"]])

    def test_rounding_and_components(self):
        for row in BOUNDARY["half_up_to_cents"]:
            self.assertEqual(money(cents(number(row["exact"]))), row["rounded"])
        for case in BOUNDARY["single_components"]:
            with self.subTest(case=case["id"]):
                actual = resources.component(case, case["resource"])
                self.compare(actual, case["expected"])
                self.assertNotEqual(actual["component_cost"], case["wrong_answer"])

    def test_haul_boundaries(self):
        for key in ("started_loads", "whole_trucks", "last_return_under_fixed_charge", "overtime_blocks"):
            group = BOUNDARY[key]
            inputs = group["inputs"]
            for row in group["rows"]:
                with self.subTest(group=key, row=row):
                    expected = row.copy()
                    expected.pop("note", None)
                    if key == "started_loads":
                        actual = resources.disposal(expected.pop("bank_m3"),
                                                    dict(inputs, swell=expected.pop("swell")), inputs)
                    elif key == "overtime_blocks":
                        actual = resources.overtime(number(expected.pop("span_minutes")), inputs)
                    elif key == "whole_trucks":
                        actual = resources.fleet(number(expected.pop("loads")), inputs["cycle_minutes"], inputs)
                    else:
                        actual = resources.fixed_trucks(number(inputs["loads"]),
                                                        number(inputs["start_interval_minutes"]),
                                                        expected.pop("cycle_minutes"), inputs)
                    self.compare(actual, expected)

    def test_holds(self):
        for case in HOLDS["rows"]:
            with self.subTest(case=case["id"]):
                row = dict(case["inputs"], allocation_id="one", price_basis="build_up", included=True)
                row["resources"] = [row.pop("resource")]
                result = run(single(row))
                self.compare({**result["lines"][0], **result["totals"],
                              "reason": result["reason"], "rejected_rows_recorded": str(len(result["rejected"]))},
                             case["expected"])
        for case in HOLDS["job_cases"]:
            with self.subTest(case=case["id"]):
                result = run(case["inputs"])
                self.compare({**result, **result["totals"]}, case["expected"])

    def test_changed_quantities(self):
        for case in HOLDS["changed_quantity"]:
            before = case["before"]
            if "source_case" in before:
                spec = deepcopy(CASES[before["source_case"]]["inputs"])
            else:
                spec = single(dict(before["inputs"], included=True))
                self.compare(run(spec)["lines"][0], before["expected"])
            change = case["after"]["inputs"]
            spec["lines"][0].update(pay_quantity=change["pay_quantity"],
                                    basis_quantity=change.get("pool_bound_to_quantity",
                                                              change.get("imported_amount_bound_to_quantity")))
            result = run(spec)
            self.compare({**result["lines"][0], **result["totals"], "reason": result["reason"]},
                         case["after"]["expected"])
            if "after_fresh_confirmation" in case:
                self.check_job(case["after_fresh_confirmation"])

    def test_review_order_and_fee_change(self):
        # Exercise checklist coverage only. No identity or release service is involved.
        old = run(CASES["brook.v15_haul"]["inputs"])
        for case in DATA["approval_cases"]:
            current = old
            seen = estimate.review_items(old) if "start" in case else set()
            revision = "v15"
            for step in case["steps"]:
                action = step["do"]
                before = current["input_digest"]
                if action.startswith("change"):
                    current = run(CASES[case["source_case"]]["inputs"])
                    revision = "v16"
                elif action.startswith("approve"):
                    seen.add((before, "approval", None, current["totals"]["bid_total"]))
                elif action.startswith("sign"):
                    seen.add((before, "variance_signature", "haul-17", action.split()[2].lstrip("+")))
                elif action.startswith("acknowledge"):
                    seen.add((before, "loss_acknowledgement", "haul-17", action.split()[2]))
                else:
                    self.fail("unknown action")
                missing = estimate.review_items(current) - seen
                self.assertEqual(step["revision"], revision)
                self.assertEqual(step["digest"] == "changed", before != current["input_digest"])
                self.assertCountEqual(step["still_missing"], [item[1] for item in missing])
                self.assertEqual(step["may_freeze"], not missing and not current["holds"])

    def test_exact_inputs_and_incomplete_allocation(self):
        for invalid in (0.1, True, "1/3", "1e2", "NaN", "1.00 ", ""):
            with self.assertRaises(ValueError):
                number(invalid)
        job = deepcopy(CASES["crew.override_with_neighbour"]["inputs"])
        job["lines"][1]["resources"][0]["rate"] = None
        result = run(job)
        self.assertIsNone(result["totals"]["bid_total"])
        self.assertIsNone(result["lines"][0]["offered_rate"])
        self.assertIsNone(result["allocation"])
