"""Exercise a dated book against independently calculated, invented examples."""

import unittest
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

from freebid.book import Book, BookError
from freebid.codec import decode, digest

FIXTURE = Path(__file__).with_name("book_examples.json").read_bytes()
DATA = decode(FIXTURE)
DEFAULTS = DATA["query_defaults"]
COMBINED_FIXTURE = Path(__file__).with_name("book_combined_examples.json").read_bytes()
COMBINED = decode(COMBINED_FIXTURE)


def make_book(rows=None, data=DATA, **changes):
    settings = {key: data[key] for key in ("places", "sectors", "firms", "must_state")}
    settings.update(changes)
    if rows is None:
        rows = data["rows"]
    return Book({key: {**data["shared_row_fields"], **row} for key, row in rows.items()},
                **settings)


class IndependentExamples(unittest.TestCase):
    data = DATA

    def test_book(self):
        self.assertEqual(digest(FIXTURE),
                         "865f6f4c996e477ec6bb0b35ae3476a9ecb37f75baa149f190fc619481264fa6")
        self.assertEqual(make_book().summary(), DATA["rows_expect"])

    def compare(self, actual, expected):
        for key, value in expected.items():
            if key == "must_not_use":
                self.assertNotIn(actual.get("row"), value)
                self.assertTrue(set(value).isdisjoint(actual.get("rows", [])))
            elif key == "wrong_totals":
                self.assertNotIn(Fraction(actual["total"]), map(Fraction, value.values()))
            elif key == "wrong_unit_costs":
                self.assertNotIn(actual["unit_cost"], map(Fraction, value.values()))
            elif key in ("rows", "components", "blocked_rows", "warnings"):
                self.assertCountEqual(actual[key], value)
            elif key == "added":
                self.assertEqual(actual[key], {k: Fraction(v) for k, v in value.items()})
            elif key == "unit_cost":
                self.assertEqual(actual[key], Fraction(value))
            else:
                self.assertEqual(actual[key], value, key)
        if actual.get("row") or actual.get("total") is not None:
            self.assertCountEqual(actual["warnings"], expected.get("warnings", []))
            if "total" in actual:
                self.assertEqual(actual["rights"],
                                 {k: self.data["rows"][k]["paid_use"] for k in expected["rows"]})
        elif actual["status"] != "selected":
            for field in ("amount", "percent", "total", "unit_cost", "added"):
                self.assertIsNone(actual.get(field), field)

    def examples(self, group, evaluate):
        statuses, reasons = Counter(), Counter()
        for name, case in self.data[group].items():
            with self.subTest(case=name):
                actual = evaluate(case)
                self.compare(actual, case["expect"])
                statuses[actual["status"]] += 1
                if "reason" in actual:
                    reasons[actual["reason"]] += 1
        self.assertEqual(dict(cases=sum(statuses.values()), by_status=statuses, by_reason=reasons),
                         self.data["expected_counts"][group])

    def test_picks(self):
        book = make_book()

        def pick(case):
            result = book.pick(**(DEFAULTS | case["input"]))
            if result["row"] is not None:
                row = DATA["rows"][result["row"]]
                self.assertEqual(result["amount"], Fraction(row["amount"]))
                self.assertEqual(result["unit"], row["unit"])
                self.assertEqual(result["paid_use"], row["paid_use"])
            return result

        self.examples("picks", pick)

    def test_costs(self):
        book = make_book()
        self.examples("costs", lambda case: book.cost(**(DEFAULTS | case["input"])))

    def test_faulty_books(self):
        def refuse(case):
            with self.assertRaises(BookError) as error:
                make_book(case["rows"])
            return error.exception.details

        self.examples("faulty_books", refuse)


class CombinedExamples(IndependentExamples):
    data = COMBINED
    test_picks = None

    def test_book(self):
        self.assertEqual(digest(COMBINED_FIXTURE),
                         "aeb167b51a4cd7391424fe26f8fdf7d87bb7a4ff107af41bde0897f35cc70b63")
        self.assertEqual(make_book(data=COMBINED).summary(), COMBINED["rows_expect"])

    def test_costs(self):
        book = make_book(data=COMBINED)
        self.examples("costs", lambda case: book.cost(**(COMBINED["query_defaults"] | case["input"])))

    def test_faulty_books(self):
        def refuse(case):
            with self.assertRaises(BookError) as error:
                make_book(case["rows"], data=COMBINED)
            return error.exception.details

        self.examples("faulty_books", refuse)


class Boundaries(unittest.TestCase):
    def test_input_order_and_snapshot(self):
        rows = deepcopy(dict(reversed(DATA["rows"].items())))
        for row in rows.values():
            row["missing"].reverse()
        firms = deepcopy(DATA["firms"])
        book = make_book(rows, firms=firms)
        rows["w11"]["paid_use"] = "no"
        firms["firm-v"]["T3"]["union"] = "no"
        book.summary()["gaps"].clear()
        self.assertEqual(book.summary(), DATA["rows_expect"])
        for case in DATA["costs"].values():
            query = DEFAULTS | case["input"]
            self.assertEqual(book.cost(**query)["total"], case["expect"]["total"])

    def test_named_row_must_match_all_dimensions(self):
        book = make_book()
        query = dict(DEFAULTS, firm="firm-u", item="T1-C1")
        for key in ("w02", "w04", "w05", "w07", "w09", "absent"):
            with self.subTest(key=key):
                result = book.cost(**query, asked_row=key, quantity="1")
                self.assertEqual(result["status"], "refused")
                self.assertIsNone(result["total"])
        self.assertEqual(book.cost("M2", **DEFAULTS, asked_row="m02", quantity="1")["total"],
                         "92.34")

    def test_missing_or_invalid_evidence(self):
        book = make_book()
        for change in (dict(firm="unlisted"), dict(paid=0), dict(paid="no"), dict(paid=None),
                       dict(on="2031-02-29"), dict(on="20310310"),
                       dict(sector_answer={"sector": "S1"}),
                       dict(sector_answer=dict(sector="S1", said_by=" ", said_on="2031-01-01")),
                       dict(sector_answer=dict(sector="S1", said_by="P", said_on="2031-04-01"))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                book.pick("T1-C1", **(DEFAULTS | change))
        for change in (dict(union=True), dict(said_by=""), dict(said_on=None)):
            firms = deepcopy(DATA["firms"])
            firms["firm-u"]["T1"].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                make_book(firms=firms)
        with self.assertRaises(ValueError):
            book.pick("T1-C1", **dict(DEFAULTS, firm="firm-u", on="2030-11-01"))

    def test_unconfirmed_operator_without_a_guess_stops_the_line(self):
        result = make_book().cost("M2", **dict(DEFAULTS, sector="S9", firm="firm-v"), quantity="1")
        self.assertEqual(result["status"], "needs_confirmation")
        self.assertIsNone(result["total"])
        self.assertNotIn("unit_cost", result)

    def test_every_contributor_requires_clearance(self):
        rows = deepcopy(DATA["rows"])
        rows["p04"]["paid_use"] = "unknown"
        rows["p05"]["paid_use"] = "no"
        rows["p07"]["paid_use"] = "no"
        book = make_book(rows)
        query = dict(DEFAULTS, item="M2", firm="firm-v", quantity="1")
        refused = book.cost(**query)
        self.assertEqual(refused["status"], "refused")
        self.assertIsNone(refused["total"])
        self.assertCountEqual(refused["blocked_rows"], ["p04", "p05"])
        trial = book.cost(**dict(query, paid=False))
        self.assertEqual(trial["warnings"], ["not_cleared_for_paid_use"])
        self.assertEqual(trial["rights"], {"m02": "yes", "w11": "yes", "p04": "unknown", "p05": "no"})
        self.assertNotIn("p07", trial["rows"])
        self.assertEqual(trial["total"], "108.67")

    def test_hierarchy_and_inclusive_leap_day(self):
        places = dict(DATA["places"], sub="R1-A")
        base = dict(DATA["rows"]["x04"], valid_until="2032-02-29")
        local = dict(base, place="sub", starts="2032-03-01", valid_until="2032-03-02")
        book = make_book(dict(a=base, b=local), places=places)
        for day, key in (("2032-02-29", "a"), ("2032-03-01", "b")):
            self.assertEqual(book.pick("G3", **dict(DEFAULTS, on=day, place="sub"))["row"], key)
        local["starts"] = "2032-02-29"
        with self.assertRaisesRegex(BookError, "overlap"):
            make_book(dict(b=local, a=base), places=places)
        with self.assertRaises(ValueError):
            make_book(places=places | {"R1": "sub"})

    def test_unknown_or_contradictory_rows(self):
        for key, change in (
            ("w02", dict(trade="T2")), ("w02", dict(unit="day")),
            ("w01", dict(wage_set="other")), ("w01", dict(sectors=[])),
            ("w01", dict(sectors=["undecided"])), ("w01", dict(sectors=["S1", "S1"])),
            ("w01", dict(source_text=" ")), ("w01", dict(date="2030-02-29")),
            ("w01", dict(supplied_by={"payroll-a": "base"})),
            ("w01", dict(supplied_by={"payroll-a": "pension"})),
            ("w01", dict(supplied_by={"payroll-a": "payroll-b"})),
            ("p04", dict(of=["base", "base"])), ("p04", dict(of=["unknown"])),
            ("p04", dict(of=[])), ("p04", dict(amount="1")), ("p04", dict(percent=None)),
            ("x01", dict(supplied_by={"freight": "F1"})), ("x01", dict(place="unknown")),
            ("m01", dict(includes=["operator", "operator"])), ("m01", dict(paid_use=True)),
            ("m01", dict(amount="0")), ("m01", dict(amount="-1")), ("m01", dict(amount="")),
            ("m01", dict(amount=1.1)), ("m01", dict(amount="1e3")), ("m01", dict(amount="NaN")),
        ):
            rows = deepcopy(DATA["rows"])
            rows[key].update(change)
            with self.subTest(key=key, change=change), self.assertRaises(ValueError):
                make_book(rows)

    def test_dimensions_cannot_disappear_with_empty_configuration(self):
        for key in ("m01", "x01", "w10"):
            row = dict(DATA["rows"][key], includes=[], missing=[])
            with self.subTest(key=key), self.assertRaises(ValueError):
                make_book({key: row}, must_state={row["kind"]: []})

    def test_quantity_and_precision(self):
        book = make_book()
        for bad in ("0", "-2", "1/2", "NaN", None, True, 1.0):
            with self.subTest(quantity=bad), self.assertRaises(ValueError):
                book.cost("G1", **DEFAULTS, quantity=bad)
        row = dict(DATA["rows"]["x01"], amount="900000000000000.000000000001")
        exact = make_book({"a": row}).cost("G1", **DEFAULTS, quantity="1.000000000001")
        self.assertEqual(exact["total"], "900000000000900.00")
        self.assertEqual(exact["unit_cost"], Fraction(row["amount"]))

    def test_percentage_basis_and_cycle(self):
        rows = deepcopy(DATA["rows"])
        rows["p04"]["of"] = ["payroll-b"]
        book = make_book(rows)
        self.assertEqual(book.pick("payroll-a", **DEFAULTS)["of"], ["payroll-b"])
        self.assertIsNone(book.cost("payroll-a", **DEFAULTS, quantity="1")["total"])
        query = dict(DEFAULTS, item="T1-C1", quantity="1", firm="firm-u")
        self.assertEqual(book.cost(**query)["added"]["payroll-a"], Fraction("0.026"))
        rows["p05"]["of"] = ["payroll-a"]
        result = make_book(rows).cost(**query)
        self.assertEqual(result["reason"], "circular_basis")
        self.assertIsNone(result["total"])

    def test_components_require_matching_units_and_kinds(self):
        for key, change in (("p04", dict(unit="day")),
                            ("m02", dict(supplied_by={"operator": "M1"})),
                            ("m02", dict(supplied_by={"operator": "M2"}))):
            rows = deepcopy(DATA["rows"])
            rows[key].update(change)
            result = make_book(rows).cost("M2", **DEFAULTS, quantity="1")
            self.assertEqual(result["status"], "refused")
            self.assertIsNone(result["total"])

    def test_explicit_additional_kind_and_invalid_percentage_context(self):
        row = dict(DATA["rows"]["m01"], kind="service", includes=[])
        required = dict(DATA["must_state"], service=[])
        book = make_book({"a": row}, must_state=required)
        self.assertEqual(book.cost("M1", **DEFAULTS, quantity="2")["total"], "176.00")
        row.update(missing=["payroll"], supplied_by={"payroll": "payroll-a"})
        required["service"] = ["payroll"]
        book = make_book({"a": row, "b": DATA["rows"]["p04"]}, must_state=required)
        self.assertIsNone(book.cost("M1", **DEFAULTS, quantity="2")["total"])

    def test_each_zero_wage_part_needs_its_own_review(self):
        row = deepcopy(DATA["rows"]["w01"])
        row["includes"] += row["missing"]
        row["parts"].update(dict.fromkeys(row.pop("missing"), "0.00"))
        row["missing"] = []
        with self.assertRaisesRegex(BookError, "zero_rate_needs_reason_and_review"):
            make_book({"a": row})
        row.update(zero_rate_reason="Row checked", zero_rate_reviewed=True)
        review = dict(zero_rate_reason="No contribution due", zero_rate_reviewed=True)
        for reviews in ({}, {"payroll-a": review},
                        {"payroll-a": review, "payroll-b": review, "payroll-c": {}},
                        dict.fromkeys(["payroll-a", "payroll-b", "payroll-c"],
                                      dict(review, zero_rate_reviewed=1)),
                        dict.fromkeys(["payroll-a", "payroll-b", "payroll-c"],
                                      dict(review, zero_rate_reason=" "))):
            with self.subTest(reviews=reviews), self.assertRaisesRegex(
                    BookError, "zero_rate_needs_reason_and_review"):
                make_book({"a": dict(row, zero_parts=reviews)})
        row["zero_parts"] = dict.fromkeys(["payroll-a", "payroll-b", "payroll-c"], review)
        result = make_book({"a": row}).cost("T1-C1", **dict(DEFAULTS, firm="firm-u"), quantity="8")
        self.assertEqual(result["total"], "240.00")
        row["parts"].update(base="0", vacation="26")
        with self.assertRaisesRegex(BookError, "zero_rate_needs_reason_and_review"):
            make_book({"a": row})
        row["zero_parts"].update(base=review, vacation=review)
        with self.assertRaisesRegex(BookError, "unexpected_zero_review"):
            make_book({"a": row})

    def test_nested_charge_is_unique(self):
        material = dict(DATA["rows"]["x02"], missing=["freight", "tipping"])
        freight = dict(DATA["rows"]["f01"], includes=["tipping"])
        tipping = dict(DATA["rows"]["f01"], item="tipping", kind="tipping", amount="5")
        required = dict(material=["freight", "tipping"], freight=["tipping"], tipping=[])
        for included in (True, False):
            if not included:
                freight.update(includes=[], missing=["tipping"],
                               supplied_by={"tipping": "separate"})
            rows = dict(a=material, b=freight, c=tipping, d=dict(tipping, item="separate"))
            for order in (["freight", "tipping"], ["tipping", "freight"]):
                material["missing"] = order
                with self.subTest(included=included, order=order):
                    result = make_book(rows, must_state=required).cost("G2", **DEFAULTS, quantity="1")
                    self.assertEqual(result, dict(status="refused", reason="duplicate_component",
                                                  total=None))

    def test_parent_row_cannot_supply_itself(self):
        row = dict(DATA["rows"]["m02"], supplied_by={"operator": "M2"})
        result = make_book({"a": row}).cost("M2", **DEFAULTS, quantity="1")
        self.assertEqual(result["reason"], "duplicate_component")
        self.assertIsNone(result["total"])

    def test_one_day_gap(self):
        rows = dict(a=DATA["rows"]["w01"], b=dict(DATA["rows"]["w02"], starts="2031-07-02"))
        book = make_book(rows)
        gap = "2031-07-01"
        self.assertEqual(book.summary()["gaps"], [dict(rows=["a", "b"], first_day=gap, last_day=gap)])
        result = book.pick("T1-C1", **dict(DEFAULTS, firm="firm-u", on=gap))
        self.assertEqual(result, dict(status="missing", row=None, reason="gap"))

    def test_freight_cannot_charge_for_the_material_that_requested_it(self):
        material = DATA["rows"]["x02"]
        freight = dict(DATA["rows"]["f01"], includes=["material"])
        book = make_book(dict(a=material, b=freight),
                         must_state=dict(material=["freight"], freight=["material"]))
        self.assertEqual(book.cost("G2", **DEFAULTS, quantity="1"),
                         dict(status="refused", reason="duplicate_component", total=None))


class CombinedPayroll(unittest.TestCase):
    """One invented rate stands for several payroll parts and is charged once."""

    def setUp(self):
        parts = ["payroll-a", "payroll-b", "payroll-c"]
        self.rows = {
            "w": dict(DATA["rows"]["w01"], supplied_by=dict.fromkeys(parts, "all-in")),
            "p": dict(DATA["rows"]["p04"], item="all-in", percent="10", of=["base"], covers=parts)}
        self.query = dict(DEFAULTS, item="T1-C1", firm="firm-u", quantity="2")

    def refused(self, reason):
        with self.assertRaisesRegex(BookError, reason) as error:
            make_book(self.rows)
        return error.exception.details

    def test_charged_once_under_its_own_name(self):
        result = make_book(self.rows).cost(**self.query)
        self.assertEqual(result["added"], {"all-in": Fraction("2.4")})
        self.assertEqual((result["unit_cost"], result["total"]), (Fraction("32.4"), "64.80"))
        self.assertEqual(result["rows"], ["w", "p"])

    def test_wage_must_name_exactly_the_covered_parts(self):
        del self.rows["w"]["supplied_by"]["payroll-c"]
        self.rows["c"] = dict(DATA["rows"]["p04"], item="payroll-c")
        self.assertEqual(self.refused("duplicate_component")["rows"], ["w"])
        self.rows["w"]["supplied_by"]["payroll-c"] = "all-in"
        self.rows["p"]["covers"] = ["payroll-a", "payroll-b"]
        self.refused("duplicate_component")
        self.rows["p"]["covers"] = ["payroll-a", "payroll-b", "payroll-c", "vacation"]
        self.refused("duplicate_component")
        del self.rows["p"]["covers"]
        self.refused("duplicate_component")

    def test_covers_is_checked(self):
        for change in (dict(covers=[]), dict(covers=["payroll-a"]), dict(covers=["payroll-a", "base"]),
                       dict(covers=["payroll-a", "unknown"]), dict(covers=["payroll-a"] * 2),
                       dict(covers="payroll-a"), dict(covers=None),
                       dict(covers=["payroll-a", "payroll-b"], item="payroll-c"),
                       dict(of=["base", "payroll-a"]), dict(of=[])):
            with self.subTest(change=change), self.assertRaises(BookError):
                make_book(self.rows | {"p": self.rows["p"] | change})
        with self.assertRaisesRegex(BookError, "invalid_basis"):
            make_book(self.rows | {"p": self.rows["p"] | dict(of=[])})
        self.rows["m"] = dict(DATA["rows"]["m01"], covers=["payroll-a", "payroll-b"])
        with self.assertRaises(BookError):
            make_book(self.rows)

    def test_a_fixed_amount_cannot_cover_several_parts(self):
        fixed = self.rows["p"]
        del fixed["percent"], fixed["of"]
        fixed["amount"] = "2.40"
        self.assertEqual(self.refused("invalid_covers")["rows"], ["p"])
        fixed["of"] = ["base"]
        self.refused("invalid_covers")

    def test_one_item_keeps_the_same_coverage(self):
        self.rows["p"]["valid_until"] = "2031-06-30"
        self.rows["q"] = dict(self.rows["p"], starts="2031-07-01", valid_until="2031-12-31",
                              covers=["payroll-a", "payroll-b"])
        self.refused("inconsistent_item")

    def test_missing_rate_names_every_part(self):
        del self.rows["p"]
        self.refused("duplicate_component")
        self.rows["p"] = dict(DATA["rows"]["p04"], item="all-in", starts="2040-01-01",
                              valid_until="2040-12-31", covers=["payroll-a", "payroll-b", "payroll-c"])
        result = make_book(self.rows).cost(**self.query)
        self.assertEqual((result["reason"], result["total"]), ("component_not_covered", None))
        self.assertEqual(result["components"], ["payroll-a", "payroll-b", "payroll-c"])

    def test_no_other_charge_can_use_a_part_without_its_own_amount(self):
        self.rows["p"]["covers"] = ["payroll-a", "payroll-b"]
        self.rows["w"]["supplied_by"]["payroll-c"] = "extra"
        self.rows["x"] = dict(DATA["rows"]["p04"], item="extra", percent="5", of=["base", "payroll-a"])
        result = make_book(self.rows).cost(**self.query)
        self.assertEqual(result, dict(status="refused", reason="combined_basis", total=None))
        self.rows["x"]["of"] = ["base"]
        self.assertEqual(make_book(self.rows).cost(**self.query)["added"],
                         {"all-in": Fraction("2.4"), "payroll-c": Fraction("1.2")})


class CombinedPayrollInside(unittest.TestCase):
    """A price that already holds a combined charge, or one of its parts, never pays it again."""

    DUPLICATE = dict(status="refused", reason="duplicate_component", total=None)

    def cost(self, case, rows=None, query=(), **must_state):
        rows = {**deepcopy(COMBINED["rows"]), **(rows or {})}
        book = make_book(rows, data=COMBINED, must_state={**COMBINED["must_state"], **must_state})
        return book.cost(**(COMBINED["query_defaults"] | COMBINED["costs"][case]["input"] | dict(query)))

    def machine(self, *inside, **changes):
        row = deepcopy(COMBINED["rows"]["m10"])
        return dict(row, includes=row["includes"] + list(inside), **changes)

    def test_machine_that_names_the_combined_charge(self):
        # One operator pays the combined charge. The other already holds some of its parts.
        for case in ("combined.machine_with_nonunion_operator", "combined.machine_with_union_operator"):
            self.assertIsNotNone(self.cost(case)["total"])
            for name in ("bundle-all", "vacation"):
                with self.subTest(case=case, name=name):
                    result = self.cost(case, dict(m10=self.machine(name)), machine=["operator", name])
                    self.assertEqual(result, self.DUPLICATE)

    def test_either_branch_can_come_first(self):
        helper = dict(COMBINED["rows"]["s04"], item="helper", kind="helper", includes=["bundle-all"],
                      missing=[], amount="3.00")
        helper = {key: value for key, value in helper.items() if key not in ("percent", "of")}
        for order in (["operator", "helper"], ["helper", "operator"]):
            for inside in (["bundle-all"], ["benefits"], []):
                rows = dict(m10=self.machine(missing=order), h=dict(helper, includes=inside))
                with self.subTest(order=order, inside=inside):
                    result = self.cost("combined.machine_with_nonunion_operator", rows,
                                       machine=["operator", "helper"], helper=inside)
                    if inside:
                        self.assertEqual(result, self.DUPLICATE)
                    else:
                        self.assertEqual(result["status"], "priced")

    def test_a_charge_under_another_name(self):
        # The operator's last payroll part comes from a separate item with its own name.
        operator = COMBINED["rows"]["k03"]
        name = operator["supplied_by"]["payroll-c"]
        machine = self.machine(supplied_by={"operator": operator["item"]})
        case, query = "combined.beside_separate_pct_row", dict(item="M9")
        self.assertEqual(self.cost(case, dict(m10=machine), query)["status"], "priced")
        machine["includes"] = [name]
        self.assertEqual(self.cost(case, dict(m10=machine), query, machine=["operator", name]), self.DUPLICATE)

    def test_one_row_cannot_hold_the_charge_and_ask_for_a_part(self):
        part = dict(COMBINED["rows"]["s04"], item="part", kind="payroll-a", amount="1.00")
        part = {key: value for key, value in part.items() if key not in ("percent", "of")}
        machine = self.machine("operator", "bundle-all", missing=["payroll-a"],
                               supplied_by={"payroll-a": "part"})
        result = self.cost("combined.machine_with_nonunion_operator", dict(m10=machine, x=part),
                           machine=["operator", "bundle-all", "payroll-a"], **{"payroll-a": []})
        self.assertEqual(result, self.DUPLICATE)

    def test_a_missing_combined_rate_does_not_hide_the_repeat(self):
        bundle = dict(COMBINED["rows"]["c01"], starts="2040-01-01", valid_until="2040-12-31")
        result = self.cost("combined.machine_with_nonunion_operator",
                           dict(m10=self.machine("bundle-all"), c01=bundle), machine=["operator", "bundle-all"])
        self.assertEqual(result, self.DUPLICATE)
