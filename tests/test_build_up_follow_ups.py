"""Hand-worked tests for FreeBid 1.5 build-up follow-ups 4 and 5.

Every expected figure is worked by hand to the cent, rounding half up
(`floor((2n + d) / (2d))` as Engineering.md states), with shared costs spread
by largest-remainder whole cents. All jobs and prices here are invented.
"""

import json
import unittest
from copy import deepcopy
from fractions import Fraction

from freebid.buildup import price


def unit_item(allocation_id, words, pay_quantity, unit, rates, *, included=True, resource_id="work"):
    return {
        "allocation_id": allocation_id,
        "words": words,
        "pay_quantity": pay_quantity,
        "unit": unit,
        "included": included,
        "price_basis": "build_up",
        "resources": [
            {"id": resource_id, "kind": "unit_cost", "quantity": "1", "rate": list(rates)},
        ],
    }


def shared_cost(words, targets, rates, *, resource_id="pool"):
    return {
        "words": words,
        "covered_by": None,
        "targets": list(targets),
        "targets_checked": True,
        "resources": [
            {"id": resource_id, "kind": "unit_cost", "quantity": "1", "rate": list(rates)},
        ],
    }


def maple_yard_job(*, excluded=("2", "4", "5")):
    """Five-item invented job for testing several items excluded at once.

    Markup: [5%, 8.5%, 12%].
    Items 1..4 are on supervision; items 2..4 are on testing; item 5 takes no shared cost.
    Buyer-fixed F1 is 250.00.
    """
    excluded = set(excluded)
    return {
        "id": "job-maple-yard",
        "paid": False,
        "sources": [],
        "markup_rate": ["0.05", "0.085", "0.12"],
        "items": {
            "1": unit_item("a1", "Clearing", "3", "ha", ["300.00", "400.00", "500.00"],
                           included="1" not in excluded, resource_id="crew"),
            "2": unit_item("a2", "Ditching", "7", "m", ["500.00", "600.00", "700.00"],
                           included="2" not in excluded, resource_id="crew"),
            "3": unit_item("a3", "Gravel", "6", "t", ["600.00", "700.00", "900.00"],
                           included="3" not in excluded, resource_id="supply"),
            "4": unit_item("a4", "Fencing", "10", "m", ["400.00", "500.00", "600.00"],
                           included="4" not in excluded, resource_id="posts"),
            "5": unit_item("a5", "Signage", "2", "each", ["150.00", "200.00", "250.00"],
                           included="5" not in excluded, resource_id="signs"),
        },
        "optional_items": {},
        "buyer_fixed": {
            "F1": {"words": "Utility allowance", "amount": "250.00"},
        },
        "shared_costs": {
            "supervision": shared_cost("Site supervision", ["1", "2", "3", "4"],
                                       ["100.00", "125.00", "150.00"], resource_id="sup"),
            "testing": shared_cost("Soil testing", ["2", "3", "4"],
                                   ["45.00", "60.00", "75.00"], resource_id="lab"),
        },
        "takes_no_shared_cost": {
            "5": "Supplied and set by specialist",
        },
    }


def birch_path_job(*, option_included=True):
    """Invented two-base-item plus one-optional-item job.

    Markup: [5%, 10%, 15%].
    Supervision (100.00) targets base items 1, 2 and optional item 3.
    Survey (50.00) targets base items 1, 2 only.
    Buyer-fixed F1 is 100.00.
    """
    return {
        "id": "job-birch-path",
        "paid": False,
        "sources": [],
        "markup_rate": ["0.05", "0.10", "0.15"],
        "items": {
            "1": unit_item("b1", "Trail grading", "4", "m", ["200.00", "300.00", "400.00"],
                           included=True, resource_id="crew"),
            "2": unit_item("b2", "Timber rail", "5", "m", ["300.00", "400.00", "500.00"],
                           included=True, resource_id="rails"),
        },
        "optional_items": {
            "3": unit_item("b3", "Trailhead kiosk", "2", "each", ["100.00", "200.00", "300.00"],
                           included=option_included, resource_id="kiosk"),
        },
        "buyer_fixed": {
            "F1": {"words": "Park permit allowance", "amount": "100.00"},
        },
        "shared_costs": {
            "supervision": shared_cost("Trail supervision", ["1", "2", "3"],
                                       ["100.00", "100.00", "100.00"], resource_id="sup"),
            "survey": shared_cost("Layout survey", ["1", "2"],
                                  ["50.00", "50.00", "50.00"], resource_id="crew"),
        },
        "takes_no_shared_cost": {},
    }


def accepted(job):
    draft = price(job)
    return price(job, draft["state"], accept=True)


class SeveralItemsExcludedAtOnce(unittest.TestCase):
    """Follow-up 4: two or more items excluded in the same price."""

    def test_three_items_excluded_at_once_worked_to_the_cent(self):
        # Hand-worked figures when items 2, 4 (shared) and 5 (exempt) are excluded together:
        # Remaining included items: 1 (direct [300, 400, 500], qty 3), 3 (direct [600, 700, 900], qty 6).
        #
        # Shared cost "supervision" [100.00, 125.00, 150.00] over remaining targets {1, 3}:
        #   low:    10000 * 3/9 = 3333+1/3 -> 33.33; 10000 * 6/9 = 6666+2/3 -> 66.67 (sum 100.00)
        #   likely: 12500 * 4/11 = 4545+5/11 -> 45.45; 12500 * 7/11 = 7954+6/11 -> 79.55 (sum 125.00)
        #   high:   15000 * 5/14 = 5357+1/7 -> 53.57; 15000 * 9/14 = 9642+6/7 -> 96.43 (sum 150.00)
        #
        # Shared cost "testing" [45.00, 60.00, 75.00] over remaining target {3} alone:
        #   3 gets [45.00, 60.00, 75.00].
        #
        # Line 1 (qty 3, markup [0.05, 0.085, 0.12]):
        #   loaded  = [333.33, 445.45, 553.57]
        #   markup  = [16.67, 37.86, 66.43]  (1666.65->1667, 3786.325->3786, 6642.84->6643)
        #   target  = [350.00, 483.31, 620.00]
        #   rate /3 = [116.67, 161.10, 206.67] (11666+2/3, 16110+1/3, 20666+2/3)
        #   form *3 = [350.01, 483.30, 620.01], variance = [0.01, -0.01, 0.01]
        #   contrib = [16.68, 37.85, 66.44]
        #
        # Line 3 (qty 6, markup [0.05, 0.085, 0.12]):
        #   shared  = [111.67, 139.55, 171.43]
        #   loaded  = [711.67, 839.55, 1071.43]
        #   markup  = [35.58, 71.36, 128.57]  (3558.35->3558, 7136.175->7136, 12857.16->12857)
        #   target  = [747.25, 910.91, 1200.00]
        #   rate /6 = [124.54, 151.82, 200.00] (12454+1/6, 15181+5/6, 20000)
        #   form *6 = [747.24, 910.92, 1200.00], variance = [-0.01, 0.01, 0.00]
        #   contrib = [35.57, 71.37, 128.57]
        #
        # Totals (with buyer_fixed F1 = 250.00):
        #   direct       = [900.00, 1100.00, 1400.00]
        #   shared       = [145.00, 185.00, 225.00]
        #   our_cost     = [1295.00, 1535.00, 1875.00]
        #   markup       = [52.25, 109.22, 195.00]
        #   form_total   = [1347.25, 1644.22, 2070.01]
        #   variance     = [0.00, 0.00, 0.01]
        #   contribution = [52.25, 109.22, 195.01]
        job = maple_yard_job(excluded=("2", "4", "5"))
        result = accepted(job)

        self.assertEqual(result["holds"], [])
        self.assertEqual(result["priced_items"], ["1", "3"])
        self.assertEqual(set(result["lines"]), {"1", "3"})
        self.assertEqual(result["excluded"], {
            key: {"status": "excluded", "shared": None, "form_rate": None, "form": None}
            for key in ("2", "4", "5")
        })

        # Excluded items stay out of the buyer's form completely.
        self.assertEqual(result["buyer_form"], {
            "rows": [
                {"item": "1", "words": "Clearing", "quantity": "3", "unit": "ha",
                 "form_rate": "161.10", "form": "483.30"},
                {"item": "3", "words": "Gravel", "quantity": "6", "unit": "t",
                 "form_rate": "151.82", "form": "910.92"},
                {"item": "F1", "words": "Utility allowance", "quantity": "1", "unit": "sum",
                 "form_rate": "250.00", "form": "250.00"},
            ],
            "total": "1644.22",
        })
        form_text = json.dumps(result["buyer_form"])
        for omitted_words in ("Ditching", "Fencing", "Signage"):
            self.assertNotIn(omitted_words, form_text)

        # Shared costs spread only over remaining items and add up to the cent.
        self.assertEqual(result["shared_costs"]["supervision"]["status"], "spread")
        self.assertEqual(result["shared_costs"]["supervision"]["shares"], {
            "1": ["33.33", "45.45", "53.57"],
            "3": ["66.67", "79.55", "96.43"],
        })
        self.assertEqual(result["shared_costs"]["testing"]["status"], "spread")
        self.assertEqual(result["shared_costs"]["testing"]["shares"], {
            "3": ["45.00", "60.00", "75.00"],
        })
        for cost in result["shared_costs"].values():
            for col, amount in enumerate(cost["amount"]):
                self.assertEqual(
                    sum(Fraction(share[col]) for share in cost["shares"].values()),
                    Fraction(amount),
                )

        # Line figures to the cent.
        self.assertEqual(result["lines"]["1"]["direct"], ["300.00", "400.00", "500.00"])
        self.assertEqual(result["lines"]["1"]["shared_by_row"], {
            "supervision": ["33.33", "45.45", "53.57"],
        })
        self.assertEqual(result["lines"]["1"]["shared"], ["33.33", "45.45", "53.57"])
        self.assertEqual(result["lines"]["1"]["loaded_cost"], ["333.33", "445.45", "553.57"])
        self.assertEqual(result["lines"]["1"]["markup"], ["16.67", "37.86", "66.43"])
        self.assertEqual(result["lines"]["1"]["target"], ["350.00", "483.31", "620.00"])
        self.assertEqual(result["lines"]["1"]["form_rate"], ["116.67", "161.10", "206.67"])
        self.assertEqual(result["lines"]["1"]["form"], ["350.01", "483.30", "620.01"])
        self.assertEqual(result["lines"]["1"]["variance"], ["0.01", "-0.01", "0.01"])
        self.assertEqual(result["lines"]["1"]["contribution"], ["16.68", "37.85", "66.44"])

        self.assertEqual(result["lines"]["3"]["direct"], ["600.00", "700.00", "900.00"])
        self.assertEqual(result["lines"]["3"]["shared_by_row"], {
            "supervision": ["66.67", "79.55", "96.43"],
            "testing": ["45.00", "60.00", "75.00"],
        })
        self.assertEqual(result["lines"]["3"]["shared"], ["111.67", "139.55", "171.43"])
        self.assertEqual(result["lines"]["3"]["loaded_cost"], ["711.67", "839.55", "1071.43"])
        self.assertEqual(result["lines"]["3"]["markup"], ["35.58", "71.36", "128.57"])
        self.assertEqual(result["lines"]["3"]["target"], ["747.25", "910.91", "1200.00"])
        self.assertEqual(result["lines"]["3"]["form_rate"], ["124.54", "151.82", "200.00"])
        self.assertEqual(result["lines"]["3"]["form"], ["747.24", "910.92", "1200.00"])
        self.assertEqual(result["lines"]["3"]["variance"], ["-0.01", "0.01", "0.00"])
        self.assertEqual(result["lines"]["3"]["contribution"], ["35.57", "71.37", "128.57"])

        # Totals to the cent.
        self.assertEqual(result["totals"], {
            "direct": ["900.00", "1100.00", "1400.00"],
            "shared": ["145.00", "185.00", "225.00"],
            "markup": ["52.25", "109.22", "195.00"],
            "contribution": ["52.25", "109.22", "195.01"],
            "our_cost": ["1295.00", "1535.00", "1875.00"],
            "known_cost": ["1295.00", "1535.00", "1875.00"],
            "form_total": ["1347.25", "1644.22", "2070.01"],
            "priced_subtotal": ["1347.25", "1644.22", "2070.01"],
            "variance": ["0.00", "0.00", "0.01"],
            "known_contribution": ["52.25", "109.22", "195.01"],
            "buyer_fixed": ["250.00", "250.00", "250.00"],
            "margin": "known",
            "markup_source": "client",
            "final": True,
            "not_final": [],
        })

    def test_excluding_several_items_from_accepted_state_reprices_remaining_and_forgets_excluded(self):
        full = maple_yard_job(excluded=())
        start = accepted(full)
        self.assertTrue(start["totals"]["final"])

        shrunk = deepcopy(full)
        for key in ("2", "4", "5"):
            shrunk["items"][key]["included"] = False
        moved = price(shrunk, start["state"])
        self.assertEqual(moved["holds"], [])
        self.assertEqual(moved["pending"], ["1", "3"])
        self.assertFalse(moved["totals"]["final"])
        self.assertEqual(moved["totals"]["not_final"], ["new_price_not_accepted"])
        self.assertEqual(moved["totals"]["form_total"], ["1347.25", "1644.22", "2070.01"])
        # Excluded items lose saved acceptance while buyer_fixed keeps its acceptance.
        saved = dict(moved["state"].accepted)
        for alloc in ("a2", "a4", "a5"):
            self.assertNotIn(("item", alloc), saved)
        self.assertIn(("buyer_fixed", "F1"), saved)

        settled = price(shrunk, moved["state"], accept=True)
        self.assertTrue(settled["totals"]["final"])
        self.assertEqual(settled["buyer_form"]["total"], "1644.22")

    def test_excluding_every_target_of_one_shared_cost_holds_it_without_guessing(self):
        # Excluding 2, 3 and 4 leaves item 1 active on supervision, but leaves no target on testing.
        job = maple_yard_job(excluded=("2", "3", "4"))
        result = price(job)
        self.assertIn({"shared_cost": "testing", "reason": "no_positive_base"}, result["holds"])
        self.assertEqual(result["shared_costs"]["testing"]["status"], "held")
        self.assertIsNone(result["shared_costs"]["testing"]["shares"])
        self.assertEqual(result["shared_costs"]["supervision"]["status"], "spread")
        self.assertEqual(result["shared_costs"]["supervision"]["shares"], {
            "1": ["100.00", "125.00", "150.00"],
        })
        self.assertIsNone(result["totals"]["form_total"])


class AcceptedOptionalItem(unittest.TestCase):
    """Follow-up 5: an optional item is included (accepted), priced, on the form, and in totals."""

    def test_accepted_optional_item_worked_to_the_cent(self):
        # Hand-worked figures for job-birch-path with optional item 3 included (accepted):
        # Direct costs: 1 = [200, 300, 400], 2 = [300, 400, 500], 3 (option) = [100, 200, 300].
        #
        # Shared cost "supervision" [100.00, 100.00, 100.00] over {1, 2, 3}:
        #   low    (200/300/100, sum 600): 3333+1/3, 5000, 1666+2/3 -> 33.33, 50.00, 16.67
        #   likely (300/400/200, sum 900): 3333+1/3, 4444+4/9, 2222+2/9 -> 33.33, 44.45, 22.22
        #   high   (400/500/300, sum 1200): 3333+1/3, 4166+2/3, 2500 -> 33.33, 41.67, 25.00
        #
        # Shared cost "survey" [50.00, 50.00, 50.00] over {1, 2} only (3 is not a target):
        #   low    (200/300, sum 500): 20.00, 30.00
        #   likely (300/400, sum 700): 2142+6/7, 2857+1/7 -> 21.43, 28.57
        #   high   (400/500, sum 900): 2222+2/9, 2777+7/9 -> 22.22, 27.78
        #
        # Line 1 (qty 4, markup [0.05, 0.10, 0.15]):
        #   shared  = [53.33, 54.76, 55.55], loaded = [253.33, 354.76, 455.55]
        #   markup  = [12.67, 35.48, 68.33]  (1266.65->1267, 3547.6->3548, 6833.25->6833)
        #   target  = [266.00, 390.24, 523.88]
        #   rate /4 = [66.50, 97.56, 130.97], form *4 = [266.00, 390.24, 523.88]
        #   var     = [0.00, 0.00, 0.00], contrib = [12.67, 35.48, 68.33]
        #
        # Line 2 (qty 5, markup [0.05, 0.10, 0.15]):
        #   shared  = [80.00, 73.02, 69.45], loaded = [380.00, 473.02, 569.45]
        #   markup  = [19.00, 47.30, 85.42]  (1900, 4730.2->4730, 8541.75->8542)
        #   target  = [399.00, 520.32, 654.87]
        #   rate /5 = [79.80, 104.06, 130.97] (7980, 10406.4->10406, 13097.4->13097)
        #   form *5 = [399.00, 520.30, 654.85], var = [0.00, -0.02, -0.02]
        #   contrib = [19.00, 47.28, 85.40]
        #
        # Optional item 3 (qty 2, markup [0.05, 0.10, 0.15]):
        #   shared  = [16.67, 22.22, 25.00] (supervision only), loaded = [116.67, 222.22, 325.00]
        #   markup  = [5.83, 22.22, 48.75]  (583.35->583, 2222.2->2222, 4875)
        #   target  = [122.50, 244.44, 373.75]
        #   rate /2 = [61.25, 122.22, 186.88] (18687.5 rounds half up to 18688)
        #   form *2 = [122.50, 244.44, 373.76], var = [0.00, 0.00, 0.01]
        #   contrib = [5.83, 22.22, 48.76]
        #
        # Totals (with buyer_fixed F1 = 100.00):
        #   direct       = [600.00, 900.00, 1200.00]
        #   shared       = [150.00, 150.00, 150.00]
        #   our_cost     = [850.00, 1150.00, 1450.00]
        #   markup       = [37.50, 105.00, 202.50]
        #   form_total   = [887.50, 1254.98, 1652.49]
        #   variance     = [0.00, -0.02, -0.01]
        #   contribution = [37.50, 104.98, 202.49]
        job = birch_path_job(option_included=True)
        result = accepted(job)

        self.assertEqual(result["holds"], [])
        self.assertEqual(result["excluded"], {})
        self.assertEqual(result["priced_items"], ["1", "2", "3"])

        # Optional item 3 appears on the buyer's form and total includes it.
        self.assertEqual(result["buyer_form"], {
            "rows": [
                {"item": "1", "words": "Trail grading", "quantity": "4", "unit": "m",
                 "form_rate": "97.56", "form": "390.24"},
                {"item": "2", "words": "Timber rail", "quantity": "5", "unit": "m",
                 "form_rate": "104.06", "form": "520.30"},
                {"item": "3", "words": "Trailhead kiosk", "quantity": "2", "unit": "each",
                 "form_rate": "122.22", "form": "244.44"},
                {"item": "F1", "words": "Park permit allowance", "quantity": "1", "unit": "sum",
                 "form_rate": "100.00", "form": "100.00"},
            ],
            "total": "1254.98",
        })

        # Shared-cost shares: 3 shares supervision only, never survey.
        self.assertEqual(result["shared_costs"]["supervision"]["shares"], {
            "1": ["33.33", "33.33", "33.33"],
            "2": ["50.00", "44.45", "41.67"],
            "3": ["16.67", "22.22", "25.00"],
        })
        self.assertEqual(result["shared_costs"]["survey"]["shares"], {
            "1": ["20.00", "21.43", "22.22"],
            "2": ["30.00", "28.57", "27.78"],
        })
        self.assertNotIn("3", result["shared_costs"]["survey"]["shares"])

        # Optional item 3 line figures to the cent.
        line3 = result["lines"]["3"]
        self.assertEqual(line3["status"], "priced")
        self.assertEqual(line3["direct"], ["100.00", "200.00", "300.00"])
        self.assertEqual(line3["shared_by_row"], {"supervision": ["16.67", "22.22", "25.00"]})
        self.assertEqual(line3["shared"], ["16.67", "22.22", "25.00"])
        self.assertEqual(line3["loaded_cost"], ["116.67", "222.22", "325.00"])
        self.assertEqual(line3["markup"], ["5.83", "22.22", "48.75"])
        self.assertEqual(line3["target"], ["122.50", "244.44", "373.75"])
        self.assertEqual(line3["form_rate"], ["61.25", "122.22", "186.88"])
        self.assertEqual(line3["form"], ["122.50", "244.44", "373.76"])
        self.assertEqual(line3["variance"], ["0.00", "0.00", "0.01"])
        self.assertEqual(line3["contribution"], ["5.83", "22.22", "48.76"])

        # Totals include the optional item.
        self.assertEqual(result["totals"], {
            "direct": ["600.00", "900.00", "1200.00"],
            "shared": ["150.00", "150.00", "150.00"],
            "markup": ["37.50", "105.00", "202.50"],
            "contribution": ["37.50", "104.98", "202.49"],
            "our_cost": ["850.00", "1150.00", "1450.00"],
            "known_cost": ["850.00", "1150.00", "1450.00"],
            "form_total": ["887.50", "1254.98", "1652.49"],
            "priced_subtotal": ["887.50", "1254.98", "1652.49"],
            "variance": ["0.00", "-0.02", "-0.01"],
            "known_contribution": ["37.50", "104.98", "202.49"],
            "buyer_fixed": ["100.00", "100.00", "100.00"],
            "margin": "known",
            "markup_source": "client",
            "final": True,
            "not_final": [],
        })

    def test_accepting_an_optional_item_into_an_already_accepted_job(self):
        # Start with optional item 3 excluded and accepted:
        #   supervision over {1, 2}: low [40.00, 60.00], likely [42.86, 57.14], high [44.44, 55.56]
        #   line 1: loaded [260.00, 364.29, 466.66], markup [13.00, 36.43, 70.00],
        #           target [273.00, 400.72, 536.66], rate /4 [68.25, 100.18, 134.17]
        #           (53666 / 4 = 13416.5 -> 13417 half up, vs 13416 half-to-even),
        #           form [273.00, 400.72, 536.68]
        #   line 2: loaded [390.00, 485.71, 583.34], markup [19.50, 48.57, 87.50],
        #           target [409.50, 534.28, 670.84], rate /5 [81.90, 106.86, 134.17],
        #           form [409.50, 534.30, 670.85]
        #   totals (+ F1 100.00): our_cost [750.00, 950.00, 1150.00],
        #                         form_total [782.50, 1035.02, 1307.53]
        job = birch_path_job(option_included=False)
        before = accepted(job)
        self.assertTrue(before["totals"]["final"])
        self.assertIn("3", before["excluded"])
        self.assertNotIn("3", before["lines"])
        self.assertEqual(before["lines"]["1"]["form_rate"], ["68.25", "100.18", "134.17"])
        self.assertEqual(before["totals"]["our_cost"], ["750.00", "950.00", "1150.00"])
        self.assertEqual(before["totals"]["form_total"], ["782.50", "1035.02", "1307.53"])
        self.assertEqual(before["buyer_form"]["total"], "1035.02")

        # Now include (accept) optional item 3: shared lists must be rechecked for the newly active item.
        job["optional_items"]["3"]["included"] = True
        held = price(job, before["state"])
        self.assertCountEqual(held["holds"], [
            {"shared_cost": "supervision", "reason": "target_list_not_checked"},
            {"shared_cost": "survey", "reason": "target_list_not_checked"},
        ])
        self.assertIsNone(held["totals"]["form_total"])

        shown = price(job, held["state"], recheck=["supervision", "survey"])
        self.assertEqual(shown["holds"], [])
        self.assertEqual(shown["pending"], ["1", "2", "3"])
        self.assertEqual(shown["totals"]["form_total"], ["887.50", "1254.98", "1652.49"])
        self.assertFalse(shown["totals"]["final"])

        done = price(job, shown["state"], accept=True)
        self.assertTrue(done["totals"]["final"])
        self.assertEqual(done["pending"], [])
        self.assertEqual(done["excluded"], {})
        self.assertIn(("item", "b3"), dict(done["state"].accepted))
        self.assertEqual(done["buyer_form"]["total"], "1254.98")


if __name__ == "__main__":
    unittest.main()
