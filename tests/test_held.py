"""Check every held job in full, against answers written before the rework."""

import json
import random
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


class RulesBetweenTheCases(unittest.TestCase):
    """Small cases of our own, where the file has no example."""

    def outcome(self, changes):
        """Return the refusal's words, or None when the job is priced or held."""
        try:
            price(change(fresh(), changes))
        except ValueError as refusal:
            return str(refusal)
        return None

    def test_a_blank_kind_is_checked_like_a_known_kind(self):
        junk = ("-1", "0", "2", "words", " 1", "1.5", "", 5, True, {}, [], ["1", "2"], ["1", "2", "3"], ["3", "2", "1"],
                "src-nowhere", "src-gravel", "exact_minutes", ["selection"], [{"id": "a"}])
        rows = [f"/items/{item}/resources/{index}/" for item, count in (("1", 3), ("2", 3), ("3", 1), ("4", 3))
                for index in range(count)]
        rows += ["/items/2/supply_options/0/", "/shared_costs/foreman/resources/0/",
                 "/shared_costs/hand-tools/resources/0/"]
        same = refused = 0
        for at in rows:
            row = fresh()
            for key in at.strip("/").split("/"):
                row = row[int(key) if isinstance(row, list) else key]
            fields = [*row.keys() - {"id", "kind"}, "zero_rate_reason", "zero_rate_reviewed", "made_up"]
            fields += ["same_cost_reason", "same_cost_reviewed"] if "shared" in at else []
            fields += [f"terms/{key}" for key in row.get("terms", {})]
            fields += [f"grades/0/{key}" for key in row.get("grades", [{}])[0]]
            fields += ["sensitivity_km"] if row["kind"] == "delivered" else []
            for field in sorted(fields):
                for value in junk:
                    with self.subTest(field=at + field, value=value):
                        known = self.outcome({at + field: value})
                        blank = self.outcome({at + field: value, at + "kind": None})
                        self.assertEqual(blank, known)
                    same += 1
                    refused += known is not None
        self.assertGreater(min(refused, same - refused), 300)

    def test_one_spelling_rule_for_every_unit(self):
        self.assertEqual(self.outcome({"/items/4/unit": "Lump Sum.", "/items/4/pay_quantity": "2"}),
                         "lump_sum_quantity_must_be_one")
        job = fresh()
        state = price(job, price(job)["state"], accept=True)["state"]
        # The buyer respells a unit. It is the same unit, so no price reopens, but a person still looks.
        result = price(change(job, {"/items/1/unit": "M."}), state)
        self.assertEqual((result["holds"], result["pending"]), ([], []))
        self.assertEqual(result["totals"]["not_final"], ["whole_job_not_accepted"])
        # Only one full stop at the end is a spelling. Anything else is another unit.
        result = price(change(job, {"/items/1/unit": "m.."}), state)
        self.assertIn(dict(item="1", reason="stale_basis"), result["holds"])

    def held(self, changes, *wanted, previous=None):
        result = price(change(fresh(), changes), previous)
        own = [row for row in result["holds"] if row["reason"] != "allocation_base_unknown"]
        self.assertCountEqual(own, wanted)
        return result

    def test_every_open_reason_is_given(self):
        self.held({"/items/5/words": None, "/items/5/pay_quantity": "99999999"},
                  dict(item="5", reason="missing_words"), dict(item="5", reason="form_rate_rounds_to_zero"))
        self.held({"/items/6/words": None, "/items/6/pay_quantity": "99999999"},
                  dict(item="6", reason="missing_words"), dict(item="6", reason="form_rate_rounds_to_zero"))
        self.held({"/items/5/price_basis": None, "/items/5/resources/0/rate": None},
                  dict(item="5", reason="missing_price_basis"),
                  dict(item="5", resource="posts", reason="missing_amount"))
        self.held({"/items/1/activity/unit": None, "/items/1/activity/production_unit": None},
                  dict(item="1", reason="missing_activity_unit"), dict(item="1", reason="output_unit_differs"))
        # An addendum beside a blank. The quantity we typed was for the old terms, so it is not compared.
        state = price(fresh())["state"]
        result = self.held({"/items/5/words": "Other posts", "/items/5/resources/0/rate": None},
                           dict(item="5", reason="stale_basis"),
                           dict(item="5", resource="posts", reason="missing_amount"), previous=state)
        self.assertIsNone(result["lines"]["5"]["components"])
        self.held({"/items/6/pay_quantity": "4"}, dict(item="6", reason="stale_basis"), previous=state)

    def test_a_stated_blank_on_a_shared_cost_holds_it(self):
        """Nothing in this cost uses days. The field is there and blank, so it is open."""
        result = self.held({"/shared_costs/hand-tools/days": None},
                           dict(shared_cost="hand-tools", reason="missing_days"))
        self.assertEqual(result["shared_costs"]["hand-tools"]["amount"], ["215.00", "260.50", "318.00"])
        self.assertEqual(result["held_items"], ["3", "4"])


def random_job(rng):
    """Invent a whole job with nothing open. Every figure is made up as it goes."""
    def money(low, high):
        return f"{rng.randrange(low * 100, high * 100) / 100:.2f}"

    def spread(low, high):
        return sorted((money(low, high) for _ in range(3)), key=Fraction)

    def supply(name, tonnes):
        return dict(id=name, kind="delivered", source_ref="pit", distance_ref="road", distance_km=money(5, 40),
                    stone_per_t=spread(9, 20), selection_per_t="0.50", loading_per_t=money(1, 3),
                    transport_per_t_km="0.17", grades=[dict(id="mix", needed_t=tonnes, loss_rate="0.04",
                                                            premium_per_t="0.00", premium_includes=[])])

    def parts(quantity):
        crew = dict(id="crew", kind="hourly", count=str(rng.randint(1, 3)), rate_per_hour=spread(25, 60),
                    burden_rate="0.2")
        goods = dict(id="goods", kind="unit_cost", quantity=str(rng.randint(1, 9)), rate=spread(20, 90))
        cloth = dict(id="cloth", kind="material", rate=money(1, 9), waste_rate="0.06")
        wait = dict(id="wait", kind="waiting", events="2", minutes_each="40", terms_ref="terms", terms=dict(
            free_minutes="15", charge="started_block", block_minutes="15", rate_per_hour=money(60, 120)))
        rows = rng.sample([crew, goods, cloth, wait, supply("stone", quantity)], rng.randint(1, 4))
        work = dict(quantity=quantity, unit="m2", production_per_hour=["30", "24", "17"])
        extra = dict(activity=work)
        if rng.random() < 0.3:
            extra["shift"] = dict(hours="8", round_up_to_shifts="0.5")
        if any(row["kind"] == "delivered" for row in rows) and rng.random() < 0.7:
            extra["supply_options"] = [supply("other", quantity)]
        return dict(extra, resources=rows)

    items = {}
    for number in range(1, rng.randint(4, 7)):
        quantity = str(rng.randint(20, 400))
        item = dict(allocation_id=f"id-{rng.randrange(10 ** 6)}-{number}", words=f"Part {number}",
                    pay_quantity=quantity, unit="m2", included=True)
        if number > 2 and rng.random() < 0.25:
            item.update(price_basis="imported_all_in", imported_amount=money(500, 9000))
        else:
            item.update(price_basis="build_up", **parts(quantity))
        items[str(number)] = item
    built = [key for key, item in items.items() if item["price_basis"] == "build_up"]
    option = dict(allocation_id="option", words="Left out", pay_quantity="5", unit="m2", included=False,
                  price_basis="build_up", **parts("5"))
    shared = {}
    for name in ("watch", "tidy", "bond")[:rng.randint(1, 3)]:
        days = dict(days=["3", "4", "6"], hours_per_day="8")
        boss = dict(id="boss", kind="hourly", count="1", rate_per_hour=spread(40, 70), burden_rate="0.1")
        lump = dict(id="lump", kind="unit_cost", quantity="1", rate=spread(100, 900))
        shared[name] = dict(words=f"Shared {name}", covered_by=None, targets_checked=True,
                            targets=sorted(rng.sample(built, rng.randint(1, len(built)))) + ["opt"],
                            **(dict(days, resources=[boss, lump]) if rng.random() < 0.5 else dict(resources=[lump])))
    listed = {key for cost in shared.values() for key in cost["targets"]}
    shared["paid"] = dict(words="Already paid", covered_by=built[0], targets=built[:1], targets_checked=True,
                          resources=[dict(id="stakes", kind="unit_cost", quantity="3", rate="7.77")])
    return dict(id="job-random", paid=False, markup_rate=["0.05", "0.09", "0.14"], items=items,
                sources=[dict(id=name, revision="r1", sha256=sha256(name.encode()).hexdigest())
                         for name in ("pit", "road", "terms")],
                optional_items={"opt": option}, shared_costs=shared,
                buyer_fixed={name: dict(words=f"Sum {name}", amount=money(50, 900))
                             for name in ("F1", "F2")[:rng.randint(0, 2)]},
                takes_no_shared_cost={key: "Stands alone" for key in built if key not in listed})


def holes(job):
    """List every hole for one place, as (what it leaves open, its sort, the edit)."""
    for key, item in job["items"].items():
        at = f"/items/{key}/"
        for field in ("words", "unit", "pay_quantity"):
            yield "offer", "blank " + field, {at + field: None}
        yield "offer", "pay quantity of nothing", {at + "pay_quantity": "0"}
        yield "cost", "blank included", {at + "included": None}
        yield "cost", "blank price_basis", {at + "price_basis": None}
        yield "cost", "addendum", {at + "words": "New words"}
        if item["price_basis"] == "imported_all_in":
            yield "offer", "blank imported_amount", {at + "imported_amount": None}
            continue
        for field in item["activity"]:
            yield "cost", "blank activity " + field, {f"{at}activity/{field}": None}
        yield "cost", "another output unit", {at + "activity/production_unit": "load"}
        yield "cost", "no output", {at + "activity/production_per_hour": ["9", "5", "0"]}
        yield "cost", "half a shift", {at + "shift": dict(hours="8", round_up_to_shifts=None)}
        yield "cost", "no resources", {at + "resources": [], at + "supply_options": None}
        if {"hourly", "material"} & {row["kind"] for row in item["resources"]}:
            yield "cost", "no activity", {at + "activity": None}
        for index, row in enumerate(item["resources"]):
            for field in sorted(row.keys() - {"id"}):
                yield "cost", f"blank {field}", {f"{at}resources/{index}/{field}": None}
            if "rate" in row:
                yield "cost", "free without a review", {f"{at}resources/{index}/rate": "0.00"}
            if "supply_options" in item and row["kind"] == "delivered":
                others = [other for other in item["resources"] if other is not row]
                if others:
                    yield "cost", "no chosen supply", {at + "resources": others}
                yield "cost", "two chosen supplies", {at + "resources/-": dict(row, id="second")}
    for name, cost in job["shared_costs"].items():
        at = f"/shared_costs/{name}/"
        sort = "covered" if cost["covered_by"] else "shared"
        for field in sorted(cost.keys() & {"words", "days", "hours_per_day", "resources"}):
            yield sort, "blank shared " + field, {at + field: None}
        yield sort, "unchecked list", {at + "targets_checked": False}
        for index, row in enumerate(cost["resources"]):
            for field in sorted(row.keys() - {"id"}):
                yield sort, "blank shared " + field, {f"{at}resources/{index}/{field}": None}
    for key in job["buyer_fixed"]:
        for field in ("words", "amount"):
            yield "fixed", "blank fixed " + field, {f"/buyer_fixed/{key}/{field}": None}
    yield "markup", "blank markup_rate", {"/markup_rate": ["0.05", None, "0.14"]}
    yield "job", "blank paid", {"/paid": None}


def whole_cents(value):
    return int(Fraction(value) * 100)


def add(rows):
    """Add three columns in whole cents, or return None when there is nothing to add."""
    rows = [[whole_cents(value) for value in row] for row in rows]
    return [f"{sum(column) / 100:.2f}" for column in zip(*rows)] if rows else None


def share_by_hand(amount, directs):
    """Largest remainder in whole cents. Ties go to the lowest allocation ID."""
    total = sum(directs.values())
    parts = {name: divmod(amount * cost, total) for name, cost in directs.items()}
    spare = amount - sum(whole for whole, _ in parts.values())
    first = sorted(parts, key=lambda name: (-parts[name][1], name.encode()))[:spare]
    return {name: whole + (name in first) for name, (whole, _) in parts.items()}


class RandomHoles(unittest.TestCase):
    """Punch holes in invented jobs. Judge only by the input and by what is shown."""

    def check_held(self, job, whole, held, punched):
        lines, costs = held["lines"], held["shared_costs"]
        hit = {sort: {path.split("/")[2] for kind, edit in punched if kind == sort for path in edit}
               for sort in ("cost", "offer", "shared", "fixed")}
        kinds = {kind for kind, _ in punched}
        # An unknown cost has no figure, and it holds every cost that would be spread over it.
        for key, line in lines.items():
            if key in hit["cost"] or job["items"][key]["price_basis"] == "imported_all_in":
                self.assertIsNone(line["direct"], key)
            else:
                self.assertEqual(line["direct"], whole["lines"][key]["direct"], key)
        for name, cost in job["shared_costs"].items():
            targets = [key for key in cost["targets"] if key in lines]
            if cost["covered_by"] is not None:
                self.assertEqual((costs[name]["status"], costs[name]["shares"]), ("covered", None))
                continue
            wait = name in hit["shared"] or bool(hit["cost"] & set(targets))
            self.assertEqual(costs[name]["status"], "held" if wait else "spread", name)
            for key in targets:
                self.assertEqual(name in lines[key]["waiting_on"], wait)
                if wait:
                    self.assertEqual((lines[key]["status"], lines[key]["form"]), ("held", None))
            if not wait:
                for column in range(3):
                    ids = {job["items"][key]["allocation_id"]: key for key in targets}
                    by_hand = share_by_hand(whole_cents(costs[name]["amount"][column]), {
                        name_: whole_cents(lines[key]["direct"][column]) for name_, key in ids.items()})
                    self.assertEqual({ids[name_]: share for name_, share in by_hand.items()}, {
                        key: whole_cents(shares[column]) for key, shares in costs[name]["shares"].items()})
        # A line is priced exactly when nothing it needs is open, and then at its own full price.
        for key, line in lines.items():
            held_here = (key in hit["cost"] | hit["offer"] or bool(line["waiting_on"])
                         or "markup" in kinds and job["items"][key]["price_basis"] != "imported_all_in")
            self.assertEqual(line["status"], "held" if held_here else "priced", key)
            if held_here:
                # Every figure that is known still shows, and each one needs the one before it.
                known = line["direct"] is not None and not line["waiting_on"]
                steps = dict(shared=known, loaded_cost=known, markup=known and "markup" not in kinds,
                             target=known and "markup" not in kinds, form_rate=False, form=False, variance=False,
                             contribution=False)
                for name, shows in steps.items():
                    self.assertEqual(line[name], whole["lines"][key][name] if shows else None, name)
            else:
                self.assertEqual(line, whole["lines"][key])
        # The totals are the sum of what the form shows.
        rows, totals = held["buyer_form"]["rows"], held["totals"]
        shown = [row["form"] for row in rows if row["form"] is not None]
        fixed = [[row["form"]] * 3 for row in rows if row["item"] in job["buyer_fixed"] and row["form"] is not None]
        priced = [line for line in lines.values() if line["form"] is not None]
        costed = [line for line in priced if line["loaded_cost"] is not None]
        self.assertEqual([row["item"] for row in rows], [*lines, *job["buyer_fixed"]])
        self.assertEqual(totals["priced_subtotal"], add([line["form"] for line in priced] + fixed))
        self.assertEqual((totals["priced_subtotal"] or [None] * 3)[1], (add([[v] for v in shown]) or [None])[0])
        self.assertEqual(totals["known_cost"], add([line["loaded_cost"] for line in costed] + fixed))
        for key, row in job["buyer_fixed"].items():
            form = next(r["form"] for r in rows if r["item"] == key)
            self.assertEqual(form, None if key in hit["fixed"] else row["amount"])
        # Nothing held is pending, and nothing is final beside a hold.
        self.assertFalse(set(held["pending"]) & (set(held["held_items"]) | hit["fixed"]))
        self.assertEqual(bool(held["holds"]), bool(kinds - {"covered"}))
        self.assertEqual(len(set(map(plain, held["holds"]))), len(held["holds"]))
        if held["holds"]:
            self.assertEqual((totals["final"], totals["margin"], held["buyer_form"]["total"]), (False, "unknown", None))
            for name in ("our_cost", "direct", "shared", "markup", "contribution", "form_total", "variance"):
                self.assertIsNone(totals[name], name)
            self.assertIn("held_line", totals["not_final"])
        else:
            self.assertEqual(totals["form_total"], totals["priced_subtotal"])
            self.assertEqual(held["buyer_form"]["total"], add([[value] for value in shown])[0])

    def test_random_holes(self):
        rng, sorts, some_priced = random.Random(20261213), set(), 0
        for number in range(400):
            job = random_job(rng)
            whole = price(job)
            self.assertEqual(whole["holds"], [])
            done = price(job, whole["state"], accept=True)
            self.assertTrue(done["totals"]["final"])
            places = {}
            for kind, sort, edit in holes(job):
                places.setdefault(next(iter(edit)).split("/")[1:3][-1], []).append((kind, sort, edit))
            count = rng.randint(1, min(3, len(places)))
            chosen = [rng.choice(places[place]) for place in rng.sample(sorted(places), count)]
            with self.subTest(job=number, holes=[sort for _, sort, _ in chosen]):
                broken = deepcopy(job)
                for _, _, edit in chosen:
                    change(broken, edit)
                # Our own edits get a fresh basis. An addendum does not.
                ours = [path.split("/")[2] for _, sort, edit in chosen if sort != "addendum"
                        for path in list(edit)[:1] if path.startswith("/items/")]
                held = price(broken, done["state"], reprice=ours)
                self.check_held(job, whole, held, [(kind, edit) for kind, _, edit in chosen])
                part = price(broken, held["state"], accept=True)
                self.assertEqual((part["pending"], part["totals"]["final"]), ([], not held["holds"]))
                # Fill the holes. Every figure comes back, and whatever was held is pending again.
                back = price(job, part["state"], reprice=ours)
                for name in ("lines", "shared_costs", "buyer_form", "signoffs", "supply_options"):
                    self.assertEqual(back[name], whole[name], name)
                self.assertEqual({k: v for k, v in back["totals"].items() if "final" not in k},
                                 {k: v for k, v in whole["totals"].items() if "final" not in k})
                lost = {row["buyer_fixed"] for row in held["holds"] if "buyer_fixed" in row}
                self.assertEqual(set(back["pending"]), set(held["held_items"]) | lost)
                self.assertFalse(back["totals"]["final"])
                self.assertTrue(price(job, back["state"], accept=True)["totals"]["final"])
            sorts |= {sort for _, sort, _ in chosen}
            some_priced += bool(held["holds"] and held["priced_items"] and held["held_items"])
        self.assertEqual(sorts, {sort for seed in range(40) for _, sort, _ in holes(random_job(random.Random(seed)))})
        self.assertGreater(some_priced, 150)


if __name__ == "__main__":
    unittest.main()
