"""Made-up checks for the rules on sizes, overlaps, backfill, haul, lines and counts.

Figures, formulas, limits and orders are read from rules/MEASURING.md each time and
worked again, by `trench()`, by thin slices or by the rule's own steps. Changing one
of them in the text, on its own, breaks a test. All shapes and jobs are invented.
"""

import json
import random
import re
import unittest
from decimal import Decimal as D
from itertools import combinations, permutations
from math import ceil, floor

from freebid.measure import agree, trench
from freebid.score import score
from test_rule_gaps import CODES, DEFAULTS, HOW, ITEMS, NUM, ROOT, TEXT, example_runs, find, flat, \
    formula, four, section

SIZES = section("## 2A. Where a size comes from")
ZONE = section("## 3. The pipe zone")
WALLS = section("## 4. Sloped walls")
OVERLAPS = section("## 5. Overlaps")
HAUL = section("## 7. Swell and truck loads")
LINES = section("### 13.3 Which lines are broken into parts")
PARTS = section("### 13.5 How each part is measured")
PARAMS = {name: row["value"] for name, row in DEFAULTS["params"].items()}
LIMIT = D("0.05")


def numbered(text, start):
    """The numbered steps that follow `start`, each as one line, in the order written."""
    lines = text[text.index(start):].split("\n")
    steps, indent = [], None
    for line in lines:
        step = re.match(r"^(\s*)(\d+)\. (.*)", line)
        if step and (indent is None or step.group(1) == indent):
            if int(step.group(2)) != len(steps) + 1:
                break
            indent = step.group(1)
            steps.append(step.group(3))
        elif steps and line.startswith(indent + "   "):
            steps[-1] += " " + line.strip()
        elif steps:
            break
    return steps


def place(case, steps, words):
    """Where the one step holding `words` stands in the list."""
    found = [k for k, step in enumerate(steps) if words in step]
    case.assertEqual(len(found), 1, (words, steps))
    return found[0]


def dig(**changes):
    """trench() on invented figures, taking any param not given from the defaults."""
    inputs = {"od_mm": "300", "invert_depth_m": "2", "length_m": "10", "walls": "sloped",
              "surface": "unpaved"}
    params = dict(PARAMS)
    for name, value in changes.items():
        (inputs if name in inputs else params)[name] = str(value)
    return trench(inputs, params)


class Sizes(unittest.TestCase):
    KINDS = {"printed for that member": 1, "worked only from printed figures": 2,
             "printed as a general figure": 3, "supplied drawing file": 4,
             "scaled from a sheet": 5, "a default": 6, "none of these": 7}

    def test_kinds_are_in_order(self):
        steps = numbered(SIZES, "**The order.**")
        self.assertEqual([place(self, steps, words) + 1 for words in self.KINDS],
                         list(self.KINDS.values()))
        self.assertIn("unresolved (rule 13.7)", steps[-1])

    def test_same_kind_list_is_in_order(self):
        steps = numbered(SIZES, "**Two figures of the same kind.**")
        order = [place(self, steps, words) for words in (
            "specification, then schedule, then drawing", "the view at the larger scale",
            "first in the drawing list", "the larger figure")]
        self.assertEqual(order, [0, 1, 2, 3])
        self.assertIn("Nothing in this list moves a figure past a higher kind, not even the "
                      "documents' own order.", flat(SIZES))

    def test_named_slab_beats_the_general_specification(self):
        general, k1, named, k2, used = find(
            self, r"slabs are " + NUM + r" m thick \(kind (\d)\), and a drawing prints " + NUM +
            r" m for one named slab \(kind (\d)\)\. That slab is " + NUM + r" m thick", SIZES)
        steps = numbered(SIZES, "**The order.**")
        kinds = {place(self, steps, "printed as a general figure") + 1: general,
                 place(self, steps, "printed for that member") + 1: named}
        self.assertEqual(kinds, {int(k1): general, int(k2): named})
        self.assertEqual(kinds[min(kinds)], used)

    def test_a_drawn_step_with_no_figure(self):
        start, scaled, typical, used = find(
            self, r"a wall is printed " + NUM + r" m thick, then drawn thicker past a step, where it "
            r"scales to " + NUM + r" m\. The general notes say walls are typically " + NUM +
            r" m\. Past the step it is " + NUM + r" m", SIZES)
        self.assertIn("use a general figure only if it changes the size the same way the drawing "
                      "does", flat(SIZES))
        fits = (D(typical) > D(start)) == (D(scaled) > D(start))
        self.assertFalse(fits)
        self.assertEqual(used, typical if fits else scaled)

    def test_finding_uses_rule_nine(self):
        percent = find(self, r"differs by more than (\d+) percent \(rule 9's test\), that is a finding",
                       SIZES)
        self.assertIn("They agree at %s percent or less." % percent,
                      flat(section("## 9. Two measurements")))

    def test_printed_clearance_and_default_minimum(self):
        od, side, a, b, total, width = find(
            self, r"OD " + NUM + r" m and a printed clearance of " + NUM + r" m a side give " + NUM +
            r" \+ 2 × " + NUM + r" = " + NUM + r" m, under the minimum, so W = " + NUM + r" m", SIZES)
        self.assertEqual((od, side), (a, b))
        self.assertEqual(D(od) + 2 * D(side), D(total))
        result = dig(od_mm=D(od) * 1000 // 1, side_clearance_m=side)
        self.assertEqual(D(result["width_m"]), D(width))
        self.assertLess(D(total), D(PARAMS["min_width_m"]))

    def test_ranges(self):
        rule = flat(SIZES)
        self.assertIn("a range: use its smaller end. For a spacing, use the larger end, as a plain spacing.", rule)
        self.assertIn('"at least" a figure: use that figure;', rule)
        self.assertIn("or the default if there is one and it is smaller;", rule)


class Limits(unittest.TestCase):
    def test_one_volume_limit_everywhere(self):
        self.assertEqual(D(find(self, r"\*\*Over " + NUM + r" m3\*\*: the limit", TEXT)), LIMIT)
        self.assertIn("Exactly 0.05 is not over.", flat(TEXT))
        texts = {"MEASURING.md": TEXT, **HOW, **{i["code"]: i["how"] for i in ITEMS}}
        seen = 0
        for name, text in texts.items():
            for value in re.findall(r"\bover " + NUM + r" m3", flat(text)):
                with self.subTest(where=name):
                    self.assertEqual(D(value), LIMIT)
                    seen += 1
        self.assertGreaterEqual(seen, 14)

    def test_one_area_limit_for_things_standing_at_the_surface(self):
        paved = find(self, r"standing in the pavement come off only where their plan area is over " +
                     NUM + r" m2 each", OVERLAPS)
        seeded = find(self, r"standing at the surface with a plan area over " + NUM + r" m2\. "
                      r"Exactly 1 is not over", PARTS)
        formed = find(self, r"deduct openings over " + NUM + r" m2; none against earth", PARTS)
        self.assertEqual((paved, seeded, formed), ("1", "1", "1"))
        self.assertIn("anything else over %s m2 standing at the surface" % seeded,
                      HOW["topsoil_seeding"])


class Trenches(unittest.TestCase):
    def test_a_pit_starts_at_the_bottom_of_the_bulk_dig(self):
        rule = section("## 2. Trench depth")
        ground, formation, bottom, a, b, depth, wrong = find(
            self, r"existing ground " + NUM + r", formation " + NUM + r", pit bottom " + NUM +
            r"\. D = " + NUM + r" − " + NUM + r" = " + NUM + r" m, so the pit needs no support\. From "
            r"existing ground D would be " + NUM + r" m", rule)
        self.assertEqual((formation, bottom), (a, b))
        self.assertEqual(D(formation) - D(bottom), D(depth))
        self.assertEqual(D(ground) - D(bottom), D(wrong))
        self.assertTrue(D(depth) <= D(PARAMS["support_depth_m"]) < D(wrong))

    def test_cover_is_cut_down_to_fit(self):
        od, below, a, b, room, used, default = find(
            self, r"a pipe of OD " + NUM + r" m with its underside " + NUM + r" m below the formation "
            r"has " + NUM + r" − " + NUM + r" = " + NUM + r" m above it, so the cover is " + NUM +
            r" m, not " + NUM + r" m", ZONE)
        self.assertEqual((a, b), (below, od))
        self.assertEqual(D(default), D(PARAMS["cover_above_m"]))
        self.assertIn("is the smaller of the cover given (printed or default) and the room left above "
                      "the pipe", flat(ZONE))
        self.assertEqual(D(below) - D(od), D(room))
        self.assertEqual(min(D(room), D(default)), D(used))
        with self.assertRaisesRegex(ValueError, "cover_above_ground"):
            dig(od_mm=int(D(od) * 1000), invert_depth_m=below)
        flush = dig(od_mm=int(D(od) * 1000), invert_depth_m=below, cover_above_m=used,
                    walls="vertical")
        self.assertEqual(D(flush["backfill_m3"]), 0)

    def test_the_steepest_safe_slope_is_used(self):
        low, high, width, depth, clear, half, deep, slope, reach, used = find(
            self, r"slopes from " + NUM + r" to " + NUM + r" across for each 1 up are allowed, or a "
            r"trench box\. W is " + NUM + r" m and D is " + NUM + r" m, and a pipe to stay runs " + NUM +
            r" m from the centre line\. At 1\.0 the top edge is " + NUM + r" ÷ 2 \+ " + NUM + r" × " +
            NUM + r" = " + NUM + r" m out, so it does not cross, and the walls are sloped at " + NUM,
            WALLS)
        ends, upright, steep = find(
            self, r"use the (\w+) one they allow for that dig that is no steeper than (\d) to 1\. If "
            r"every slope they allow is steeper than 1 to 1, use the (\w+),", WALLS)
        self.assertEqual((ends, upright, steep), ("steepest", "1", "flattest"))

        def pick(slopes):
            safe = [s for s in slopes if s >= D(upright)]
            return min(safe) if safe else max(slopes)

        self.assertEqual(pick([D(low), D(high)]), D(used))
        self.assertEqual(pick([D("0.5"), D("0.75")]), D("0.75"))
        self.assertEqual((half, deep, slope), (width, depth, used))
        self.assertEqual(D(width) / 2 + D(depth) * D(used), D(reach))
        self.assertLess(D(reach), D(clear))
        self.assertGreater(D(width) / 2 + D(depth) * D(high), D(clear))  # the flatter end crosses

    def test_choice_of_kinds(self):
        steps = numbered(WALLS, "- **What the documents say about a dig**")
        self.assertEqual([place(self, steps, words) for words in (
            "**Required.**", "**Named, but left open.**", "**Silent.**")], [0, 1, 2])
        order = [steps[1].index(words) for words in (
            "every kind is sloped: the walls are `sloped`, with no crossing test",
            "every kind is vertical or supported: the walls are `vertical`",
            "some are sloped and some are not: use the crossing test. "
            "No crossing gives `sloped`. A crossing gives `vertical`.")]
        self.assertEqual(order, sorted(order))
        self.assertIn('"as required", "if necessary", "where needed"', steps[1])

    def test_dig_to_take_a_pipe_out(self):
        od, under, length, a, side, width, depth, wrong, w2, top, d2, l2, hole = find(
            self, r"an old pipe of OD " + NUM + r" m, its underside " + NUM + r" m down, taken out over "
            + NUM + r" m: W = " + NUM + r" \+ 2 × " + NUM + r" = " + NUM + r" m, D = " + NUM +
            r" m and not " + NUM + r" m, and the hole is \(" + NUM + r" \+ " + NUM + r"\) ÷ 2 × " + NUM +
            r" × " + NUM + r" = " + NUM + r" m3", OVERLAPS)
        bedding, cover = find(self, r"`(\w+)` and `(\w+)` are `0`, and only the width", OVERLAPS)
        result = dig(od_mm=int(D(od) * 1000), invert_depth_m=under, length_m=length,
                     **{bedding: "0", cover: "0"})
        self.assertEqual((a, side), (od, PARAMS["side_clearance_m"]))
        self.assertEqual([D(result[k]) for k in ("width_m", "depth_m", "top_width_m")],
                         [D(width), D(depth), D(top)])
        self.assertEqual((w2, d2, l2), (width, depth, length))
        self.assertEqual(result["excavation_m3"], hole)
        self.assertEqual(D(under) + D(PARAMS["bedding_below_m"]), D(wrong))
        across, two, run, pipe, whole, less, dug, fill = find(
            self, r"The old pipe takes up π × \(" + NUM + r"/(\d)\)² × " + NUM + r" = " + NUM + r" m3 of that, so the ground dug "
            r"is " + NUM + r" − " + NUM + r" = " + NUM + r" m3\. The fill is the whole " + NUM + r" m3", OVERLAPS)
        self.assertEqual((across, two, run), (od, "2", length))
        self.assertEqual(four(formula("π × r² × L", r=D(od) / 2, L=D(length))), pipe)
        self.assertGreater(D(pipe), LIMIT)
        self.assertEqual((whole, less, fill, D(whole) - D(less)), (hole, pipe, hole, D(dug)))

    def test_trench_length_worked_line(self):
        ends = re.findall(r"- at a structure ([^,]+),(?: with no new pit,)? half (its outside size|the "
                          r"pit's length) along the run;", flat(OVERLAPS))
        self.assertEqual(ends, [("this job sets in a pit", "the pit's length"),
                                ("already there", "its outside size")])
        run, pit, old, a, b, two, c, also, result = find(
            self, r"a run is " + NUM + r" m between centres\. At one end is a new manhole in a pit " + NUM
            + r" m across, at the other an existing chamber " + NUM + r" m long\. Trench length = " + NUM
            + r" − " + NUM + r" ÷ (\d) − " + NUM + r" ÷ (\d) = " + NUM + r" m", OVERLAPS)
        self.assertEqual((a, b, c, two, also), (run, pit, old, "2", "2"))
        self.assertEqual(D(run) - D(pit) / 2 - D(old) / 2, D(result))
        self.assertIn("so a drop or riser adds nothing", flat(OVERLAPS))

    def test_width_round_several_tubes(self):
        od, gap, across, a, side, width = find(
            self, r"two ducts of OD " + NUM + r" m side by side, " + NUM + r" m apart, are " + NUM +
            r" m across, so W = " + NUM + r" \+ 2 × " + NUM + r" = " + NUM + r" m", OVERLAPS)
        self.assertEqual(2 * D(od) + D(gap), D(across))
        self.assertEqual((a, side), (across, PARAMS["side_clearance_m"]))
        self.assertEqual(max(D(PARAMS["min_width_m"]), D(across) + 2 * D(side)), D(width))


    def test_width_round_a_concrete_block(self):
        block, a, side, width = find(self, r"a block " + NUM + r" m wide gives W = " + NUM + r" \+ 2 × " + NUM +
                                     r" = " + NUM + r" m", OVERLAPS)
        self.assertEqual((a, side), (block, PARAMS["side_clearance_m"]))
        self.assertEqual(max(D(PARAMS["min_width_m"]), D(block) + 2 * D(side)), D(width))

    def test_main_run_and_run_ends(self):
        self.assertIn("The main run is the one that carries straight on. Where none does, it is the one with the "
                      "largest pipe, and if those are equal, the one with the deepest trench at the junction.",
                      flat(OVERLAPS))
        ends = flat(OVERLAPS)[flat(OVERLAPS).index("**Where a run ends.**"):]
        for words in ("the centre of a manhole, catch basin, chamber or vault", "the work limit line;",
                      "the centre of a valve, hydrant, pump or cap it ends at;",
                      "the drawn end of the pipe, as at a headwall, building, tank or open outlet."):
            self.assertIn(words, ends)

    def test_optional_sheet_piling_is_settled_one_way(self):
        self.assertIn("all sheet piling the documents require, temporary or permanent, is `sheet_piling`",
                      flat(LINES))
        self.assertIn("`sheet_piling` is only for sheet piling the documents require.", flat(WALLS))
        self.assertNotIn("all sheet piling, temporary or permanent", flat(TEXT))
        self.assertIn("Where the documents leave the need or the kind open (rule 4), see excavation_support.",
                      HOW["sheet_piling"])
        self.assertIn("Support whose need or kind the documents leave open is here, even if sheet piling is a kind "
                      "they name.", HOW["excavation_support"])
        self.assertIn("All forming inside a repair outline is repair_concrete, the forming for concrete beyond "
                      "the old faces included.", HOW["formwork"])


class Support(unittest.TestCase):
    """What a note about the walls does, read from rule 4's three steps."""

    def outcome(self, words, depth):
        """Walls and support for a dig with nothing in the way, by the step that quotes `words`."""
        steps = numbered(WALLS, "- **What the documents say about a dig**")
        step = steps[place(self, steps, words)]
        if "every kind is vertical or supported" in step:
            walls = find(self, r"every kind is vertical or supported: the walls are `(\w+)`", step)
        elif "unless a slope is given" in step:
            walls = find(self, r"the walls are `(\w+)` unless a slope is given", step)
        else:
            self.assertIn("Use the crossing test.", step)
            walls = find(self, r"\*\*The crossing test\.\*\* The walls are `(\w+)`", WALLS)
        tested = dig(invert_depth_m=D(depth) - D(PARAMS["bedding_below_m"]), walls=walls)
        self.assertEqual(D(tested["depth_m"]), D(depth))
        if "is counted whatever the depth" in step:
            return walls, True
        self.assertIn("Support follows the depth test.", step)
        return walls, tested["needs_support"]

    def test_worked_lines(self):
        shallow, deep, walls, walls_open, only, silent = find(
            self, r"for a trench " + NUM + r" m deep and one " + NUM + r" m deep: \"shore this trench\" gives "
            r"(\w+) walls and support for both, and so does \"shore this trench with a box or timber shoring\"\. \"Shoring as required\" gives (\w+) walls for both, and support "
            r"only for the " + NUM + r" m one\. With no note and nothing in the way, both are (\w+) and neither has "
            r"support\.", WALLS)
        self.assertLess(D(shallow), D(PARAMS["support_depth_m"]))
        self.assertGreater(D(deep), D(PARAMS["support_depth_m"]))
        for depth in (shallow, deep):
            with self.subTest(depth=depth):
                self.assertEqual(self.outcome("must design the shoring", depth), (walls, True))
                self.assertEqual(self.outcome("with a box or timber shoring", depth), (walls, True))
                for words in ('"as required"', '"as directed", "may"', 'The word "support" with no kind'):
                    self.assertEqual(self.outcome(words, depth), (walls_open, depth == only))
                self.assertEqual(self.outcome("only point to the safety regulations", depth), (silent, False))
        self.assertEqual(only, deep)

    def test_a_price_line_for_support(self):
        line, some, none = find(
            self, r"For a line for support, such as \"Shoring, ([^\"]+)\", rule 4 decides which of the digs shown need "
            r"support, and the line's own words count there as a note, so they settle the walls as well as "
            r"the support\. (\w+) those digs on the line; if none needs "
            r"support, the line is (\w+)\.", LINES)
        self.assertEqual((some, none), ("Measure", "zero"))
        self.assertIn('"%s"' % line, find(self, r"Some lines are there only in case: ([^.]+)\.", LINES))
        lengths = {"1.0": 12, "2.0": 30, "2.5": 8}  # invented digs with nothing else said about them
        needing = [run for depth, run in lengths.items() if self.outcome('"%s"' % line, depth)[1]]
        self.assertEqual(sum(needing), 38)
        self.assertFalse(self.outcome('"%s"' % line, "1.0")[1])

    def test_a_note_speaks_only_for_the_digs_it_covers(self):
        limit, other = find(self, r"shore digs over " + NUM + r" m deep is silent about a " + NUM + r" m dig", WALLS)
        self.assertLess(D(other), D(limit))
        self.assertGreater(D(other), D(PARAMS["support_depth_m"]))

    def test_every_file_says_the_same(self):
        items = {item["code"]: item["how"] for item in ITEMS}
        for how in (HOW["excavation_support"], items["trench_support"]):
            self.assertIn("rule 4: whatever the depth where the documents draw or plainly require it, else", how)
        self.assertIn("This test is only for a dig where the documents do not draw or plainly require support.",
                      flat(WALLS))
        self.assertIn("a run that rule 4 gives support has it even where `needs_support` is false", flat(OVERLAPS))
        self.assertIn("and rule 4 alone decides `excavation_support`", flat(LINES))
        self.assertIn("Rule 4 says which digs have support (`excavation_support`): a trench counts its trench "
                      "length, a pit its bottom perimeter, a bulk dig the length of edge supported.", flat(PARTS))
        # The depth itself is written once for measurers, in rule 4.
        for text in (PARTS, LINES, *HOW.values(), *items.values()):
            self.assertNotRegex(flat(text), r"(?<!\d)1\.2 m\b")


class SharedGround(unittest.TestCase):
    def test_who_keeps_it(self):
        self.assertIn("The ground stays with the first of these: a bulk dig, a pit for new work, a "
                      "trench for new work, a dig to take something out.", flat(OVERLAPS))

    def test_worked_line_and_formula(self):
        shape = find(self, r"Shared volume = (h ÷ 6 × \([^)]+\))\.", OVERLAPS)
        width, depth, slope, length, apart, hole, up, h, a1, am, a2, shared, x, y, z, both = find(
            self, r"each W " + NUM + r" m, D " + NUM + r" m, slope " + NUM + r" and " + NUM + r" m long, "
            r"with centre lines " + NUM + r" m apart\. Each hole is " + NUM + r" m3\. The walls meet " +
            NUM + r" m above the bottom, so h = " + NUM + r", a1 = " + NUM + r", am = [\d. ×]+ = " + NUM +
            r" and a2 = [\d. ×]+ = " + NUM + r"\. Shared volume = [^=]+ = " + NUM + r" m3, and the two "
            r"digs together are " + NUM + r" \+ " + NUM + r" − " + NUM + r" = " + NUM + r" m3", OVERLAPS)
        w, d, s, run, gap = map(D, (width, depth, slope, length, apart))
        meet = (gap - w) / (2 * s)
        self.assertEqual((meet, d - meet), (D(up), D(h)))

        def plan(z_up):  # the plan area both holes cover, z_up above the bottom
            return max(D(0), w + 2 * s * z_up - gap) * run

        self.assertEqual([plan(meet), plan(meet + D(h) / 2), plan(d)], [D(a1), D(am), D(a2)])
        worked = formula(shape, h=D(h), a1=D(a1), am=D(am), a2=D(a2))
        self.assertEqual(four(worked), shared)
        slices = 2000
        thin = sum(plan((k + D("0.5")) * d / slices) for k in range(slices)) * d / slices
        self.assertLess(abs(thin - D(shared)), D("0.001"))
        one = dig(od_mm="400", invert_depth_m=d - D(PARAMS["bedding_below_m"]), length_m=length)
        self.assertEqual((D(one["width_m"]), D(one["excavation_m3"])), (w, D(hole)))
        self.assertEqual((x, y), (hole, hole))
        self.assertEqual((D(z), D(x) + D(y) - D(z)), (D(shared), D(both)))


    def test_two_lines_with_a_pipe_on_each(self):
        zone, dug1, hole, z1, fill1, h2, shared, dug2, d2, z2, fill2, haul = find(
            self, r"each with a pipe zone of " + NUM + r" m3 outside the shared ground\. Line 1 keeps the shared "
            r"ground: it digs " + NUM + r" m3 and fills " + NUM + r" − " + NUM + r" = " + NUM + r" m3\. Line 2 digs "
            + NUM + r" − " + NUM + r" = " + NUM + r" m3 and fills " + NUM + r" − " + NUM + r" = " + NUM +
            r" m3\. Each hauls its own " + NUM + r" m3 in bank\.", OVERLAPS)
        self.assertEqual((z1, z2, haul, hole, d2), (zone, zone, zone, dug1, dug2))
        run = dig(od_mm="400", invert_depth_m="1.85", length_m="10")
        self.assertEqual((D(run["excavation_m3"]), D(run["haul_bank_m3"])), (D(h2), D(zone)))
        self.assertEqual(D(find(self, r"Shared volume = [^=]+ = " + NUM + r" m3, and the two", OVERLAPS)), D(shared))
        moved, a, b, less1, c, d, more2 = find(
            self, r"If " + NUM + r" m3 of line 2's pipe zone lay in the shared ground, it would come off line 1's "
            r"fill: " + NUM + r" − " + NUM + r" = " + NUM + r" m3 for line 1 and " + NUM + r" \+ " + NUM + r" = " +
            NUM + r" m3 for line 2, with the same haul\.", OVERLAPS)
        self.assertEqual((a, b, c, d), (fill1, moved, fill2, moved))
        for one, two in ((fill1, fill2), (less1, more2)):  # what is dug is put back or hauled
            self.assertEqual(D(dug1) + D(dug2), D(one) + D(two) + 2 * D(haul))

    def test_split_height_worked_line(self):
        shape = find(self, r"Shared volume = (h ÷ 6 × \([^)]+\))\.", OVERLAPS)
        w, d, run, apart, near, far, ground = map(D, find(
            self, r"beside a run with vertical walls, W " + NUM + r" m, D " + NUM + r" m and " + NUM + r" m long, with "
            r"centre lines " + NUM + r" m apart\. Measured up from the first run's bottom, its slope reaches the "
            r"second run's near bottom corner at " + NUM + r" m and the far wall at " + NUM + r" m, and the ground is "
            r"at " + NUM + r" m", OVERLAPS))
        wide, deep, slope = map(D, find(self, r"two runs side by side, each W " + NUM + r" m, D " + NUM + r" m, slope "
                                        + NUM, OVERLAPS))

        def plan(up):
            reach = wide / 2 + up * slope - (apart - w / 2)
            return min(w, max(D(0), reach)) * run if up >= deep - d else D(0)

        self.assertEqual(((apart - w / 2 - wide / 2) / slope, (apart + w / 2 - wide / 2) / slope), (near, far))
        self.assertEqual((deep - d, deep), (near, ground))

        def piece(low, high):
            return formula(shape, h=high - low, a1=plan(low), am=plan((low + high) / 2), a2=plan(high))

        low, high, a, b, total, wrong = find(
            self, r"Lower part = [^=]+ = " + NUM + r" m3\. Upper part = [^=]+ = " + NUM + r" m3\. Shared volume = " +
            NUM + r" \+ " + NUM + r" = " + NUM + r" m3\. Not split, it would come out wrong, at " + NUM + r" m3",
            OVERLAPS)
        self.assertEqual((a, b), (low, high))
        self.assertEqual([four(piece(near, far)), four(piece(far, ground))], [four(D(low)), four(D(high))])
        self.assertEqual(four(piece(near, ground)), wrong)
        slices = 2000
        thin = sum(plan((k + D("0.5")) * deep / slices) for k in range(slices)) * deep / slices
        self.assertLess(abs(thin - D(total)), D("0.001"))


class BackfillAndHaul(unittest.TestCase):
    def strip(self):
        self.ways = find(self, r"n is how many sloped walls it touches: (\d) for the full width, (\d) for a "
                         r"strip along one edge, and (\d) with vertical walls\.", ZONE)
        shape = find(self, r"that does not end over a slope, w wide at the top, takes (t × [^.]+) × L\.", ZONE)
        return lambda t, w, n, slope: formula(shape.replace("−", "-"), t=D(t), w=D(w), n=D(n),
                                            slope=D(slope))

    def test_surface_layer_worked_line(self):
        strip = self.strip()
        self.assertEqual(self.ways, ("2", "1", "0"))
        width, depth, slope, length, top, deep, full, half, part = find(
            self, r"W " + NUM + r" m, D " + NUM + r" m, slope " + NUM + r", " + NUM + r" m long, so the top "
            r"width is " + NUM + r" m\. Layers " + NUM + r" m deep over the full width take [^=]+ = " + NUM +
            r" m3\. Over half the width, " + NUM + r" m along one side, they take [^=]+ = " + NUM + r" m3",
            ZONE)
        self.assertEqual(D(width) + 2 * D(depth) * D(slope), D(top))
        self.assertEqual(D(top) / 2, D(half))
        both, one, _ = self.ways
        self.assertEqual(four(strip(deep, top, both, slope) * D(length)), full)
        self.assertEqual(four(strip(deep, half, one, slope) * D(length)), part)
        # Thin slices of the same hole, as an outside check on the formula.
        step = D(deep) / 1000
        thin = sum(D(top) - 2 * D(slope) * (k + D("0.5")) * step for k in range(1000)) * step
        self.assertEqual(four(thin * D(length)), full)

    def terms(self):
        """Rule 3's backfill and rule 7's haul, each as signed things read from the text."""
        backfill = find(self, r"\*\*Backfill\*\* = (hole − .+?)\. It is never below zero", ZONE)
        signs = {"hole": 1, "pipe zone": 0, "new surface layers": 0, "bedding or base layers": 0,
                 "every other solid thing": 0, "any space the documents leave unfilled": 0}
        for name in signs:
            before = re.search(r"([−+]?) ?" + re.escape(name), backfill)
            self.assertIsNotNone(before, name)
            signs[name] = {"": 1, "+": 1, "−": -1}[before.group(1)]
        steps = re.findall(r"- (the new things|plus|less)(.*?)(?=; - |\. This|: the asphalt)",
                           flat(HAUL)[:flat(HAUL).index("Count only the part")])
        haul = {}
        for word, rest in steps:
            for name in ("pipe zone", "structures", "new surface layers", "unfilled", "buried things",
                         "old pavement surface", "left in place inside those", "no dig hauls for yet"):
                if name in rest:
                    haul[name] = -1 if word == "less" else 1
        return signs, haul

    def test_the_soil_balances(self):
        """Soil dug less soil put back is the haul, for any mix of things in the hole."""
        signs, haul = self.terms()
        self.assertEqual(set(haul), {"pipe zone", "structures", "new surface layers", "unfilled",
                                     "buried things", "old pavement surface", "left in place inside those",
                                     "no dig hauls for yet"})
        self.assertIn("Take each space off once. A thing inside the pipe zone, a layer or a structure goes with it. "
                      "Space that a new surface layer shares with the pipe zone goes with the layer.", flat(ZONE))
        self.assertIn("any other solid thing in the zone over 0.05 m3, new or left in place − any part of a new "
                      "surface layer that reaches into the zone.", flat(ZONE))
        for hole, zone, layers, base, new, stays, inside, out, old, left in (
                (60, 15, 10, 0, 0, 0, 0, 0, 3, 0), (40, 8, 0, 2, 5, 1, 0, 4, 0, 0),
                (90, 12, 6, 1, 3, 2, 0, 7, 2, 10), (20, 0, 0, 0, 0, 0, 0, 6, 0, 0),
                (50, 15, 0, 0, 0, 0, 4, 0, 0, 0), (70, 12, 6, 2, 3, 2, 5, 7, 2, 9)):
            put_back = (signs["hole"] * hole + signs["pipe zone"] * zone
                        + signs["new surface layers"] * layers
                        + signs["bedding or base layers"] * base
                        + signs["every other solid thing"] * (new + stays)
                        + signs["any space the documents leave unfilled"] * left)
            worked = (haul["pipe zone"] * zone + haul["structures"] * (new + base)
                      + haul["new surface layers"] * layers + haul["unfilled"] * left
                      + haul["left in place inside those"] * inside
                      + haul["buried things"] * out + haul["old pavement surface"] * old)
            self.assertEqual(hole - stays - inside - out - old - put_back, worked)

    def test_a_group_nets_before_hauling(self):
        steps = numbered(HAUL, "- **Net before you haul or import.**")
        self.assertEqual([place(self, steps, words) for words in (
            "Digs are in one group if they are on the same line or share ground (rule 5), even only a wedge, directly "
            "or through other digs.", "In each group, add up the figures of each line.",
            "Fill the shortages from the surpluses, the earliest line first on both sides.")], [0, 1, 2])
        new1, out1, a, b, short, new2, out2, new3, over, c, d, bank, e, factor, loose = find(
            self, r"Line 1 puts in " + NUM + r" m3 and takes out an old tank of " + NUM + r" m3, so it is " + NUM +
            r" − " + NUM + r" = " + NUM + r" m3 short\. Line 2 puts in " + NUM + r" m3 and takes out " + NUM +
            r" m3, so it is level\. Line 3 puts in " + NUM + r" m3, so it has " + NUM + r" m3 over\. They are one "
            r"group\. Nothing is imported, and only line 3 hauls: " + NUM + r" − " + NUM + r" = " + NUM +
            r" m3 bank, or " + NUM + r" × " + NUM + r" = " + NUM + r" m3 loose", HAUL)
        signs = self.terms()[1]
        figures = {line: signs["structures"] * D(new) + signs["buried things"] * D(out)
                   for line, new, out in ((1, new1, out1), (2, new2, out2), (3, new3, "0"))}
        self.assertEqual((a, b, c, d, e), (out1, new1, over, short, bank))
        self.assertEqual(figures, {1: -D(short), 2: 0, 3: D(over)})
        self.assertEqual(self.net(figures), ({1: 0, 2: 0, 3: D(bank)}, {1: 0, 2: 0, 3: 0}))
        self.assertEqual(self.net({1: 5, 2: -7, 3: 4, 4: -1}), ({1: 0, 2: 0, 3: 1, 4: 0}, {1: 0, 2: 0, 3: 0, 4: 0}))
        self.assertEqual(D(factor), 1 + D(PARAMS["swell"]))
        self.assertEqual(four(D(bank) * D(factor)), loose)

    @staticmethod
    def net(figures):
        """One group's lines: fill the shortages from the surpluses, earliest line first on both sides."""
        haul = {line: max(figure, 0) for line, figure in figures.items()}
        short = {line: max(-figure, 0) for line, figure in figures.items()}
        for to in sorted(figures):
            for giver in sorted(figures):
                moved = min(short[to], haul[giver])
                short[to] -= moved
                haul[giver] -= moved
        return haul, short

    KINDS = ("a bulk dig", "a pit for new work", "a trench for new work", "a dig to take something out")

    def random_job(self, rng):
        """One to four digs and the blocks of ground in them: (digs, before, after, owner, size)."""
        digs = [dict(line=rng.randint(1, 3), kind=rng.choice(self.KINDS), bad=rng.random() < 0.15)
                for _ in range(rng.randint(1, 4))]
        places = [(k,) for k in range(len(digs))]
        places += [pair for pair in combinations(range(len(digs)), 2) if rng.random() < 0.5]
        blocks = []
        for where in places:
            for _ in range(rng.randint(1, 6)):
                before = rng.choice(("soil",) * 6 + ("pavement", "out", "stays"))
                after = rng.choice(("fill",) * 3 + ("zone", "structure", "base", "layer", "layer in zone")
                                   + (() if before == "stays" else ("loose pipe", "unfilled")))
                blocks.append((where, before, after, rng.choice(where), rng.randint(1, 20)))
        return digs, blocks

    def test_ten_thousand_random_jobs_balance(self):
        """What is dug and bought is put back or hauled, counted block by block and by the rules."""
        order = find(self, r"The ground stays with the first of these: ([^.]+)\.", OVERLAPS).split(", ")
        self.assertEqual(tuple(order), self.KINDS)
        signs, terms = self.terms()
        rng = random.Random(1219)
        linked = unresolved = 0
        for _ in range(10000):
            digs, blocks = self.random_job(rng)
            everyone = range(len(digs))

            def keeper(where):
                return min(where, key=lambda k: (order.index(digs[k]["kind"]), digs[k]["line"], k))

            def joined(same_line):
                """Groups of digs joined by shared ground, and by a common line too if asked."""
                group = list(everyone)
                links = [where for where, *_ in blocks if len(where) == 2]
                if same_line:
                    links += [(a, b) for a, b in combinations(everyone, 2) if digs[a]["line"] == digs[b]["line"]
                              and not digs[a]["bad"] and not digs[b]["bad"]]
                for a, b in links * len(digs):
                    group = [min(group[a], group[b]) if g in (group[a], group[b]) else g for g in group]
                return group

            touching = joined(False)
            linked += len(set(touching)) < len(digs)
            if any(digs[a]["bad"] != digs[b]["bad"] for a, b in combinations(everyone, 2)
                   if touching[a] == touching[b]):
                unresolved += 1  # rule 7: their soil differs, so a person settles the haul
                continue
            figure, put_back, hauled, bought = {}, {}, {}, {}
            for k in everyone:
                def total(test):
                    return sum(size for where, before, after, owner, size in blocks
                               if test(where, before, after, owner))

                def kept(where):
                    return keeper(where) == k

                def mine(names):
                    """This dig's own things: its zone, structure or base, wherever no bulk dig keeps the ground."""
                    return lambda w, b, a, o: a in names and o == k and digs[keeper(w)]["kind"] != self.KINDS[0]

                put_back[k] = (
                    signs["hole"] * total(lambda w, b, a, o: kept(w))
                    + signs["pipe zone"] * total(lambda w, b, a, o: kept(w) and a == "zone")
                    + signs["new surface layers"] * total(lambda w, b, a, o: kept(w) and a.startswith("layer"))
                    + signs["bedding or base layers"] * total(lambda w, b, a, o: kept(w) and a == "base")
                    + signs["every other solid thing"] * total(
                        lambda w, b, a, o: kept(w) and (a in ("structure", "loose pipe") or (b, a) == ("stays", "fill")))
                    + signs["any space the documents leave unfilled"] * total(
                        lambda w, b, a, o: kept(w) and a == "unfilled"))
                dug = total(lambda w, b, a, o: kept(w) and b in ("soil", "pavement"))
                old = terms["old pavement surface"] * total(lambda w, b, a, o: kept(w) and b == "pavement")
                if digs[k]["kind"] == self.KINDS[0]:
                    figure[k] = dug - put_back[k] + old
                else:
                    own = mine(("zone", "structure", "base"))
                    figure[k] = (
                        terms["pipe zone"] * total(mine(("zone",)))
                        + terms["structures"] * total(mine(("structure", "base")))
                        + terms["new surface layers"] * total(lambda w, b, a, o: kept(w) and a.startswith("layer"))
                        + terms["no dig hauls for yet"] * total(lambda w, b, a, o: kept(w) and a == "loose pipe")
                        + terms["unfilled"] * total(lambda w, b, a, o: kept(w) and a == "unfilled")
                        + terms["left in place inside those"] * total(
                            lambda w, b, a, o: b == "stays" and (own(w, b, a, o) or kept(w) and a.startswith("layer")))
                        + terms["buried things"] * total(lambda w, b, a, o: kept(w) and b == "out") + old)
                if digs[k]["bad"]:
                    hauled[k], bought[k] = dug + old, put_back[k]
            groups = joined(True)
            for group in set(groups):
                members = [k for k in everyone if groups[k] == group and not digs[k]["bad"]]
                lines = {}
                for k in members:
                    lines[digs[k]["line"]] = lines.get(digs[k]["line"], 0) + figure[k]
                haul, short = self.net(lines)
                self.assertFalse(any(haul.values()) and any(short.values()), (digs, blocks))
                for line in lines:
                    hauled[group, line], bought[group, line] = haul[line], short[line]
            soil = sum(size for _, before, _, _, size in blocks if before == "soil")
            filled = sum(size for _, before, after, _, size in blocks if after == "fill" and before != "stays")
            self.assertEqual(sum(put_back.values()), filled, (digs, blocks))
            self.assertEqual(soil + sum(bought.values()), filled + sum(hauled.values()), (digs, blocks))
        self.assertGreater(linked, 3000)
        self.assertGreater(unresolved, 300)

    def test_a_pit_across_the_edge_of_a_bulk_dig(self):
        """The bulk dig hauls all it digs, so the pit hauls only for what lies outside it."""
        self.assertIn("That already covers everything put into the ground it shares with a pit or trench, so there the "
                      "pit or trench hauls only for what lies outside the bulk dig.", flat(HAUL))
        signs, _ = self.terms()
        bulk, hole, shared, in_shared, outside = map(D, ("100", "30", "12", "4", "6"))  # invented
        dug = bulk + hole - shared
        put_back = signs["hole"] * (hole - shared) + signs["every other solid thing"] * outside
        self.assertEqual(dug - put_back, bulk + outside)
        self.assertNotEqual(dug - put_back, bulk + outside + in_shared)

    def test_old_pavement_is_not_hauled_as_soil_from_a_bulk_dig(self):
        sign = find(self, r"A bulk dig's haul is the bank volume dug and not put back, (\w+) the old pavement surface in "
                    r"its ground, by the same rule as for a pit or trench \(above\)\.", HAUL)
        self.assertIn("less the old pavement surface in that ground: the asphalt or concrete, not the base under it. Use "
                      "its printed thickness,", flat(HAUL))
        self.assertEqual({"less": -1, "plus": 1}[sign], self.terms()[1]["old pavement surface"])
        self.assertIn("for a bulk dig, the volume dug and not put back, less the old pavement surface.",
                      HOW["surplus_haul"])

    def test_narrow_edge_strip(self):
        strip = self.strip()
        triangle = find(self, r"narrower than t × slope is a triangle: (w² ÷ \(2 × slope\)) × L\.", ZONE)
        wide, deep, slope, a, b, s, length, edge, near, far, side1, side2, full, less, half, rest = find(
            self, r"A strip only " + NUM + r" m wide along that side is narrower than " + NUM + r" × " + NUM +
            r", so it takes " + NUM + r" × " + NUM + r" ÷ \(2 × " + NUM + r"\) × " + NUM + r" = " + NUM +
            r" m3\. The strip from " + NUM + r" to " + NUM + r" m touches neither edge\. It is the full width less the " +
            NUM + r" m strip on one side and the " + NUM + r" m strip on the other: " + NUM + r" − " + NUM + r" − " +
            NUM + r" = " + NUM + r" m3\.", ZONE)
        self.assertEqual((a, b, s, near, less, side1, side2), (wide, wide, slope, wide, edge, wide, far))
        self.assertLess(D(wide), D(deep) * D(slope))

        def area(w):
            return formula(triangle, w=D(w), slope=D(slope))

        self.assertEqual(four(area(wide) * D(length)), edge)
        self.assertEqual(area(D(deep) * D(slope)), strip(deep, D(deep) * D(slope), 1, slope))  # they meet there
        self.assertEqual(four(strip(deep, far, 1, slope) * D(length)), half)
        self.assertEqual(D(full) - D(less) - D(half), D(rest))

        def thin(low, high):
            step = (D(high) - D(low)) / 2000
            return sum(min(D(deep), (D(low) + (k + D("0.5")) * step) / D(slope)) for k in range(2000)) * step

        self.assertLess(abs(thin(0, wide) * D(length) - D(edge)), D("0.001"))
        self.assertLess(abs(thin(near, far) * D(length) - D(rest)), D("0.001"))

    def test_random_strips_by_integration(self):
        """Every strip by the rule's three steps, against the hole's own width at each depth."""
        strip = self.strip()
        triangle = find(self, r"narrower than t × slope is a triangle: (w² ÷ \(2 × slope\)) × L\.", ZONE)
        steps = flat(ZONE)
        self.assertIn("A strip ends over a slope when it ends less than t × slope from an edge.", steps)
        self.assertIn("Any other strip is the full width, at that strip's t, less the edge strips beside it: one if it "
                      "runs from one edge and ends over the far slope, two if it touches neither edge.", steps)
        both, one, upright = (int(n) for n in self.ways)

        def edge(t, w, top, slope):
            if not w:
                return D(0)
            if slope and w < t * slope:
                return formula(triangle, w=w, slope=slope)
            if top - w < t * slope:
                return strip(t, top, both, slope) - edge(t, top - w, top, slope)
            return strip(t, w, one if slope else upright, slope)

        def by_rule(t, low, high, top, slope):
            if not low:
                return edge(t, high, top, slope) if high < top else strip(t, top, both if slope else upright, slope)
            if high == top:
                return edge(t, top - low, top, slope)
            return strip(t, top, both if slope else upright, slope) - edge(t, low, top, slope) \
                - edge(t, top - high, top, slope)

        def by_depth(t, low, high, top, slope):
            def across(z):
                return max(D(0), min(high, top - z * slope) - max(low, z * slope))
            cuts = {D(0), t}
            if slope:  # where a wall passes an end of the strip, or the two walls close on it
                cuts |= {z for z in (low / slope, high / slope, (top - low) / slope, (top - high) / slope)
                         if 0 < z < t}
            cuts = sorted(cuts)
            return sum((across(a) + across(b)) / 2 * (b - a) for a, b in zip(cuts, cuts[1:]))

        rng = random.Random(517)
        seen = {"near slope": 0, "far slope": 0, "neither edge": 0}
        for _ in range(5000):
            width, depth = D(rng.randint(60, 200)) / 100, D(rng.randint(50, 400)) / 100
            slope = D(rng.choice(("0", "0.5", "1", "1.5", "2")))
            t, top = D(rng.randint(5, int(depth * 100))) / 100, width + 2 * depth * slope
            low, high = sorted(D(n) / 100 for n in rng.sample(range(0, int(top * 100) + 1), 2))
            low, high = rng.choice(((low, high), (D(0), low), (D(0), high), (low, top), (high, top)))
            if low == high:
                continue
            seen["near slope"] += low == 0 and high < t * slope
            seen["far slope"] += low == 0 and 0 < top - high < t * slope
            seen["neither edge"] += 0 < low and high < top
            with self.subTest(t=t, low=low, high=high, top=top, slope=slope):
                self.assertLess(abs(by_rule(t, low, high, top, slope) - by_depth(t, low, high, top, slope)),
                                D("1e-12"))
        self.assertGreater(min(seen.values()), 200, seen)

    def test_layer_over_part_of_a_pit(self):
        shape = find(self, r"\*Pit\.\* The layers take (t ÷ 6 × \([^)]+\)), where a1, am and a2 are the plan areas they "
                     r"cover inside the hole at their bottom, middle and top\.", ZONE)
        top, slope, deep, wide, mid, at, low, down, w1, w2, total = find(
            self, r"a square pit " + NUM + r" m across at the top, slope " + NUM + r", with a layer " + NUM +
            r" m deep on a strip " + NUM + r" m wide along one side\. The pit is " + NUM + r" m across at " + NUM +
            r" m down and " + NUM + r" m at " + NUM + r" m, so the strip is " + NUM + r" m and then " + NUM +
            r" m wide\. The layer takes [^=]+ = " + NUM + r" m3", ZONE)

        def across(z):
            return D(top) - 2 * z * D(slope)

        def plan(z):
            return across(z) * (D(wide) - z * D(slope))

        self.assertEqual((D(at), D(down)), (D(deep) / 2, D(deep)))
        self.assertEqual((across(D(at)), across(D(down))), (D(mid), D(low)))
        self.assertEqual((D(wide) - D(at) * D(slope), D(wide) - D(down) * D(slope)), (D(w1), D(w2)))
        worked = formula(shape, t=D(deep), a1=plan(D(deep)), am=plan(D(deep) / 2), a2=plan(D(0)))
        self.assertEqual(four(worked), total)
        step = D(deep) / 1000
        self.assertLess(abs(sum(plan((k + D("0.5")) * step) for k in range(1000)) * step - D(total)), D("0.001"))

    def test_subtotal_with_an_unknown_layer(self):
        """The same unknown layer is taken off the fill and added to the haul (rule 13.7)."""
        rule = section("### 13.7 Parts partly measured")
        backfill, haul = self.terms()
        added = find(self, r"- An unknown amount that would be added is ([^,.]+), and the subtotal is the (\w+)\.", rule)
        taken = find(self, r"- An unknown amount that would be taken off makes it `(\w+)`", rule)
        self.assertEqual((added, taken), (("left out", "rest"), "null"))
        self.assertIn("If the rest is not above zero, it is `null`.", flat(rule))

        def subtotal(signs, known, unknown):
            rest = sum(signs[name] * D(amount) for name, amount in known.items())
            return None if signs[unknown] < 0 or rest <= 0 else rest

        hole, zone, fill, a, factor, loose, other, total = find(
            self, r"a hole of " + NUM + r" m3 has a pipe zone of " + NUM + r" m3 and required new pavement of unknown "
            r"thickness\. The pavement would come off the fill, so the fill is `(\w+)`\. It would be added to the "
            r"haul, so the haul's subtotal is " + NUM + r" × " + NUM + r" = " + NUM + r" m3 loose\. With a second dig "
            r"on the line that has " + NUM + r" m3 of fill, the fill's subtotal is " + NUM + r" m3", rule)
        layers = "new surface layers"
        self.assertEqual(fill, "null")
        self.assertIsNone(subtotal(backfill, {"hole": hole, "pipe zone": zone}, layers))
        bank = subtotal(haul, {"pipe zone": zone}, layers)
        self.assertEqual((bank, D(factor)), (D(a), 1 + D(PARAMS["swell"])))
        self.assertEqual(four(bank * D(factor)), loose)
        self.assertEqual(four(D(other)), total)
        self.assertIsNone(subtotal(backfill, {"pipe zone": zone}, "hole"))  # no hole size: nothing left
        rows = [{"item": "item_5/fill", "words": "fill", "unit": "m3", "quantity": quantity,
                 "kind": "unresolved", "sheet": "C-1", "sum": "not measured: base thickness not given"}
                for quantity in (None, total)]
        runs = example_runs(self)
        for run, row in zip(runs, rows):
            run["items"].append(row)
        result = score(runs)
        self.assertTrue(result["same"])
        self.assertFalse(result["pass"])

    def test_haul_worked_lines(self):
        zone, layers, old, a, b, c, bank, same, factor, loose = find(
            self, r"a pipe zone of " + NUM + r" m3, new surface layers of " + NUM + r" m3 and old asphalt of "
            + NUM + r" m3 in its hole: " + NUM + r" \+ " + NUM + r" − " + NUM + r" = " + NUM + r" m3 bank, or "
            + NUM + r" × " + NUM + r" = " + NUM + r" m3 loose", HAUL)
        _, signs = self.terms()
        self.assertEqual((a, b, c, same), (zone, layers, old, bank))
        self.assertEqual(signs["pipe zone"] * D(zone) + signs["new surface layers"] * D(layers)
                         + signs["old pavement surface"] * D(old), D(bank))
        self.assertEqual(D(factor), 1 + D(PARAMS["swell"]))
        self.assertEqual(four(D(bank) * D(factor)), loose)
        tank, hole, less, short, fill = find(
            self, r"An old tank of " + NUM + r" m3 is taken out of a hole of " + NUM + r" m3, and nothing new "
            r"goes in: 0 − " + NUM + r" is below zero, so there is no haul, and " + NUM + r" m3 of the " +
            NUM + r" m3 of fill is imported", HAUL)
        self.assertEqual((less, short, fill), (tank, tank, hole))
        self.assertLess(D(tank), D(hole))

    def test_plain_trench_is_still_what_the_tool_gives(self):
        self.assertIn("For a plain unpaved trench this is just the pipe zone: haul in bank = Z × W × L.",
                      flat(HAUL))
        plain = {name: D(value) for name, value in dig().items() if isinstance(value, str)}
        self.assertEqual(plain["excavation_m3"] - plain["haul_bank_m3"], plain["backfill_m3"])


class CountsAndConcrete(unittest.TestCase):
    def count(self, length, spacing, ends):
        times, plus = find(self, r"count = floor\(\(length − (\d+) × edge distance\) ÷ spacing\) \+ "
                                 r"(\d+), and never fewer than 1\.", PARTS)
        self.assertEqual(int(times), len(ends))
        return max(1, floor((D(length) - sum(ends)) / D(spacing)) + int(plus))

    def test_one_printed_end(self):
        length, spacing, edge, a, b, c, d, pieces = find(
            self, r"a line " + NUM + r" m long at " + NUM + r" m, with " + NUM + r" m printed at one end only: "
            r"floor\(\(" + NUM + r" − " + NUM + r" − " + NUM + r"\) ÷ " + NUM + r"\) \+ 1 = (\d+) pieces", PARTS)
        self.assertEqual((a, b, d), (length, edge, spacing))
        self.assertEqual(D(c), D(spacing) / 2)
        self.assertEqual(self.count(length, spacing, [D(edge), D(spacing) / 2]), int(pieces))
        self.assertIn("Never scale it, even from a view drawn to scale.", flat(PARTS))

    def test_bars_use_the_cover(self):
        order = find(self, r"The edge distance is the first of these: ([^.]+)\.", PARTS).split("; ")
        self.assertEqual(order, ["a printed distance to the first bar",
                                 "the printed concrete cover at that edge", "half the spacing"])
        length, spacing, cover, face, total, wrong = find(
            self, r"a wall " + NUM + r" m long with upright bars at " + NUM + r" m on each face and " + NUM +
            r" m cover: floor\([^=]+ = (\d+) a face, so (\d+) bars\. Half the spacing would give (\d+) a face",
            PARTS)
        edges = {"cover": D(cover), "half": D(spacing) / 2}
        used = edges["cover" if "cover" in order[1] else "half"]
        self.assertEqual(self.count(length, spacing, [used] * 2), int(face))
        self.assertEqual(int(face) * 2, int(total))
        self.assertEqual(self.count(length, spacing, [edges["half"]] * 2), int(wrong))
        self.assertNotEqual(face, wrong)

    def test_a_maximum_spacing_rounds_up(self):
        turn, times, plus = find(
            self, r"\(\"max\", \"at most\", \"not more than\"\), round up: count = (\w+)\(\(length − (\d+) × edge "
            r"distance\) ÷ spacing\) \+ (\d+)\.", PARTS)
        spacing, length, cover, step, each = find(
            self, r"At \"" + NUM + r" m max\" it is ceil\(\(" + NUM + r" − 2 × " + NUM + r"\) ÷ " + NUM +
            r"\) \+ 1 = (\d+) a face", PARTS)
        self.assertEqual((turn, times, step), ("ceil", "2", spacing))
        self.assertEqual(ceil((D(length) - 2 * D(cover)) / D(spacing)) + int(plus), int(each))
        self.assertEqual(self.count(length, spacing, [D(cover)] * 2) + 1, int(each))
        # The gaps are then never wider than the maximum; one bar fewer would break it.
        self.assertLessEqual((D(length) - 2 * D(cover)) / (int(each) - 1), D(spacing))
        self.assertGreater((D(length) - 2 * D(cover)) / (int(each) - 2), D(spacing))
        self.assertIn("ceil in place of floor where the spacing is a maximum", HOW["anchors_dowels"])
        self.assertIn("rounded up for a maximum spacing", HOW["reinforcing"])

    def test_rows_at_a_maximum_spacing_are_even(self):
        gap = find(self, r"The pieces are then set out evenly from the first to the last, so the gap is (\(length − 2 × "
                         r"edge distance\) ÷ \(count − 1\))\.", PARTS)
        self.assertEqual(gap, "(length − 2 × edge distance) ÷ (count − 1)")
        high, wide, narrow = map(D, find(self, r"a trapezoid " + NUM + r" m high, narrowing from " + NUM + r" m to " +
                                         NUM + r" m", PARTS))
        numbers = find(
            self, r"the same face at " + NUM + r" m max both ways, with " + NUM + r" m printed at every edge: "
            r"ceil\([^=]+ = (\d+) rows, [^=]+ = " + NUM + r" m apart, so at ([\d., and]+) m, where the face is "
            r"([\d., and]+) m wide; ([\d +]+) = (\d+) pieces\. At " + NUM + r" m steps the last row would fall off the "
            r"face\.", PARTS)
        spacing, edge, rows, apart, places, widths, counts, total, step = numbers

        def count(length):
            return ceil((length - 2 * D(edge)) / D(spacing)) + 1

        self.assertEqual((count(high), step), (int(rows), spacing))
        even = (high - 2 * D(edge)) / (int(rows) - 1)
        self.assertEqual(even, D(apart))
        at = [D(edge) + k * even for k in range(int(rows))]
        across = [wide - (wide - narrow) * z / high for z in at]
        self.assertEqual([D(n) for n in re.findall(r"\d+\.\d+", places)], at)
        self.assertEqual([D(n) for n in re.findall(r"\d+\.\d+", widths)], across)
        self.assertEqual([int(n) for n in counts.split(" + ")], [count(w) for w in across])
        self.assertEqual(sum(count(w) for w in across), int(total))
        self.assertGreater(D(edge) + (int(rows) - 1) * D(spacing), high)
        self.assertIn("each next row one spacing further, or for a maximum spacing one even gap further.", flat(PARTS))

    def test_equally_near_symbols(self):
        pick = {"fewest": min, "most": max}[find(
            self, r"If two pairs are equally near, choose the pairing that leaves the (\w+) things\.", PARTS)]
        one, other = [D("0"), D("1.0")], [D("0.5"), D("1.5")]  # invented: three pairs, each 0.5 m apart

        def things(order):
            used, pairs = set(), 0
            for a, b in order:
                if ("one", a) not in used and ("other", b) not in used:
                    used |= {("one", a), ("other", b)}
                    pairs += 1
            return len(one) + len(other) - pairs

        pairs = [(a, b) for a in one for b in other if abs(a - b) <= 1]
        near = [p for p in pairs if abs(p[0] - p[1]) == D("0.5")]
        self.assertEqual(len(near), 3)
        self.assertEqual({things(order) for order in permutations(near)}, {2, 3})
        self.assertEqual(pick(things(order) for order in permutations(near)), 2)

    def test_bar_table(self):
        """Each mass is the bar's area, to the nearest 100 mm2, at the steel density."""
        density = D(find(self, r"steel plates at " + NUM + r" kg/m3", PARTS))
        rows = re.findall(r"\| (\d+)M \| ([\d.]+) \| ([\d.]+) \|", PARTS)
        self.assertEqual([size for size, _, _ in rows], ["10", "15", "20", "25", "30", "35"])
        for size, across, mass in rows:
            with self.subTest(bar=size):
                area = round(float(across) ** 2 * 3.14159265 / 4 / 100) * 100
                self.assertEqual(D(area) * density / 10 ** 6, D(mass))

    def test_slab_runs_across_the_wall(self):
        steps = numbered(PARTS, "- **Concrete that meets concrete**")
        self.assertEqual([place(self, steps, words) for words in (
            "a footing keeps its full drawn size", "a slab runs across the full thickness of every wall",
            "a column, pier, beam or cap stops at the underside of the slab",
            "the code that comes first in the list")], [0, 1, 2, 3])
        self.assertIn("Only a joint that is both drawn and labelled as one", steps[1])
        slab, wall, run, a, b, c, shared, code = find(
            self, r"a slab " + NUM + r" m thick meets a wall " + NUM + r" m thick and " + NUM + r" m long that "
            r"carries on above it\. The " + NUM + r" × " + NUM + r" × " + NUM + r" = " + NUM + r" m3 they share "
            r"is `(\w+)`", PARTS)
        self.assertEqual((a, b, c), (slab, wall, run))
        self.assertEqual(four(D(slab) * D(wall) * D(run)), shared)
        self.assertEqual(code, "concrete_slab")
        self.assertIn("runs across the full thickness of every wall it meets", HOW["concrete_slab"])
        self.assertIn("gives way to every new slab it meets", HOW["concrete_wall"])

    def test_repair_worked_line(self):
        steps = numbered(PARTS, "- **What counts as a repair.**")
        codes = [re.findall(r"`(\w+)`", step)[0] for step in steps]
        self.assertEqual(codes, ["removal_pavement", "removal_concrete", "repair_concrete",
                                 "removal_concrete"])
        long, high, out, area, a, b, c, volume = find(
            self, r"a repair outline " + NUM + r" × " + NUM + r" m is patched to the old face, then built out "
            + NUM + r" m: " + NUM + r" m2 of `repair_concrete` and " + NUM + r" × " + NUM + r" × " + NUM +
            r" = " + NUM + r" m3 of `concrete_wall`, with no `formwork`", PARTS)
        self.assertEqual((a, b, c), (long, high, out))
        self.assertEqual(D(long) * D(high), D(area))
        self.assertEqual(four(D(area) * D(out)), volume)

    def test_what_counts_as_one_thing(self):
        steps = numbered(PARTS, "- **How finely to count (`each`).**")
        rank = [place(self, steps, words) for words in (
            "**An accessory**", "**A piece with its own tag, mark or schedule row**",
            "**A piece with its own callout or legend name**", "**Pieces with no mark and no name**")]
        self.assertEqual(rank, [0, 1, 2, 3])
        pumps, panels, joined, posts, apart = find(
            self, r"has a tagged handwheel: (\d+) things\. One schedule row for a set of (\d+) panels bolted "
            r"together is (\d+), and one row for a set of (\d+) separate bollards is (\d+)\.", PARTS)

        def things(pieces):
            """pieces: (accessory, own mark, joined group); steps taken in the text's order."""
            total, groups = 0, set()
            for accessory, marked, group in pieces:
                tests = {rank[0]: accessory, rank[1]: marked}
                first = next((step for step in sorted(tests) if tests[step]), None)
                if first == rank[0]:
                    continue
                if first == rank[1] or group is None:
                    total += 1
                else:
                    groups.add(group)
            return total + len(groups)

        self.assertEqual(things([(False, True, "p"), (False, True, "p"), (True, True, "p")]), int(pumps))
        self.assertEqual(things([(False, False, "set")] * int(panels)), int(joined))
        self.assertEqual(things([(False, False, None)] * int(posts)), int(apart))

    def test_symbols_are_read_in_order(self):
        steps = numbered(PARTS, "- **Symbols.**")
        self.assertEqual([place(self, steps, words) for words in (
            "a number of things is printed beside it", "a volume, area, thickness or weight is printed beside it",
            "it has a tag, or the name of a single object", "it has no words")], [0, 1, 2, 3])

    def test_smooth_bars_use_the_steel_density(self):
        bar = find(self, r"its round area × length × " + NUM + r" kg/m3", PARTS)
        plate = find(self, r"steel plates at " + NUM + r" kg/m3", PARTS)
        self.assertEqual(bar, plate)
        self.assertIn("(steel %s," % plate, HOW["steel"])

    def test_small_worked_counts(self):
        ducts, run, total = find(self, r"(\d+) ducts in one bank " + NUM + r" m long are " + NUM + r" m", PARTS)
        self.assertEqual(int(ducts) * D(run), D(total))
        lifted, off, back = find(self, r"(\d+) precast barriers lifted out, stored and reset are (\d+) in "
                                 r"`removal_other` and (\d+) in `installed_unit`", PARTS)
        self.assertEqual((off, back), (lifted, lifted))

    def test_weight_worked_line(self):
        area, thick, density, weight = find(
            self, r"asphalt " + NUM + r" m2 × " + NUM + r" m at a printed " + NUM + r" t/m3 is " + NUM + r" t",
            section("## 14. One spelling"))
        self.assertEqual(four(D(area) * D(thick) * D(density)), weight)


class FormulasInTheCodeLists(unittest.TestCase):
    """Each sentence that holds a formula, whole, so nothing can be added before or after it."""

    SENTENCES = {
        "repair_concrete": [
            "Where the drawings give a share of a surface, area = share x surface area, written as the sum.",
        ],
        "excavation_structure": [
            "Bank volume of the pit, sized by rule 5: outside size of the base outline (the base slab where it "
            "sticks out, else the structure) + 2 x side clearance, in that outline's plan shape, whatever the "
            "structure above it: a round outline gives a round pit, a square outline a square pit, down to the "
            "underside of the structure's base plus the bedding below, if any (rule 2A), ground level by rule 2 "
            "(wholly inside a bulk dig, the bottom of that dig), walls per rule 4 and sloped 1 to 1 where the "
            "drawings are silent.",
        ],
        "riprap": [
            "Volume in place from the drawn section x length, including the voids between stones, less every solid "
            "thing over 0.05 m3 in it.",
        ],
        "surplus_haul": [
            "Haul in bank by rule 7, x (1 + swell): for a pit or trench, the new things put in the hole less the "
            "old things left inside them and the buried things and old pavement taken out; for a bulk dig, the "
            "volume dug and not put back, less the old pavement surface.",
        ],
        "reinforcing": [
            "Bars: (run length + laps) x nominal mass per metre (CSA G30.18).",
            "A run with no drawn lap that is longer than 12 m gets n = ceil((L - 12) / (12 - lap)) laps, lap as in "
            "the general notes or else 40 bar diameters.",
            "Mesh: net area covered x mass per m2 of the mesh style, laps as drawn and none added where none are "
            "drawn.",
        ],
        "anchors_dowels": [
            "Where given by spacing, count each face as rows x columns, never area / spacing squared: per direction"
            " floor((length - 2 x edge distance) / spacing) + 1, at least 1, or ceil in place of floor where the "
            "spacing is a maximum, edge distance as printed, never scaled, and half the spacing where none is "
            "printed.",
        ],
        "steel": [
            "Never bearing piles (piles), and never a thing taken off and put back (installed_unit). kg = section "
            "mass per metre x length as drawn, plus plates at area x thickness x density (steel 7850, aluminium "
            "2700 kg/m3); t = kg / 1000.",
        ],
        "coating_steel": [
            "Section perimeter x length, plus both faces of plates, for every face the drawings say is coated.",
        ],
        "sheet_piling": [
            "Length along the wall centre line x height from top to toe as drawn, for sheet piling the documents "
            "require.",
        ],
        "rock_excavation": [
            "Extra over trench_excavation: the rock is still counted in trench_excavation, and this item pays only "
            "the extra cost of breaking and removing it, so no cubic metre is counted twice.",
        ],
    }

    def test_each_formula_sentence_is_whole(self):
        found = {}
        for code, how in [*HOW.items(), *((item["code"], item["how"]) for item in ITEMS)]:
            for sentence in re.split(r"(?<=\.) (?=[A-Z0-9])", how):
                if re.search(r" x |\bx \d| / |=| \+ |squared|twice|double", sentence):
                    found.setdefault(code, []).append(sentence)
        self.assertEqual(found, self.SENTENCES)


class WhichLine(unittest.TestCase):
    def test_steps_and_worked_line(self):
        steps = numbered(LINES, "- **Which line drawn work belongs to.**")
        rank = [place(self, steps, words) for words in (
            "The line whose clause puts the work in", "The line whose form words name the work",
            "For supporting work only", "The **whole-job line**, if there is one",
            "the key `unlisted/<part code>`")]
        self.assertEqual(rank, [0, 1, 2, 3, 4])

        def holder(**claims):
            names = ("clause", "words", "supports", "whole_job", "unlisted")
            order = dict(zip(names, rank))
            return claims[min(claims, key=order.get)]

        on_dig, on_chamber, alone = find(
            self, r"The chamber's dig, shoring and any haul are on line (\d)\. The chamber and the fill are on line "
            r"(\d)\. Without line 1, all of it is on line (\d)\.", LINES)
        self.assertEqual(holder(words="1", supports="2", unlisted="none"), on_dig)
        self.assertEqual(holder(supports="2", unlisted="none"), on_chamber)
        self.assertEqual(holder(supports="2", unlisted="none"), alone)
        self.assertEqual(holder(clause="4", words="1"), "4")
        self.assertIn("A line that names digging also names that dig's support and hauling away its surplus",
                      flat(LINES))
        self.assertIn("It does not name bedding or fill.", flat(LINES))
        self.assertIn("A unit-price line that names digging holds that dig's support and haul in the same way, "
                      "whatever kind of line the supported thing is on.", flat(LINES))

    def test_an_only_in_case_line_scores_as_zero(self):
        words, quantity, kind, total = find(
            self, r"Some lines are there only in case: ([^.]+)\. Where the documents show no work for such a "
            r"line, its quantity is `([^`]+)`, kind `([^`]+)`, its sheet is the form page and its sum is "
            r"`([^`]+)`", LINES)
        row = {"item": "item_9", "words": "provisional", "unit": "m3", "quantity": quantity, "kind": kind,
               "sheet": "form p. 3", "sum": total, "printed_quantity": "50", "printed_unit": "m3"}
        runs = example_runs(self)
        for run in runs:
            run["items"].append(dict(row))
        result = score(runs)
        self.assertTrue(result["pass"])
        scored = {each["item"]: each for each in result["rows"]}["item_9"]
        self.assertEqual((scored["status"], D(scored["high"])), ("agree", 0))
        self.assertFalse(scored["against_printed"]["agree"])
        optional = find(self, r"or instead of other work: ([^.]+)\. A line that is there only in case", LINES)
        self.assertFalse(set(re.findall(r'"([^"]+)"', words)) & set(re.findall(r'"([^"]+)"', optional)))

    def test_the_code_lists_agree_with_the_rules(self):
        items = {item["code"]: item["how"] for item in ITEMS}
        for how, words in (
                (HOW["sheet_piling"], "Length along the wall centre line x height from top to toe as drawn"),
                (HOW["excavation_support"], "For a bulk dig, the length of edge supported, only where the documents "
                                            "draw or plainly require it."),
                (HOW["excavation_structure"], "plus the bedding below, if any (rule 2A)"),
                (HOW["excavation_structure"], "(wholly inside a bulk dig, the bottom of that dig)"),
                (HOW["fill"], "Less any space left unfilled."),
                (HOW["fill"], "where native still runs short after netting (rule 7)"),
                (HOW["surplus_haul"], "less the old things left inside them"),
                (HOW["surplus_haul"], "Net the digs first (rule 7)."),
                (HOW["concrete_footing"], "Where two footings cross, the space they share is counted once, on the "
                                          "earlier line."),
                (HOW["granular"], "Includes the pipe zone less its pipe (rule 3)"),
                (HOW["removal_other"], "matched one to one, the nearest pair first"),
                (HOW["removal_other"], "measure it again in installed_unit, or in pipe for pipe"),
                (HOW["pipe"], "Pipe taken up and laid again is here too, as reinstalled, not supplied."),
                (HOW["installed_unit"], "A thing taken off and put back, other than pipe, is counted here"),
                (items["pavement_removal"], "Pits under pavement are added the same way."),
                (items["trench_support"], "other than required sheet piling"),
                (items["trench_surplus_haul"], "haul all the ground dug less the old pavement surface"),
                (items["trench_surplus_haul"], "with all the trenches netted together"),
                (items["imported_fill"], "the amount still short after netting the trenches")):
            with self.subTest(words=words):
                self.assertIn(words, how)
        self.assertNotIn("add the backfill volume", items["trench_surplus_haul"])
        about = json.loads((ROOT / "rules" / "lump_sum_parts.json").read_text(encoding="utf-8"))["about"]
        self.assertIn("if it still fits two, the first code in this list wins", about)

    def test_a_clause_must_pass_both_points(self):
        steps = numbered(LINES, "- **Work that no drawing shows.**")
        self.assertEqual(len(steps), 2)
        self.assertIn("only when both of these are true", flat(LINES))
        self.assertIn("it requires the work", steps[0])
        self.assertIn("it says what the work is done to, or where, in this job", steps[1])


class SettledChoices(unittest.TestCase):
    """Choices with no figure to work again. Each is the deciding half of its sentence, so
    that turning a choice round is a deliberate edit here too."""

    CHOICES = (
        # Sizes and defaults
        "use the one for payment", "existing concrete is shown straight below, the bedding is 0",
        "the documents are silent, and the default applies", "shown straight on the pipe, the cover is 0",
        "With neither, the stretch between the two places is unresolved",
        "Where a printed size does not match the line as drawn, use the printed size.",
        # Digs
        "only if the whole pit, sloped sides included, then lies inside that bottom",
        "is worked from the existing ground, and the bulk dig keeps the ground they share (rule 5)", "The order of the work makes no difference",
        "there is no pit or trench dig and no pipe zone",
        "Split t wherever different edges start to bound that area.",
        "Topsoil the documents say to save and put back is native material. It is part of the backfill",
        "Without those words, topsoil is imported.",
        "If a new layer is required and its thickness is not given, the backfill and the haul are unresolved.",
        "its digging is still measured, and its bedding, backfill and haul are unresolved",
        "Soil, rock, pavement, base and topsoil are not taken off.",
        "take nothing off, either here or from the backfill, and name it in the sum",
        "the backfill fills the space of a thing taken out, but not the space of a thing left in place",
        "If none is printed, take nothing off, and say so in the sum.",
        "It covers the whole bottom of the dig, straight up", "Tubes cast into concrete** have no pipe zone",
        "The same wedge is counted twice where a run ends at a pit.",
        # Lines and codes
        "The kind of work decides, never the name.",
        "An expansion or isolation joint is an end. A construction or control joint is not.",
        "the new concrete is unresolved and the repair is not",
        "A technical section that only describes work names no line.",
        "is passed over at every step", "Write nothing about any other clause that fails.",
        "`environmental` needs only the first point",
        "Nothing comes off because another line holds similar work",
        "both lines hold their own work in full. If not, work that both name is extra, and is on the optional "
        "line only.",
        "a lump-sum option holds only `general` and a unit-price one is unresolved",
        "It never goes to an ordinary line or to `unlisted`.",
        "A line of the form always keeps its row, and so does a part that is unresolved.",
        "the digging, support, bedding, fill and haul of that pit get no rows",
        # Counts and materials
        "One mark or row given to a set is not the pieces' own mark.",
        "A piece that serves two or more things is not an accessory.",
        "a bar with an end in existing concrete is drilled in, and a bar with both ends in new concrete is cast in",
        "neither give nor draw how many hold it, they go with that thing and are not counted",
        "Anywhere else it is `excavation_bulk`, by the depth the documents give.",
        "whatever it is made of, precast concrete included", "Pipe laid again is `pipe`, by length, concrete pipe included.",
        "There is no smallest size or length.", "couplings and caps belong to `pipe`",
        "the bar stops at each edge of it, less the cover, and each solid stretch is its own bar",
        "The area beside the dig is not added.", "Never use a density from anywhere else.",
        # Choices that a blind try at breaking the rules got past the checks above
        "but leave open which wall, or whether support is needed",
        "or a slope allowed in its place)", "The word \"support\" with no kind counts as a supported kind.",
        "This holds even where the kind of support is left open",
        "so they settle the walls as well as the support.",
        "This holds even where sheet piling is the only vertical choice.",
        "The line of a wall's face running through the junction is not a joint",
        "forming inside it are `repair_concrete`, never", "names only that digging",
        "A run also ends at a drawn gap", "whether or not it carries a fluid",
        'a view with no scale, or marked "not to scale", comes last',
        "handed to the owner is counted only as taken off", "does not change the kind.",
        # Support, pipes that stand proud, things of unknown size, forming, pointers
        "\"The contractor must design the shoring\" plainly requires shoring.",
        "Where they give only the walls, support follows the depth test.",
        "such as \"to meet the safety regulations\", do not leave open whether it is needed",
        "leave the method to the contractor and name neither a kind of wall nor support",
        "Sheet piling named \"as required\", or as one of two or more kinds, does not count as required.",
        "use the flattest, and support follows the depth test.",
        "If any part of the pipe stands above that level",
        "If the size or depth of the thing this dig is made for is not given, the digging is unresolved.",
        "A thing of unknown size met in a dig made for something else makes nothing unresolved",
        "or nothing taken off for a buried thing of unknown size met in another dig (rule 5), the work can be measured",
        "all forming inside the outline stays in `repair_concrete`, the forming for this new concrete included",
        "A pipe, duct or cable is one thing for its whole run inside that dig or material",
        "Work it for each dig, run or member on its own, then add those up, leaving out any that is `null`.",
        # Digs: which line, which dig, what comes off
        "Between two of the same kind, it stays with the one on the earlier line.",
        "Each dig still hauls for its own new things, and rule 7 nets the digs.",
        "The excavation quantity is the ground dug: the hole less each existing pipe, structure or other buried thing "
        "over 0.05 m3 in it, whether it stays or is taken out.",
        "A vertical drop or riser drawn on a section adds its drawn height. Used by `pipe`",
        "If that comes to zero or less, there is no trench there: no `trench()` call, pipe zone, support or paving. "
        "The pits share ground where they overlap, and the pipe keeps its length.",
        "It is for trenches and pits: a bulk dig has support only where the documents draw or plainly require it, by "
        "the length of edge supported.",
        "a pit its bottom perimeter, a bulk dig the length of edge supported.",
        "are unresolved, each `null`.", "bedding below, if any (rule 2A), and its walls",
        "its quantity is the ground dug, its sum",
        "What is left over is hauled, and what is still short is imported, each on the line that has it.",
        "all the trenches count as one line.",
        "Leave out optional lines and digs whose soil cannot go back (below).",
        "A dig counts on the line that holds its digging. On the standard list",
        "If such a dig shares ground, directly or through other digs, with one whose soil can go back, the haul of them "
        "all is unresolved, and so are `backfill` and `imported_fill` on the standard list.",
        "It is then a solid thing in the pits (rules 3 and 7).",
        "Put the digs in groups, bulk digs included.", "with an upright line between strips.",
        "plus any new solid thing over 0.05 m3 in the ground this dig keeps (rule 5) that no dig hauls for yet, such as "
        "a pipe past the end of its trench;",
        "Count only the part of each that is inside the hole, and each space once, as rule 3 does for the backfill.",
        "the haul is all the ground dug (rule 5), less the old pavement surface",
        "FreeBid choice: the wedge left where sloped walls and pavement cuts overlap is counted twice, which errs on "
        "the safe side. The same",
        "Only the 2 percent test between two measurements uses the recorded 4-decimal figures (rule 9).",
        "Measure t down from the level the dig starts from. A layer above that level, or in the cutback beyond the "
        "hole, takes nothing off.",
        "rounded **up** to a whole load", "Loose volume = bank × (1 + swell).",
        "The dig that keeps the shared ground also has the backfill in it.",
        "all the backfill becomes imported fill",
        "On the standard list it moves from `backfill` to `imported_fill`.",
        "Inside it, where the bulk dig's bottom is at or below",
        "or for a run the drawn side slope where the spot is on the slope.",
        # Walls
        "A wall or support drawn only as an option, or as one choice beside a slope, belongs to step 2, even if a "
        "detail draws it.",
        "\"As required to meet the safety regulations\" does: \"as required\" wins.",
        # Lines, codes and counts
        "For two printed levels, any difference is a finding: the 2 percent is only for sizes.",
        "the code that comes **first** in the list wins", "the code that comes first in the list keeps the space.",
        "If two lines fit at the same step, the earlier by position takes the work.",
        "If no line takes it, the key `unlisted/<part code>`",
        "A form with a whole-job line has `unlisted` keys only for work that line's own clause leaves out.",
        "Where two things of the same code cross, such as two footings, the space they share is counted once, on the "
        "earlier line.",
        "Match them one to one, the nearest pair first: a symbol matches at most one on another sheet.",
        "Anything else is the same count in `installed_unit`, and never also in `steel` or another code.",
        "and the sum says `reinstalled, not supplied`.",
        "rule 13.5 says how to count pieces at a maximum spacing;",
        "half the spacing, which makes a plain count floor(length ÷ spacing).", "existing pipe that stays where it is",
        "the count is the larger of the marked count and the specification's number",
        "A part is **unresolved** when any of its work cannot be measured",
        "If the documents give no density, or only a range, the line is unresolved",
        "The sum says `support required` for step 1's support.",
        "Support by any of the steps above, other than required sheet piling, is `trench_support`",
        "The tool refuses such a run, so work its digging by the formulas.",
        "or support that rule 4's depth test decides)", "Where they leave the need or the kind open, rule 4 decides;",
        "or open water), the walls are `vertical`.",
    )

    def test_each_choice_is_still_made_the_same_way(self):
        text = flat(TEXT)
        for words in self.CHOICES:
            with self.subTest(words=words):
                self.assertEqual(text.count(words), 1)


class NineMoreChoices(unittest.TestCase):
    """Each deciding sentence stands once, in the rule that uses it. The cases are in the examples file."""

    SENTENCES = (
        (PARTS, "Old concrete that stays keeps its space: what lies inside a new member's drawn size "
                "comes off by the 0.05 m3 limit above."),
        (PARTS, "New cast-in-place concrete that only thickens, lengthens or encases an old member takes "
                "the code for that kind of member, and any upright member that is not a wall "
                "counts as a column."),
        (PARTS, "Any other takes the code of the member it is drawn as, even where it sits in an old one. "
                "Where new members meet, the space goes in this order:"),
        (LINES, "measure all that is marked. The words add nothing to it, and take nothing from work the "
                "documents require elsewhere."),
        (LINES, 'a note that names only scattered pieces ("repair deteriorated areas" '
                "inside a hatched bay), leaves the extent unknown, the part is unresolved (13.7)."),
        (PARTS, "A part is put back where the same element fills it out to the old face again, even if the "
                "part beside it is left off."),
        (PARTS, "such a part stays in the repair unless it covers over 1 m2 by itself."),
        (PARTS, "A drilled-in piece runs to its own end, or to the first coupler at or outside the mouth "
                "of its hole."),
        (PARTS, "separate bars side by side in one hole count as drawn or scheduled."),
        (PARTS, "One length held in a hole at each end, or passing right through, is one piece."),
        (PARTS, "take off each thing in it that is not repaired, such as an opening, a joint or another "
                "material, if it covers over 1 m2 there by itself."),
        (PARTS, "A repair that goes right through counts on one face, the larger if they differ."),
        (LINES, "each of them holds the work on, or in support of, its own things."),
        (LINES, "goes whole to the earliest of those it serves. Work for a thing on any other line stays "
                "out, unless the clause names that thing."),
        (LINES, "A clause for one line alone comes before a clause for a group, whether it puts the work "
                "in or leaves it out, and a line's own form words come before a heading."),
        (PARTS, "is measured each time it is set in place, whether by count, length, area or volume."),
        (PARTS, "gets no row, unless the form has a line for it, which then measures it each time it is "
                "taken up."),
        (OVERLAPS, "Ground the documents show filled, then dug again at a later stage for other work or to "
                   "take something out, is not shared: it is dug twice, and each dig has its own fill and "
                   "haul. Under a bulk dig, rule 2 decides instead."),
        (LINES, "show the same kind of thing at the same place: within 1 m on plan, matched as in 13.5, or "
                "at the same spot on one structure."),
        (LINES, "by tag, mark, schedule row or service, as old and new, as put in at different stages "
                "(temporary and final, say), or with one standing clear above the other."),
        (LINES, "two such views show one thing if they share a mark, or if they share a name and sizes and "
                "are not told apart as above, and otherwise two."),
        (OVERLAPS, "straight through everything set in the line, with nothing taken off."),
        (OVERLAPS, "Nothing else ends a run: not a matchline, and not a valve, fitting, meter or any other "
                   "thing set in the line part way along, whatever its length."),
        (ZONE, "The pipe and any such things on it or in its line fill one space: take it off once."),
    )

    def test_each_deciding_sentence_stands_once(self):
        for rule, sentence in self.SENTENCES:
            with self.subTest(sentence=sentence[:60]):
                self.assertEqual(flat(rule).count(sentence), 1)
                self.assertEqual(flat(TEXT).count(sentence), 1)

    def test_the_code_list_gives_way_only_to_new_members(self):
        self.assertIn("the underside of the new slab it meets, and at the face of a new wall",
                      HOW["concrete_frame"])
        self.assertIn("Old concrete that stays keeps its space", HOW["concrete_footing"])
        self.assertIn("straight through everything set in the line", HOW["pipe"])

    def test_one_filled_space_comes_off_the_bedding_once(self):
        """A 4 m zone, 0.40 m pipe, and a 1 m long, 0.60 m meter in place of the pipe, by thin slices."""
        zone, pipe, meter, step = D("3.4"), D("0.40"), D("0.60"), D("0.01")
        area = {size: D(str(trench_area(size))) for size in (pipe, meter)}
        filled = sum((area[meter] if D(1) <= step * k < D(2) else area[pipe]) * step for k in range(400))
        self.assertEqual(four(zone - filled), "2.7403")


def trench_area(size):
    return formula("π × (OD/2)²", OD=size)


class TheFileItself(unittest.TestCase):
    FILES = ("MEASURING.md", "lump_sum_parts.json", "standard_items.json", "measuring_defaults.json")

    def test_every_printed_sum_works_out(self):
        """Every plain sum printed in the text, such as `60 + 60 − 10 = 110`, to the decimals shown."""
        body = flat(re.sub(r"```.*?```", " ", TEXT, flags=re.DOTALL))
        worked = 0
        for result in re.finditer(r" = " + NUM, body):
            tail = re.search(r"(?:floor|ceil|[\d. ×÷+−()])*$", body[:result.start()]).group(0)
            left = re.sub(r"^[. ]+", "", tail)
            before = body[:result.start() - len(left)].rstrip(" ")[-1:]
            # Skip a tail of something longer, such as `π × 2.0 ÷ 3`, or a bare number.
            if not re.search(r"[×÷+−]", left) or re.match(r"[×÷+−)]", left) \
                    or left.count("(") != left.count(")") or before in "|×÷+−":
                continue
            with self.subTest(sum=left + result.group(0)):
                text = re.sub(r"\d+(?:\.\d+)?", lambda m: "D('%s')" % m.group(0), left)
                for sign, plain in (("×", "*"), ("÷", "/"), ("−", "-")):
                    text = text.replace(sign, plain)
                value = D(eval(text, {"D": D, "floor": floor, "ceil": ceil}))  # noqa: S307 - text from this repo
                places = len(result.group(1).partition(".")[2])
                self.assertLessEqual(abs(value - D(result.group(1))), D(1).scaleb(-places) / 2)
                worked += 1
        self.assertGreaterEqual(worked, 35)

    def test_every_rule_pointed_to_exists(self):
        rules = set(re.findall(r"^#{2,3} (\d+A?(?:\.\d)?)\.? ", TEXT, re.MULTILINE))
        self.assertTrue({"2A", "13", "13.7", "14"} <= rules)
        for name in self.FILES:
            text = flat((ROOT / "rules" / name).read_text(encoding="utf-8"))
            for start in re.finditer(r"\brules? (\d+A?(?:\.\d)?(?:(?:, | and | to )\d+A?(?:\.\d)?)*)", text):
                for number in re.findall(r"\d+A?(?:\.\d)?", start.group(1)):
                    with self.subTest(file=name, rule=number):
                        self.assertIn(number, rules)

    def test_every_code_named_exists(self):
        known = CODES | {item["code"] for item in ITEMS} | set(dig())
        for prefix in ("concrete_", "removal_", "excavation_", "coating_", "repair_", "sheet_", "surplus_",
                       "installed_", "anchors_", "topsoil_", "paving_asphalt", "trench_s", "imported_"):
            for code in re.findall(r"`(%s\w*)`" % prefix, TEXT):
                with self.subTest(code=code):
                    self.assertIn(code, known)

    def test_order_of_use_points_at_the_rules_in_turn(self):
        steps = numbered(TEXT, "## Order of use")
        self.assertEqual([place(self, steps, words) for words in (
            "Key the lines", "Settle which work is in the job", "Find the sizes", "Work each hole on its own",
            "Take off ground that two digs share, then things already in the ground",
            "Measure the finished work", "Work the backfill (rule 3) and the haul (rule 7)",
            "mark what is unresolved")], list(range(8)))

    def test_every_named_point_is_where_it_is_said_to_be(self):
        body = flat(TEXT)
        pointers = list(re.finditer(r"\(see \*\*([^*]+)\*\*, (above|below)\)", body))
        self.assertGreaterEqual(len(pointers), 2)
        for pointer in pointers:
            with self.subTest(point=pointer.group(1)):
                at = re.search(r"- \*\*" + re.escape(pointer.group(1)) + r"\.?\*\*", body).start()
                self.assertEqual("below" if at > pointer.start() else "above", pointer.group(2))
        # "Next point" may only be used for the very next bullet.
        after = re.findall(r"\(next point\)\.(.{0,900}?)- \*\*([^*]+)\*\*", body)
        self.assertEqual([name for _, name in after], ["Inside a bulk dig."])

    def test_no_history_in_the_rules(self):
        for name in self.FILES:
            text = (ROOT / "rules" / name).read_text(encoding="utf-8")
            self.assertNotRegex(text, r"(?i)\breading [AB]\b|\bquestion \d|\brulings?\b|\bformerly\b")


if __name__ == "__main__":
    unittest.main()
