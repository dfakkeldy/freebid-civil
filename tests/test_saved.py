"""Rebuild made-up saved estimates and account for every cent that moves."""

import json
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

from freebid import buildup
from freebid.legacy import import_estimate
from freebid.saved import check, job_from


EXAMPLE = json.loads(Path(__file__).with_name("record_examples.json").read_bytes())["legacy_job"]["input"]
COLUMNS = ("low", "likely", "high")


def made_up(items, lines, **totals):
    """Write an invented export. Each line is (item, low, likely, high)."""
    return dict(
        items={str(key): dict(zip(COLUMNS, row), name=f"Invented item {key}") for key, row in items.items()},
        lines=[dict(zip(COLUMNS, row), item=item, name=f"Invented cost {n}", rate="Invented card",
                    basis=f"Invented working {n}") for n, (item, *row) in enumerate(lines, 1)],
        rates=[], security=[0, 0, 0], in_estimate="", left_out="", **totals)


# Item 1 is saved as 26 but its lines make 25. Direct is saved as 45 but the items make 46.
# Price before tax is saved as 53.5 but direct and overhead make 52.5. The last total is 1 too high.
WRONG_TOTALS = made_up(
    {1: (15, 26, 35), 2: (7, 9, 11)}, [(1, 10, 20, 30), (1, 5, 5, 5), (2, 7, 9, 11)],
    direct=[22, 35, 45], op=[0.25, 0.5, 0.5], op_amt=[5.5, 17.5, 22.5], ecp=[27.5, 53.5, 67.5],
    hst=[1, 1, 1], tap=[28.5, 54.5, 69.5])

# Low: 1.255 and 0.395 round to 1.26 and 0.40, but one rounding of the total gives 1.65.
# Likely: the saved 4.50 is not the saved rate of the saved direct cost, which is 4.4783334229.
ODD_PERCENT = made_up(
    {1: (10.04, 20.2, 30.3), 2: (3.16, 6.67, 9.99)}, [(1, 10.04, 20.2, 30.3), (2, 3.16, 6.67, 9.99)],
    direct=[13.2, 26.87, 40.29], op=[0.125, 0.16666667, 0.1875], op_amt=[1.65, 4.5, 7.55],
    ecp=[14.85, 31.37, 47.84], hst=[0, 0, 0], tap=[14.85, 31.37, 47.84])


def load(old):
    return import_estimate("demo", json.dumps(old, ensure_ascii=False).encode())


class SavedEstimate(unittest.TestCase):
    def rows(self, report):
        return {(row["field"], row["scenario"]): row for row in report["rows"]}

    def check_rows(self, rows, expected):
        """Expected rows are (saved, rebuilt, difference, known, new, causes)."""
        for key, (*figures, causes) in expected.items():
            with self.subTest(row=key):
                names = ("saved", "rebuilt", "saved_minus_rebuilt", "known", "new")
                self.assertEqual([Decimal(rows[key][name]) for name in names], list(map(Decimal, figures)))
                self.assertEqual({k: Decimal(v) for k, v in rows[key]["causes"].items()},
                                 {k: Decimal(v) for k, v in causes.items()})

    def differing(self, report):
        return {(row["field"], row["scenario"]) for row in report["differences"]}

    def test_example_gives_the_same_dollars(self):
        record = load(EXAMPLE)
        report = check(record)
        self.assertTrue(report["agrees"])
        self.assertEqual(report["differences"], [])
        self.assertEqual(report["import_differences"], [])
        self.assertEqual(report["holds"], [])
        rows = self.rows(report)
        self.assertEqual(len(rows), 15)
        expected = {"item/2": ("180.00", "240.00", "380.00"), "item/10": ("220.00", "260.00", "320.00"),
                    "direct": ("400.00", "500.00", "700.00"), "op_amt": ("50.00", "125.00", "350.00"),
                    "ecp": ("450.00", "625.00", "1050.00")}
        for field, values in expected.items():
            self.assertEqual(tuple(rows[field, column]["rebuilt"] for column in COLUMNS), values)

    def test_missing_unit_and_quantity_become_a_stated_lump_sum(self):
        record = load(EXAMPLE)
        job, report = job_from(record), check(record)
        self.assertEqual(report["lump_sums"], ["2", "10"])
        for item in job["items"].values():
            self.assertEqual((item["unit"], item["pay_quantity"]), ("lump sum", "1"))
            self.assertNotIn("activity", item)
        self.assertEqual([r["id"] for r in job["items"]["2"]["resources"]], ["line-1", "line-3"])
        self.assertEqual(job["items"]["2"]["resources"][0]["rate"], ["100", "130", "160"])
        self.assertEqual(job["markup_rate"], ["0.125", "0.25", "0.5"])
        self.assertEqual(job["sources"][0]["sha256"], record["sources"][0]["sha256"])

    def test_old_prices_are_never_accepted_or_cleared_for_use(self):
        result = buildup.price(job_from(load(EXAMPLE)))
        self.assertFalse(result["totals"]["final"])
        self.assertEqual(result["totals"]["not_final"], ["new_price_not_accepted"])
        self.assertEqual(result["warnings"], [dict(reason="rate_rights_not_checked")])

    def test_saved_total_that_does_not_equal_its_parts(self):
        record = load(WRONG_TOTALS)
        report = check(record)
        self.assertFalse(report["agrees"])
        self.assertEqual({(d["field"], d["scenario"]): d["saved_minus_sum"] for d in report["import_differences"]},
                         {("item/1", "likely"): "1", ("items", "high"): "-1", ("ecp", "likely"): "1.0",
                          ("tap", "high"): "1.0"})
        expected = {
            ("item/1", "likely"): ("26", "25", "1", "1", "0", {"at_import": "1"}),
            ("direct", "likely"): ("35", "34", "1", "1", "0", {"at_import": "1"}),
            ("direct", "high"): ("45", "46", "-1", "-1", "0", {"at_import": "-1"}),
            ("op_amt", "likely"): ("17.5", "17", "0.5", "0.5", "0", {"at_import": "0.5"}),
            ("op_amt", "high"): ("22.5", "23", "-0.5", "-0.5", "0", {"at_import": "-0.5"}),
            ("ecp", "likely"): ("53.5", "51", "2.5", "2.5", "0", {"at_import": "2.5"}),
            ("ecp", "high"): ("67.5", "69", "-1.5", "-1.5", "0", {"at_import": "-1.5"}),
        }
        self.assertEqual(self.differing(report), set(expected))
        self.check_rows(self.rows(report), expected)

    def test_overhead_that_is_not_a_round_percent(self):
        report = check(load(ODD_PERCENT))
        self.assertEqual(report["import_differences"], [])
        likely = {"overhead_not_at_saved_rate": "0.0216665771", "rounding": "-0.0016665771"}
        expected = {
            ("op_amt", "low"): ("1.65", "1.66", "-0.01", "0", "-0.01", {"rounding": "-0.01"}),
            ("op_amt", "likely"): ("4.5", "4.48", "0.02", "0", "0.02", likely),
            ("ecp", "low"): ("14.85", "14.86", "-0.01", "0", "-0.01", {"rounding": "-0.01"}),
            ("ecp", "likely"): ("31.37", "31.35", "0.02", "0", "0.02", likely),
        }
        self.assertEqual(self.differing(report), set(expected))
        self.check_rows(self.rows(report), expected)

    def test_known_and_new_causes_that_cancel_stay_visible(self):
        old = dict(WRONG_TOTALS, op_amt=[5.5, 17, 22.5])
        row = self.rows(check(load(old)))["op_amt", "likely"]
        self.assertEqual(Decimal(row["saved_minus_rebuilt"]), 0)
        self.assertEqual({k: Decimal(v) for k, v in row["causes"].items()},
                         {"at_import": Decimal("0.5"), "overhead_not_at_saved_rate": Decimal("-0.5")})

    def test_part_of_a_cent_is_rounding_and_not_lost(self):
        old = made_up({1: (1.005, 2, 3)}, [(1, 1.005, 2, 3)], direct=[1.005, 2, 3], op=[0, 0, 0],
                      op_amt=[0, 0, 0], ecp=[1.005, 2, 3], hst=[0, 0, 0], tap=[1.005, 2, 3])
        report = check(load(old))
        row = ("1.005", "1.01", "-0.005", "0", "-0.005", {"rounding": "-0.005"})
        expected = {(field, "low"): row for field in ("item/1", "direct", "ecp")}
        self.assertEqual(self.differing(report), set(expected))
        self.check_rows(self.rows(report), expected)

    def test_zero_needs_a_person_to_name_its_line(self):
        old = made_up({1: (4, 5, 9), 2: (1, 1, 1)}, [(1, 4, 5, 6), (1, 0, 0, 3), (2, 1, 1, 1)],
                      direct=[5, 6, 10], op=[0, 0, 0], op_amt=[0, 0, 0], ecp=[5, 6, 10],
                      hst=[0, 0, 0], tap=[5, 6, 10])
        record = load(old)
        report = check(record)
        self.assertEqual(report["zero_lines"], [dict(line="line-2", item="1", reviewed=False)])
        self.assertEqual(report["holds"], [dict(item="1", reason="zero_rate_needs_reason_and_review",
                                               resource="line-2")])
        self.assertFalse(report["agrees"])
        rows = self.rows(report)
        self.assertIsNone(rows["item/1", "high"]["rebuilt"])
        self.assertIsNone(rows["ecp", "high"]["saved_minus_rebuilt"])
        self.assertEqual(rows["item/2", "high"]["rebuilt"], "1.00")
        self.assertIn(("item/1", "high"), self.differing(report))
        report = check(record, zeros_reviewed=["line-2"])
        self.assertTrue(report["agrees"])
        self.assertEqual(report["zero_lines"], [dict(line="line-2", item="1", reviewed=True)])
        resource = job_from(record, zeros_reviewed=["line-2"])["items"]["1"]["resources"][1]
        self.assertEqual(resource["zero_rate_reason"], "Invented working 2")
        for named in (["line-1"], ["line-9"], ["line-2", "line-2"], "line-2"):
            with self.subTest(named=named), self.assertRaisesRegex(ValueError, "invalid_zeros_reviewed"):
                check(record, zeros_reviewed=named)

    def test_item_without_lines_is_held_and_not_taken_as_its_saved_total(self):
        old = dict(EXAMPLE, lines=[row for row in EXAMPLE["lines"] if row["item"] == 2])
        report = check(load(old))
        self.assertEqual(report["holds"], [dict(item="10", reason="missing_build_up")])
        self.assertFalse(report["agrees"])
        self.assertIsNone(self.rows(report)["item/10", "low"]["rebuilt"])

    def test_number_the_engine_cannot_hold_is_refused_and_named(self):
        long = 0.1234567890123
        line = dict(EXAMPLE["lines"][0], low=long)
        for old, name in ((dict(EXAMPLE, op=[long, 0.25, 0.5]), "op"),
                          (dict(EXAMPLE, lines=[line, *EXAMPLE["lines"][1:]]), "line-1")):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, f"saved_number_too_long/{name}$"):
                check(load(old))

    def test_rate_that_falls_between_columns_is_refused(self):
        with self.assertRaisesRegex(ValueError, "range_inverted"):
            check(load(dict(EXAMPLE, op=[0.5, 0.25, 0.125])))

    def test_changed_record_is_refused(self):
        record = load(EXAMPLE)
        record["lines"][0]["range"][0] = "101"
        with self.assertRaisesRegex(ValueError, "changed_import"):
            check(record)

    def test_engine_fault_is_never_called_rounding(self):
        record = load(EXAMPLE)
        wrong = {"_component": lambda real: lambda *a: tuple(v + 1 for v in real(*a)),
                 "_markup": lambda real: lambda *a: real(*a) + 1,
                 "_form": lambda real: lambda *a: tuple(v + 1 for v in real(*a))}
        fields = {"_component": ("item/2", "2"), "_markup": ("op_amt", "2"), "_form": ("ecp", "2")}
        for name, fault in wrong.items():
            with self.subTest(fault=name), mock.patch.object(buildup, name, fault(getattr(buildup, name))):
                report = check(record)
                field, cents = fields[name]
                self.assertFalse(report["agrees"])
                self.assertEqual(Decimal(self.rows(report)[field, "low"]["causes"]["unexplained"]),
                                 -Decimal(cents) / 100)


if __name__ == "__main__":
    unittest.main()
