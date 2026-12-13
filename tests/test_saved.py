"""Rebuild made-up saved estimates and account for every cent that moves."""

import json
import re
import unittest
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from unittest import mock

from freebid import buildup
from freebid.legacy import import_estimate
from freebid.saved import check, job_from


COLUMNS = ("low", "likely", "high")
FIGURES = ("saved_minus_rebuilt", "known", "new")


def figures(words):
    """Mark decimal text so that it reaches the file exactly as written."""
    return ["#" + word for word in words.split()]


def load(old):
    raw = re.sub(r'"#([0-9.]+)"', r"\1", json.dumps(old, ensure_ascii=False))
    return import_estimate("demo", raw.encode())


def made_up(items, lines, **totals):
    """Write an invented export. Each line is (item, "low likely high")."""
    blank = dict(hst="0 0 0", tap="0 0 0", security="0 0 0")
    return dict(
        items={str(key): dict(zip(COLUMNS, figures(row)), name=f"Invented item {key}")
               for key, row in items.items()},
        lines=[dict(zip(COLUMNS, figures(row)), item=item, name=f"Invented cost {n}", rate="Invented card",
                    basis=f"Old note {n}") for n, (item, row) in enumerate(lines, 1)],
        rates=[], in_estimate="", left_out="",
        **{name: figures(row) for name, row in {**blank, **totals}.items()})


EXAMPLE = json.loads(Path(__file__).with_name("record_examples.json").read_bytes(),
                     parse_float=lambda written: "#" + written)["legacy_job"]["input"]

# Item 1 is saved as 26 but its lines make 25. Direct is saved as 45 but the items make 46.
# Price before tax is saved as 53.5 but direct and overhead make 52.5. Tax is left out of the check.
WRONG_TOTALS = dict(
    items={1: "15 26 35", 2: "7 9 11"}, lines=[(1, "10 20 30"), (1, "5 5 5"), (2, "7 9 11")],
    direct="22 35 45", op="0.25 0.5 0.5", op_amt="5.5 17.5 22.5", ecp="27.5 53.5 67.5",
    tap="27.5 53.5 67.5")

# Low: 1.255 and 0.395 round to 1.26 and 0.40, but one rounding of the total gives 1.65.
# Likely: the saved 4.50 is not the saved rate of the saved direct cost, which is 4.4783334229.
ODD_PERCENT = dict(
    items={1: "10.04 20.20 30.30", 2: "3.16 6.67 9.99"},
    lines=[(1, "10.04 20.20 30.30"), (2, "3.16 6.67 9.99")],
    direct="13.20 26.87 40.29", op="0.125 0.16666667 0.1875", op_amt="1.65 4.50 7.55",
    ecp="14.85 31.37 47.84", tap="14.85 31.37 47.84")

# One item and no overhead, so each row is easy to follow.
ONE_ITEM = dict(items={1: "10 10 10"}, lines=[(1, "6 6 6"), (1, "4 4 4")],
                direct="10 10 10", op="0 0 0", op_amt="0 0 0", ecp="10 10 10")

# Line 2 is zero in two columns.
WITH_ZERO = dict(items={1: "4 5 9", 2: "1 1 1"}, lines=[(1, "4 5 6"), (1, "0 0 3"), (2, "1 1 1")],
                 direct="5 6 10", op="0 0 0", op_amt="0 0 0", ecp="5 6 10")


def same(field, scenario, saved, rebuilt=None):
    return field, scenario, saved, rebuilt or f"{Decimal(saved):.2f}", "0 0 0", {}


def held(field, scenario, saved):
    return field, scenario, saved, None, None, {}


def half_down(amount):
    """A wrong engine rule. An exact half cent goes down."""
    whole, rest = divmod(amount * 100, 1)
    return int(whole) + (rest * 2 > 1)


class SavedEstimate(unittest.TestCase):
    maxDiff = None

    def see(self, rows):
        """Read every row in order. Amounts keep their text and differences compare by value."""
        def value(row, name):
            return None if row[name] is None else Decimal(row[name])
        return [(row["field"], row["scenario"], row["saved"], row["rebuilt"],
                 *(value(row, name) for name in FIGURES),
                 {name: Decimal(part) for name, part in row["causes"].items()}) for row in rows]

    def check_rows(self, rows, expected):
        wanted = [(field, scenario, saved, rebuilt,
                   *(map(Decimal, split.split()) if split else (None,) * 3),
                   {name: Decimal(part) for name, part in causes.items()})
                  for field, scenario, saved, rebuilt, split, causes in expected]
        self.assertEqual(self.see(rows), wanted)

    def listed(self, report):
        return [(row["field"], row["scenario"]) for row in report["differences"]]

    def test_example_gives_the_same_dollars(self):
        record = load(EXAMPLE)
        report = check(record)
        self.assertIs(report["agrees"], True)
        for name in ("differences", "import_differences", "holds", "zero_lines"):
            self.assertEqual(report[name], [], name)
        self.check_rows(report["rows"], [
            same("line-1", "low", "100"), same("line-3", "low", "80"), same("item/2", "low", "180"),
            same("item/2/op_amt", "low", "22.500"), same("item/2/ecp", "low", "202.500"),
            same("line-2", "low", "220"), same("item/10", "low", "220"),
            same("item/10/op_amt", "low", "27.500"), same("item/10/ecp", "low", "247.500"),
            same("direct", "low", "400"), same("op_amt", "low", "50"), same("ecp", "low", "450"),
            same("line-1", "likely", "130"), same("line-3", "likely", "110"), same("item/2", "likely", "240"),
            same("item/2/op_amt", "likely", "60.00"), same("item/2/ecp", "likely", "300.00"),
            same("line-2", "likely", "260"), same("item/10", "likely", "260"),
            same("item/10/op_amt", "likely", "65.00"), same("item/10/ecp", "likely", "325.00"),
            same("direct", "likely", "500"), same("op_amt", "likely", "125"), same("ecp", "likely", "625"),
            same("line-1", "high", "160"), same("line-3", "high", "220"), same("item/2", "high", "380"),
            same("item/2/op_amt", "high", "190.0"), same("item/2/ecp", "high", "570.0"),
            same("line-2", "high", "320"), same("item/10", "high", "320"),
            same("item/10/op_amt", "high", "160.0"), same("item/10/ecp", "high", "480.0"),
            same("direct", "high", "700"), same("op_amt", "high", "350"), same("ecp", "high", "1050")])

    def test_worked_out_rows_are_marked(self):
        """The old file has no overhead or price for one item. Those two are worked out."""
        rows = check(load(made_up(**ONE_ITEM)))["rows"]
        self.assertEqual([(row["field"], row["scenario"], row["derived"]) for row in rows], [
            (field, c, derived) for c in COLUMNS for field, derived in (
                ("line-1", False), ("line-2", False), ("item/1", False), ("item/1/op_amt", True),
                ("item/1/ecp", True), ("direct", False), ("op_amt", False), ("ecp", False))])

    def test_missing_unit_and_quantity_become_a_stated_lump_sum(self):
        record = load(EXAMPLE)
        job, report = job_from(record), check(record)
        self.assertEqual(report["lump_sums"], ["2", "10"])
        self.assertEqual([(key, item["unit"], item["pay_quantity"], "activity" in item,
                           [(r["id"], r["quantity"], r["rate"]) for r in item["resources"]])
                          for key, item in job["items"].items()],
                         [("2", "lump sum", "1", False, [("line-1", "1", ["100", "130", "160"]),
                                                         ("line-3", "1", ["80", "110", "220"])]),
                          ("10", "lump sum", "1", False, [("line-2", "1", ["220", "260", "320"])])])
        self.assertEqual(job["markup_rate"], ["0.125", "0.25", "0.5"])
        self.assertEqual(job["sources"][0]["sha256"], record["sources"][0]["sha256"])

    def test_old_prices_are_never_accepted_or_cleared_for_use(self):
        result = buildup.price(job_from(load(EXAMPLE)))
        self.assertFalse(result["totals"]["final"])
        self.assertEqual(result["totals"]["not_final"], ["new_price_not_accepted"])
        self.assertEqual(result["warnings"], [dict(reason="rate_rights_not_checked")])

    def test_changing_the_job_or_report_cannot_change_the_evidence(self):
        record = load(made_up(**dict(WITH_ZERO, ecp="5 6 11")))
        kept = deepcopy(record)
        job = job_from(record, zero_reasons={"line-2": "Not needed here"})
        job["markup_rate"][0] = "0.9"
        job["sources"][0]["sha256"] = "0"
        for item in job["items"].values():
            for resource in item["resources"]:
                resource["rate"][0] = "999"
        report = check(record)
        report["import_differences"][0]["saved_minus_sum"] = "999"
        report["import_differences"].clear()
        self.assertEqual(record, kept)

    def test_saved_total_that_does_not_equal_its_parts(self):
        record = load(made_up(**WRONG_TOTALS))
        report = check(record)
        self.assertIs(report["agrees"], False)
        self.assertEqual(report["import_differences"], [
            dict(field="ecp", scenario="likely", saved_minus_sum="1.0"),
            dict(field="item/1", scenario="likely", saved_minus_sum="1"),
            dict(field="items", scenario="high", saved_minus_sum="-1")])
        differing = [
            ("item/1", "likely", "26", "25.00", "1 1 0", {"import/item/1": "1"}),
            ("direct", "likely", "35", "34.00", "1 1 0", {"import/item/1": "1"}),
            ("op_amt", "likely", "17.5", "17.00", "0.5 0.5 0", {"import/item/1": "0.5"}),
            ("ecp", "likely", "53.5", "51.00", "2.5 2.5 0", {"import/item/1": "1.5", "import/ecp": "1"}),
            ("direct", "high", "45", "46.00", "-1 -1 0", {"import/items": "-1"}),
            ("op_amt", "high", "22.5", "23.00", "-0.5 -0.5 0", {"import/items": "-0.5"}),
            ("ecp", "high", "67.5", "69.00", "-1.5 -1.5 0", {"import/items": "-1.5"})]
        self.check_rows(report["differences"], differing)
        a, b, c, d, e, f, g = differing
        self.check_rows(report["rows"], [
            same("line-1", "low", "10"), same("line-2", "low", "5"), same("item/1", "low", "15"),
            same("item/1/op_amt", "low", "3.75"), same("item/1/ecp", "low", "18.75"),
            same("line-3", "low", "7"), same("item/2", "low", "7"),
            same("item/2/op_amt", "low", "1.75"), same("item/2/ecp", "low", "8.75"),
            same("direct", "low", "22"), same("op_amt", "low", "5.5"), same("ecp", "low", "27.5"),
            same("line-1", "likely", "20"), same("line-2", "likely", "5"), a,
            same("item/1/op_amt", "likely", "12.5"), same("item/1/ecp", "likely", "37.5"),
            same("line-3", "likely", "9"), same("item/2", "likely", "9"),
            same("item/2/op_amt", "likely", "4.5"), same("item/2/ecp", "likely", "13.5"), b, c, d,
            same("line-1", "high", "30"), same("line-2", "high", "5"), same("item/1", "high", "35"),
            same("item/1/op_amt", "high", "17.5"), same("item/1/ecp", "high", "52.5"),
            same("line-3", "high", "11"), same("item/2", "high", "11"),
            same("item/2/op_amt", "high", "5.5"), same("item/2/ecp", "high", "16.5"), e, f, g])

    def test_overhead_that_is_not_a_round_percent(self):
        report = check(load(made_up(**ODD_PERCENT)))
        self.assertEqual(report["import_differences"], [])
        likely = {"overhead_not_at_saved_rate": "0.0216665771", "rounding": "-0.0016665771"}

        def rounds(field, scenario, saved, rebuilt, part):
            return field, scenario, saved, rebuilt, f"{part} 0 {part}", {"rounding": part}

        self.check_rows(report["differences"], [
            rounds("item/1/op_amt", "low", "1.25500", "1.26", "-0.005"),
            rounds("item/1/ecp", "low", "11.29500", "11.30", "-0.005"),
            rounds("item/2/op_amt", "low", "0.39500", "0.40", "-0.005"),
            rounds("item/2/ecp", "low", "3.55500", "3.56", "-0.005"),
            rounds("op_amt", "low", "1.65", "1.66", "-0.01"),
            rounds("ecp", "low", "14.85", "14.86", "-0.01"),
            rounds("item/1/op_amt", "likely", "3.3666667340", "3.37", "-0.003333266"),
            rounds("item/1/ecp", "likely", "23.5666667340", "23.57", "-0.003333266"),
            rounds("item/2/op_amt", "likely", "1.1116666889", "1.11", "0.0016666889"),
            rounds("item/2/ecp", "likely", "7.7816666889", "7.78", "0.0016666889"),
            ("op_amt", "likely", "4.50", "4.48", "0.02 0 0.02", likely),
            ("ecp", "likely", "31.37", "31.35", "0.02 0 0.02", likely),
            rounds("item/1/op_amt", "high", "5.681250", "5.68", "0.00125"),
            rounds("item/1/ecp", "high", "35.981250", "35.98", "0.00125"),
            rounds("item/2/op_amt", "high", "1.873125", "1.87", "0.003125"),
            rounds("item/2/ecp", "high", "11.863125", "11.86", "0.003125"),
            ("op_amt", "high", "7.55", "7.55", "0 0 0",
             {"overhead_not_at_saved_rate": "-0.004375", "rounding": "0.004375"}),
            ("ecp", "high", "47.84", "47.84", "0 0 0",
             {"overhead_not_at_saved_rate": "-0.004375", "rounding": "0.004375"})])

    def test_known_and_new_causes_that_cancel_are_listed(self):
        old = made_up(**dict(WRONG_TOTALS, op_amt="5.5 17 22.5"))
        rows = [row for row in check(load(old))["differences"] if row["field"] == "op_amt"]
        self.check_rows(rows, [
            ("op_amt", "likely", "17", "17.00", "0 0.5 -0.5",
             {"import/item/1": "0.5", "overhead_not_at_saved_rate": "-0.5"}),
            ("op_amt", "high", "22.5", "23.00", "-0.5 -0.5 0", {"import/items": "-0.5"})])

    def test_fault_that_cancels_a_known_difference_is_listed(self):
        record = load(made_up(**dict(ONE_ITEM, items={1: "10.01 10.01 10.01"}, direct="10.01 10.01 10.01",
                                     ecp="10.01 10.01 10.01")))
        real = buildup._component
        with mock.patch.object(buildup, "_component", lambda row, work: tuple(
                v + (row["id"] == "line-1") for v in real(row, work))):
            report = check(record)
        self.assertIs(report["agrees"], False)
        both = {"import/item/1": "0.01", "unexplained": "-0.01"}
        self.check_rows([row for row in report["differences"] if row["scenario"] == "low"], [
            ("line-1", "low", "6", "6.01", "-0.01 0 -0.01", {"unexplained": "-0.01"}),
            ("item/1", "low", "10.01", "10.01", "0 0.01 -0.01", both),
            ("item/1/ecp", "low", "10", "10.01", "-0.01 0 -0.01", {"unexplained": "-0.01"}),
            ("direct", "low", "10.01", "10.01", "0 0.01 -0.01", both),
            ("ecp", "low", "10.01", "10.01", "0 0.01 -0.01", both)])

    def test_two_import_differences_that_cancel_are_listed(self):
        old = made_up(**dict(ONE_ITEM, items={1: "10 10 11"}))
        rows = check(load(old))["differences"]
        both = {"import/items": "-1", "import/item/1": "1"}
        self.check_rows(rows, [
            ("item/1", "high", "11", "10.00", "1 1 0", {"import/item/1": "1"}),
            ("direct", "high", "10", "10.00", "0 0 0", both), ("ecp", "high", "10", "10.00", "0 0 0", both)])

    def test_opposite_faults_on_two_lines_or_items_do_not_vanish(self):
        record = load(EXAMPLE)
        self.assertIs(check(record)["agrees"], True)
        component = buildup._component
        with mock.patch.object(buildup, "_component", lambda row, work: tuple(
                v + {"line-1": 1, "line-3": -1}.get(row["id"], 0) for v in component(row, work))):
            report = check(record)
        self.assertIs(report["agrees"], False)
        self.assertEqual(self.listed(report), [(line, c) for c in COLUMNS for line in ("line-1", "line-3")])
        self.assertEqual([row["causes"] for row in report["differences"]],
                         [{"unexplained": "-0.01"}, {"unexplained": "0.01"}] * 3)
        for name, fields in (("_markup", ("op_amt", "ecp")), ("_form", ("ecp",))):
            real, calls = getattr(buildup, name), iter([1] * 3 + [-1] * 3)

            def wrong(*args):
                value, step = real(*args), next(calls)
                return value + step if name == "_markup" else (value[0], value[1] + step)

            with self.subTest(fault=name), mock.patch.object(buildup, name, wrong):
                report = check(record)
                self.assertIs(report["agrees"], False)
                self.assertEqual(self.listed(report), [(f"item/{item}/{field}", c) for c in COLUMNS
                                                       for item in ("2", "10") for field in fields])

    def test_half_a_cent_goes_up_and_any_other_rounding_is_unexplained(self):
        old = made_up({1: "1.005 2 3"}, [(1, "1.005 2 3")], direct="1.005 2 3", op="0.5 0.5 0.5",
                      op_amt="0.505 1 1.5", ecp="1.510 3 4.5", tap="1.510 3 4.5")
        up = {"rounding": "-0.005"}
        # Direct becomes 1.01. Half of it is 0.505, which goes up to 0.51.
        total = {"overhead_not_at_saved_rate": "0.0025", "rounding": "-0.0075"}
        self.check_rows(check(load(old))["differences"], [
            ("line-1", "low", "1.005", "1.01", "-0.005 0 -0.005", up),
            ("item/1", "low", "1.005", "1.01", "-0.005 0 -0.005", up),
            ("item/1/op_amt", "low", "0.5050", "0.51", "-0.005 0 -0.005", up),
            ("item/1/ecp", "low", "1.5150", "1.52", "-0.005 0 -0.005", up),
            ("direct", "low", "1.005", "1.01", "-0.005 0 -0.005", up),
            ("op_amt", "low", "0.505", "0.51", "-0.005 0 -0.005", total),
            ("ecp", "low", "1.510", "1.52", "-0.010 0 -0.010", dict(total, rounding="-0.0125"))])
        with mock.patch.object(buildup, "cents", half_down):
            rows = check(load(old))["differences"]
        self.check_rows(rows[:1], [("line-1", "low", "1.005", "1.00", "0.005 0 0.005",
                                    {"rounding": "-0.005", "unexplained": "0.01"})])
        self.assertTrue(all("unexplained" in row["causes"] for row in rows))

    def test_zero_needs_the_callers_own_reason(self):
        record = load(made_up(**WITH_ZERO))
        report = check(record)
        self.assertIs(report["agrees"], False)
        self.assertEqual(report["zero_lines"], [dict(line="line-2", item="1", reason=None, old_note="Old note 2")])
        self.assertEqual(report["holds"], [dict(item="1", reason="zero_rate_needs_reason_and_review",
                                               resource="line-2")])
        self.assertNotIn("Old note", json.dumps(job_from(record)))
        reasons = {"line-2": "Left out of this invented job"}
        report = check(record, zero_reasons=reasons)
        self.assertIs(report["agrees"], True)
        self.assertEqual(report["zero_lines"], [dict(line="line-2", item="1", reason="Left out of this invented job",
                                                    old_note="Old note 2")])
        resource = job_from(record, zero_reasons=reasons)["items"]["1"]["resources"][1]
        self.assertEqual(resource["zero_rate_reason"], "Left out of this invented job")
        for given in (["line-2"], {"line-1": "Words"}, {"line-9": "Words"}):
            with self.subTest(given=given), self.assertRaisesRegex(ValueError, "invalid_zero_reasons"):
                check(record, zero_reasons=given)
        for words in (" ", "0", True, None):
            with self.subTest(words=words), self.assertRaisesRegex(ValueError, "zero_reason_needs_words"):
                check(record, zero_reasons={"line-2": words})

    def test_other_lines_of_a_held_item_are_still_compared(self):
        report = check(load(made_up(**WITH_ZERO)))
        expected = []
        for c, a, zero, item, total in (("low", "4", "0", "4", "5"), ("likely", "5", "0", "5", "6"),
                                        ("high", "6", "3", "9", "10")):
            expected += [same("line-1", c, a), held("line-2", c, zero), held("item/1", c, item),
                         held("item/1/op_amt", c, "0"), held("item/1/ecp", c, item),
                         same("line-3", c, "1"), same("item/2", c, "1"), same("item/2/op_amt", c, "0"),
                         same("item/2/ecp", c, "1"),
                         held("direct", c, total), held("op_amt", c, "0"), held("ecp", c, total)]
        self.check_rows(report["rows"], expected)
        # Every held row is listed as a difference too, the cost line included.
        self.check_rows(report["differences"], [row for row in expected if row[3] is None])

    def test_price_after_tax_is_reported_and_not_rebuilt(self):
        for c, amount in enumerate(("11 10 10", "10 11 10", "10 10 11")):
            with self.subTest(column=COLUMNS[c]):
                report = check(load(made_up(**dict(ONE_ITEM, tap=amount))))
                self.assertEqual([(row["field"], row["scenario"], Decimal(row["saved_minus_sum"]))
                                  for row in report["import_differences"]], [("tap", COLUMNS[c], Decimal(1))])
                self.assertIs(report["agrees"], True)
                self.assertEqual(report["differences"], [])

    def test_item_without_lines_is_held_and_not_taken_as_its_saved_total(self):
        old = dict(EXAMPLE, lines=[row for row in EXAMPLE["lines"] if row["item"] == 2])
        report = check(load(old))
        self.assertEqual(report["holds"], [dict(item="10", reason="missing_build_up")])
        self.assertIs(report["agrees"], False)
        self.assertEqual(self.listed(report), [(field, c) for c in COLUMNS for field in (
            "item/10", "item/10/op_amt", "item/10/ecp", "direct", "op_amt", "ecp")])

    def test_number_with_too_many_digits_is_refused_and_named(self):
        long = "0.1234567890123"
        cases = {"line-1": dict(lines=[(1, f"{long} 6 6"), (1, "4 4 4")]), "item/1": dict(items={1: f"{long} 10 10"})}
        cases.update({name: {name: f"{long} 1 1"} for name in ("direct", "op", "op_amt", "ecp")})
        for name, changes in cases.items():
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, f"^saved_number_too_long/{name}$"):
                check(load(made_up(**dict(ONE_ITEM, **changes))))
        for name in ("hst", "tap", "security"):
            with self.subTest(name=name):
                self.assertIs(check(load(made_up(**dict(ONE_ITEM, **{name: f"{long} 1 1"}))))["agrees"], True)

    def test_rate_that_falls_between_columns_is_refused(self):
        with self.assertRaisesRegex(ValueError, "range_inverted"):
            check(load(made_up(**dict(ONE_ITEM, op="0.5 0.25 0.125"))))

    def test_anything_but_a_record_is_refused(self):
        for junk in (None, [], "bad", 5, True, b"{}"):
            for use in (check, job_from):
                with self.subTest(junk=junk, use=use.__name__), self.assertRaisesRegex(ValueError, "invalid_record"):
                    use(junk)

    def test_changed_record_is_refused(self):
        record = load(EXAMPLE)
        record["lines"][0]["range"][0] = "101"
        with self.assertRaisesRegex(ValueError, "changed_import"):
            check(record)


if __name__ == "__main__":
    unittest.main()
