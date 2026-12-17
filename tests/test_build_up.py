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
# Lists of rows, where order means nothing. Any other list is a range in cost order.
ROWS = {"sources", "resources", "supply_options", "grades", "targets", "sensitivity_km"}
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
            # Dan chose on 15 December 2026, by pay basis. This job gives none, so it still holds.
            self.assertEqual(result["holds"], [dict(item="9", reason="missing_pay_basis")])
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
        reason = "zero_rate_not_reviewed"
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
                # Item 12 has nothing else in it, so a free part leaves no rate to print.
                self.assertEqual(result["holds"], [] if item != "12" else
                                 [dict(item="12", reason="form_rate_rounds_to_zero")])
        result = self.held({"/items/12/resources/0/rate": ["0", "731.45", "799.95"]}, "12", reason, "benches")
        self.assertEqual(result["held_items"], ["12"])
        result = price(change(fresh(), {"/shared_costs/testing/resources/0/rate": "0.00"}))
        self.assertEqual(result["holds"], [dict(shared_cost="testing", reason=reason)])

    def test_missing_facts_hold(self):
        for changes, item, reason, name in (
                ({"/items/4/pay_quantity": None}, "4", "missing_pay_quantity", None),
                ({"/items/4/pay_quantity": "0"}, "4", "nonpositive_pay_quantity", None),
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
                ({"/markup_rate": ["0.05", None, "0.14"]}, "12", "missing_markup", None),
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
                ({"/items/4/pay_quantity": "-164"}, "negative_charge"),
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
        # The accepted job is back again, with one figure spelled another way.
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
        # Every line keeps its price. The form prints a new number, so it is not final.
        result = price(job, state)
        self.assertEqual((result["holds"], result["pending"]), ([], []))
        self.assertEqual(result["totals"]["not_final"], ["whole_job_not_accepted"])
        self.assertEqual(result["buyer_form"]["total"], "132565.47")
        # The issued terms still reopen it under its new number.
        change(job, {"/items/40/pay_quantity": "318.0"})
        self.assertEqual(price(job, state)["holds"], [])
        change(job, {"/items/40/unit": "yd2"})
        self.assertEqual(price(job, state)["holds"][0], dict(item="40", reason="stale_basis"))

    def test_an_addendum_to_an_option_is_not_forgotten(self):
        job = fresh()
        state = accepted(job)["state"]
        change(job, {"/optional_items/13/pay_quantity": "4"})
        result = price(job, state)
        self.assertEqual((result["holds"], result["pending"]), ([], []))
        change(job, {"/optional_items/13/included": True})
        self.assertIn(dict(item="13", reason="stale_basis"), price(job, result["state"])["holds"])

    def test_a_paid_job_warns_about_rate_rights(self):
        result = price(change(fresh(), {"/paid": True}))
        self.assertEqual(result["warnings"], [dict(reason="rate_rights_not_checked")])
        self.check(result["totals"], dict(form_total=DATA["job"]["expected"]["totals"]["form_total"]))


class ReviewFaults(Compare):
    """Thirteen faults and one gap that a review found in the first version."""

    def setUp(self):
        self.job = fresh()
        self.state = accepted(self.job)["state"]

    def not_final(self, result, reason):
        self.assertFalse(result["totals"]["final"])
        self.assertEqual(result["totals"]["not_final"], [reason])

    def test_01_deleting_a_row_needs_acceptance(self):
        for table, key in (("items", "12"), ("buyer_fixed", "F1"), ("optional_items", "13")):
            with self.subTest(row=key):
                job = fresh()
                del job[table][key]
                if key == "12":
                    job["takes_no_shared_cost"] = {}
                result = price(job, self.state)
                self.assertEqual((result["holds"], result["pending"]), ([], []))
                self.not_final(result, "whole_job_not_accepted")
                self.assertTrue(price(job, result["state"], accept=True)["totals"]["final"])

    def test_01_every_input_is_part_of_what_was_accepted(self):
        """None of these moves a printed figure. All of them once stayed final."""
        option = next(c for c in DATA["haul_cases"] if c["id"] == "haul.supported_alternative")["set"]
        covered = {"/shared_costs/testing/covered_by": "11"}
        in_free_time = {"/items/8/resources/4/minutes_each": "20"}
        one_shift = {"/items/4/activity": {"quantity": "50", "unit": "trip", "production_per_hour": "10"},
                     "/items/4/shift": {"hours": "8", "round_up_to_shifts": "1"},
                     "/items/4/resources": fresh()["items"]["4"]["resources"][:1]}
        text = "Invented sheet T: the orange pit, second printing."
        for start, changes in (
                (covered, {"/shared_costs/testing/resources/0/rate": "999.00"}),
                (option, {"/items/7/supply_options/0/stone_per_t": "50.00"}),
                (option, {"/items/7/supply_options/0/source_ref": "src-biscuit"}),
                (option, {"/sources/5/text": text, "/sources/5/sha256": sha256(text.encode()).hexdigest()}),
                (in_free_time, {"/items/8/resources/4/terms/rate_per_hour": "999.00"}),
                (one_shift, {"/items/4/activity/quantity": "70"}),
                ({}, {"/markup_rate": ["0.05500001", "0.08250001", "0.11750001"]}),
                ({}, {"/items/12/resources/0/rate": ["688.00", "731.4500001", "799.95"]}),
                ({}, {"/shared_costs/supervision/words": "Watch something else"}),
                ({}, {"/paid": True}),
                ({}, {"/items/12/included": False})):
            with self.subTest(changes=changes):
                job = change(fresh(), start)
                done = accepted(job)
                self.assertTrue(done["totals"]["final"])
                change(job, changes)
                result = price(job, done["state"])
                self.assertEqual((result["holds"], result["pending"]), ([], []))
                self.not_final(result, "whole_job_not_accepted")
                self.refuse("review_changed_inputs", job, done["state"], accept=True)

    def test_01_row_order_and_spelling_may_differ(self):
        case = next(c for c in DATA["haul_cases"] if c["id"] == "haul.two_grades")["set"]
        job = change(fresh(), dict(case, **{"/items/7/resources/3/sensitivity_km": ["28.4", "39.9"]}))
        done = accepted(job)

        def respell(value, key=None):
            if isinstance(value, dict):
                return {k: respell(v, k) for k, v in reversed(value.items())}
            if isinstance(value, list):
                # Three figures in cost order are one range. Everything else here is a list of rows.
                figures = [respell(v, key) for v in value]
                return figures if key not in ROWS else figures[::-1]
            if isinstance(value, str) and key not in {"id", "allocation_id", "targets", "revision"} \
                    and NUMBER.fullmatch(value):
                return "0" + value + ("0" if "." in value else ".0")
            return value

        other = respell(job)
        self.assertNotEqual(other, job)
        result = price(other, done["state"])
        self.assertTrue(result["totals"]["final"])
        self.assertEqual(result["totals"], done["totals"])
        self.assertTrue(price(other, done["state"], accept=True)["totals"]["final"])
        # A number in words or in a name is text, so its spelling counts.
        change(job, {"/items/12/words": "40"})
        state = accepted(job)["state"]
        change(job, {"/items/12/words": "40.0"})
        self.assertFalse(price(job, state)["totals"]["final"])

    def test_02_swapped_references_reopen_the_item(self):
        stone = self.job["items"]["7"]["resources"][3]
        stone["source_ref"], stone["distance_ref"] = stone["distance_ref"], stone["source_ref"]
        result = price(self.job, self.state)
        self.assertIn(dict(item="7", reason="stale_basis"), result["holds"])
        self.assertEqual(price(self.job, result["state"], reprice=["7"])["holds"], [])

    def test_03_accepting_beside_a_hold_is_not_the_whole_job(self):
        rate = self.job["items"]["12"]["resources"][0]["rate"]
        change(self.job, {"/shared_costs/supervision/days": ["19", "23", "31"],
                          "/items/12/resources/0/rate": None})
        held = price(self.job, self.state)
        part = price(self.job, held["state"], accept=True)
        self.not_final(part, "held_line")
        change(self.job, {"/items/12/resources/0/rate": rate})
        # Item 12 had no price while it was held, so its old acceptance is gone.
        result = price(self.job, part["state"])
        self.assertEqual((result["holds"], result["pending"]), ([], ["12"]))
        self.not_final(result, "new_price_not_accepted")

    def test_04_the_same_cost_twice_is_not_final(self):
        samples = {"id": "lab", "kind": "unit_cost", "quantity": ["6", "8", "11"], "rate": "143.20"}
        foreman = {"id": "boss", "kind": "hourly", "count": "1", "rate_per_hour": "47.90", "burden_rate": "0"}
        for name, resource, item, index in (("testing", samples, "4", 0), ("supervision", foreman, "1", 0)):
            with self.subTest(shared=name):
                job = change(fresh(), {f"/items/{item}/resources/-": resource})
                if name == "supervision":
                    # 15 hours on item 1, and 2 days of 7.5 hours in the shared row.
                    job["items"][item]["activity"]["production_per_hour"] = "0.4"
                    job["shared_costs"][name]["days"] = "2"
                result = accepted(job)
                self.assertIsNotNone(result["totals"]["form_total"])
                self.not_final(result, "same_cost_twice")
                shared = job["shared_costs"][name]["resources"][index]
                self.assertIn(dict(reason="same_cost_twice", item=item, resource=resource["id"],
                                   shared_cost=name, shared_resource=shared["id"]), result["warnings"])
                shared["same_cost_reason"] = "Two separate costs that happen to match"
                self.not_final(accepted(job), "same_cost_twice")
                shared["same_cost_reviewed"] = True
                done = accepted(job)
                self.assertTrue(done["totals"]["final"])
                self.assertEqual(done["warnings"], [])
        # The item that pays for it is often off the list, with covered_by forgotten.
        job = change(fresh(), {"/items/1/resources/-": samples})
        self.assertNotIn("1", job["shared_costs"]["testing"]["targets"])
        self.not_final(accepted(job), "same_cost_twice")
        # An item that is left out charges nothing.
        job = change(fresh(), {"/optional_items/13/resources/-": samples})
        self.assertTrue(accepted(job)["totals"]["final"])
        self.refuse("invalid_fields_id", change(fresh(), {"/items/1/resources/0/same_cost_reason": "No"}))

    def test_04_bought_goods_count_as_the_same_cost(self):
        bench = {"id": "bench", "kind": "material", "rate": "100", "waste_rate": "0"}
        for waste, quantity in (("0", "5"), ("0.2", "5"), ("0.2", "6")):
            with self.subTest(waste=waste, quantity=quantity):
                job = change(fresh(), {
                    "/items/12/resources/-": dict(bench, waste_rate=waste),
                    "/shared_costs/testing/resources/-": {"id": "seats", "kind": "unit_cost",
                                                          "quantity": quantity, "rate": "100"}})
                if "quantity" not in job["items"]["12"].get("activity", {}):
                    job["items"]["12"]["activity"] = {"quantity": "5", "unit": "each", "production_per_hour": "1"}
                result = accepted(job)
                self.not_final(result, "same_cost_twice")
                self.assertIn(dict(reason="same_cost_twice", item="12", resource="bench",
                                   shared_cost="testing", shared_resource="seats"), result["warnings"])

    def test_05_a_blank_quantity_never_settles_the_dispute(self):
        work = {"unit": "each", "production_per_hour": "1"}
        for quantity in (["5", None, "6"], None, ["5", "5", ""]):
            with self.subTest(quantity=quantity):
                result = price(change(fresh(), {"/items/12/activity": dict(work, quantity=quantity)}))
                # With some columns measured, nobody can tell which quantity divides either.
                partial = quantity is not None
                self.assertEqual(result["holds"], [dict(item="12", reason="missing_quantity")]
                                 + [dict(item="12", reason="missing_pay_basis")] * partial)
                self.assertEqual(result["held_items"], ["12"])
                self.assertIsNone(result["lines"]["12"]["form"])
        result = price(change(fresh(), {"/items/12/activity": dict(work, quantity=["5", "5", "6"])}))
        self.assertEqual(result["holds"], [dict(item="12", reason="missing_pay_basis")])

    def test_05_a_stated_activity_must_be_whole(self):
        """Item 12 has no crew and no material, so nothing else asks for these."""
        work = {"quantity": "5", "unit": "each", "production_per_hour": "1"}
        shift = {"hours": "8", "round_up_to_shifts": "1"}
        self.assertEqual(price(change(fresh(), {"/items/12/activity": work, "/items/12/shift": shift}))["holds"], [])
        unstated = {key: work[key] for key in ("quantity", "unit")}
        for activity, stated, reasons in (
                (dict(work, quantity=None), shift, ["missing_quantity"]),
                (dict(work, unit=None), shift, ["missing_activity_unit"]),
                (dict(work, production_per_hour=None), shift, ["missing_output"]),
                (dict(work, production_per_hour=["2", "", "1"]), shift, ["missing_output"]),
                (unstated, shift, ["missing_output"]),
                (dict(work, production_per_hour="0"), shift, ["zero_output"]),
                (dict(work, production_unit=None), shift, ["output_unit_differs"]),
                (work, None, ["missing_shift"]),
                (work, dict(shift, hours=None), ["missing_shift"]),
                (None, dict(shift, round_up_to_shifts=""), ["missing_activity", "missing_shift"]),
                (dict(work, quantity=None, production_per_hour=None), dict(shift, hours=None),
                 ["missing_quantity", "missing_output", "missing_shift"])):
            with self.subTest(activity=activity, shift=stated):
                result = price(change(fresh(), {"/items/12/activity": activity, "/items/12/shift": stated}))
                self.assertEqual(result["holds"], [dict(item="12", reason=reason) for reason in reasons])
                self.assertEqual(result["held_items"], ["12"])
        self.refuse("nonpositive_quantity", change(fresh(), {"/items/4/activity": None,
                                                             "/items/4/shift": dict(shift, hours="-5")}))

    def test_06_a_new_id_needs_a_reprice(self):
        change(self.job, {"/items/12/allocation_id": "new", "/items/12/pay_quantity": "10"})
        held = price(self.job, self.state, recheck=list(self.job["shared_costs"]))
        self.assertEqual(held["holds"], [dict(item="12", reason="new_item_needs_reprice")])
        again = price(self.job, held["state"], accept=True)
        self.assertEqual(again["holds"], held["holds"])
        done = price(self.job, again["state"], reprice=["12"])
        self.assertEqual((done["holds"], done["pending"]), ([], ["12"]))
        # A shared cost with a new name starts unchecked for the same reason.
        job = fresh()
        job["shared_costs"]["tests"] = job["shared_costs"].pop("testing")
        result = price(job, self.state)
        wanted = [dict(shared_cost="tests", reason="target_list_not_checked")]
        self.assertEqual(result["holds"], wanted)
        self.assertEqual(price(job, result["state"])["holds"], wanted)
        self.assertEqual(price(job, result["state"], recheck=["tests"])["holds"], [])

    def test_07_an_id_that_left_is_forgotten(self):
        gone = deepcopy(self.job)
        for cost in gone["shared_costs"].values():
            cost["targets"] = [key for key in cost["targets"] if key != "3"]
        del gone["items"]["3"]
        away = price(gone, self.state)
        self.assertEqual(away["holds"], [])
        back = price(self.job, away["state"], reprice=["3"])
        self.assertEqual({row["reason"] for row in back["holds"]}, {"target_list_not_checked"})
        self.assertEqual(len(back["holds"]), 5)
        unnamed = price(self.job, away["state"])
        self.assertIn(dict(item="3", reason="new_item_needs_reprice"), unnamed["holds"])

    def test_08_a_zero_form_rate_always_holds(self):
        free = {"/items/12/resources/0/rate": "0.00", "/items/12/resources/0/zero_rate_reason": "A gift",
                "/items/12/resources/0/zero_rate_reviewed": True}
        tiny = {"/items/12/resources/0/rate": "0.0001"}
        for changes in (free, tiny, dict(free, **{"/items/12/resources/0/rate": ["0", "1", "2"]})):
            with self.subTest(changes=changes):
                result = price(change(fresh(), changes))
                self.assertEqual(result["holds"], [dict(item="12", reason="form_rate_rounds_to_zero")])
                self.assertEqual(result["held_items"], ["12"])

    def test_09_a_job_with_nothing_in_it_is_never_final(self):
        job = self.job
        for item in job["items"].values():
            item["included"] = False
        for shared in (job["shared_costs"], {}):
            with self.subTest(shared=len(shared)):
                result = accepted(dict(job, shared_costs=shared))
                self.assertIn(dict(job="job-town", reason="nothing_included"), result["holds"])
                self.not_final(result, "held_line")
                self.assertIsNone(result["totals"]["form_total"])

    def test_10_blank_facts_hold_and_bad_ones_refuse(self):
        stone = "/items/7/resources/3/"
        wait = "/items/8/resources/4/"
        for changes, hold in (
                ({"/items/4/unit": None}, dict(item="4", reason="missing_unit")),
                ({"/items/4/words": " "}, dict(item="4", reason="missing_words")),
                ({"/items/4/included": None}, dict(item="4", reason="missing_included")),
                ({"/items/4/price_basis": None}, dict(item="4", reason="missing_price_basis")),
                ({"/items/4/activity/unit": ""}, dict(item="4", reason="missing_activity_unit")),
                ({"/items/4/resources": None}, dict(item="4", reason="missing_build_up")),
                ({"/items/4/resources/0/kind": None}, dict(item="4", reason="missing_kind", resource="lead")),
                ({stone + "grades": None}, dict(item="7", reason="missing_quantity", resource="biscuit")),
                ({stone + "grades/0/premium_includes": None},
                 dict(item="7", reason="missing_premium_includes", resource="biscuit")),
                ({wait + "terms": None}, dict(item="8", reason="waiting_terms_unknown", resource="mix-truck-wait")),
                ({"/shared_costs/signs/words": None}, dict(shared_cost="signs", reason="missing_words")),
                ({"/shared_costs/signs/resources": None}, dict(shared_cost="signs", reason="missing_build_up")),
                ({"/shared_costs/signs/targets_checked": None},
                 dict(shared_cost="signs", reason="target_list_not_checked")),
                ({"/buyer_fixed/F1/words": None}, dict(buyer_fixed="F1", reason="missing_words")),
                ({"/paid": None}, dict(job="job-town", reason="missing_paid"))):
            with self.subTest(changes=changes):
                result = price(change(fresh(), changes))
                self.assertIn(hold, result["holds"])
                self.assertIsNone(result["totals"]["form_total"])
                self.assertFalse(result["totals"]["final"])
                if "item" in hold:
                    self.assertIn(hold["item"], result["held_items"])
        # These blanks price nothing, so they hold nothing.
        for changes in ({"/items/7/supply_options": None}, {stone + "sensitivity_km": None}):
            self.assertEqual(price(change(fresh(), changes))["holds"], [])
        imported = next(c for c in DATA["variants"] if c["id"] == "import.all_in")["set"]
        for base, item in (({}, "12"), ({}, "4"), (imported, "9")):
            for shift in ({"hours": "-8", "round_up_to_shifts": "1"}, {"hours": "8", "round_up_to_shifts": "0"}):
                with self.subTest(item=item, shift=shift):
                    self.refuse("nonpositive_quantity", change(fresh(), dict(base, **{f"/items/{item}/shift": shift})))

    def test_11_allocation_cases_through_a_whole_job(self):
        ran = 0
        for case in DATA["allocation_cases"]:
            with self.subTest(case=case["id"]):
                def lump(amount, name):
                    # A zero has been reviewed here, so its share can still be checked.
                    return {"id": name, "kind": "unit_cost", "quantity": "1", "rate": amount,
                            "zero_rate_reason": "Stated in the case", "zero_rate_reviewed": True}

                rows = case["rows"]
                amounts = case.get("amounts", [case.get("amount")])
                job = dict(fresh(), markup_rate="0", sources=[], optional_items={}, buyer_fixed={},
                           takes_no_shared_cost={})
                job["items"] = {row["item"]: {
                    "allocation_id": row["allocation_id"], "words": "Part " + row["item"], "pay_quantity": "1",
                    "unit": "lump sum", "included": True, "price_basis": "build_up",
                    "resources": [lump(row["direct"], "part")]} for row in rows}
                job["shared_costs"] = {f"cost-{n}": {
                    "words": "Shared", "covered_by": None, "targets": [row["item"] for row in rows],
                    "targets_checked": True, "resources": [lump(amount, "whole")]}
                    for n, amount in enumerate(amounts)}
                result = price(job)
                total = {row["item"]: sum(Fraction(cost["shares"][row["item"]][1])
                                          for cost in result["shared_costs"].values()) for row in rows}
                self.assertEqual(total, {k: Fraction(v) for k, v in case["expected"]["shares"].items()})
                self.assertEqual(sum(total.values()), Fraction(case["expected"]["total"]))
            ran += 1
        self.assertEqual(ran, 6)

    def test_12_trial_distances_show_on_a_supported_haul(self):
        case = next(c for c in DATA["haul_cases"] if c["id"] == "haul.distance_unsupported")
        job = change(fresh(), {"/items/7/resources/3/sensitivity_km": ["28.4", "31.3", "39.9"]})
        result = accepted(job)
        self.assertEqual(len(result["sensitivity"]), 1)
        self.check(result["sensitivity"][0], dict(case["expect"]["sensitivity"], item="7"))
        self.check_result(result, DATA["job"]["expected"])

    def test_13_a_malformed_state_is_refused(self):
        good = {name: getattr(self.state, name) for name in self.state.__dataclass_fields__}
        for name in good:
            for junk in (None, 5, (5,), ((),), (("a", []),), (([], "b"),), ["a"], {"a": "b"}, object()):
                if (name, junk) in (("offer", None), ("shown", None)):
                    continue
                with self.subTest(field=name, junk=repr(junk)[:20]):
                    with self.assertRaises(ValueError) as refusal:
                        price(self.job, buildup.BuildUpState(**dict(good, **{name: junk})))
                    self.assertIs(type(refusal.exception), ValueError)
        for junk in ({}, "state", 5, good):
            self.refuse("invalid_state", self.job, junk)

    def test_14_delivered_tonnes_are_compared(self):
        change(self.job, {"/items/7/pay_quantity": "700", "/items/7/activity/quantity": "700"})
        result = price(self.job, self.state, reprice=["7"])
        self.assertEqual(result["holds"], [])
        self.assertEqual(result["warnings"], [dict(reason="delivered_tonnes_differ", item="7",
                                                   needed_t=["643"] * 3, pay_quantity="700")])
        two = next(c for c in DATA["haul_cases"] if c["id"] == "haul.two_grades")["set"]
        self.assertEqual(price(change(fresh(), two))["warnings"], [])
        for unit in ("Tonnes", "TONNE", "T", "t.", "metric tonnes"):
            with self.subTest(unit=unit):
                job = change(fresh(), {"/items/7/pay_quantity": "700", "/items/7/unit": unit,
                                       "/items/7/activity/quantity": "700"})
                self.assertEqual([row["reason"] for row in price(job)["warnings"]], ["delivered_tonnes_differ"])

    def test_04_the_same_cost_is_found_however_it_is_split(self):
        testing = ["859.20", "1145.60", "1575.20"]
        lump = {"id": "samples", "kind": "unit_cost", "quantity": "1", "rate": testing}
        boss = {"id": "boss", "kind": "hourly", "count": "1", "rate_per_hour": "47.90", "burden_rate": "0"}
        paddles = price(fresh())["shared_costs"]["signs"]["components"]["paddles"]
        flat = {"id": "flat", "kind": "unit_cost", "quantity": "1", "rate": paddles}
        crew = {"/items/1/activity/production_per_hour": "0.4", "/shared_costs/supervision/days": "1",
                "/shared_costs/supervision/resources/0/count": "2", "/items/1/resources/-": boss}
        for name, changes in (("testing", {"/items/11/resources/-": lump}), ("supervision", crew),
                              ("signs", {"/items/11/resources/-": flat})):
            with self.subTest(shared=name):
                result = accepted(change(fresh(), changes))
                self.not_final(result, "same_cost_twice")
                self.assertEqual({row["shared_cost"] for row in result["warnings"]}, {name})

    def test_04_two_zero_costs_are_not_the_same_cost(self):
        nothing = {"kind": "unit_cost", "quantity": "1", "rate": "0", "zero_rate_reason": "Lent for free",
                   "zero_rate_reviewed": True}
        job = change(fresh(), {"/items/11/resources/-": dict(nothing, id="lent"),
                               "/shared_costs/testing/resources/-": dict(nothing, id="loan", quantity="2")})
        result = accepted(job)
        self.assertEqual(result["warnings"], [])
        self.assertTrue(result["totals"]["final"])

    def test_20_marks_and_words_must_be_the_right_type(self):
        shared, own = "/shared_costs/testing/resources/0/", "/items/4/resources/0/"
        for path in (shared + "same_cost_reviewed", shared + "zero_rate_reviewed", own + "zero_rate_reviewed"):
            for value in ("yes", "true", 1):
                with self.subTest(path=path, value=value), self.assertRaises(ValueError):
                    price(change(fresh(), {path: value}))
        for path in (shared + "same_cost_reason", own + "zero_rate_reason", "/items/4/activity/production_unit"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                price(change(fresh(), {path: 123}))
        self.assertEqual(price(change(fresh(), {"/paid": "  "}))["warnings"], [])

    def test_15_our_quantity_is_compared_however_the_unit_is_typed(self):
        for unit in ("M2", "m2."):
            with self.subTest(unit=unit):
                job = change(fresh(), {"/items/9/activity/quantity": "341", "/items/9/activity/unit": unit})
                self.assertIn(dict(item="9", reason="missing_pay_basis"), price(job)["holds"])

    def test_16_an_alternative_needs_one_chosen_supply(self):
        case = next(c for c in DATA["haul_cases"] if c["id"] == "haul.supported_alternative")["set"]
        job = change(fresh(), case)
        hold = dict(item="7", reason="unclear_chosen_supply")
        self.assertNotIn(hold, price(job)["holds"])
        rows = job["items"]["7"]["resources"]
        stone = next(r for r in rows if r["kind"] == "delivered")
        for left in ([r for r in rows if r is not stone], [*rows, dict(stone, id="second")]):
            with self.subTest(supplies=len(left) - len(rows) + 1):
                job["items"]["7"]["resources"] = left
                result = accepted(job)
                self.assertIn(hold, result["holds"])
                self.assertIsNone(result["totals"]["form_total"])
                self.assertFalse(result["totals"]["final"])

    def test_17_a_blank_kind_never_hides_an_impossible_figure(self):
        base = {"id": "mystery", "kind": None}
        for figures, reason in (({"rate": "-3"}, "negative_rate"), ({"waste_rate": "1.5"}, None),
                                ({"rate": ["3", "2", "1"]}, "range_inverted"),
                                ({"rate_per_hour": "words"}, None), ({"made_up": "3"}, None),
                                ({"grades": [{"id": "a", "needed_t": "-1"}]}, None)):
            for place in ("/items/4/resources/-", "/shared_costs/signs/resources/-"):
                with self.subTest(figures=figures, place=place), self.assertRaises(ValueError):
                    price(change(fresh(), {place: dict(base, **figures)}))
        result = price(change(fresh(), {"/items/4/resources/-": dict(base, rate="3", terms=None)}))
        self.assertIn(dict(item="4", reason="missing_kind", resource="mystery"), result["holds"])

    def test_18_a_held_fixed_sum_prints_no_amount(self):
        result = price(change(fresh(), {"/buyer_fixed/F1/words": None}))
        row = next(r for r in result["buyer_form"]["rows"] if r["item"] == "F1")
        self.assertEqual((row["form_rate"], row["form"]), (None, None))

    def test_19_a_bad_number_never_looks_like_a_good_one(self):
        imported = next(c for c in DATA["variants"] if c["id"] == "import.all_in")["set"]
        job = change(fresh(), imported)
        state = accepted(job)["state"]
        self.assertTrue(price(job, state)["totals"]["final"])
        change(job, {"/items/9/resources/0/burden_rate": "47/200"})
        self.assertFalse(price(job, state)["totals"]["final"])
        self.refuse("review_changed_inputs", job, state, accept=True)

    def test_21_excluding_an_accepted_item_forgets_its_acceptance(self):
        # Worked by hand from job-town inputs:
        # Item 12 (allocation_id e5, takes no shared cost): 5 * [688.00, 731.45, 799.95]
        # = direct/loaded [3440.00, 3657.25, 3999.75]; markup [0.055, 0.0825, 0.1175]
        # = [189.20, 301.72, 469.97]; target = [3629.20, 3958.97, 4469.72];
        # form_rate (/5) = [725.84, 791.79, 893.94]; form (*5) = [3629.20, 3958.95, 4469.70].
        # Excluding item 12 subtracts it from the job totals:
        # our_cost = [107535.16, 122756.75, 150378.96] - [3440.00, 3657.25, 3999.75]
        #          = [104095.16, 119099.50, 146379.21];
        # form_total = [113252.53, 132565.47, 167603.99] - [3629.20, 3958.95, 4469.70]
        #            = [109623.33, 128606.52, 163134.29] (likely buyer_form total 128606.52).
        self.assertIn(("item", "e5"), dict(self.state.accepted))
        away = price(change(self.job, {"/items/12/included": False}), self.state)
        self.assertIn("12", away["excluded"])
        self.assertNotIn("12", away["lines"])
        self.assertEqual((away["holds"], away["pending"]), ([], []))
        self.check(away["totals"], dict(our_cost=["104095.16", "119099.50", "146379.21"],
                                        form_total=["109623.33", "128606.52", "163134.29"]))
        self.assertEqual(away["buyer_form"]["total"], "128606.52")
        self.not_final(away, "whole_job_not_accepted")
        with self.subTest(case="exempt_excluded"):
            self.assertNotIn(("item", "e5"), dict(away["state"].accepted))

        back = price(change(self.job, {"/items/12/included": True}), away["state"])
        self.assertEqual(back["holds"], [])
        self.check(back["lines"]["12"], dict(direct=["3440.00", "3657.25", "3999.75"],
                                             form_rate=["725.84", "791.79", "893.94"],
                                             form=["3629.20", "3958.95", "4469.70"]))
        self.check(back["totals"], dict(our_cost=["107535.16", "122756.75", "150378.96"],
                                        form_total=["113252.53", "132565.47", "167603.99"]))
        self.assertEqual(back["buyer_form"]["total"], "132565.47")
        with self.subTest(case="exempt_reincluded"):
            self.assertEqual((back["pending"], back["totals"]["final"], back["totals"]["not_final"]),
                             (["12"], False, ["new_price_not_accepted"]))
        settled = price(self.job, back["state"], accept=True)
        self.assertEqual((settled["pending"], settled["totals"]["final"], settled["totals"]["not_final"]),
                         ([], True, []))
        self.assertIn(("item", "e5"), dict(settled["state"].accepted))

        # Accepting the job without item 12 still leaves item 12 forgotten if it returns later.
        without = price(change(fresh(), {"/items/12/included": False}), away["state"], accept=True)
        self.assertTrue(without["totals"]["final"])
        with self.subTest(case="accepted_while_excluded"):
            self.assertNotIn(("item", "e5"), dict(without["state"].accepted))
            readded = price(fresh(), without["state"])
            self.assertEqual((readded["pending"], readded["totals"]["final"], readded["totals"]["not_final"]),
                             (["12"], False, ["new_price_not_accepted"]))

        # Same rule for an item that shares costs (item 3, allocation_id k10).
        away3 = price(change(fresh(), {"/items/3/included": False}), self.state)
        self.assertEqual(away3["holds"], [])
        with self.subTest(case="shared_item_excluded"):
            self.assertNotIn(("item", "k10"), dict(away3["state"].accepted))
        back3 = price(fresh(), away3["state"])
        self.assertEqual(back3["holds"], [])
        self.check(back3["totals"], dict(form_total=["113252.53", "132565.47", "167603.99"]))
        with self.subTest(case="shared_item_reincluded"):
            self.assertEqual((back3["pending"], back3["totals"]["final"], back3["totals"]["not_final"]),
                             (["3"], False, ["new_price_not_accepted"]))

    def test_21_excluding_an_unaccepted_item_leaves_it_pending(self):
        # Worked by hand from job-town inputs: item 12 (e5) has form [3629.20, 3958.95, 4469.70],
        # so job form_total moves from [113252.53, 132565.47, 167603.99] to
        # [109623.33, 128606.52, 163134.29] when excluded and back again when included.
        # An item never accepted stays absent from saved acceptance and returns pending.
        draft = price(fresh())
        self.assertIn("12", draft["pending"])
        self.assertEqual(draft["state"].accepted, ())
        away = price(change(fresh(), {"/items/12/included": False}), draft["state"])
        self.assertNotIn("12", away["pending"])
        self.assertEqual(away["state"].accepted, ())
        self.check(away["totals"], dict(form_total=["109623.33", "128606.52", "163134.29"]))
        back = price(fresh(), away["state"])
        self.assertEqual(back["pending"], [str(n) for n in range(1, 13)] + ["F1"])
        self.not_final(back, "new_price_not_accepted")
        self.check(back["totals"], dict(form_total=["113252.53", "132565.47", "167603.99"]))

        # Same when every other line was accepted while item 12 was held (so 12 was never accepted).
        held_job = change(fresh(), {"/items/12/resources/0/rate": None})
        part = price(held_job, price(held_job)["state"], accept=True)
        unaccepted = price(fresh(), part["state"])
        self.assertEqual((unaccepted["holds"], unaccepted["pending"]), ([], ["12"]))
        self.assertNotIn(("item", "e5"), dict(unaccepted["state"].accepted))
        away_part = price(change(fresh(), {"/items/12/included": False}), unaccepted["state"])
        self.assertEqual((away_part["holds"], away_part["pending"]), ([], []))
        self.assertNotIn(("item", "e5"), dict(away_part["state"].accepted))
        back_part = price(fresh(), away_part["state"])
        self.assertEqual((back_part["holds"], back_part["pending"]), ([], ["12"]))
        self.not_final(back_part, "new_price_not_accepted")
        self.assertNotIn(("item", "e5"), dict(back_part["state"].accepted))

    def test_21_excluding_an_item_keeps_buyer_fixed_acceptance(self):
        # Worked by hand from job-town inputs: buyer-fixed sum F1 is 3750.00 (no shared cost,
        # no markup). Excluding an unrelated item (12 exempt, or 3 on shared costs) leaves F1's
        # printed figure and saved acceptance digest untouched, and never makes F1 pending.
        f1_digest = dict(self.state.accepted)[("buyer_fixed", "F1")]
        for item in ("12", "3"):
            with self.subTest(excluded=item):
                away = price(change(fresh(), {f"/items/{item}/included": False}), self.state)
                self.assertEqual(dict(away["state"].accepted).get(("buyer_fixed", "F1")), f1_digest)
                self.assertNotIn("F1", away["pending"])
                self.check(away["totals"], dict(buyer_fixed=["3750.00"] * 3))
                row = next(r for r in away["buyer_form"]["rows"] if r["item"] == "F1")
                self.assertEqual((row["form_rate"], row["form"]), ("3750.00", "3750.00"))
                back = price(fresh(), away["state"])
                self.assertEqual(dict(back["state"].accepted).get(("buyer_fixed", "F1")), f1_digest)
                self.assertNotIn("F1", back["pending"])


def places(value, path=()):
    """List every field of the job, as the container, its path and the key."""
    for key, child in list(value.items() if isinstance(value, dict) else enumerate(value)):
        yield path, key, child
        if isinstance(child, (dict, list)):
            yield from places(child, (*path, key))


def edits(job):
    """Make every single change of five kinds. Each one is a fresh copy of the job."""
    def edit(path):
        copy = target = deepcopy(job)
        for key in path:
            target = target[key]
        return copy, target

    def twin(child, key):
        child = deepcopy(child)
        if isinstance(child, dict):
            child.update({name: "twin" for name in ("id", "allocation_id") if name in child})
        return "twin" if isinstance(child, str) and isinstance(key, int) else child

    rows = list(places(job))
    children = {}
    for path, key, child in rows:
        children.setdefault(path, []).append((key, child))
        copy, target = edit(path)
        del target[key]
        yield "delete", (*path, key), copy
        if child is not None:
            copy, target = edit(path)
            target[key] = None
            yield "blank", (*path, key), copy
        if key in ("id", "allocation_id", "revision"):
            copy, target = edit(path)
            target[key] = "renamed"
            yield "rename", (*path, key), copy
        if isinstance(child, str) and NUMBER.fullmatch(child):
            copy, target = edit(path)
            target[key] = str(int(Fraction(child)) + 1)
            yield "new figure", (*path, key), copy
        # A copied row under its own new ID, then the same row again with the old one.
        if path and isinstance(key, int):
            for row in (twin(child, key), deepcopy(child)):
                copy, target = edit(path)
                target.append(row)
                yield "add", (*path, key), copy
        elif len(path) == 1 and isinstance(child, (dict, str)) and isinstance(key, str):
            for row in (twin(child, key), deepcopy(child)):
                copy, target = edit(path)
                target["77"] = row
                yield "add", (*path, key), copy
            copy, target = edit(path)
            target["78"] = target.pop(key)
            yield "rename", (*path, key), copy
    for path, pairs in children.items():
        for index, (left, a) in enumerate(pairs):
            for right, b in pairs[index + 1:]:
                if a != b:
                    copy, target = edit(path)
                    target[left], target[right] = target[right], target[left]
                    yield "swap", (*path, left, right), copy
                # The same field in two rows side by side, such as two items.
                if isinstance(a, dict) and isinstance(b, dict):
                    for field in a.keys() & b.keys():
                        if a[field] != b[field]:
                            copy, target = edit(path)
                            one, two = target[left], target[right]
                            one[field], two[field] = two[field], one[field]
                            yield "swap", (*path, left, right, field), copy


def small_job():
    """Keep one item of each sort, an option, the fixed sum and two shared costs."""
    job = fresh()
    kept = ("3", "7", "8", "12")
    job["items"] = {key: job["items"][key] for key in kept}
    job["shared_costs"] = {key: job["shared_costs"][key] for key in ("supervision", "signs")}
    for cost in job["shared_costs"].values():
        cost["targets"] = [key for key in cost["targets"] if key in kept]
    return job


class OneChangeAtATime(Compare):
    def sweep(self, job):
        """After acceptance any new value is not final, and a price that moved says so."""
        start = accepted(job)
        self.assertTrue(start["totals"]["final"])

        def printed(form, source):
            numbers = {**source["items"], **source["optional_items"]}
            return {numbers[row["item"]]["allocation_id"] if row["item"] in numbers else row["item"]:
                    (row["form_rate"], row["form"]) for row in form["rows"]}

        before = printed(start["buyer_form"], job)
        counts = {}
        for kind, path, edited in edits(job):
            count = counts.setdefault(kind, [0, 0, 0])
            count[0] += 1
            with self.subTest(change=kind, path=path):
                try:
                    result = price(edited, start["state"])
                except ValueError as refusal:
                    self.assertIs(type(refusal), ValueError)
                    count[1] += 1
                    continue
                self.assertNotEqual(edited, job)
                # Two whole rows of one list changing places is the only edit that is no change.
                moved = kind == "swap" and isinstance(path[-1], int) and path[-3] in ROWS
                self.assertEqual(result["totals"]["final"], moved)
                if moved:
                    self.assertEqual(result["buyer_form"], start["buyer_form"])
                    count[2] += 1
                    continue
                self.refuse("review_changed_inputs", edited, start["state"], accept=True)
                after = printed(result["buyer_form"], edited)
                numbers = {**edited["items"], **edited["optional_items"]}
                told = {numbers[key]["allocation_id"] if key in numbers else key
                        for key in (*result["pending"], *result["held_items"])}
                told |= {row["buyer_fixed"] for row in result["holds"] if "buyer_fixed" in row}
                for key, figures in after.items():
                    if figures != before.get(key):
                        self.assertIn(key, told)
                # A held job stays open, whatever a person accepts beside the hold.
                again = price(edited, result["state"], accept=True)
                clear = not result["holds"] and "same_cost_twice" not in result["totals"]["not_final"]
                self.assertEqual(again["totals"]["final"], clear)
                self.assertEqual(again["totals"]["form_total"], result["totals"]["form_total"])
        return counts

    def test_every_single_change_needs_acceptance(self):
        counts = self.sweep(small_job())
        self.assertEqual(set(counts), {"delete", "blank", "rename", "new figure", "add", "swap"})
        for kind, (made, refused, moved) in counts.items():
            self.assertGreater(made - refused - moved, 10, kind)
            self.assertEqual(moved > 0, kind == "swap")


if __name__ == "__main__":
    unittest.main()
