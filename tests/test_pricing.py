"""Run saved examples separately from their inputs, including every revision."""

import re
import unittest
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
from pathlib import Path

from freebid.codec import decode, digest
from freebid.pricing import bind_issued, price
from freebid.record import draft
from freebid.resources import money


DATA = decode(Path(__file__).with_name("pricing_examples.json").read_bytes())
AMOUNTS = {"cost", "form_rate", "form", "form_less_cost", "our_cost", "known_cost",
           "form_total", "priced_subtotal", "forecast", "worth", "covered", "eligible",
           "resting_on_guesses"}


def inputs(name):
    return deepcopy(dict(DATA["jobs"][name]["inputs"], settings=DATA["settings"]))


def apply_changes(job, changes):
    for pointer, value in changes.items():
        if not pointer.startswith("/") or re.search(r"~(?![01])", pointer):
            raise ValueError("invalid pointer")
        target = job
        tokens = pointer.split("/")[1:]
        for index, token in enumerate(tokens):
            key = token.replace("~1", "/").replace("~0", "~")
            if isinstance(target, list):
                if not re.fullmatch(r"0|[1-9][0-9]*", key):
                    raise ValueError("invalid array index")
                key = int(key)
            if index == len(tokens) - 1:
                target[key] = deepcopy(value)
            else:
                target = target[key]


def reviewed(job):
    draft = price(job)
    return price(job, draft["state"], accept=True)


class SavedExamples(unittest.TestCase):
    def test_example_coverage(self):
        self.assertEqual(len(DATA["jobs"]), 3)
        self.assertEqual(len(DATA["variants"]), 53)
        self.assertEqual(len(DATA["addenda"]), 7)
        self.assertEqual(sum(len(s["steps"]) for s in DATA["addenda"]), 20)
        self.assertEqual(len(DATA["fault_checks"]), 48)

    def check(self, actual, expected, field=None):
        if isinstance(expected, dict):
            self.assertIsInstance(actual, dict)
            if field == "passed_over":
                self.assertEqual(actual, expected)
            else:
                self.assertTrue(expected)
                for key, value in expected.items():
                    self.assertIn(key, actual)
                    self.check(actual[key], value, key)
        elif isinstance(expected, list):
            self.assertIsInstance(actual, list)
            self.assertEqual(len(actual), len(expected))
            for number, value in zip(actual, expected):
                self.check(number, value, field)
        elif expected is None or isinstance(expected, bool):
            self.assertIs(actual, expected)
        elif field in AMOUNTS:
            self.assertIsInstance(expected, str)
            self.assertRegex(actual, r"^-?[0-9]+\.[0-9]{2}\Z")
            self.assertEqual(Decimal(actual), Decimal(expected))
        else:
            self.assertEqual(actual, expected)

    def test_jobs(self):
        self.assertTrue(DATA["jobs"])
        for name, example in DATA["jobs"].items():
            with self.subTest(job=name):
                job = inputs(name)
                expected = example["expected"]
                self.assertEqual(set(job["items"]), set(expected["lines"]))
                self.assertTrue({"our_cost", "form_total", "forecast"} <= expected["totals"].keys())
                original = deepcopy(job)
                result = reviewed(job)
                self.check(result, expected)
                self.assertEqual(job, original)
                self.assertEqual(result, price(job, result["state"]))

    def test_variants(self):
        cases = DATA["variants"]
        self.assertTrue(cases)
        self.assertEqual(len(cases), len({case["id"] for case in cases}))
        for case in cases:
            with self.subTest(variant=case["id"]):
                job = inputs(case["job"])
                apply_changes(job, case["set"])
                expected = case["expect"]
                if "rejected" in expected:
                    self.assertEqual(set(expected), {"rejected"})
                    with self.assertRaises(ValueError) as refusal:
                        price(job)
                    self.assertEqual(str(refusal.exception), expected["rejected"])
                else:
                    self.check(reviewed(job), expected)

    def test_addenda(self):
        cases = DATA["addenda"]
        self.assertTrue(cases)
        self.assertEqual(len(cases), len({case["id"] for case in cases}))
        for case in cases:
            with self.subTest(sequence=case["id"]):
                job = inputs(case["job"])
                result = reviewed(job)
                self.assertTrue(case["steps"])
                for index, step in enumerate(case["steps"]):
                    action = step["do"]
                    self.assertIn(action, ("addendum", "reprice", "accept"))
                    apply_changes(job, step.get("set", {}))
                    refresh = [step["item"]] if action == "reprice" else []
                    result = price(job, result["state"], reprice=refresh, accept=action == "accept")
                    with self.subTest(step=index, action=action):
                        self.check(result, step["expect"])


def schedule():
    settings = deepcopy(DATA["settings"])
    day = settings["low_bid_line"]["in_force_from"]
    book = dict(id="row", kind="book", paid_use="yes", range=["2", "3", "4"])
    item = dict(words="Count blocks", pay="measured", quantity="1", unit="block", offers=[book])
    return dict(id="sample", client="buyer", paid=False, whole_job=False, kind="civil",
                pricing_date=day, saved_rate_max_age_days=None, markup=["0"] * 3,
                settings=settings, items={"x": item})


class PricingChecks(unittest.TestCase):
    def test_require_complete_policy_even_with_markup(self):
        for path in ((), ("settings",), ("settings", "low_bid_line"), ("settings", "range_limits"),
                     ("items", "x"), ("items", "x", "offers", 0)):
            job = schedule()
            target = job
            for key in path:
                target = target[key]
            for field in list(target):
                with self.subTest(path=path, field=field):
                    value = target.pop(field)
                    try:
                        if path == ("settings",) and field == "default_markup":
                            # Left out, the default is 10 percent.
                            price(job)
                        else:
                            with self.assertRaises(ValueError):
                                price(job)
                    finally:
                        target[field] = value
            target["extra"] = True
            with self.assertRaises(ValueError):
                price(job)

    def test_refuse_malformed_inputs(self):
        for pointer, value in (
                ("/paid", 1), ("/whole_job", "false"), ("/kind", "unknown"),
                ("/pricing_date", "invalid"), ("/saved_rate_max_age_days", "1.2"),
                ("/settings/default_markup", "-1"), ("/settings/low_bid_line/rate", True),
                ("/settings/low_bid_line/cover_must_exceed", "2"),
                ("/settings/low_bid_line/in_force_until", ""),
                ("/settings/range_limits/low_at_most", "1"),
                ("/settings/range_limits/high_at_least", "1"),
                ("/markup", ["0"]), ("/items", {}), ("/items/x/words", ""),
                ("/items/x/quantity", 1.0), ("/items/x/quantity", None),
                ("/items/x/amount", "2"), ("/items/x/pay", "other"),
                ("/items/x/offers", {}), ("/items/x/offers/0", None),
                ("/items/x/offers/0/paid_use", True), ("/items/x/offers/0/kind", "other"),
                ("/items/x/offers/0/range", [None] * 3)):
            with self.subTest(field=pointer, value=value), self.assertRaises(ValueError):
                job = schedule()
                apply_changes(job, {pointer: value})
                price(job)
        # A rate the form shows as $0.00 holds the line, as freebid.buildup does, rather than refusing the job.
        job = schedule()
        apply_changes(job, {"/items/x/offers/0/range": ["0.001"] * 3})
        line = price(job)["lines"]["x"]
        self.assertEqual(line["held"], "form_rate_rounds_to_zero")
        self.assertIsNone(line["form"])
        job = schedule()
        job["settings"]["low_bid_line"].update(in_force_from="2040-03-01", in_force_until="2040-02-29")
        with self.assertRaises(ValueError):
            price(job)

    def test_offer_changes_are_visible_before_review(self):
        job = schedule()
        offers = job["items"]["x"]["offers"]
        past = dict(kind="client_past", id="saved", client=job["client"], all_in=False,
                    saved_on=job["pricing_date"], range=["7"] * 3)
        offers.append(past)
        original = reviewed(job)
        self.assertEqual(original["lines"]["x"]["offer"], "saved")
        quote = dict(kind="quote", job=job["id"], id="new", valid_until=job["pricing_date"],
                     range=["8"] * 3)
        offers.append(quote)
        result = price(job, original["state"])
        self.assertEqual(result["lines"]["x"]["offer"], "new")
        self.assertEqual(result["pending"], ["x"])
        self.assertFalse(result["totals"]["final"])
        offers.reverse()
        self.assertEqual(price(job, result["state"])["lines"], result["lines"])
        offers.append(deepcopy(quote))
        with self.assertRaisesRegex(ValueError, "duplicate_offer"):
            price(job)
        offers[-1]["id"] = "another"
        self.assertEqual(price(job)["lines"]["x"]["held"], "two_current_offers")

    def test_paid_and_client_boundaries(self):
        job = schedule()
        job["paid"] = True
        offers = job["items"]["x"]["offers"]
        offers[0]["paid_use"] = "unknown"
        offers.extend([dict(id="proposal", kind="guess", range=["3"] * 3),
                       dict(id="wrong", kind="client_job", job=job["id"], client="elsewhere",
                            all_in=True, range=["5"] * 3)])
        result = reviewed(job)
        self.assertIsNone(result["lines"]["x"]["offer"])
        self.assertEqual(set(result["lines"]["x"]["passed_over"]), {o["id"] for o in offers})
        for field in ("our_cost", "form_total", "forecast", "covered", "eligible"):
            self.assertIsNone(result["totals"][field])
        offers[-1]["client"] = job["client"]
        result = reviewed(job)["totals"]
        self.assertIsNone(result["our_cost"])
        self.assertEqual(result["form_total"], ["5.00"] * 3)
        self.assertEqual(result["eligible"], result["covered"])
        self.assertEqual(result["resting_on_guesses"], "0.00")

    def test_exact_coverage_comparison(self):
        job = schedule()
        job["whole_job"] = True
        rule = job["settings"]["low_bid_line"]
        threshold = Fraction(rule["cover_must_exceed"])
        covered = max(1, threshold.numerator * 100)
        remainder = max(1, (threshold.denominator - threshold.numerator) * 100)
        job["items"]["x"]["offers"][0]["range"] = [money(remainder)] * 3
        job["items"]["y"] = deepcopy(job["items"]["x"])
        row = dict(kind="client_job", id="own", job=job["id"], client=job["client"], all_in=False)
        job["items"]["y"]["offers"] = [row]
        for extra, applied in ((0, threshold > 0), (1, threshold == 1)):
            with self.subTest(extra=extra):
                row["range"] = [money(covered + extra)] * 3
                result = reviewed(job)["totals"]
                self.assertIs(result["low_bid_line"]["applied"], applied)
                total = Decimal(money(covered + remainder + extra))
                adjustment = (total * Decimal(rule["rate"])).quantize(Decimal("0.01"), ROUND_HALF_UP)
                self.assertEqual(result["low_bid_line"]["worth"], [str(adjustment)] * 3)
                self.assertEqual(result["form_total"], [str(total)] * 3)
                self.assertEqual(result["forecast"], [str(total + adjustment if applied else total)] * 3)
                self.assertEqual(result["final"], not applied)

    def test_widening_ties_and_inferred_quantities(self):
        job = schedule()
        job["whole_job"] = True
        item = job["items"].pop("x")
        item["offers"] = [dict(kind="guess", id="proposal", range=["3"] * 3)]
        job["items"] = {"z": item, "y": deepcopy(item), "w": dict(item, quantity="2")}
        job["items"]["a"] = dict(words="Count squares", pay="lump_sum", unit="sum", quantity="1",
                                 our_quantity=dict(label="INFERRED", unit="each", range=["2"] * 3),
                                 offers=[dict(kind="book", id="row", paid_use="yes", range=["4"] * 3)])
        result = reviewed(job)
        self.assertEqual(result["totals"]["widen_order"], ["w", "y", "z", "a"])
        self.assertEqual(result["totals"]["not_final"], ["range_too_narrow"])

    def test_accept_requires_a_separate_unchanged_draft(self):
        job = schedule()
        draft_price = price(job)
        self.assertFalse(draft_price["totals"]["final"])
        self.assertEqual(draft_price["pending"], ["x"])
        with self.assertRaises(ValueError):
            price(job, accept=True)
        for options in (dict(reprice=["x"], accept=True), dict(reprice=["missing"]),
                        dict(reprice=["x", "x"]), dict(accept=1)):
            with self.subTest(options=options), self.assertRaises(ValueError):
                price(job, draft_price["state"], **options)
        for field, value in (("id", "other"), ("client", "other"), ("markup", None)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                price(dict(job, **{field: value}), draft_price["state"], accept=True)

    def test_stale_until_repriced_or_restored_exactly(self):
        original = schedule()
        original["items"]["x"]["source_revision"] = "first"
        accepted = reviewed(original)
        job = deepcopy(original)
        job["items"]["x"]["quantity"] = "2"
        stale = price(job, accepted["state"])
        for pointer, value in (("/items/x/source_revision", "second"),
                               ("/items/x/offers/0/range", ["9"] * 3),
                               ("/scope_revision", "new"), ("/markup", None)):
            changed = deepcopy(original)
            apply_changes(changed, {pointer: value})
            result = price(changed, stale["state"])
            self.assertEqual(result["lines"]["x"]["held"], "stale_price")
            self.assertFalse(price(changed, result["state"], accept=True)["totals"]["final"])
        pending = price(job, stale["state"], reprice=["x"])
        self.assertEqual(pending["pending"], ["x"])
        self.assertEqual(price(original, pending["state"]), accepted)

    def test_new_item_cannot_be_accepted_while_stale(self):
        job = schedule()
        first = reviewed(job)
        job["items"]["y"] = deepcopy(job["items"]["x"])
        added = price(job, first["state"])
        still = price(job, added["state"], accept=True)
        self.assertEqual(still["lines"]["y"]["held"], "stale_price")
        self.assertIsNone(still["totals"]["form_total"])
        refreshed = price(job, still["state"], reprice=["y"])
        self.assertEqual(refreshed["pending"], ["y"])
        self.assertTrue(price(job, refreshed["state"], accept=True)["totals"]["final"])

    def test_record_coverage_and_local_source_revision(self):
        job = schedule()
        job["items"]["y"] = deepcopy(job["items"]["x"])
        record = draft(job["id"], "scope")
        for key, item in job["items"].items():
            source = dict(id=key, revision="initial", kind="document", sha256=digest(key.encode()))
            record["sources"].append(source)
            record["items"].append(dict(id=key, number=key, description=item["words"], unit=item["unit"],
                                        quantity="1.00", source=dict(id=key, revision="initial", page="1")))
        initial = reviewed(bind_issued(job, record))
        for pointer, value in (("/items/x/words", "Different"), ("/items/x/quantity", "2"),
                               ("/items/x/unit", "pair"), ("/items/z", job["items"]["x"]),
                               ("/items", {"x": job["items"]["x"]})):
            changed = deepcopy(job)
            apply_changes(changed, {pointer: value})
            with self.subTest(pointer=pointer), self.assertRaises(ValueError):
                bind_issued(changed, record)
        record["sources"][0]["revision"] = "replacement"
        record["items"][0]["source"]["revision"] = "replacement"
        revised = price(bind_issued(job, record), initial["state"])
        self.assertEqual(revised["lines"]["x"]["held"], "stale_price")
        self.assertEqual(revised["lines"]["y"], initial["lines"]["y"])
        self.assertEqual(revised["totals"]["priced_subtotal"], initial["lines"]["y"]["form"])

    def test_ineligible_offers_do_not_win(self):
        job = schedule()
        offers = job["items"]["x"]["offers"]
        offers.extend([
            dict(id="other", kind="client_job", client=job["client"], job="another",
                 all_in=False, range=["1"] * 3),
            dict(id="future", kind="client_past", client=job["client"], saved_on="2099-12-31",
                 all_in=False, range=["2"] * 3),
        ])
        line = price(job)["lines"]["x"]
        self.assertEqual(line["offer"], "row")
        self.assertEqual(line["passed_over"], {"other": "other_job", "future": "future_rate"})

    def test_payment_guard_reasons(self):
        job = schedule()
        item = job["items"]["x"]
        item["our_quantity"] = dict(range=["1"] * 3, label="VERIFIED", unit="pair")
        with self.assertRaisesRegex(ValueError, "unit_mismatch"):
            price(job)
        job["items"]["x"] = dict(words="Fixed amount", pay="fixed_sum", unit="lot",
                                 quantity="1", amount="10.001")
        with self.assertRaisesRegex(ValueError, "fractional_cent"):
            price(job)
        first = reviewed(schedule())
        for field in ("client", "id"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "wrong_job"):
                price(dict(schedule(), **{field: "other"}), first["state"])

    def test_record_measurement_cannot_disappear(self):
        job = schedule()
        job["items"]["x"]["pay_basis"] = "remeasured"
        record = draft(job["id"], "initial")
        ref = dict(id="drawing", revision="a", page="1")
        record["sources"].append(dict(id="drawing", revision="a", kind="document",
                                      sha256=digest(b"example")))
        measurement = dict(quantity="7", unit="block", sheet="A", sum="5 + 2",
                           difference_note="Include the extension", source=ref)
        record["items"].append(dict(id="x", number="1", description="Count blocks", unit="block",
                                    quantity="1", source=ref, measurement=measurement))
        for supplied in (None, "6"):
            if supplied:
                job["items"]["x"]["our_quantity"] = dict(range=[supplied] * 3, unit="block",
                                                           label="INFERRED", note="Extend to fence")
            with self.subTest(supplied=supplied), self.assertRaisesRegex(ValueError, "measurement_mismatch"):
                bind_issued(job, record)
        job["items"]["x"]["our_quantity"]["range"] = ["6", "7.0", "8"]
        wrong = deepcopy(record)
        wrong["items"][0]["measurement"]["unit"] = "pair"
        with self.assertRaisesRegex(ValueError, "measurement_mismatch"):
            bind_issued(job, wrong)
        bound = bind_issued(job, record)
        line = reviewed(bound)["lines"]["x"]
        self.assertEqual(line["cost"][1], "21.00")
        self.assertEqual(line["form"][1], "3.00")
        with self.assertRaisesRegex(ValueError, "scope_mismatch"):
            bind_issued(bound, dict(record, scope_revision="reissued"))
        stale = deepcopy(bound)
        stale["items"]["x"]["source_revision"] = "obsolete"
        with self.assertRaisesRegex(ValueError, "source_mismatch"):
            bind_issued(stale, record)
        revised = bind_issued(job, dict(record, scope_revision="reissued"))
        self.assertEqual(price(revised, reviewed(bound)["state"])["lines"]["x"]["held"], "stale_price")

    def test_scope_change_alone_holds_the_price(self):
        job = schedule()
        before = reviewed(dict(job, scope_revision="first"))
        revised = price(dict(job, scope_revision="second"), before["state"])
        self.assertEqual(revised["lines"]["x"]["held"], "stale_price")

    def test_no_known_cost_is_not_zero(self):
        job = schedule()
        job["items"]["x"]["offers"] = []
        self.assertIsNone(price(job)["totals"]["known_cost"])

    LUMP_SUMS = ("lump sum", "Lump Sum", "LUMP SUM", "Lump Sum.", "lump sum.")

    def test_a_lump_sum_is_one_however_it_is_paid(self):
        """Two lump sums on one line would double the price. freebid.buildup refuses them for the same reason."""
        for unit in self.LUMP_SUMS:
            for quantity in ("2", "0.5", "1.01"):
                with self.subTest(unit=unit, quantity=quantity):
                    job = inputs("job-c")
                    apply_changes(job, {"/items/c1/pay": "measured", "/items/c1/unit": unit,
                                        "/items/c1/quantity": quantity})
                    with self.assertRaises(ValueError) as refusal:
                        price(job)
                    self.assertEqual(str(refusal.exception), "lump_sum_quantity_must_be_one")

    def test_one_lump_sum_still_prices(self):
        expected = reviewed(inputs("job-c"))
        self.assertTrue(expected["totals"]["final"])
        for unit in self.LUMP_SUMS:
            for pay in ("measured", "lump_sum"):
                for quantity in ("1", "1.00"):
                    with self.subTest(unit=unit, pay=pay, quantity=quantity):
                        job = inputs("job-c")
                        apply_changes(job, {"/items/c1/pay": pay, "/items/c1/unit": unit, "/items/c1/quantity": quantity})
                        result = reviewed(job)
                        self.assertEqual(result["lines"]["c1"], expected["lines"]["c1"])
                        self.assertTrue(result["totals"]["final"])

    def test_two_of_a_counted_unit_still_price(self):
        for unit in ("each", "lump", "sum", "lump sum item"):
            with self.subTest(unit=unit):
                job = schedule()
                job["items"]["x"].update(unit=unit, quantity="2")
                self.assertEqual(reviewed(job)["lines"]["x"]["form"][1], "6.00")

    def test_two_lump_sums_in_a_bound_record_are_refused(self):
        for unit in self.LUMP_SUMS:
            with self.subTest(unit=unit):
                job = schedule()
                job["items"]["x"].update(unit=unit)
                record = draft(job["id"], "scope")
                record["sources"].append(dict(id="form", revision="a", kind="document", sha256=digest(b"example")))
                record["items"].append(dict(id="x", number="1", description=job["items"]["x"]["words"], unit=unit,
                                            quantity="1", source=dict(id="form", revision="a", page="1")))
                before = reviewed(bind_issued(job, record))
                self.assertTrue(before["totals"]["final"])
                job["items"]["x"]["quantity"] = record["items"][0]["quantity"] = "2"
                bound = bind_issued(job, record)
                for call in (dict(), dict(previous=before["state"]), dict(previous=before["state"], reprice=["x"])):
                    with self.assertRaises(ValueError) as refusal:
                        price(bound, **call)
                    self.assertEqual(str(refusal.exception), "lump_sum_quantity_must_be_one")

    def test_equivalent_amounts_keep_their_basis(self):
        job = schedule()
        job["items"]["y"] = dict(words="Fixed amount", pay="fixed_sum", unit="lot",
                                 quantity="1", amount="2500.00")
        job["items"]["x"]["our_quantity"] = dict(range=["1", "1.25", "2"], label="INFERRED",
                                                 note="Includes the extension")
        job["items"]["x"]["pay_basis"] = "remeasured"
        before = reviewed(job)
        for pointer, value in (("/items/y/amount", "2500"), ("/items/x/quantity", "1.00"),
                               ("/items/x/our_quantity/range", ["1.0", "1.250", "2.000"])):
            with self.subTest(field=pointer):
                changed = deepcopy(job)
                apply_changes(changed, {pointer: value})
                after = price(changed, before["state"])
                self.assertEqual(after["lines"], before["lines"])
                self.assertEqual(after["totals"], before["totals"])
                self.assertEqual(after["pending"], [])
        for pointer, key, value in (("/items/y/amount", "y", "2500.01"),
                                     ("/items/x/our_quantity/range/1", "x", "1.26")):
            changed = deepcopy(job)
            apply_changes(changed, {pointer: value})
            stale = price(changed, before["state"])
            self.assertEqual(stale["lines"][key]["held"], "stale_price")
            refreshed = price(changed, stale["state"], reprice=[key])
            self.assertEqual(refreshed["pending"], [key])
            self.assertFalse(refreshed["totals"]["final"])
