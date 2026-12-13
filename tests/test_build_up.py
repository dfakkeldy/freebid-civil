"""Check the build-up against answers that were written before any code."""

import json
import re
import unittest
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from unittest import mock

from freebid import buildup
from freebid.buildup import price
from freebid.codec import decode
from freebid.resources import cents


RAW = Path(__file__).with_name("build_up_examples.json").read_bytes()
DATA = decode(RAW)
# Plain figures, or exact fractions, rather than money in cents.
EXACT = {"crew_hours", "waiting_hours", "needed_t", "bought_t", "cost_per_needed_t",
         "cost_per_extra_km", "exact_share_cents", "quantity", "distance_km"}
NAMES = {"id", "item", "line", "resource", "shared_cost", "held_items", "priced_items",
         "words", "unit"}
# Every key in these must match, so an extra or missing part fails too.
WHOLE = {"components", "shared_by_row", "shares", "waiting_hours", "parts", "delivered"}
NUMBER = re.compile(r"-?[0-9]+(?:\.[0-9]+|/[0-9]+)?")


def fresh():
    return deepcopy(DATA["job"]["inputs"])


def change(job, changes):
    for pointer, value in changes.items():
        target = job
        *path, last = pointer.split("/")[1:]
        for key in path:
            target = target[int(key)] if isinstance(target, list) else target[key]
        if last == "-":
            target.append(deepcopy(value))
        else:
            target[int(last) if isinstance(target, list) else last] = deepcopy(value)
    return job


def accepted(job):
    return price(job, price(job)["state"], accept=True)


def share_out(amount, rows):
    """Spread one amount with the same function that the job uses."""
    costs = {row["allocation_id"]: (cents(Fraction(row["direct"])),) * 3 for row in rows}
    shares = buildup._shares((cents(Fraction(amount)),) * 3, costs)
    return {row["item"]: shares[row["allocation_id"]][1] for row in rows}


def dollars(shares):
    return {key: f"{value // 100}.{value % 100:02d}" for key, value in shares.items()}


class Compare(unittest.TestCase):
    def check(self, actual, expected, field=None):
        if isinstance(expected, dict):
            self.assertIsInstance(actual, dict, field)
            if field in WHOLE:
                self.assertEqual(set(actual), set(expected), field)
            for key, value in expected.items():
                self.assertIn(key, actual)
                self.check(actual[key], value, field if field in EXACT else key)
        elif isinstance(expected, list):
            self.assertIsInstance(actual, list, field)
            self.assertEqual(len(actual), len(expected), field)
            for left, right in zip(actual, expected):
                self.check(left, right, field)
        elif isinstance(expected, str) and field not in NAMES and NUMBER.fullmatch(expected):
            self.assertIsInstance(actual, str, field)
            if field not in EXACT:
                self.assertRegex(actual, r"\A-?[0-9]+\.[0-9]{2}\Z")
            self.assertEqual(Fraction(actual), Fraction(expected), field)
        else:
            self.assertEqual(actual, expected, field)

    def check_result(self, result, expected):
        expected = {key: value for key, value in expected.items() if key != "also_run"}
        if "holds" in expected:
            wanted = [json.dumps(row, sort_keys=True) for row in expected.pop("holds")]
            found = [json.dumps(row, sort_keys=True) for row in result["holds"]]
            self.assertCountEqual(found, wanted)
        if "sensitivity" in expected:
            self.assertEqual(len(result["sensitivity"]), 1)
            self.check(result["sensitivity"][0], expected.pop("sensitivity"))
        if "buyer_form" in expected:
            form = dict(expected.pop("buyer_form"))
            for words in form.pop("must_not_appear"):
                self.assertNotIn(words, json.dumps(result["buyer_form"], ensure_ascii=False))
            self.check(result["buyer_form"], form)
        self.check(result, expected)

    def check_shares(self, result):
        """Shares must add up to each amount, in every column."""
        for name, row in result["shared_costs"].items():
            if row["status"] == "spread":
                for column, amount in enumerate(row["amount"]):
                    self.assertEqual(sum(Fraction(s[column]) for s in row["shares"].values()),
                                     Fraction(amount), name)

    def refuse(self, reason, job, *args, **options):
        with self.assertRaises(ValueError) as refusal:
            price(job, *args, **options)
        self.assertEqual(str(refusal.exception), reason)


class SavedExamples(Compare):
    def test_fixture_is_untouched(self):
        self.assertEqual(sha256(RAW).hexdigest(),
                         "8aed4fb98563bb1136d9cae34f44e1aa2ed8c3a9fbb1d95601c1ab3fc66d9161")
        counted = {key: len(DATA[key]) for key in DATA if key.endswith(("cases", "variants", "sequences"))}
        self.assertEqual(counted, dict(variants=14, waiting_cases=13, haul_cases=9, hold_cases=21,
                                       stale_sequences=4, allocation_cases=6))
        self.assertEqual(len(DATA["fault_checks"]["rows"]), 15)
        self.assertEqual([row["id"] for row in DATA["needs_a_choice"]], ["open.our_quantity_differs"])
        self.assertEqual(len(DATA["readings"]), 16)

    def test_job(self):
        job, expected = fresh(), DATA["job"]["expected"]
        result = accepted(job)
        self.assertEqual(job, fresh())
        self.assertEqual(set(result["lines"]), set(expected["lines"]))
        self.assertEqual(len(result["lines"]), 12)
        self.assertEqual(set(result["shared_costs"]), set(expected["shared_costs"]))
        self.assertEqual(set(result["excluded"]), set(expected["excluded"]))
        self.assertEqual(result["holds"], [])
        self.check_result(result, expected)
        self.check_shares(result)
        self.assertEqual(result, price(job, result["state"]))

    def test_reversed_order(self):
        def backwards(table):
            return dict(reversed(table.items()))

        job = fresh()
        for key in ("items", "shared_costs", "optional_items", "buyer_fixed", "takes_no_shared_cost"):
            job[key] = backwards(job[key])
        for cost in job["shared_costs"].values():
            cost["targets"].reverse()
        self.assertEqual(next(iter(job["items"])), "12")
        result, normal = accepted(job), accepted(fresh())
        self.check_result(result, DATA["job"]["expected"])
        for part in normal.keys() - {"state"}:
            # Compare the text, so a different order fails as well.
            self.assertEqual(json.dumps(result[part]), json.dumps(normal[part]), part)

    def run_cases(self, group):
        ran = refused = 0
        for case in DATA[group]:
            with self.subTest(case=case["id"]):
                job = change(fresh(), case["set"])
                expected = case["expect"]
                if "rejected" in expected:
                    self.refuse(expected["rejected"], job)
                    refused += 1
                else:
                    result = accepted(job)
                    self.check_result(result, expected)
                    self.check_shares(result)
            ran += 1
        return ran, refused

    def test_variants(self):
        self.assertEqual(self.run_cases("variants"), (14, 0))

    def test_waiting(self):
        self.assertEqual(self.run_cases("waiting_cases"), (13, 1))

    def test_haul(self):
        self.assertEqual(self.run_cases("haul_cases"), (9, 0))

    def test_holds_and_refusals(self):
        self.assertEqual(self.run_cases("hold_cases"), (21, 8))

    def test_addenda(self):
        sequences = steps = 0
        for case in DATA["stale_sequences"]:
            job = fresh()
            result = accepted(job)
            self.assertTrue(result["totals"]["final"])
            for number, step in enumerate(case["steps"]):
                with self.subTest(sequence=case["id"], step=number):
                    self.assertIn(step["do"], ("addendum", "reprice", "accept"))
                    change(job, step.get("set", {}))
                    result = price(job, result["state"], accept=step["do"] == "accept",
                                   reprice=[step["item"]] if step["do"] == "reprice" else ())
                    self.check_result(result, step["expect"])
                    self.check_shares(result)
                steps += 1
            sequences += 1
        self.assertEqual((sequences, steps), (4, 13))

    def test_allocation(self):
        ran = wrong = 0
        for case in DATA["allocation_cases"]:
            with self.subTest(case=case["id"]):
                expected = case["expected"]
                for rows in (case["rows"], case["rows"][::-1]):
                    total = dict.fromkeys((row["item"] for row in rows), 0)
                    for amount in case.get("amounts", [case.get("amount")]):
                        for key, value in share_out(amount, rows).items():
                            total[key] += value
                    self.assertEqual(dollars(total), expected["shares"])
                    self.assertEqual(sum(total.values()), cents(Fraction(expected["total"])))
                if "exact_share_cents" in expected:
                    costs = {row["allocation_id"]: cents(Fraction(row["direct"])) for row in case["rows"]}
                    exact, _ = buildup._allocate(cents(Fraction(case["amount"])), costs)
                    self.assertEqual({row["item"]: str(exact[row["allocation_id"]]) for row in case["rows"]},
                                     expected["exact_share_cents"])
                for mistake in case.get("wrong_answers", []):
                    self.assertNotEqual(dollars(total), mistake["shares"])
                    wrong += 1
            ran += 1
        self.assertEqual((ran, wrong), (6, 5))

    def test_two_grade_mistakes(self):
        """Pay selection twice, or the loss twice, and get the two wrong totals in the file."""
        case = next(c for c in DATA["haul_cases"] if c["id"] == "haul.two_grades")
        wrong = {row["mistake"]: row["delivered_total"] for row in case["wrong_answers"]}
        self.assertEqual(len(wrong), 2)
        job = change(fresh(), case["set"])
        grade = job["items"]["7"]["resources"][3]["grades"][0]
        grade["premium_includes"] = []
        self.check(price(job)["lines"]["7"]["components"]["biscuit"], wrong["Pay selection on both grades"])
        grade["premium_includes"] = ["selection"]
        with mock.patch.object(buildup, "_extra_tonnes", lose_twice):
            self.check(price(job)["lines"]["7"]["components"]["biscuit"], wrong["Take the loss twice"])


def lose_twice(needed, loss):
    return needed * ((1 + loss) ** 2 - 1)


def round_alone(pool, costs):
    """Round each share by itself and ignore what is left over."""
    total = sum(costs.values())
    return None, {key: cents(Fraction(pool * cost, total * 100)) for key, cost in costs.items()}


def merge_lists(ready):
    """Add costs that share a target list, then spread the sum once under one name."""
    groups = {}
    for name, (amount, costs) in ready.items():
        groups.setdefault(frozenset(costs), []).append(name)
    result = {}
    for names in groups.values():
        costs = ready[names[0]][1]
        total = buildup._sum(ready[name][0] for name in names)
        result[names[0]] = buildup._shares(total, costs)
        result.update({name: dict.fromkeys(costs, (0, 0, 0)) for name in names[1:]})
    return result


def fault(name, job):
    """Return the functions to replace. The calculator itself holds no fault switch."""
    real = {key: getattr(buildup, key) for key in ("_waiting_cost", "_form_total", "_buyer_form")}
    amounts = [tuple(cents(Fraction(v)) for v in row["amount"])
               for row in DATA["job"]["expected"]["shared_costs"].values()]

    def mark_up_fixed(forms, fixed):
        factors = [Fraction(rate) for rate in job["markup_rate"]]
        return real["_form_total"](forms, [tuple(c + cents(Fraction(c, 100) * f) for c, f in zip(row, factors))
                                           for row in fixed])

    def print_shared(items, lines, sums, total):
        form = real["_buyer_form"](items, lines, sums, total)
        form["rows"] += [dict(item=key, words=row["words"]) for key, row in job["shared_costs"].items()]
        return form

    return {
        "Add burden twice": dict(_burdened=lambda rate, burden: rate * (1 + burden) ** 2),
        "Leave burden out": dict(_burdened=lambda rate, burden: rate),
        "Leave waste out of materials": dict(_with_waste=lambda quantity, waste: quantity),
        "Leave the loss out of delivered stone": dict(_extra_tonnes=lambda needed, loss: Fraction(0)),
        "Take the loss on delivered stone twice": dict(_extra_tonnes=lose_twice),
        "Charge known waiting twice": dict(_waiting_cost=lambda *a: 2 * real["_waiting_cost"](*a)),
        "Use the slowest output in the low column": dict(
            _hours=lambda quantity, output: tuple(q / p for q, p in zip(quantity, output[::-1]))),
        "Put markup on direct cost only": dict(
            _markup=lambda direct, shared, factor: cents(Fraction(direct, 100) * factor)),
        "Extend the unrounded form rate": dict(
            _form=lambda target, quantity: (cents(Fraction(target, 100) / quantity), target)),
        "Round each share by itself": dict(_allocate=round_alone),
        "Add shared rows with the same list together before spreading": dict(_spread=merge_lists),
        "Spread every shared cost over all twelve items": dict(
            _sharers=lambda cost, items: [key for key, item in items.items() if item["included"]]),
        "Price the option that was left out": dict(_included=lambda item: True),
        "Put markup on the buyer's fixed sum": dict(_form_total=mark_up_fixed),
        "Print the shared costs as extra items as well as spreading them": dict(
            _form_total=lambda forms, fixed: real["_form_total"](forms, [*fixed, *amounts]),
            _buyer_form=print_shared),
    }[name]


class FaultChecks(Compare):
    def test_every_fault_is_caught(self):
        ran = 0
        expected = DATA["job"]["expected"]
        for row in DATA["fault_checks"]["rows"]:
            name = row["fault"]
            with self.subTest(fault=name):
                job = fresh()
                if name == "Price the option that was left out":
                    # The stated total needs item 13 priced and on three lists, as in
                    # include.option. A sound calculator ignores it there while it is left out.
                    option = next(c for c in DATA["variants"] if c["id"] == "include.option")["set"]
                    change(job, {key: value for key, value in option.items() if key.endswith("/targets")})
                self.check_result(accepted(job), expected)
                with mock.patch.multiple(buildup, **fault(name, job)):
                    broken = accepted(job)
                wrong = dict(row["wrong"])
                lines = wrong.pop("lines", {})
                self.check(broken["totals"], wrong)
                self.check(broken["lines"], lines)
                with self.assertRaises(self.failureException):
                    self.check_result(broken, expected)
                if name == "Round each share by itself":
                    with self.assertRaises(self.failureException):
                        self.check_shares(broken)
            ran += 1
        self.assertEqual(ran, 15)

    def test_an_option_on_no_list_is_held(self):
        with mock.patch.object(buildup, "_included", lambda item: True):
            result = price(fresh())
        self.assertEqual(result["held_items"], ["13"])
        self.assertIsNone(result["totals"]["form_total"])


class OpenChoice(Compare):
    def test_neither_answer_is_chosen(self):
        ran = 0
        for case in DATA["needs_a_choice"]:
            result = accepted(change(fresh(), case["set"]))
            line = result["lines"]["9"]
            self.check(line, dict(case["same_either_way"], status="held", form_rate=None, form=None))
            self.assertEqual(result["holds"], [dict(item="9", reason="our_quantity_differs")])
            self.assertEqual(result["held_items"], ["9"])
            self.check(result["totals"], dict(our_cost=None, form_total=None, final=False))
            self.assertIsNone(result["buyer_form"]["total"])
            shown = json.dumps({key: value for key, value in result.items() if key != "state"})
            for choice in case["choices"]:
                for figure in (choice["form_rate"], choice["form"], choice["form_total"]):
                    self.assertNotIn(json.dumps(figure), shown)
                ran += 1
        self.assertEqual(ran, 2)


class RulesTheFileLeavesThin(Compare):
    """Small cases of our own. They add no answer to the saved file."""

    def held(self, changes, item, reason, resource=None):
        result = price(change(fresh(), changes))
        row = dict(item=item, reason=reason, **(dict(resource=resource) if resource else {}))
        self.assertIn(row, result["holds"])
        self.assertIn(item, result["held_items"])
        self.assertIsNone(result["lines"][item]["form"])
        self.assertIsNone(result["totals"]["form_total"])
        return result

    def test_grades_add_up_before_rounding(self):
        # Two grades of 0.5 t at 0.01 per tonne each hold half a cent. Together they
        # make one cent. Rounding each grade first would make two.
        grade = dict(needed_t="0.5", loss_rate="0", premium_per_t="0", premium_includes=[])
        stone = {"stone_per_t": "0.01", "loading_per_t": "0.01", "transport_per_t_km": "0.01",
                 "distance_km": "1", "grades": [dict(grade, id="a"), dict(grade, id="b")]}
        job = change(fresh(), {f"/items/7/resources/3/{key}": value for key, value in stone.items()})
        haul = price(job)["lines"]["7"]["delivered"]["biscuit"]
        self.check(haul["parts"], dict(stone=["0.01"] * 3, selection=["0.00"] * 3, grade_premium=["0.00"] * 3,
                                       loading=["0.01"] * 3, transport=["0.01"] * 3, losses=["0.00"] * 3))
        # The cost per tonne comes from the rounded total, here 0.03 for 0.99 t.
        change(job, {"/items/7/resources/3/grades/1/needed_t": "0.49"})
        haul = price(job)["lines"]["7"]["delivered"]["biscuit"]
        self.assertEqual((haul["total"], haul["cost_per_needed_t"]), (["0.03"] * 3, ["1/33"] * 3))

    def test_a_zero_rate_needs_a_reason_and_a_review(self):
        reason = "zero_rate_needs_reason_and_review"
        rates = (("3", 0, "operator", "rate_per_hour"), ("4", 3, "pipe", "rate"), ("12", 0, "benches", "rate"),
                 ("7", 3, "biscuit", "stone_per_t"), ("7", 3, "biscuit", "loading_per_t"),
                 ("7", 3, "biscuit", "transport_per_t_km"), ("8", 4, "mix-truck-wait", "terms/rate_per_hour"))
        for item, index, name, field in rates:
            with self.subTest(rate=field, item=item):
                where = f"/items/{item}/resources/{index}/"
                unexplained = {where + field: "0"}
                unreviewed = dict(unexplained, **{where + "zero_rate_reason": "Lent by a friend"})
                tick_only = dict(unexplained, **{where + "zero_rate_reviewed": True})
                for changes in (unexplained, unreviewed, tick_only):
                    self.held(changes, item, reason, name)
                result = price(change(fresh(), dict(unreviewed, **{where + "zero_rate_reviewed": True})))
                self.assertEqual(result["held_items"], [])
        result = self.held({"/items/12/resources/0/rate": ["0", "731.45", "799.95"]}, "12", reason, "benches")
        self.assertEqual(result["held_items"], ["12"])
        result = price(change(fresh(), {"/shared_costs/testing/resources/0/rate": "0.00"}))
        self.assertEqual(result["holds"], [dict(shared_cost="testing", reason=reason)])

    def test_missing_facts_hold(self):
        for changes, item, reason, name in (
                ({"/items/4/pay_quantity": None}, "4", "missing_pay_quantity", None),
                ({"/items/4/activity/quantity": None}, "4", "missing_quantity", None),
                ({"/items/4/activity": None}, "4", "missing_activity", None),
                ({"/items/4/activity/production_per_hour": ["15", None, "9"]}, "4", "missing_output", None),
                ({"/items/4/activity/production_per_hour": ["15", "12", "0"]}, "4", "zero_output", None),
                ({"/items/4/shift": None}, "4", "missing_shift", None),
                ({"/items/4/resources": []}, "4", "missing_build_up", None),
                ({"/items/4/resources/0/count": ""}, "4", "missing_amount", "lead"),
                ({"/items/7/resources/3/selection_per_t": None}, "7", "missing_amount", "biscuit"),
                ({"/items/7/resources/3/grades/0/needed_t": None}, "7", "missing_quantity", "biscuit"),
                ({"/items/8/resources/4/events": None}, "8", "waiting_time_unknown", "mix-truck-wait"),
                ({"/items/8/resources/4/terms/charge": None}, "8", "waiting_terms_unknown", "mix-truck-wait"),
                ({"/markup_rate": None}, "12", "missing_markup", None),
                ({"/takes_no_shared_cost/12": ""}, "12", "item_on_no_target_list", None),
                ({"/items/12/pay_quantity": "9999999"}, "12", "form_rate_rounds_to_zero", None)):
            with self.subTest(changes=changes):
                self.held(changes, item, reason, name)
        result = price(change(fresh(), {"/shared_costs/signs/hours_per_day": None}))
        self.assertEqual(result["holds"], [dict(shared_cost="signs", reason="missing_hours_per_day")])

    def test_no_blank_ever_reaches_the_form(self):
        """Blank every figure and word behind the form, one at a time."""
        def leaves(value, path):
            rows = value.items() if isinstance(value, dict) else enumerate(value)
            for key, child in rows:
                where = f"{path}/{key}"
                if isinstance(child, (dict, list)) and child:
                    yield from leaves(child, where)
                elif isinstance(child, str):
                    yield where

        job = fresh()
        wanted = [where for part in ("markup_rate", "items", "buyer_fixed", "shared_costs")
                  for where in leaves(job[part], "/" + part)]
        held = refused = 0
        for where in wanted:
            with self.subTest(blank=where):
                try:
                    result = price(change(fresh(), {where: None}))
                except ValueError:
                    refused += 1
                    continue
                self.assertTrue(result["holds"])
                self.assertIsNone(result["totals"]["form_total"])
                self.assertIsNone(result["totals"]["our_cost"])
                held += 1
        self.assertGreater(held, 200)
        self.assertGreater(refused, 100)
        self.assertEqual(held + refused, len(wanted))

    def test_impossible_values_are_refused(self):
        wait = "/items/8/resources/4/"
        for changes, reason in (
                ({"/items/4/pay_quantity": "0"}, "nonpositive_quantity"),
                ({"/items/4/pay_quantity": "-164"}, "nonpositive_quantity"),
                ({"/items/1/pay_quantity": "2"}, "lump_sum_quantity_must_be_one"),
                ({wait + "terms/block_minutes": "0"}, "nonpositive_quantity"),
                ({wait + "minutes_each": ["55", "40", "25"]}, "range_inverted"),
                ({wait + "minutes_each": ["25", "40"]}, "range_shape"),
                ({wait + "terms/free_minutes": "-1"}, "negative_charge"),
                ({wait + "terms/charge": "whole_day"}, "unknown_charge_rule"),
                ({wait + "terms/charge": "exact_minutes"}, "conflicting_waiting_terms"),
                ({"/items/4/activity/production_per_hour": "-1"}, "negative_charge"),
                ({"/items/4/shift": {"hours": "0", "round_up_to_shifts": "1"}}, "nonpositive_quantity"),
                ({"/items/4/resources/3/waste_rate": "3"}, "not_a_fraction"),
                ({"/markup_rate": ["5.5", "8.25", "11.75"]}, "not_a_fraction"),
                ({"/markup_rate": ["0.2", "0.1", "0.1"]}, "range_inverted"),
                ({"/items/4/resources/0/rate_per_hour": 41.3}, "float"),
                ({"/items/4/resources/0/rate_per_hour": 41}, "invalid_decimal"),
                ({"/items/4/resources/0/rate_per_hour": "4e1"}, "invalid_decimal"),
                ({"/items/4/resources/0/minimum_hours": "4"}, "invalid_fields_id"),
                ({"/items/4/override": "80.00"}, "invalid_fields_allocation_id"),
                ({"/items/4/resources/0/kind": "percent_of_price"}, "unknown_resource"),
                ({"/shared_costs/signs/resources/0/kind": "percent_of_price"}, "unknown_resource"),
                ({"/items/4/resources/0/kind": ["hourly"]}, "unknown_resource"),
                ({"/shared_costs/testing/targets": ["4", "12"]}, "target_takes_no_shared_cost"),
                ({"/shared_costs/testing/targets": ["4", "F1"]}, "unknown_target"),
                ({"/buyer_fixed/F1/amount": "10.005"}, "fractional_cent"),
                ({"/buyer_fixed/12": {"words": "Same number", "amount": "1.00"}}, "duplicate_item_number"),
                ({"/items/4/imported_amount": "5.00"}, "mixed_price_basis"),
                ({"/items/7/resources/3/distance_ref": "src-nowhere"}, "missing_source")):
            with self.subTest(changes=changes):
                self.refuse(reason, change(fresh(), changes))
        # A bad figure in one part still refuses the job when another part is blank.
        self.refuse("negative_charge", change(fresh(), {"/items/6/resources/0/rate_per_hour": None,
                                                        "/items/6/resources/0/burden_rate": "-0.1"}))

    def test_a_new_item_clears_every_list(self):
        """The flags stay true here, so the calculator has to notice by itself."""
        job = fresh()
        state = accepted(job)["state"]
        item = deepcopy(job["optional_items"]["13"])
        job["items"]["14"] = dict(item, allocation_id="g2", included=True)
        for name in ("supervision", "site-hut", "bond"):
            job["shared_costs"][name]["targets"].append("14")
        names = list(job["shared_costs"])
        result = price(job, state, reprice=["14"])
        self.assertCountEqual(result["holds"], [dict(shared_cost=name, reason="target_list_not_checked")
                                                for name in names])
        self.assertEqual(result["priced_items"], ["12"])
        self.assertEqual(price(job, result["state"])["holds"], result["holds"])
        some = price(job, result["state"], recheck=names[1:])
        self.assertEqual([row["shared_cost"] for row in some["holds"]], names[:1])
        done = price(job, some["state"], recheck=names[:1])
        self.assertEqual((done["holds"], done["totals"]["not_final"]), ([], ["new_price_not_accepted"]))
        self.assertTrue(price(job, done["state"], accept=True)["totals"]["final"])
        # An item that leaves and comes back was already covered by that check.
        job["items"]["3"]["included"] = False
        away = price(job, done["state"])
        job["items"]["3"]["included"] = True
        self.assertEqual(price(job, away["state"])["holds"], [])

    def test_a_whole_shift_step_stays(self):
        # 164 m at 20.5 m an hour takes 8 hours, which is already four steps of 2.
        job = change(fresh(), {"/items/4/activity/production_per_hour": "20.5",
                               "/items/4/shift": {"hours": "8", "round_up_to_shifts": "0.25"}})
        self.assertEqual(price(job)["lines"]["4"]["crew_hours"], ["8"] * 3)
        change(job, {"/items/4/activity/production_per_hour": "20.4"})
        self.assertEqual(price(job)["lines"]["4"]["crew_hours"], ["10"] * 3)

    def test_covered_by_only_stops_the_spreading(self):
        result = price(change(fresh(), {"/shared_costs/testing/covered_by": "11"}))
        self.check(result["shared_costs"]["testing"], dict(status="covered", shares=None))
        self.check(result["lines"]["11"]["direct"], DATA["job"]["expected"]["lines"]["11"]["direct"])
        self.assertEqual(result["warnings"], [dict(reason="cost_not_seen_in_covering_item",
                                                   shared_cost="testing", item="11")])
        # The item still needs a list that is really spread.
        result = price(change(fresh(), {f"/shared_costs/{key}/covered_by": "1" for key in
                                        ("supervision", "site-hut", "bond")}))
        self.assertIn(dict(item="11", reason="item_on_no_target_list"), result["holds"])

    def test_signatures_follow_the_likely_variance(self):
        case = next(c for c in DATA["variants"] if c["id"] == "import.all_in")
        result = price(change(fresh(), case["set"]))
        expected = [(key, line["variance"][1]) for key, line in result["lines"].items()
                    if line["variance"][1] != "0.00"]
        self.assertIn(("9", "-0.14"), expected)
        self.assertEqual([(row["line"], row["amount"]) for row in result["signoffs"]], expected)
        result = price(change(fresh(), {"/markup_rate": "0"}))
        self.assertIn(dict(type="loss_acknowledgement", line="7", amount="1.89"), result["signoffs"])

    def test_acceptance_covers_only_the_prices_shown(self):
        job = fresh()
        draft = price(job)
        self.assertEqual(draft["totals"]["not_final"], ["new_price_not_accepted"])
        done = price(job, draft["state"], accept=True)
        self.refuse("review_changed_inputs", job, accept=True)
        change(job, {"/shared_costs/supervision/days": ["19", "23", "31"]})
        self.refuse("review_changed_inputs", job, done["state"], accept=True)
        # Our own days moved eleven prices. Item 12 and the fixed sum keep their acceptance.
        moved = price(job, done["state"])
        self.assertEqual(moved["pending"], [str(n) for n in range(1, 12)])
        self.assertFalse(moved["totals"]["final"])
        change(job, {"/shared_costs/supervision/days": ["14", "17", "22.0"]})
        self.assertTrue(price(job, moved["state"])["totals"]["final"])
        change(job, {"/buyer_fixed/F1/amount": "9128.37"})
        self.assertEqual(price(job, done["state"])["pending"], ["F1"])
        self.refuse("wrong_job", dict(job, id="job-other"), done["state"])
        self.refuse("invalid_reprice", job, done["state"], reprice=["99"])
        self.refuse("invalid_recheck", job, done["state"], recheck=["tea"])

    def test_state_follows_the_allocation_id(self):
        job = fresh()
        state = accepted(job)["state"]
        job["items"]["40"] = job["items"].pop("9")
        for cost in job["shared_costs"].values():
            cost["targets"] = ["40" if key == "9" else key for key in cost["targets"]]
        result = price(job, state)
        self.assertTrue(result["totals"]["final"])
        self.assertEqual(result["buyer_form"]["total"], "132565.47")
        # The issued terms still reopen it under its new number.
        change(job, {"/items/40/pay_quantity": "318.0"})
        self.assertTrue(price(job, state)["totals"]["final"])
        change(job, {"/items/40/unit": "yd2"})
        self.assertEqual(price(job, state)["holds"][0], dict(item="40", reason="stale_basis"))

    def test_an_addendum_to_an_option_is_not_forgotten(self):
        job = fresh()
        state = accepted(job)["state"]
        change(job, {"/optional_items/13/pay_quantity": "4"})
        result = price(job, state)
        self.assertTrue(result["totals"]["final"])
        change(job, {"/optional_items/13/included": True})
        self.assertIn(dict(item="13", reason="stale_basis"), price(job, result["state"])["holds"])

    def test_a_paid_job_warns_about_rate_rights(self):
        result = price(change(fresh(), {"/paid": True}))
        self.assertEqual(result["warnings"], [dict(reason="rate_rights_not_checked")])
        self.check(result["totals"], dict(form_total=DATA["job"]["expected"]["totals"]["form_total"]))


if __name__ == "__main__":
    unittest.main()
