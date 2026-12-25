"""Run the independent examples without using expected values as inputs."""

import hashlib
import json
import unittest
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from freebid import estimate, resources
from freebid.resources import cents, money, number

DATA = json.loads(Path(__file__).with_name("section_p.json").read_text(encoding="utf-8"))
CASES = {case["id"]: case for case in DATA["worked_examples"]}
BOUNDARY = DATA["boundary_cases"]
HOLDS = DATA["hold_cases"]
# The approvals as the file has them, from before a review recorded a unit or a markup.
EARLIER = {key: deepcopy(CASES[key]["inputs"]) for key in (
    "crew.override", "crew.override_with_neighbour", "crew.loss_offered_again", "mixed.override_known_line",
    "mixed.override_opaque_accepted")}


def review_again(job):
    """Record on each approval the unit and markup that its own case gives. No expected answer changes."""
    for line in job.get("lines", ()):
        if "override" in line:
            line["override"]["bound_to"]["unit"] = line["unit"]
            if line["price_basis"] == "build_up":
                line["override"]["bound_to"]["markup_rate"] = job["markup_rate"]
    return job


for _case in (*DATA["worked_examples"], *BOUNDARY["full_lines"]):
    review_again(_case["inputs"])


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


def inject_fault(fault):
    """Change one arithmetic step for one test, leaving the fixture unchanged."""
    offer = estimate._offer

    def extend_before_rounding(line, row, *args):
        offer(line, row, *args)
        target = number(row["pricing_target"])
        extension = cents(number(line["pay_quantity"]) * row["rate_before_rounding"])
        row.update(extension=money(extension), variance=money(extension - cents(target)),
                   contribution=money(extension - cents(number(row["loaded_cost"]))))

    if fault == "extend_before_rounding_rate":
        return patch.object(estimate, "_offer", extend_before_rounding)

    def faulty_component(line, resource, confirmed):
        result = resources.component(line, resource, confirmed)
        kind = resource["kind"]
        if fault == "remove_a_truck" and kind == "truck_block":
            # Bill the rounded-down fleet without changing the dispatch schedule.
            trucks = int(result["haul_timing"]["trucks_before_rounding_up"])
            cost = trucks * number(resource["billed_hours_per_truck"]) * number(resource["rate_per_hour"])
        elif fault == "loose_volume_for_crew" and kind == "hourly":
            hours = result["crew_hours"] * number(line["haul"]["swell"])
            result["crew_hours"] = hours
            cost = hours * number(resource["rate_per_hour"])
        elif fault == "duplicate_burden" and kind == "hourly":
            cost = number(result["component_cost"]) * (1 + number(resource["burden_rate"]))
        elif fault == "sum_overtime_before_rounding" and kind == "truck_hourly":
            blocks = sum(int(t["overtime_blocks"]) for t in result["trucks"])
            extra = blocks * number(resource["overtime_block_minutes"]) * number(resource["rate_per_hour"]) / 60
            cost = number(result["component_cost"]) - number(result["overtime_total"]) + extra
            result["overtime_total"] = money(cents(extra))
        else:
            return result
        result["component_cost"] = money(cents(cost))
        return result

    return patch.object(estimate, "component", faulty_component)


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
                    trap = case["discrepancy_check"]
                    wrong = trap["team_rows_sorted_by_database_key_by_mistake"]
                    self.assertEqual(trap["bid_total"], copies[0]["totals"]["bid_total"])
                    mismatches = [a["allocation_id"] for a, b in zip(copies[0]["lines"], wrong)
                                  if any(a[k] != v for k, v in b.items())]
                    self.assertEqual(mismatches, trap["expected"]["lines_that_differ"])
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
            for stale in case["after"]["never_offer"]:
                for key in ("offered_rate", "extension"):
                    self.assertNotEqual(result["lines"][0][key], stale[key])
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

    def test_answer_coverage(self):
        # A removed expectation weakens a comparison even if case counts stay unchanged.
        self.assertEqual(hashlib.sha256(Path(__file__).with_name("section_p.json").read_bytes()).hexdigest(),
                         "076e88c4f2692550d98d43f2b64af83f929c40aa9745bfe7cec9c3757874b829")
        self.assertEqual(len(DATA["worked_examples"]), 24)
        for group, count in {"half_up_to_cents": 9, "started_loads": 5, "whole_trucks": 3,
                             "last_return_under_fixed_charge": 3, "overtime_blocks": 8,
                             "single_components": 6, "full_lines": 12}.items():
            cases = BOUNDARY[group]
            self.assertEqual(len(cases if isinstance(cases, list) else cases["rows"]), count, group)
        for group, count in {"rows": 13, "job_cases": 4, "changed_quantity": 2}.items():
            self.assertEqual(len(HOLDS[group]), count, group)
        self.assertEqual([len(x["steps"]) for x in DATA["approval_cases"]], [2, 2, 4])
        alternatives = DATA["alternate_selections"]["expected"]
        self.assertEqual(len(alternatives["lines"]), 3)
        self.assertEqual(len(alternatives["selections"]), 3)
        self.assertEqual(len(DATA["fault_checks"]["rows"]), 5)

    def test_shorter_hauls(self):
        for quantity, count in (("720", "4"), ("1000", "6"), ("1200", "7")):
            with self.subTest(quantity=quantity):
                job = deepcopy(CASES["brook.v15_haul"]["inputs"])
                line = job["lines"][-1]
                line["pay_quantity"] = line["activity"]["quantity"] = quantity
                result = run(job)
                self.assertEqual(result["job_status"], "priced")
                timing = result["lines"][-1]["haul_timing"]
                self.assertEqual(timing["trucks"], count)
                self.assertLessEqual(timing["last_return_minute"], 960)
                self.assertGreaterEqual(timing["same_truck_interval_minutes"], 48)
                self.assertEqual(timing["unpriced_wait_minutes"] > 0, count != "7")
                if quantity == "720":
                    self.assertEqual(timing["unpriced_wait_minutes"], (number("14.76") - 9) * 60)
                    self.assertEqual(timing["crew_hours"], 9)
                hourly = deepcopy(CASES["final_trip.hourly_offer"]["inputs"])
                alt = hourly["lines"][-1]
                alt["pay_quantity"] = alt["activity"]["quantity"] = quantity
                alt["resources"][1]["trucks"] = count
                priced = run(hourly)["lines"][-1]
                self.assertEqual(priced["status"], "priced")
                self.assertEqual(timing["unpriced_wait_minutes"], priced["haul_timing"]["unpriced_wait_minutes"])
                self.assertEqual(max(t["last_return"] for t in priced["trucks"]),
                                 timing["last_return_minute"])

    def test_known_faults(self):
        for fault in DATA["fault_checks"]["rows"]:
            with self.subTest(fault=fault["id"]):
                case = CASES[fault["case"]]
                self.check_job(case)
                with inject_fault(fault["id"]):
                    result = run(case["inputs"])
                    row = next(r for r in result["lines"] if r["allocation_id"] in ("crew-a", "haul-17"))
                    values = {**result["totals"], **row, **row["components"]}
                    for key, wrong in fault["wrong"].items():
                        self.assertEqual(Fraction(values[key]), Fraction(wrong), key)
                    with self.assertRaises(AssertionError):
                        self.check_job(case)

    def test_resource_and_schedule_guards(self):
        job = CASES["crew.computed"]["inputs"]
        line = job["lines"][0]
        haul = CASES["brook.v15_haul"]["inputs"]["lines"][-1]
        opaque = CASES["mixed.computed"]["inputs"]["lines"][0]
        for reason, changed in (
            ("mixed_price_basis", dict(opaque, resources=line["resources"])),
            ("import_mismatch", dict(opaque, imported_buckets=["1.00"])),
            ("fractional_cent", dict(opaque, imported_amount="10.001")),
            ("nothing_selected", dict(line, included=False)),
            ("missing_unit", dict(line, activity=dict(line["activity"], unit=None))),
            ("zero_production", dict(line, activity=dict(line["activity"], production_per_hour="-1"))),
            ("multiple_fleet_quotes", dict(haul, resources=haul["resources"] +
                                           [dict(haul["resources"][1], id="second")])),
            ("form_rate_rounds_to_zero", dict(line, pay_quantity="1000000")),
        ):
            with self.subTest(reason=reason):
                result = run(dict(single(changed), billing_terms_confirmed=True))
                self.assertEqual(result["reason"], reason)
                self.assertIsNone(result["totals"]["bid_total"])

    def test_import_hold_does_not_block_indirects(self):
        expected = CASES["mixed.override_opaque_pending"]["expected"]
        for change, reason in ((dict(imported_amount=None), "missing_amount"),
                               (dict(basis_quantity="2"), "quantity_changed_since_basis")):
            with self.subTest(change=change):
                job = deepcopy(CASES["mixed.computed"]["inputs"])
                job["lines"][0].update(change)
                result = run(job)
                self.assertEqual(result["holds"], [dict(line="import-1", reason=reason)])
                self.compare(result["lines"][1], expected["lines"][1])
                self.compare(result["totals"], expected["totals"])

    def test_unknown_contribution_is_not_break_even(self):
        job = deepcopy(CASES["mixed.computed"]["inputs"])
        opaque = job["lines"][0]
        job["lines"][1]["resources"][0]["rate_per_hour"] = None
        for spec in (single(opaque), job, CASES["rounding.blank_is_not_zero"]["inputs"]):
            with self.subTest(lines=len(spec["lines"])):
                total = run(spec)["totals"]
                self.assertIsNone(total["known_contribution"])
                self.assertIsNone(total["margin_on_sale"])
        self.assertEqual(estimate.display("-2.50"), "-$2.50")

    def test_equivalent_quantity_and_pending_override(self):
        job = deepcopy(CASES["crew.override"]["inputs"])
        job["lines"][0]["pay_quantity"] = "100.0"
        self.compare(run(job), CASES["crew.override"]["expected"])
        job = deepcopy(CASES["mixed.override_opaque_pending"]["inputs"])
        job["lines"][0]["override"]["unknown_cost_acknowledged"] = True
        self.assertEqual(run(job)["signoffs"], [])
        self.assertIsNone(run(job)["totals"]["bid_total"])

    def test_round_the_full_truck_charge_once(self):
        terms = dict(minimum_hours="0.5", rate_per_hour="100.01", overtime_block_minutes="30")
        self.assertEqual(resources.overtime(number("60"), terms)["truck_cost"], terms["rate_per_hour"])


class OverrideReviewTests(unittest.TestCase):
    """An approval of an offered rate stands only while what it was reviewed under stands."""

    def withdrawn(self, job, key, offer):
        """The line holds with no offer of its own. What was offered is still shown."""
        result = run(job)
        row = next(row for row in result["lines"] if row["allocation_id"] == key)
        self.assertEqual(result["holds"], [dict(line=key, reason="stale_override")])
        self.assertEqual((row["status"], row["offered_rate"], row["extension"], row["contribution"]),
                         ("held", None, None, None))
        self.assertEqual(row["withdrawn_offer"], offer)
        self.assertIsNone(result["totals"]["bid_total"])
        self.assertNotIn("override_review", [item["type"] for item in result["signoffs"]])
        return result

    CREW = dict(offered_rate="13.00", extension="1300.00", contribution_at_new_cost="100.00")
    OPAQUE = dict(offered_rate="9900.00", extension="9900.00", contribution_at_new_cost=None)

    def job(self, key="crew.override", line=0, **changes):
        job = deepcopy(CASES[key]["inputs"])
        job["lines"][line].update(changes)
        return job

    def test_a_new_markup_withdraws_the_offer(self):
        result = self.withdrawn(dict(self.job(), markup_rate="0.25"), "crew-a", self.CREW)
        self.assertEqual(result["lines"][0]["pricing_target"], "1500.00")
        self.assertEqual(result["totals"]["priced_subtotal"], "0.00")
        for markup in ("0", "0.09", "0.100001"):
            with self.subTest(markup=markup):
                self.withdrawn(dict(self.job(), markup_rate=markup), "crew-a", self.CREW)

    def test_a_new_unit_withdraws_the_offer(self):
        self.withdrawn(self.job(unit="m3"), "crew-a", self.CREW)

    def test_only_the_reviewed_line_is_withdrawn(self):
        job = dict(self.job("mixed.override_known_line"), markup_rate="0.25")
        self.assertEqual(self.withdrawn(job, "crew-a", self.CREW)["totals"]["priced_subtotal"], "10000.00")

    def test_the_same_terms_written_another_way_keep_the_offer(self):
        expected = CASES["crew.override"]["expected"]["totals"]["bid_total"]
        for name, job in (("0.1", dict(self.job(), markup_rate="0.1")), ("M.", self.job(unit="M.")),
                          ("default", dict(self.job(), markup_rate=None))):
            with self.subTest(written=name):
                result = run(job)
                self.assertEqual((result["holds"], result["totals"]["bid_total"]), ([], expected))
        # The default markup is a policy too. Moving off it needs a new review.
        self.withdrawn(dict(self.job(), markup_rate="0.12"), "crew-a", self.CREW)

    def test_square_metres_are_one_unit_in_either_spelling(self):
        job = self.job(unit="m²")
        job["lines"][0]["override"]["bound_to"]["unit"] = "m2"
        self.assertEqual(run(job)["holds"], [])

    def test_an_earlier_approval_waits_for_a_new_review(self):
        """Nothing shows which unit or markup it was given under, so an unchanged job doesn't prove it."""
        for key, inputs in EARLIER.items():
            with self.subTest(case=key):
                line = next(line for line in inputs["lines"] if "override" in line)
                self.assertNotIn("unit", line["override"]["bound_to"])
                before = deepcopy(inputs)
                imported = line["price_basis"] == "imported_all_in"
                offer = dict(self.OPAQUE if imported else self.CREW)
                if key == "crew.loss_offered_again":
                    offer["contribution_at_new_cost"] = "-20.00"
                    result = run(inputs)
                    self.assertEqual(result["holds"], [dict(line="crew-a", reason="stale_override", loss_if_kept="20.00")])
                    self.assertEqual(result["lines"][0]["withdrawn_offer"], offer)
                    self.assertIsNone(result["totals"]["bid_total"])
                else:
                    self.withdrawn(inputs, line["allocation_id"], offer)
                self.assertEqual(inputs, before)  # The saved approval is left as it was.
                again = run(review_again(deepcopy(inputs)))
                self.assertEqual(again["holds"], [])
                self.assertEqual(again["totals"]["bid_total"], CASES[key]["expected"]["totals"]["bid_total"])

    def test_an_earlier_approval_never_outlives_a_change(self):
        """The approval names neither term, and $1,300 stood while the target went from $1,320 to $1,500."""
        for change in (dict(markup_rate="0.25"), dict(unit="m3")):
            with self.subTest(change=change):
                job = deepcopy(EARLIER["crew.override"])
                (job if "markup_rate" in change else job["lines"][0]).update(change)
                self.withdrawn(job, "crew-a", self.CREW)

    def test_every_term_must_be_on_the_approval(self):
        for term in ("unit", "markup_rate"):
            for value in (None, "", "  "):
                with self.subTest(term=term, value=value):
                    job = self.job()
                    job["lines"][0]["override"]["bound_to"][term] = value
                    self.withdrawn(job, "crew-a", self.CREW)
            with self.subTest(term=term, value="left out"):
                job = self.job()
                del job["lines"][0]["override"]["bound_to"][term]
                self.withdrawn(job, "crew-a", self.CREW)
        for term, value in (("unit", 5), ("unit", ["m"]), ("markup_rate", "10%"), ("markup_rate", 0.1),
                            ("markup_rate", ["0.10"])):
            with self.subTest(term=term, value=value):
                job = self.job()
                job["lines"][0]["override"]["bound_to"][term] = value
                self.withdrawn(job, "crew-a", self.CREW)
        # A number that isn't text matches nothing, even one that a float holds exactly.
        job = dict(self.job(), markup_rate="0.25")
        job["lines"][0]["override"]["bound_to"]["markup_rate"] = 0.25
        self.withdrawn(job, "crew-a", self.CREW)

    def test_markup_never_touches_an_imported_price(self):
        job = dict(self.job("mixed.override_opaque_accepted"), markup_rate="0.25")
        self.assertNotIn("markup_rate", job["lines"][0]["override"]["bound_to"])
        result = run(job)
        self.assertEqual((result["holds"], result["lines"][0]["offered_rate"]), ([], "9900.00"))
        job["lines"][0]["unit"] = "each"
        self.withdrawn(job, "import-1", self.OPAQUE)
