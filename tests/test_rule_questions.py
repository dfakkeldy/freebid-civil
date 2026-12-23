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
        rule = flat(SIZES)
        self.assertIn("Where nothing conflicts, nothing in this list, and no order of precedence, "
                      "moves a figure past a higher kind.", rule)
        self.assertIn("the figure used keeps its own kind and its own source.", rule)
        self.assertNotIn("not even the documents' own order", rule)

    def test_a_conflict_is_asked_even_with_an_order_of_precedence(self):
        rule = flat(SIZES)
        self.assertIn("The conflict test below applies only to requirements printed directly "
                      "(kinds 1 and 3).", rule)
        self.assertIn("Write both figures, and where each comes from,", rule)
        self.assertIn("Two figures conflict only when no one size meets both.", rule)
        self.assertIn("A conflict is a question for the buyer, whether or not the documents print "
                      "an order of precedence.", rule)
        self.assertIn("in one line of the run's `open` list, whatever the difference between "
                      "them.", rule)
        self.assertIn("Until it is answered, the run measures with a provisional figure.", rule)
        self.assertIn("even where it is the lower kind.", rule)
        self.assertIn("Where they print no order, or it does not separate the two, the higher "
                      "kind is used.", rule)

    def test_reading_together_comes_first(self):
        rule = flat(SIZES)
        self.assertIn("What one asks for and another does not mention is asked for, and that is "
                      "not a difference.", rule)
        self.assertIn("A general figure gives way like this unless it binds every member:", rule)
        self.assertIn("a bound and a member's own figure that keeps inside it: the member's own;",
                      rule)
        self.assertIn('the stricter, so the larger "at least" or the smaller "at most".', rule)

    def test_a_binding_figure_conflicts_with_a_named_size(self):
        general, k1, named, k2, used, kept = find(
            self, r"every wall is " + NUM + r" m thick, with no exception \(kind (\d)\), and a "
            r"drawing prints " + NUM + r" m for one named wall \(kind (\d)\)\. No one size meets "
            r"both\. The specification governs, so the run measures that wall at " + NUM +
            r" m as a provisional figure, still kind (\d), and writes both figures in the `open` "
            r"list", SIZES)
        steps = numbered(SIZES, "**The order.**")
        self.assertEqual(int(k1), place(self, steps, "printed as a general figure") + 1)
        self.assertEqual(int(k2), place(self, steps, "printed for that member") + 1)
        self.assertNotEqual(D(general), D(named))
        self.assertGreater(int(k1), int(k2))
        self.assertEqual(used, general)
        self.assertEqual(kept, k1)

    def test_amendments_apply_only_where_the_documents_say(self):
        rule = flat(SIZES)
        self.assertIn("its words take the place of the words they change, for the work they name, "
                      "and of nothing else.", rule)
        self.assertIn("Where it is not clear that an amendment applies, or to which work, it "
                      "changes nothing until the buyer says:", rule)
        self.assertLess(rule.index("First settle which documents apply."),
                        rule.index("Then use the first of these that gives the size:"))

    def test_named_slab_beats_the_general_specification(self):
        general, k1, named, k2, used = find(
            self, r"as a general figure, that slabs are " + NUM + r" m thick \(kind (\d)\), and a "
            r"drawing prints " + NUM + r" m for one named slab \(kind (\d)\)\. The two do not "
            r"conflict, and that slab is " + NUM + r" m thick", SIZES)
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
        self.assertIn("The 2 percent is for a figure checked against one that is worked from other "
                      "figures.", flat(SIZES))
        self.assertIn("are a conflict (above): both are written whatever the difference.",
                      flat(SIZES))
        self.assertIn("The figure used stays, as a provisional figure, until a person settles it.",
                      flat(SIZES))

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
        self.assertIn('"at least" a figure: measure with that figure, or with a larger one that '
                      "the documents give for the same thing.", rule)
        self.assertIn('It is still a minimum: where a run states what the documents require, it '
                      'says "at least" that figure, and never that figure alone.', rule)
        self.assertIn("as that least grade and not as a named product;", rule)
        self.assertIn('"at most" a figure: measure with that figure, or with a smaller one that '
                      "the documents give for the same thing,", rule)
        self.assertIn("it is still a maximum.", rule)
        self.assertIn("a compatible minimum and maximum form a range.", rule)
        self.assertIn("unless an applicable exact figure within it specifies the size.", rule)
        self.assertIn("A smaller default applies only to a lone maximum.", rule)
        self.assertNotIn('"at least" a figure: use that figure;', rule)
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
        ends = re.findall(r"- at a structure ([^,]+), half (its outside size|the pit's length) along the run[;.]",
                          flat(OVERLAPS))
        self.assertEqual(ends, [("this job sets in a pit", "the pit's length"),
                                ("already there", "its outside size")])
        run, pit, old, a, b, two, c, also, result = find(
            self, r"a run is " + NUM + r" m between centres\. At one end is a new manhole in a pit " + NUM
            + r" m across, at the other an existing chamber " + NUM + r" m long\. Trench length = " + NUM
            + r" − " + NUM + r" ÷ (\d) − " + NUM + r" ÷ (\d) = " + NUM + r" m", OVERLAPS)
        self.assertEqual((a, b, c, two, also), (run, pit, old, "2", "2"))
        self.assertEqual(D(run) - D(pit) / 2 - D(old) / 2, D(result))
        run, old, pit, a, b, two, result = find(
            self, r"a run is " + NUM + r" m from its drawn open end to the centre of an old stone fountain, " + NUM +
            r" m across outside\. This job digs a pit " + NUM + r" m long round the fountain, as deep as the trench\. Trench "
            r"length = " + NUM + r" − " + NUM + r" ÷ (\d) = " + NUM + r" m", OVERLAPS)
        self.assertGreater(D(pit), D(old))
        self.assertEqual((a, b, two), (run, pit, "2"))
        self.assertEqual(D(run) - D(pit) / 2, D(result))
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

    def test_two_of_a_kind_on_one_line(self):
        self.assertIn("Between two of the same kind, it stays with the one on the earlier line. Between two of the "
                      "same kind on one line, a pit keeps it before a trench.", flat(OVERLAPS))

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

    def test_a_bulk_dig_too_narrow_for_the_trench(self):
        run, w, d, wide, deep, top, hole, kept, left, zone, fill = map(D, find(
            self, r"a run " + NUM + r" m long, W " + NUM + r" m, D " + NUM + r" m from the existing ground, sides 1 to "
            r"1, lies under a walk whose own dig is " + NUM + r" m wide and " + NUM + r" m deep\. From the bottom of "
            r"the walk's dig the top width would be [^=]+ = " + NUM + r" m, over [\d.]+ m, so the trench is worked "
            r"from the existing ground: [^=]+ = " + NUM + r" m3\. The walk's dig keeps [^=]+ = " + NUM + r" m3 of it, "
            r"and the trench is [^=]+ = " + NUM + r" m3\. With a pipe zone of " + NUM + r" m3 the trench's fill is "
            r"[^=]+ = " + NUM + r" m3: the walk is not in the trench's ground", flat(TEXT)))
        self.assertEqual(top, w + 2 * (d - deep))
        self.assertGreater(top, wide)  # so it does not fit in the walk's dig
        one = dig(od_mm="300", invert_depth_m=d - D(PARAMS["bedding_below_m"]), length_m=run)
        self.assertEqual((D(one["width_m"]), D(one["excavation_m3"]), D(one["haul_bank_m3"])), (w, hole, zone))
        # The walk's dig lies wholly inside the sloped hole, and no soil is lost or counted twice.
        self.assertEqual((kept, left), (wide * deep * run, hole - kept))
        self.assertEqual(kept + left, fill + zone + kept)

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
                         "old pavement surface", "left in place inside those", "no dig hauls for yet", "`granular`"):
                if name in rest:
                    haul[name] = -1 if word == "less" else 1
        return signs, haul

    def test_the_soil_balances(self):
        """Soil dug less soil put back is the haul, for any mix of things in the hole."""
        signs, haul = self.terms()
        self.assertEqual(set(haul), {"pipe zone", "structures", "new surface layers", "unfilled",
                                     "buried things", "old pavement surface", "left in place inside those",
                                     "no dig hauls for yet", "`granular`"})
        self.assertIn("Take each space off once. A thing inside the pipe zone, a layer or a structure goes with it. "
                      "All `granular` placed in the hole beside or round a structure, such as drainage stone, "
                      "comes off too. Space that a new surface layer shares with the pipe zone goes with the layer.", flat(ZONE))
        self.assertIn("any other solid thing in the zone over 0.05 m3, new or left in place − any part of a new "
                      "surface layer that reaches into the zone.", flat(ZONE))
        for hole, zone, layers, base, new, stays, inside, out, old, left, stone in (
                (60, 15, 10, 0, 0, 0, 0, 0, 3, 0, 0), (40, 8, 0, 2, 5, 1, 0, 4, 0, 0, 7),
                (90, 12, 6, 1, 3, 2, 0, 7, 2, 10, 4), (20, 0, 0, 0, 0, 0, 0, 6, 0, 0, 0),
                (50, 15, 0, 0, 0, 0, 4, 0, 0, 0, 0), (70, 12, 6, 2, 3, 2, 5, 7, 2, 9, 1)):
            put_back = (signs["hole"] * hole + signs["pipe zone"] * zone
                        + signs["new surface layers"] * layers
                        + signs["bedding or base layers"] * base
                        + signs["every other solid thing"] * (new + stays)
                        + signs["any space the documents leave unfilled"] * left - stone)
            worked = (haul["pipe zone"] * zone + haul["structures"] * (new + base)
                      + haul["new surface layers"] * layers + haul["unfilled"] * left
                      + haul["left in place inside those"] * inside
                      + haul["buried things"] * out + haul["old pavement surface"] * old
                      + haul["`granular`"] * stone)
            self.assertEqual(hole - stays - inside - out - old - put_back, worked)

    def test_stone_round_a_structure_takes_the_room_of_soil(self):
        chamber, bed, hole, stone, a, b, c, d, back, e, f, g, haul = find(
            self, r"a chamber of " + NUM + r" m3 stands on a bed of " + NUM + r" m3, in a hole of " + NUM + r" m3, with " + NUM +
            r" m3 of drainage stone round it\. The backfill is " + NUM + r" − " + NUM + r" − " + NUM + r" − " + NUM + r" = " +
            NUM + r" m3\. The haul in bank is " + NUM + r" \+ " + NUM + r" \+ " + NUM + r" = " + NUM + r" m3", HAUL)
        self.assertEqual((a, b, c, d, e, f, g), (hole, chamber, bed, stone, chamber, bed, stone))
        self.assertEqual(D(hole) - D(chamber) - D(bed) - D(stone), D(back))
        self.assertEqual(D(hole) - D(back), D(haul))  # What isn't put back leaves.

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
        result = score(runs)  # subtotals are never compared
        self.assertEqual((result["same"], result["pass"], result["for_a_person"]), (True, True, ["item_5/fill"]))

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
        order = find(self, r"At any other end the edge distance is the first of these: ([^.]+)\.", PARTS).split("; ")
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

    def test_long_pit_worked_line(self):
        long, wide, bottom, *levels, total, ground, depth = find(
            self, r"a wall's pit is " + NUM + r" × " + NUM + r" m at the bottom, at " + NUM + r", with sides 1 to 1\. "
            r"The nearest levels to its corners are " + NUM + r" and " + NUM + r" in front and " + NUM + r" and " + NUM
            + r" behind, so the ground is " + NUM + r" ÷ 4 = " + NUM + r" and D is " + NUM + r" m\.", TEXT)
        self.assertEqual(sum(map(D, levels)), D(total))
        self.assertEqual(D(total) / 4, D(ground))
        self.assertEqual(D(ground) - D(bottom), D(depth))
        long, wide, depth = D(long), D(wide), D(depth)
        areas = [(long + n * depth) * (wide + n * depth) for n in (0, 1, 2)]
        shown = find(self, r"The pit is 2\.00 ÷ 6 × \(53\.56 \+ 4 × 22\.6 × 4\.6 \+ 24\.6 × 6\.6\) = " + NUM + " m3", TEXT)
        self.assertEqual(four(depth / 6 * (areas[0] + 4 * areas[1] + areas[2])), shown)

    def test_fill_above_a_long_pit_worked_line(self):
        wide, long, level, one, two, a, b, high, shown = find(
            self, r"the hole reaches " + NUM + r" m behind a wall " + NUM + r" m long at level " + NUM + r", and the fill "
            r"there is drawn up to " + NUM + r" at one end and " + NUM + r" at the other: " + NUM + r" × " + NUM + r" × "
            + NUM + r" = " + NUM + r" m3 is added", TEXT)
        self.assertEqual((a, b), (wide, long))
        self.assertEqual((D(one) + D(two)) / 2 - D(level), D(high))
        self.assertEqual(four(D(wide) * D(long) * D(high)), shown)

    def test_fill_above_a_pit_that_turns_a_corner(self):
        one, two, wide, high, total = find(
            self, r"with outside faces " + NUM + r" m and " + NUM + r" m long, the hole reaching " + NUM + r" m past them "
            r"and the fill drawn " + NUM + r" m above the dig's level, that side adds [^=]+= " + NUM + " m3", TEXT)
        # The outside square, wide x wide, is left at the dig's level.
        self.assertEqual(four(D(wide) * (D(one) + D(two)) * D(high)), total)

    def test_fill_below_the_level_of_a_sloped_pit(self):
        low, narrow, wide, level, a, b, long, high, total = find(
            self, r"the fill is drawn down to " + NUM + r", where the sloped hole is " + NUM + r" m wide, and it is " + NUM
            + r" m wide at " + NUM + r": \(" + NUM + r" \+ " + NUM + r"\) ÷ 2 × " + NUM + r" × " + NUM + r" = " + NUM
            + " m3 comes off", TEXT)
        low, narrow, wide, level, long, high = map(D, (low, narrow, wide, level, long, high))
        self.assertEqual((D(a), D(b), high), (narrow, wide, level - low))
        self.assertEqual(wide - narrow, high * D(str(PARAMS["slope_h_per_v"])))
        # The space really left empty, by thin level slices of the sloped hole.
        slices = 1000
        empty = sum((narrow + (wide - narrow) * (2 * k + 1) / (2 * slices)) * high / slices for k in range(slices)) * long
        self.assertEqual(four(empty), total)
        self.assertGreater(wide * long * high, empty)

    def test_patch_over_a_trench_worked_line(self):
        wide, long, asphalt, base, area, stone, off = find(
            self, r"a trench " + NUM + r" m wide with upright sides runs " + NUM + r" m under a lane, and the job's new "
            r"pavement is " + NUM + r" m of asphalt on " + NUM + r" m of base\. The patch is [^=]+= " + NUM
            + r" m2, its base is [^=]+= " + NUM + r" m3, and [^=]+= " + NUM + " m3 comes off the backfill", TEXT)
        wide, long, asphalt, base = map(D, (wide, long, asphalt, base))
        cutback = D(str(PARAMS["cutback_m"]))
        self.assertEqual(four((wide + 2 * cutback) * long), area)
        self.assertEqual(four(wide * long * base), stone)
        self.assertEqual(four(wide * long * (asphalt + base)), off)

    def test_layer_laid_flat_worked_line(self):
        long, wide, deep, shown = find(
            self, r"an apron " + NUM + r" × " + NUM + r" m, its underside " + NUM + r" m down, is [^=]+= " + NUM + " m3", TEXT)
        self.assertEqual(four(D(long) * D(wide) * D(deep)), shown)
        self.assertIn("The dig for a layer laid flat in the ground, such as a riprap apron, a loose paver or a walk, is here (rule 5).",
                      HOW["excavation_bulk"])

    def test_holes_for_posts_worked_line(self):
        count, across, deep, dug, loose = find(
            self, NUM + r" sign posts stand in round footings " + NUM + r" m across and " + NUM + r" m deep, with their tops at "
            r"the ground\. The holes are [^=]+= " + NUM + r" m3, and so is the concrete\. The haul is [^=]+= " + NUM
            + " m3 loose", TEXT)
        volume = D(count) * trench_area(D(across)) * D(deep)
        self.assertGreater(D(deep), D(across))
        self.assertEqual(four(volume), dug)
        self.assertEqual(four(volume * (1 + D(str(PARAMS["swell"])))), loose)
        self.assertIn("The hole for a post footing deeper than its longer side or its diameter is the footing's own "
                      "outline, with no working room or bedding, and no forms below the ground, except "
                      "where a form, tube or fill goes round it (rule 5).", HOW["excavation_structure"])

    def test_the_surface_is_counted_once_worked_line(self):
        wide, pit, over, strip, lost, long, adds = find(
            self, r"a trench with upright walls, " + NUM + r" m wide, ends at an upright pit " + NUM + r" m square, all under "
            r"asphalt\. The patch over the pit is [^=]+= " + NUM + r" m2\. The strip is " + NUM + r" m wide and starts at the side "
            r"of the pit, so its first " + NUM + r" m is in the pit's patch already\. A trench " + NUM + r" m long adds [^=]+= "
            + NUM + " m2", TEXT)
        wide, pit, long = map(D, (wide, pit, long))
        cut = D(str(PARAMS["cutback_m"]))
        self.assertEqual((wide + 2 * cut, cut), (D(strip), D(lost)))
        self.assertEqual(four((pit + 2 * cut) ** 2), over)
        # The ground covered, counted on a 50 mm grid: the pit's patch centred on 0, the strip from the pit's side.
        step, half = D("0.05"), (pit / 2 + cut)
        cells = set()
        for x0, x1, y in ((-half, half, half), (pit / 2, pit / 2 + long, wide / 2 + cut)):
            cells |= {(a, b) for a in range(int(x0 / step), int(x1 / step)) for b in range(int(-y / step), int(y / step))}
        self.assertEqual(four(len(cells) * step * step), four(D(over) + D(adds)))

    def test_a_bar_round_an_outline_worked_line(self):
        bars, a, b, cover, lap, ring, laps, total = find(
            self, NUM + r" bars run round a slab " + NUM + r" × " + NUM + r" m with " + NUM + r" m cover and a lap of " + NUM
            + r" m\. L = [^=]+= " + NUM + r" m, and ceil\([^)]+\) = " + NUM + r" laps, so the bars are [^=]+= " + NUM + " m", TEXT)
        bars, a, b, cover, lap, ring = map(D, (bars, a, b, cover, lap, ring))
        self.assertEqual(2 * (a + b) - 8 * cover, ring)
        # The fewest 12 m bars that close the ring, each lapped on to the next.
        need = next(n for n in range(1, 99) if n * (12 - lap) >= ring)
        self.assertEqual(need, int(laps))
        self.assertEqual(bars * (ring + need * lap), D(total))

    def test_closed_ties_worked_line(self):
        ties, a, b, cover, total = find(
            self, NUM + r" ties in a column " + NUM + r" × " + NUM + r" m with " + NUM + r" m cover are [^=]+= " + NUM + " m", TEXT)
        self.assertEqual(int(ties) * 2 * (D(a) + D(b) - 4 * D(cover)), D(total))

    def test_environmental_and_turned_up_edges(self):
        for words in ("use the log nearest to the dig on plan, and compare levels where it gives them, else depths below the existing ground.",
                      "Every line with such a dig has its own row, unless another line names dewatering or environmental "
                      "controls, but a hole for a post (rule 5) never brings one in."):
            self.assertIn(words, HOW["environmental"])
        self.assertIn("An edge turned up counts only where a drawing shows it turned up; words alone add nothing, and the sum "
                      "names them.", HOW["geotextile"])

    def test_a_coat_below_grade_worked_line(self):
        around, high, down, coat = find(
            self, r"walls " + NUM + r" m round and " + NUM + r" m high stand on a base slab, with a roof slab over them flush with "
            r"their outside\. The base slab's top is " + NUM + r" m below grade, and the roof's top is at grade\. The coat is "
            r"[^=]+= " + NUM + " m2", TEXT)
        self.assertGreater(D(down), D(high))
        self.assertEqual(four(D(around) * D(down)), coat)
        self.assertIn("On a wall, rule 13.5 says how far up and down.", HOW["coating_concrete"])

    def test_silent_needs_no_detail_and_no_words(self):
        steps = numbered(WALLS, "  1. ")
        self.assertIn("No detail draws the dig's sides, and the words say nothing", steps[2])
        self.assertIn("draws them upright, with or without words, so it is step 1", flat(WALLS))

    def test_a_patch_goes_with_its_dig(self):
        self.assertIn("and cutting out and putting back the pavement over its dig.", flat(LINES))
        self.assertIn("names the patch over another line's dig only where its words or its clause name the patch, the "
                      "trench, or the road that is cut.", flat(LINES))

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
        self.assertIn("runs across the full thickness of every new wall it meets, unless a joint is drawn and labelled there.",
                      HOW["concrete_slab"])
        self.assertIn("gives way to the new slabs it meets", HOW["concrete_wall"])
        self.assertIn("with one exception: a slab on the ground, such as a walk, an apron or a ground floor, stops at the near "
                      "face of a wall that carries on both above and below it, and that wall keeps the space. At any other slab, "
                      "a wall below stops", steps[1])
        self.assertIn("A slab on the ground stops at the face of a wall that carries on above and below it.", HOW["concrete_slab"])
        self.assertIn("But a wall that carries on above and below a slab on the ground keeps its space, and that slab stops at its "
                      "face.", HOW["concrete_wall"])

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
            "A bar that closes on itself gets ceil(L / (12 - lap)) laps, and a closed tie, stirrup or hoop none (rule 13.5).",
            "Mesh: area of the slab or face it is drawn in, with no edge cover off, less openings over 1 m2, x mass per m2 "
            "of the mesh style, laps as drawn and none added where none are drawn.",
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
            "Section perimeter x length, plus both faces of plates, for every face the documents require to be coated, a "
            "specification clause counting by rule 13.3's test.",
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
        "use the sizes for the work, as if no payment limit were printed",
        "those unit-price lines say `limits: payment`, and every other row worked from the size of a dig, parts and support "
        "included, says `limits: work`, after any `ground:` tag.",
        "Where the slope of a side changes part way up, for a trench or a pit, split the dig at that level, and any surface "
        "layer or shared ground that crosses it. Work each part alone, from its own bottom and top.",
        "its quantity is, for fittings and other things counted by `each`, the count × the weight printed for one. Anything else "
        "is the volume in place",
        "A counted thing with no printed weight is the same, but its sum gives the count, then `not measured: weight not given`.",
        "existing concrete is shown straight below, the bedding is 0",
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
        "each cut has two ends, and each end left in the ground that nothing new is joined to is 1 cap.",
        "a pin or stake driven into soil or asphalt.", "a grating or grate of any size with its frame,",
        "The scheduled or printed length, even for a bar that meets an opening.",
        "the longer runs through and the shorter stops at its face, for upright bars and for the bars that tie the walls to a "
        "base.", "The end that stops has no cover of its own: bars along the wall run to the face there, and for the count the "
        "edge distance is a printed distance to the first bar, or else half the spacing. At any other end", "wall, abutment, wing wall, upstand and curb are `concrete_wall`",
        "These steps are also for any other new cast-in-place concrete whose name is not in the list of codes.",
        "is measured to its drawn edge, scaled if no size is printed (kind 5).",
        "A missing dimension is never a reason to leave it out.",
        "The dig goes out at least that far, and soil drawn over it inside the dig, up to the underside of any imported topsoil, is "
        "`fill`.", "If no view of it gives a scale, its work is unresolved.",
        "But nothing comes off a face for a pipe, duct, fitting or bar that meets it or goes through it, unless that one thing "
        "covers over 1 m2 of the face.",
        "the coat runs to that limit, over the edge of any slab or roof flush with the wall's face.",
        "Ground cut away past the bulk dig's own surface so that a wall, beam or other member fits is a pit with its own row, "
        "`excavation_structure`, even where the words call it trimming.",
        "Where a section draws soil straight against the member, the member's faces are the sides of that pit: no working room "
        "there, and no forms. Trimming a floor or a slope to its drawn surface has no row.",
        "Where two new cast-in-place members meet, neither has forms on the part that touches, unless the documents show or ask "
        "for an upright joint there with no board in it.",
        "Then that part is formed once, on the line that comes first on the form.",
        "An edge beside a gap left open, or filled only with sealant, needs forms, however narrow the gap.",
        "has no lap, and no hook unless its size is printed.",
        "With no size at all it goes with that thing, whose sum names it. With any size it is `removal_concrete`.",
        "The same goes for such a layer on a piece measured by weight.",
        "With no limit it is the wall's own height. Either way it stops at the top of the footing or base slab under the wall, "
        "unless the words name that as well.",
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
        "FreeBid choice: the wedge of earth left where sloped walls overlap is counted twice, which errs on the safe "
        "side. The same",
        "Patches, and areas of grass or topsoil put back, never overlap. Draw the outline of each patch or top on the "
        "plan, at pits, branches and crossings too, and measure the ground they cover together.",
        "At a bend its area is its width × the length along the centre line, with nothing added for the corner.",
        "Only the 2 percent test between two measurements uses the recorded 4-decimal figures (rule 9).",
        "Measure t down from the level the dig starts from.",
        "rounded **up** to a whole load", "Loose volume = bank × (1 + swell).",
        "The dig that keeps the shared ground also has the backfill in it.",
        "all the backfill becomes imported fill",
        "On the standard list it moves from `backfill` to `imported_fill`.",
        "Inside it, where the bulk dig's bottom is at or below",
        "or for a run the drawn side slope where the spot is on the slope.",
        "Where only some of the soil cannot go back, such as one layer, none of the soil of a dig that meets it goes back. "
        "Topsoil is not such a layer: rule 3 covers it. A dig meets the layer unless the first of these that there is shows "
        "none of it between the level the dig starts from and its bottom: a section of that dig; the borehole or test pit log "
        "nearest to it on plan. Compare levels where the log gives them, and depths below the existing ground where it does not.",
        "unless it is only dug and filled back: nothing goes into it, nothing but soil comes out of it, and that soil can go "
        "back.",
        "and is deeper than its longer side or its diameter, is cast straight against the ground.",
        "It has no working room, default bedding or support, and no forms below the ground. Rule 4 does not apply to it.",
        "so nothing is filled back, and all of the footing in the hole is hauled, with any layer drawn under it, even when "
        "they are not over 0.05 m3.",
        "A form, tube or fill round it below the ground makes it an ordinary pit, whether the documents draw it or only "
        "name it.",
        "It is named by one label, note, schedule row or clause about that footing or that kind of footing.",
        "A clause on formwork in general, or for all concrete or all footings, names none.",
        "Where nothing says how far down it goes, it goes to the underside.",
        "Where it stops part way down, the pit stops there too, with no bedding at that level, and the walls and support go by "
        "the pit's own depth.",
        "Below it, the footing stands in a hole of its own outline, as above, with no forms.",
        "The pit and that hole are one dig: all of the footing in it, with any layer drawn under it, comes off the fill "
        "and is hauled, even when it is not over 0.05 m3.",
        "If the documents also say that the same part of the footing is cast against the ground, it is, and that is a finding "
        "for a person.",
        "Below it, the width is the mean of the hole's widths on that side at the drawn top and at the dig's level, so that "
        "no ground outside a sloped hole is counted.",
        "The longer arm keeps the square at a corner; if they are equal, the one on the earlier line or with the first name.",
        "Where the bottom of a pit is over 5 m long and not round,",
        "and where a pipe runs out of a bank to an open end, at the ground.",
        "A detail that draws the layer ending in line with the base, or a set way past it, has drawn its size: the rest of the "
        "bottom is filled back.",
        "take nothing off the other for it. Only the dig with no size is unresolved. Name it in the other's sum.",
        "that is where the pipe goes into the piece, not the far end of it.",
        "But an old post footing of the shape in **Holes for posts**, below, comes out in its own outline: no ground round it is "
        "dug, so it has no digging row, and its space is filled. Rule 7 takes its space off the haul, even one not over 0.05 m3.",
        "The edges of cast-in-place concrete laid this way, such as a walk, still need forms (rule 13.5), because the neat "
        "outline only leaves a little digging out of the sum.",
        "Where two pieces join, the cut between them is upright. Every other side stands or slopes by rule 4. The whole pit is "
        "one piece there, so one crossing anywhere makes all those sides vertical. The depth test takes each piece's own D, and "
        "support is counted along its sides that are not cuts.",
        "Where they are on two lines, the shared area stays with the dig that the order in **Other digs that overlap**, below, "
        "puts first: a new pit before a new trench.",
        "the depth to the underside of it and of any bed drawn under it,",
        # Walls
        "Only the things in that list count: not a fence, sign, tree, curb or walk, nor a pipe, duct or cable left in the "
        "ground out of use.",
        "A wall or support drawn only as an option, or as one choice beside a slope, belongs to step 2, even if a "
        "detail draws it.",
        "\"As required to meet the safety regulations\" does: \"as required\" wins.",
        # Lines, codes and counts
        "is supporting work of the thing the dig is for, even where another line names the digging.",
        "less openings over 1 m2, and no edge cover comes off.",
        "joint filler, sealant, saw cuts, curing and tack coat have no row. The sum of that slab, wall or paving names them.",
        "A hole broken or cored in an existing structure only to bring in a pipe, duct or cable, and made good round it, is "
        "one `open` row instead.",
        "Support, pavement or any other part that is needed only if a depth not given turns out large enough has no row. The "
        "sum of the digging names it.",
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
        "If a density is needed and the documents give none, or only a range, the line is unresolved",
        "the depth test takes the whole depth, and the walls are a safe slope only if every part is, leaving out an upright "
        "part at the bottom no more than 1.2 m high, which the regulation allows ([s. 166(1)(b)][ns]).",
        "A pile shown carrying on above the concrete is in it for the concrete's own depth there.",
        "The sum says `support required` for step 1's support.",
        "Support by any of the steps above, other than required sheet piling, is `trench_support`",
        "The tool refuses such a run, so work its digging by the formulas.",
        "Where they leave the need or the kind open, rule 4 decides;",
        "or open water), the walls are `vertical`.",
    )

    def test_each_choice_is_still_made_the_same_way(self):
        text = flat(TEXT)
        for words in self.CHOICES:
            with self.subTest(words=words):
                self.assertEqual(text.count(words), 1)


NAMES = {part["code"]: part["words"] for part in json.loads((ROOT / "rules/lump_sum_parts.json").read_text(encoding="utf-8"))["parts"]}


class WhatTheRehearsalsSettled(unittest.TestCase):
    """Every deciding sentence added after the made-up jobs, whole, so that none can be turned round or cut short unseen.

    The sums in their worked lines are worked again in the tests above.
    """

    RULES = (
        "**A long pit.** Where the bottom of a pit is over 5 m long and not round, such as under a wall or a "
        "building, one level at its centre would miss the slope of the ground.",
        "Work it like this instead, with the tag `ground: corner levels`:",
        "Cut the bottom into rectangles, only where its underside steps and where it turns a corner.",
        "The ground level of each piece is the mean of the levels at its four bottom corners.",
        "A corner takes the first of these: a surface file, read there; the nearest existing spot level printed on "
        "the sheet, by straight line, the higher if two are equally near; then sources 6, 4, 7 and 8.",
        "A1, Am and A2 (rule 5) follow from that. Ground that two sloped pieces share at an inside corner is dug once.",
        "**Drawn, with no printed size.** A layer or part drawn past another one, such as gravel carried out past "
        "the back of a wall, is measured to its drawn edge, scaled if no size is printed (kind 5).",
        "**Cover that is cut down to fit.** In three places the cover stops lower, so the run is not refused: inside "
        "a bulk dig (rule 2), at the level the trench starts from; under new surface layers, at the underside of the "
        "layers over the pipe's centre line; and where a pipe runs out of a bank to an open end, at the ground.",
        "The new pavement, its base and imported topsoil come off the backfill, each by the volume of it that lies "
        "inside the hole.",
        "That holds even where a clause says to fill the hole to the ground beside it: the clause says what the fill "
        "is, and the layer drawn there is still laid.",
        "**Fill drawn above or below the level of a long pit** (rule 2).",
        "Behind a wall the fill may be drawn higher than that level, and in front of it lower.",
        "Take each side of the wall alone: a width × the length × the height between the drawn top of the fill and "
        "the dig's level.",
        "The drawn top is the mean of its levels at the two ends.",
        "Above the level, the width is that of the hole on that side at the dig's level.",
        "Any layer or drainage stone drawn there comes off the width.",
        "A side above the level adds to the backfill, and a side below it takes off.",
        "Rule 7 takes the same amounts off the haul, or adds them.",
        "The drawn top of the fill is the underside of any new surface layer drawn there, such as imported topsoil "
        "or the gravel of a walk.",
        "That layer is then not taken off a second time.",
        "The length is the length of the wall's own face on that side.",
        "Work each piece of the pit alone.",
        "The square outside a corner and the ground past the ends of the wall are left at the dig's level.",
        "Ground that two pieces share, as on the inside of a corner, is counted once.",
        "Leave out space that lies inside another hole, below the level that hole is dug from: its own fill has it "
        "already.",
        "A detail made for that dig which draws its sides upright gives `vertical`, and one which draws them sloped "
        "gives `sloped`.",
        "A note that leaves the method to the contractor does not undo what that detail draws.",
        "Look at every section and detail of the dig before using step 3.",
        "A trench detail whose sides go straight up past the pipe draws them upright, with or without words, so it "
        "is step 1.",
        "For step 1 the sum names the detail or the clause, such as `walls vertical, drawn in 2/C-5`.",
        "Pavement is cut only where a dig's own top outline, before the cutback, lies at least partly on it. Try the "
        "top outline of every dig, the small holes for new and old posts too, against each edge of pavement that "
        "stays, and split a run where that changes. A dig that only touches the pavement's edge, or comes near it, "
        "has no patch.",
        "Inside the bulk dig's plan outline, a pit or trench that fits there (below) starts at the bottom of the bulk "
        "dig at that spot.",
        "Split a run where it crosses the edge of the bulk dig, and where the test for a run, next, changes. A pit is "
        "one piece. It starts at the bottom of the bulk dig only if the whole pit, sloped sides included, then lies "
        "inside that bottom. A piece of a run starts there only if its whole top width, worked from there, lies "
        "inside the bulk dig's plan outline. Any other pit or piece that reaches into the bulk dig is worked from the "
        "existing ground, and the bulk dig keeps the ground they share (rule 5).",
        "A layer above that level, in the cutback beyond the hole, or in ground that a bulk dig keeps (rule 5), takes "
        "nothing off.",
        "It is a bulk dig like any other in rules 2, 5 and 7, and inside another bulk dig it starts at the bottom of "
        "that one. A patch over a dig, and topsoil or grass put back over one, are not such layers: rule 3 covers "
        "them. Nothing lies under the layer but what is drawn.",
        "the new things the dig was made for: the pipe zone with its pipe, structures over 0.05 m3 each, the layers "
        "under any structure, even a smaller one, and new surface layers (rule 3);",
        "**What a patch is made of.** Use the layers the documents give for the patch or for the road it is in.",
        "If they give none, the job's own new pavement is the general figure (rule 2A): its asphalt or concrete over "
        "the whole patch, and its base layers only inside the hole.",
        "The part of them in the hole comes off the backfill (rule 3).",
        "If the job has no new pavement either, the thickness is not given.",
        "**The surface is counted once.** Patches, and areas of grass or topsoil put back, never overlap.",
        "A strip along a run ends where its trench length ends.",
        "Where the size or depth of one dig is not given, take nothing off the other for it.",
        "At a flared end section or another end piece, that is where the pipe goes into the piece, not the far end "
        "of it.",
        "**Holes for posts.** A concrete footing that only holds a fence, rail, gate, bollard, sign or pole, and is "
        "deeper than its longer side or its diameter, is cast straight against the ground.",
        "Its hole is the footing's own outline, with the sides straight up, down to its underside.",
        "Only the footing goes in the hole, so nothing is filled back, and all of the footing in the hole is "
        "hauled, with any layer drawn under it, even when they are not over 0.05 m3.",
        "Where its top is below the ground, the hole goes on up at the same size and is filled above it.",
        "A layer drawn under the footing makes the hole that much deeper.",
        "Everything else is as for a pit:",
        "`excavation_structure`, the level it starts from, the cutback round it, and ground shared with another dig.",
        "**A layer laid flat in the ground** with no structure on it, such as a riprap apron, a loose paver or a "
        "walk, is not a structure and has no pit.",
        "Its dig is the layer's own outline × the depth to the underside of it and of any bed drawn under it, with "
        "the sides straight up and no working room, and is `excavation_bulk`.",
        "Leave out digs with no size given too.",
        "A dig with no size makes the haul of its own line unresolved, unless it is only dug and filled back: "
        "nothing goes into it, nothing but soil comes out of it, and that soil can go back.",
        "**Supporting work** is work that is there only so a thing can be built or taken out: its digging, support, "
        "bedding, fill, haul, forming, reinforcing and fixings, and cutting out and putting back the pavement over "
        "its dig.",
        "A line for paving, for gravel or for removing pavement names the patch over another line's dig only where "
        "its words or its clause name the patch, the trench, or the road that is cut.",
        "Otherwise the patch, with its `removal_pavement`, `granular` and paving, is supporting work of the thing "
        "the dig is for, even where another line names the digging.",
        "An accessory is joined to one thing, and only holds, covers, closes, connects or works that one thing, or "
        "only marks, protects or decorates it and has no use apart from it: a manhole's base, barrels, frame and "
        "cover; a valve's box or actuator; a sign's post; a platform's safety chain; a pin or stake driven into soil "
        "or asphalt.",
        "**Small work that goes with a slab, wall or paving**: joint filler, sealant, saw cuts, curing and tack coat "
        "have no row.",
        "At any other slab, a wall below stops at the slab's underside and a wall above starts at its top, whether "
        "or not the wall carries on past the slab.",
        "Where two walls meet at a corner, the longer runs through and the shorter stops at its face, for upright "
        "bars and for the bars that tie the walls to a base.",
        "If they are equal, the one with the first name runs through, or with no names the upper one on the plan.",
        "**Length of a bar.** The scheduled or printed length, even for a bar that meets an opening.",
        "**A bar that runs right round an outline** and closes on itself, such as the edge bars of a slab, with no "
        "length, lap or hook drawn.",
        "L is the outline of the concrete moved in by the cover, the same for every bar of the set.",
        "It takes ceil(L ÷ (12 − lap)) laps.",
        "**A closed tie, stirrup or hoop** has no lap, and no hook unless its size is printed.",
        "Its length is the outline of the concrete moved in by the cover.",
        "Where an old pipe that runs on both ways is cut and the documents ask for caps but give no number, each cut "
        "has two ends, and each end left in the ground that nothing new is joined to is 1 cap.",
        "**Welded wire mesh**: kg = its area × the mass per m2 of the mesh, worked from its wire sizes and spacing, "
        "or from the maker's table where no wire size is given.",
        "Its area is that of the slab or face it is drawn in, less openings over 1 m2, and no edge cover comes off.",
        "a rail, handrail or guardrail with its posts, a grating or grate of any size with its frame, a ladder, "
        "stair, ramp, walkway or platform;",
        "*How far on a wall.* Where the words coat a wall up or down to a limit, such as \"below grade\", the coat "
        "runs to that limit, over the edge of any slab or roof flush with the wall's face.",
        "A concrete footing or base that only holds one thing taken out follows the rule for a holding block, above.",
        "part of it is not drawn, a level or size it needs is not given, or it depends on another part that is "
        "unresolved (for example fill or surplus haul that needs an excavation depth that is not given).",
    )
    CODES = (
        ("removal_concrete",
         "nor a hole broken or cored only to bring in a pipe, duct or cable (open)"),
        ("environmental",
         "For that last test, use the log nearest to the dig on plan, and "
         "compare levels where it gives them, else depths below the existing ground."),
        ("removal_pavement",
         "Ground under two patches is counted once (rule 5)."),
        ("granular",
         "Includes the pipe zone less its pipe (rule 3) and the layer under a structure, default or drawn, over the "
         "whole bottom of the dig unless its own size is drawn or printed (rule 5)."),
        ("geotextile",
         "Laps are not counted; they belong in the order waste."),
        ("concrete_wall",
         "A wall runs from the top of its footing to its top, and gives way to the new slabs it meets: below, it "
         "stops at the slab's underside; above, it starts at the slab's top."),
        ("formwork",
         "The edges of cast-in-place concrete laid flat in the ground, such as a walk, are formed (rule 5)."),
        ("formwork",
         "Nothing comes off a face for a pipe, duct, fitting or bar that covers 1 m2 of it or less."),
        ("steel",
         "Steel and aluminium other than bearing piles: members, plates, rails, gratings and grates, ladders, "
         "stairs, platforms"),
        ("paving_asphalt",
         "Patches take the cutback of rule 5, and the same area as the removal."),
        ("paving_asphalt",
         "Ground under two patches is counted once."),
        ("topsoil_seeding",
         "Plan area restored, ground under two digs counted once: to the limit drawn or printed, else the top of the "
         "dig, less pavement put back and anything else over 1 m2 standing at the surface (MEASURING.md rule 13.5)."),
    )

    def test_each_rule_stands_whole(self):
        text = flat(TEXT)
        for words in self.RULES:
            with self.subTest(words=words[:60]):
                self.assertEqual(text.count(words), 1)

    def test_each_code_says_the_same(self):
        for code, words in self.CODES:
            with self.subTest(code=code, words=words[:60]):
                self.assertIn(words, HOW[code] + " " + NAMES[code])


class NineMoreChoices(unittest.TestCase):
    """Each deciding sentence stands once, in the rule that uses it. The cases are in the examples file."""

    SENTENCES = (
        (PARTS, "Old concrete that stays keeps its space: what lies inside a new member's drawn size "
                "comes off by the 0.05 m3 limit above."),
        (PARTS, "New cast-in-place concrete that only thickens, lengthens or encases an old member takes "
                "the code for that kind of member."),
        (PARTS, "one higher than both its plan sizes, or clear of the ground, is a `concrete_frame`; any other is a "
                "`concrete_footing`."),
        (PARTS, "Any other takes the code of the member it is drawn as, even where it sits in an old one, "
                "or with no name the code by **The code for that concrete**, below, with the old one as the other thing. "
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
        (PARTS, "A repair that goes right through runs between two opposite faces and counts on one of them, the one "
                "with the larger repaired area. Where a strip along any edge of a wall, or its end, is taken off "
                "through its thickness, those two are its side faces, never that edge or end."),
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


class SevenMoreChoices(unittest.TestCase):
    """Each deciding sentence stands whole, and its sum is worked again."""

    RULES = (
        "A view may draw a structure with an inner and an outer line, and print a size that does not say which one it is.",
        "It is the line that its dimension line ends on.",
        "A label is different: its leader points at the thing and not at a face, so it does not show this, even where its "
        "arrow ends on one of the two lines.",
        "If no dimension line shows it, scale both lines, on any view that has a scale and where the two can be told apart, "
        "and take the one that the whole size is nearer to.",
        "If there is no such view, take the outer line, and that is a finding for a person.",
        "**A PDF is a sheet**, however it is read.",
        "Two lines that look like one on the page may come apart when it is enlarged, or in the line data inside the file.",
        "It shows how many lines there are and where a dimension line ends, and a size scaled from it is kind 5.",
        "That is still the drawing.",
        "Two lines so thick that they overlap are still two.",
        "What is on a hidden layer, or lies wholly under a patch that covers it, is not drawn.",
        "On a scanned sheet there is only the picture.",
        "The size of the other line then has its own place in the order: worked from a printed wall thickness, or else scaled.",
        "A cable laid straight in the ground, not in a tube, has neither default.",
        "Its zone has only the layers that the documents draw or print: one drawn only under the cable stops at its "
        "underside, and the cable does not come off it.",
        "With none drawn, there is no pipe zone and no bedding, its dig goes to its underside, and the hole is filled round "
        "it.",
        "part-width pavement, buried things, shared ground, several tubes or a cable with no tube.",
        "A surface that has to be put back over the hole and that nothing names (rule 13.5) is such a layer.",
        "FreeBid choice: both defaults come from a guide for pipe.",
        "But a part of a side that every choice draws the same way is not a choice: it stands as drawn, and step 2 settles "
        "only the rest.",
        "Where the drawn part is upright and at the bottom, the slope and the crossing test start from its top.",
        "If the rest comes out vertical, the whole side is vertical.",
        "A thing in the bottom of the dig on plan does not count, because upright walls would meet it too.",
        "It is in the bottom if it reaches 0.10 m or more inside the bottom outline, whether or not it goes right across.",
        "For a pit, the thing then does not count at all.",
        "For a run, it does not count along the stretch where it stays inside the top edge, if it is in the bottom anywhere "
        "on that stretch.",
        "A thing that reaches in less than 0.10 m counts as if it were outside.",
        "But where this job digs a pit there, at least as deep as the trench, and the edge of its bottom is farther out, it "
        "is the distance from the structure's centre to that edge.",
        "A pit whose size or depth is not given changes nothing here;",
        "A material's name belongs to a mark only where the words stand inside its outline, their leader or arrow ends in "
        "it, or a legend, note or clause ties the name to that mark or that place.",
        "The same mark then has that name on every sheet, unless a sheet gives it another.",
        "Words that only stand near an outline name nothing in it.",
        "A surface with no name is not taken as pavement (rule 5), grass or anything else.",
        "Where the surface has to be put back and nothing names it (**Symbols**, above), it fits no code yet: it goes in "
        "`<line key>/open` (13.3), and no surface code has a row for it.",
        "But if every surface it could be has the same code, use that code.",
        "That is for a row with nothing else in it.",
        "Where another dig in the same row needs the part anyway, the row is unresolved: that dig gives the subtotal, and "
        "the sum names the one whose depth is not given.",
    )

    def test_each_deciding_sentence_stands_once(self):
        text = flat(TEXT)
        for words in self.RULES:
            with self.subTest(words=words):
                self.assertEqual(text.count(words), 1)

    def test_the_standard_list_names_the_same_runs(self):
        """The runs that a trench() output doesn't settle are the same in the rules and in the standard list."""
        about = json.loads((ROOT / "rules" / "standard_items.json").read_text(encoding="utf-8"))["about"]
        runs = ("new surface layers, part-width pavement, buried things, shared ground, several tubes{} a cable with no tube")
        self.assertIn(runs.format(" or"), flat(TEXT))
        self.assertIn("for a run with " + runs.format(",") + " or support the documents require, start from it", about)

    def test_a_size_that_names_no_face(self):
        printed, again, inner, outer, inside, wall, a, b, outside, label, too = find(
            self, r"a box is printed " + NUM + r" × " + NUM + r" m, and its lines scale to " + NUM + r" m and " + NUM +
            r" m\. So " + NUM + r" m is the inside\. With walls printed " + NUM + r" m thick, the outside is " + NUM +
            r" \+ 2 × " + NUM + r" = " + NUM + r" m\. The same holds if " + NUM + r" × " + NUM +
            r" m stands in a label, whichever line its leader ends on", SIZES)
        self.assertEqual((label, too), (printed, printed))
        self.assertLess(abs(D(printed) - D(inner)), abs(D(printed) - D(outer)))
        self.assertLess(D(inner), D(outer))
        self.assertEqual((again, inside, a, b), (printed, printed, printed, wall))
        self.assertEqual(D(printed) + 2 * D(wall), D(outside))

    def test_a_pit_drawn_upright_at_the_bottom(self):
        side, depth, low, slope, part, rest, total = find(
            self, r"a pit " + NUM + r" m square and " + NUM + r" m deep is drawn upright for the lowest " + NUM +
            r" m, with a slope of " + NUM + r" or timber bracing above that, and nothing is near it\. It is [^=]+ = " + NUM +
            r" m3, and above that [^=]+ = " + NUM + r" m3, so " + NUM + r" m3, with no support", WALLS)
        side, depth, low, slope = map(D, (side, depth, low, slope))
        height = depth - low
        # Thin slices, each at its own middle, against the printed sum.
        n = 2000
        slices = sum((side + 2 * slope * height * (2 * k + 1) / (2 * n)) ** 2 for k in range(n)) * height / n
        self.assertEqual(four(side * side * low), part)
        self.assertLess(abs(slices - D(rest)), D("0.001"))
        self.assertEqual(D(part) + D(rest), D(total))
        self.assertGreater(depth, D(PARAMS["support_depth_m"]))
        self.assertLessEqual(low, D("1.2"))
        self.assertGreaterEqual(slope, 1)

    def test_a_cable_with_nothing_drawn_round_it(self):
        across, down, width, length, hole, cable, limit, filled = find(
            self, r"a cable " + NUM + r" m across, its underside " + NUM + r" m down, lies alone in a trench " + NUM +
            r" m wide with upright sides, " + NUM + r" m long\. The hole is [^=]+ = " + NUM + r" m3\. The cable is [^=]+ = "
            + NUM + r" m3, not over " + NUM + r" m3, so all " + NUM + r" m3 is filled back and nothing is hauled", ZONE)
        self.assertEqual(max(D(PARAMS["min_width_m"]), D(across) + 2 * D(PARAMS["side_clearance_m"])), D(width))
        self.assertEqual(four(D(width) * D(down) * D(length)), hole)
        self.assertEqual(four(formula("π × r² × L", r=D(across) / 2, L=D(length))), cable)
        self.assertEqual(D(limit), LIMIT)
        self.assertLessEqual(D(cable), LIMIT)
        self.assertEqual(filled, hole)

    def test_a_thing_in_the_bottom(self):
        least = find(self, r"It is in the bottom if it reaches " + NUM + r" m or more inside", WALLS)
        side, depth, far, near, support = find(
            self, r"a pit " + NUM + r" m square is " + NUM + r" m deep, and a garden shed to stay is beside it\. If the shed reaches "
            + NUM + r" m inside the bottom, the walls are sloped and there is no support\. If it reaches in " + NUM +
            r" m, they are vertical, with " + NUM + r" m of support", WALLS)
        self.assertTrue(D(near) < D(least) <= D(far))
        self.assertGreater(D(depth), D(PARAMS["support_depth_m"]))
        self.assertEqual(4 * D(side), D(support))


class TwoChoicesOnWidthAndForms(unittest.TestCase):
    """Each deciding sentence stands whole, and its sum is worked again."""

    def test_drawn_sides_at_a_printed_clearance(self):
        text = flat(TEXT)
        for words in (
                "A printed clearance goes into that sum, and the minimum width still applies unless the documents give one.",
                "The minimum width is for trenches: a pit has none.",
                "With no width and no clearance printed, two sides drawn on a view that has a scale give W, read or scaled "
                "from it (kind 4 or 5), even under the minimum.",
                "For the two sides of a trench, **Width** says when the drawing gives W."):
            with self.subTest(words=words):
                self.assertEqual(text.count(words), 1)
        pipe, side, a, b, total, width, still = find(
            self, r"OD " + NUM + r" m and a printed clearance of " + NUM + r" m a side give " + NUM + r" \+ 2 × " + NUM +
            r" = " + NUM + r" m, under the minimum, so W = " + NUM + r" m\. Two trench sides drawn at a printed clearance only "
            r"show that clearance: they give no width of their own, and W is still " + NUM + r" m", SIZES)
        self.assertEqual((a, b), (pipe, side))
        self.assertEqual(D(pipe) + 2 * D(side), D(total))
        self.assertLess(D(total), D(PARAMS["min_width_m"]))
        self.assertEqual((D(width), still), (D(PARAMS["min_width_m"]), width))

    def test_a_form_that_is_only_named(self):
        side, again, deep, bed, a, room, dig, hole, b, c, forms, d, e, f, plain = find(
            self, r"a gate post footing is " + NUM + r" × " + NUM + r" m and " + NUM + r" m deep, with its top at the ground and "
            + NUM + r" m of gravel drawn under it\. Its label says it is cast in a plywood box, and no box is drawn\. The "
            r"documents ask for upright walls\. It is an ordinary pit: \(" + NUM + r" \+ 2 × " + NUM + r"\)² × " + NUM + r" = " + NUM + r" m3, with 4 × " + NUM + r" × " +
            NUM + r" = " + NUM + r" m2 of forms\. With no form drawn or named, the hole is " + NUM + r" × " + NUM + r" × " + NUM
            + r" = " + NUM + r" m3, with no forms", OVERLAPS)
        self.assertEqual({side}, {again, a, b, d, e})
        self.assertEqual((c, D(room), f), (deep, D(PARAMS["side_clearance_m"]), dig))
        self.assertGreater(D(deep), D(side))  # It has the shape of a post footing.
        self.assertEqual(D(deep) + D(bed), D(dig))
        self.assertLessEqual(D(dig), D(PARAMS["support_depth_m"]))  # The upright walls it asks for need no support.
        self.assertEqual(four((D(side) + 2 * D(room)) ** 2 * D(dig)), hole)
        self.assertEqual(four(4 * D(side) * D(deep)), forms)
        self.assertEqual(four(D(side) ** 2 * D(dig)), plain)

    def test_a_form_that_stops_part_way_down(self):
        side, again, deep, top, bottom, over, dig, a1, am, a2, pit, b, c, low, hole, total, e, f, forms, g, h, i, footing, fill, gone, \
            swell, loose = find(
            self, r"a rail post footing is " + NUM + r" × " + NUM + r" m and " + NUM + r" m deep, with its top at the ground\. A "
            r"note puts a form round the top " + NUM + r" m, and nothing is said about walls\. The pit is " + NUM + r" m square "
            r"at the bottom and " + NUM + r" m square at the top, " + NUM + r" ÷ 6 × \(" + NUM + r" \+ 4 × " + NUM + r" \+ " +
            NUM + r"\) = " + NUM + r" m3\. The hole below it is " + NUM + r" × " + NUM + r" × " + NUM + r" = " + NUM +
            r" m3\. The dig is " + NUM + r" m3, with 4 × " + NUM + r" × " + NUM + r" = " + NUM + r" m2 of forms\. The "
            r"footing is " + NUM + r" × " + NUM + r" × " + NUM + r" = " + NUM + r" m3, so the fill is " + NUM + r" m3 and the "
            r"haul is " + NUM + r" × " + NUM + r" = " + NUM + r" m3 loose", OVERLAPS)
        self.assertEqual((g, h, i, gone, D(swell)), (side, side, deep, footing, 1 + D(str(PARAMS["swell"]))))
        self.assertEqual(D(side) ** 2 * D(deep), D(footing))
        self.assertEqual(D(total) - D(footing), D(fill))
        self.assertEqual(four(D(footing) * D(swell)), loose)
        self.assertEqual({side}, {again, b, c, e})
        self.assertEqual({top}, {dig, f})
        self.assertGreater(D(deep), D(side))  # It has the shape of a post footing.
        self.assertEqual(D(side) + 2 * D(PARAMS["side_clearance_m"]), D(bottom))  # No bedding: the pit stops with the form.
        self.assertEqual(D(bottom) + 2 * D(top) * D(PARAMS["slope_h_per_v"]), D(over))  # Silent walls slope.
        self.assertEqual((D(bottom) ** 2, ((D(bottom) + D(over)) / 2) ** 2, D(over) ** 2), (D(a1), D(am), D(a2)))
        self.assertEqual(four(D(top) / 6 * (D(a1) + 4 * D(am) + D(a2))), pit)
        self.assertEqual(D(deep) - D(top), D(low))
        self.assertEqual(four(D(side) ** 2 * D(low)), hole)
        self.assertEqual(D(pit) + D(hole), D(total))
        self.assertEqual(four(4 * D(side) * D(top)), forms)


class BarsInHoles(unittest.TestCase):
    """A run with drilled holes on it: the rule's steps, against bars laid out by position.

    A hole is (start, end, kind, given): where it lies on the run, whether it holds the "near" or "far" end of the run or
    the run goes "through" it, and the length the documents give for the piece in it, or None.
    """

    def setUp(self):
        self.stock = D(find(self, r"each piece is a run of its own\. P is the length of the piece in a hole: the one given, printed or worked only from "
                            r"printed figures, such as embedment \+ projection, or else a full stock bar, " + NUM + r" m\. An "
                            r"embedment alone does not give it\.", PARTS))
        steps = numbered(PARTS, "- **A bar run with a drilled hole on it.**")
        self.assertEqual(len(steps), 3)
        find(self, r"^Pick one hole: first those with a given piece length, the longer piece first; then a drilled "
             r"end; then the hole whose middle is nearest to an end of the run\. If two are equal, take the left one on the "
             r"drawing, or the lower one if neither is farther left\.$", steps[0])
        self.assertIn("Where a hole is longer than its piece and the run goes on past it, nothing settles the run: both its "
                      "rows are unresolved (13.7).", flat(PARTS))
        short, self.left = find(
            self, r"^If P is L or more, the run is one piece: count 1 and weigh nothing\. So with no piece length given, a run of " +
            NUM + r" m or less is one piece, even with both ends drilled\. If P is less than L, count 1 and take the "
            r"piece off\. At a drilled end it starts at the bottom of the hole and leaves one run, (L − P \+ lap) long\. At a hole the run "
            r"passes through, it sits as the documents say, or else with its middle at the middle of the hole, or as near to "
            r"that as keeps the whole piece inside the run\. It leaves a run on each side, each with its own lap, and nothing on "
            r"a side it reaches the end of\. The lap to it is never more than what sticks out of its last hole on that side: if "
            r"less sticks out, the rest starts at the mouth of the hole\.$", steps[1])
        self.assertEqual((D(short), self.stock), (D(12), D(12)))
        find(self, r"^Each run that is left is a run of its own\. If a hole is still on it, start again at step 1\. If not, "
             r"weigh it as any other run\. One piece counts once, however many holes it passes through, and those holes are "
             r"then done with\.$", steps[2])
        self.laps = find(self, r"gets n = ceil\((\(L − 12\) ÷ \(12 − lap\))\) laps", PARTS)

    def by_rule(self, run, lap, holes=()):
        """Count and metres weighed, by the steps. Every run that is left is measured from its own start."""
        if not holes:
            return 0, run + max(0, ceil(formula(self.laps.replace("−", "-"), L=run, lap=lap))) * lap
        given = [hole for hole in holes if hole[3]]
        ends = [hole for hole in holes if hole[2] != "through"]
        if given:
            hole = max(given, key=lambda h: (h[3], -h[0]))
        else:
            hole = min(ends or holes, key=lambda h: (min(h[0] + h[1], 2 * run - h[0] - h[1]) if not ends else 0, h[0]))
        piece = hole[3] or self.stock
        if piece >= run:
            return 1, D(0)
        if hole[1] - hole[0] > piece:
            return None, None  # nothing settles the run
        at = {"near": D(0), "far": run - piece,
              "through": min(max((hole[0] + hole[1] - piece) / 2, D(0)), run - piece)}[hole[2]]
        passed = [h for h in holes if h == hole or at <= h[0] and h[1] <= at + piece]
        out = min(h[0] for h in passed) - at, at + piece - max(h[1] for h in passed)
        count, weighed = 1, D(0)
        for bare, sticks, before in ((at, out[0], True), (run - at - piece, out[1], False)):
            if bare:
                rest = formula(self.left.replace("−", "-"), L=bare + piece, P=piece, lap=min(lap, max(sticks, D(0))))
                moved = D(0) if before else run - rest
                still = [(a - moved, b - moved, kind, length) for a, b, kind, length in holes
                         if (a, b, kind, length) not in passed and (a < at) == before]
                more, metres = self.by_rule(rest, lap, still)
                if more is None:
                    return None, None
                count, weighed = count + more, weighed + metres
        return count, weighed

    @staticmethod
    def laid_out(run, lap, holes):
        """The same run laid out: every bar as (start, end, drilled in), at its place on the run."""
        bars, spans = [], [(D(0), run)]
        while spans:
            start, end = spans.pop()
            open_ = [(a, b, kind, given) for a, b, kind, given in holes
                     if (a < end and start < b or a == b == {"near": start, "far": end}.get(kind))  # or no depth given
                     and not any(held and s <= a and b <= e for s, e, held in bars)]
            if not open_:
                while end - start > 12:
                    bars.append((start, start + 12, False))
                    start += 12 - lap
                bars.append((start, end, False))
                continue
            if end - start <= 12 and not any(given for *_, given in open_):
                bars.append((start, end, True))
                continue
            a, b, kind, given = sorted(open_, key=lambda h: (
                (0, -h[3]) if h[3] else (1, 0) if h[2] != "through"
                else (2, min((h[0] + h[1]) / 2 - start, end - (h[0] + h[1]) / 2)), h[0]))[0]
            size = given or D(12)
            if size >= end - start:
                bars.append((start, end, True))  # cut to fit
                continue
            first = {"near": start, "far": end - size, "through": (a + b - size) / 2}[kind]
            first = end - size if first + size > end else max(first, start)
            last = first + size
            bars.append((first, last, True))
            if first > start:
                mouth = min([h[0] for h in holes if first <= h[0] and h[1] <= last] + [a])
                spans.append((start, max(first, min(first + lap, mouth))))
            if last < end:
                mouth = max([h[1] for h in holes if first <= h[0] and h[1] <= last] + [b])
                spans.append((min(last, max(last - lap, mouth)), end))
        return sorted(bars)

    def check(self, run, lap, holes):
        """Lay the bars, check the layout on its own, then compare the count and the weight with the steps."""
        bars = self.laid_out(run, lap, holes)
        reach = D(0)
        for start, end, _ in bars:
            self.assertLessEqual(start, reach)  # no gap anywhere on the run
            reach = max(reach, end)
        self.assertEqual((bars[0][0], reach), (0, run))

        def join(bar, after):
            """The lap a bar gives on one side: the lap, or what sticks out of a drilled-in piece's last hole if less."""
            start, end, held = bar
            mouths = [b for a, b, *_ in holes if start < b <= end] if after else [a for a, *_ in holes if start <= a < end]
            return min(lap, end - max(mouths) if after else min(mouths) - start) if held and mouths else lap

        for bar in bars:
            start, end, held = bar
            for at_end, after, laps in ((start == 0, False, [(o, o[1] - start) for o in bars if o[0] < start]),
                                        (end == run, True, [(o, end - o[0]) for o in bars if o[1] > end])):
                if held:  # two drilled-in pieces stay where their holes put them, so they may lap by more
                    self.assertTrue(at_end or any(
                        size >= min(join(o, not after), join(bar, after)) if o[2] else size == join(bar, after)
                        for o, size in laps))
                else:
                    self.assertTrue(at_end or any(size == join(o, not after) for o, size in laps))
        for start, end, held in bars:
            self.assertTrue(held or end - start <= 12)
            self.assertFalse(not held and any(a < end and start < b for a, b, *_ in holes))  # only counted pieces in a hole
        self.assertEqual(self.by_rule(run, lap, holes),
                         (sum(held for *_, held in bars), sum((e - s for s, e, held in bars if not held), D(0))))

    def test_known_answers(self):
        near, far, through = "near", "far", "through"
        for run, lap, holes, count, weighed in (  # invented: kind, hole's length, its middle if passed through, given piece
                ("10", "1.0", [(near, ".3", 0, None)], 1, "0"), ("12", "1.0", [(near, ".3", 0, None), (far, ".3", 0, None)], 1, "0"),
                ("12.01", "1.0", [(near, ".3", 0, None)], 1, "1.01"), ("20", "1.0", [(near, ".3", 0, None)], 1, "9"),
                ("20", "1.0", [(near, ".3", 0, None), (far, ".3", 0, None)], 2, "0"), ("30", "1.0", [], 0, "32"),
                ("30", "1.0", [(far, ".3", 0, None)], 1, "20"),
                ("30", "1.0", [(near, ".3", 0, None), (far, ".3", 0, None)], 2, "8"),
                ("1.4", "0.6", [(near, ".3", 0, "1.5")], 1, "0"), ("1.5", "0.6", [(near, ".3", 0, "1.5")], 1, "0"),
                ("8", "0.6", [(near, ".3", 0, "1.5")], 1, "7.1"), ("20", "0.6", [(far, ".3", 0, "1.5")], 1, "19.7"),
                ("20", "0.6", [(near, ".3", 0, "1.5"), (far, ".3", 0, "1.5")], 2, "18.8"),
                ("20", "0.6", [(near, ".3", 0, "1.5"), (far, ".3", 0, None)], 2, "7.7"),
                ("8", "0.6", [(near, ".3", 0, None), (far, ".3", 0, "1.5")], 2, "0"),
                ("2.2", "0.6", [(near, ".3", 0, "1.5"), (far, ".3", 0, "1.5")], 2, "0"),
                ("2.8", "0.6", [(near, ".3", 0, "1.5"), (far, ".3", 0, "3.0")], 1, "0"),
                # less sticks out than the lap: a short piece, and a stock bar in a deep hole
                ("10", "1.0", [(near, ".3", 0, "0.5")], 1, "9.7"), ("20", "1.0", [(near, "11.5", 0, None)], 1, "8.5"),
                # no embedment found: L is worked without it, and the end still counts as drilled
                ("7.8", "0.8", [(near, "0", 0, None)], 1, "0"), ("16", "0.8", [(near, "0", 0, None)], 1, "4.8"),
                ("16", "0.8", [(far, "0", 0, None)], 1, "4.8"), ("30", "1.0", [(near, "0", 0, None), (far, "0", 0, None)], 2, "8"),
                # holes the run goes through: one, one near an end, one 12 m piece through two, then two pieces
                ("20", "0.6", [(through, ".2", "4", "1.5")], 1, "20.3"),
                ("20", "0.6", [(through, ".2", "0.5", "1.5")], 1, "19.7"),
                ("30", "1.0", [(through, ".2", "14", None), (through, ".2", "16", None)], 1, "20"),
                ("40", "1.0", [(through, ".2", "8", None), (through, ".2", "30", None)], 2, "20")):
            run = D(run)
            holes = [(*{near: (D(0), D(size)), far: (run - D(size), run),
                        through: (D(at) - D(size) / 2, D(at) + D(size) / 2)}[kind], kind, piece and D(piece))
                     for kind, size, at, piece in holes]
            with self.subTest(run=run, holes=holes):
                self.assertEqual(self.by_rule(run, D(lap), holes), (count, D(weighed)))
                self.check(run, D(lap), holes)

    def test_a_drawn_coupler_splits_the_run(self):
        """A coupler 0.5 m from a drilled end, then 24.5 m with no lap drawn: two runs, worked one by one."""
        dowel, size = (D(0), D("0.5"), "near", None), D("0.3")
        for holes, count, weighed in (([], 1, "26.5"), ([(D("24.5") - size, D("24.5"), "far", None)], 2, "14.5")):
            with self.subTest(holes=holes):
                pieces = [self.by_rule(D("0.5"), D(1), [dowel]), self.by_rule(D("24.5"), D(1), holes)]
                self.assertEqual(tuple(map(sum, zip(*pieces))), (count, D(weighed)))

    def test_a_hole_longer_than_its_piece(self):
        deep, plain = (D(0), D("12.5"), "near", None), (D("29.7"), D(30), "far", None)
        for holes in ([deep], [deep, plain], [(D(0), D(1), "near", D("0.9"))], [(D(8), D(9), "through", D("0.9"))]):
            with self.subTest(holes=holes):
                self.assertEqual(self.by_rule(D(30), D(1), holes), (None, None))
        self.assertEqual(self.by_rule(D("12.5"), D(1), [(D(0), D("12.5"), "near", D(13))]), (1, 0))

    def test_every_mix_of_ends_and_holes(self):
        """Every pair of ends with no hole, one or two between them, at each edge, then runs drawn at random."""
        ends = [None] + [(D(size), piece and D(piece)) for size, piece in (
            (".3", None), ("11.5", None), (".3", ".5"), (".3", "1.5"), (".9", "4"), (".3", "12"), (".3", "13"))]
        lengths = ["1", "1.5", "3", "8", "11.99", "12", "12.01", "13", "23", "23.01", "24", "35", "50"]
        between = [[], [(".5", ".2", None)], [(".5", ".4", ".5")], [(".2", ".3", "1.5")],
                   [(".3", ".2", None), (".6", ".4", None)], [(".3", ".4", ".6"), (".8", ".2", None)],
                   [(".4", ".2", "2"), (".45", ".2", "2")]]
        jobs = [(D(run), D(lap), near, far, [(D(at) * D(run), D(size), piece and D(piece)) for at, size, piece in holes])
                for run in lengths for lap in (".6", "1") for near in ends for far in ends for holes in between]
        rng = random.Random(1812)

        def any_piece(size):
            return rng.choice((None, size + D(rng.randint(0, 400)) / 100, size + D(rng.randint(0, 60)) / 100))

        for _ in range(6000):
            run = D(rng.choice((1200, 1201, 2300, rng.randint(50, 1400), rng.randint(1200, 6000)))) / 100
            near, far = [rng.choice((None, (size, any_piece(size)))) for size in
                         (D(rng.choice((rng.randint(5, 90), rng.randint(5, 1190)))) / 100 for _ in range(2))]
            jobs.append((run, D(rng.randint(30, 140)) / 100, near, far, [
                (D(rng.randint(0, int(run * 100))) / 100, size, any_piece(size))
                for size in (D(rng.randint(5, 90)) / 100 for _ in range(rng.randint(0, 4)))]))
        worked = set()
        for run, lap, near, far, middles in jobs:
            holes = [(D(0), near[0], "near", near[1])] if near else []
            holes += [(at - size / 2, at + size / 2, "through", piece) for at, size, piece in middles]
            holes = sorted(holes + ([(run - far[0], run, "far", far[1])] if far else []))
            if any(a < 0 or b > run for a, b, *_ in holes) or any(one[1] >= two[0] for one, two in zip(holes, holes[1:])):
                continue  # the holes don't fit on the run, or run into one another
            with self.subTest(run=run, lap=lap, holes=holes):
                self.check(run, lap, holes)
            worked.add((near and bool(near[1]), far and bool(far[1]), min(len(middles), 2), run > 12))
        self.assertEqual(len(worked), 3 * 3 * 3 * 2)  # every mix was really worked, at both sizes of run

    def test_worked_line_with_both_ends_drilled(self):
        lap, run, a, stock, b, first, c, stock2, d, second, count, weighed = find(
            self, r"lap " + NUM + r" m, no piece length given: a " + NUM + r" m run with both ends drilled leaves " + NUM + r" − " +
            NUM + r" \+ " + NUM + r" = " + NUM + r" m, then " + NUM + r" − " + NUM + r" \+ " + NUM + r" = " + NUM + r" m, so count "
            r"(\d) and weigh " + NUM + r" m", PARTS)
        self.assertEqual((a, b, c, d, weighed), (run, lap, first, lap, second))
        self.assertEqual((D(stock), D(stock2)), (self.stock, self.stock))
        size, L = D("0.3"), D(run)
        self.assertEqual(self.by_rule(L, D(lap), [(D(0), size, "near", None), (L - size, L, "far", None)]),
                         (int(count), D(weighed)))

    def test_worked_line_with_a_piece_right_through_its_hole(self):
        (lap, piece, run, size, hole, half, half_hole, out, a, b, near, c, d, far, count, x, y, z, weighed) = find(
            self, r"lap " + NUM + r" m, P " + NUM + r" m: a " + NUM + r" m run passes through a hole " + NUM + r" m long whose "
            r"middle is " + NUM + r" m from one end\. Only " + NUM + r" − " + NUM + r" = " + NUM + r" m sticks out each side, so "
            r"the sides are " + NUM + r" − " + NUM + r" = " + NUM + r" m and " + NUM + r" − " + NUM + r" = " + NUM + r" m\. The "
            r"second is over 12 m and takes a lap, so count (\d) and weigh " + NUM + r" \+ " + NUM + r" \+ " + NUM + r" = " + NUM +
            r" m", PARTS)
        L, at, own = D(run), D(hole), D(size) / 2
        self.assertEqual((D(half), D(half_hole), D(b), D(d)), (D(piece) / 2, own, own, own))
        self.assertLess(D(out), D(lap))
        self.assertEqual((a, D(c), x, y, z), (hole, L - at, near, far, lap))
        self.assertEqual(self.by_rule(L, D(lap), [(at - own, at + own, "through", D(piece))]), (int(count), D(weighed)))


class ConcreteRoundOtherThings(unittest.TestCase):
    """New concrete with a new pile, pipe, post or steel member: three exceptions, then its code."""

    def setUp(self):
        self.steps = numbered(PARTS, "- **The code for that concrete.**")
        up, flat_ = find(self, r"an upright plate with its height and its plan length both over (\d+) times its thickness is "
                         r"`concrete_wall`, a flat plate with both plan sizes over (\d+) times its depth is `concrete_slab`, "
                         r"and anything else is `concrete_frame`\.", self.steps[3])
        self.assertEqual({up, flat_}, {find(self, r"Exactly (\d+) times is not over\.", PARTS)})
        self.times = int(up)

    def shape(self, thick, *sizes, upright):
        """Step 4 for concrete that the other thing neither ends in nor stands on."""
        if all(D(size) > self.times * D(thick) for size in sizes):
            return "concrete_wall" if upright else "concrete_slab"
        return "concrete_frame"

    def test_three_exceptions_in_order(self):
        exceptions = numbered(PARTS, "- **New concrete in, on or round a thing that is not cast-in-place concrete**")
        self.assertEqual([place(self, exceptions, words) for words in (
            "*Inside a bearing pile's shell*, between its cut-off level and its toe", "*Part of a thing counted by `each`*",
            "*A holding block with no size at all*")], [0, 1, 2])
        words = find(self, r"There are (\w+) exceptions and no others:", PARTS)
        self.assertEqual({"three": 3}[words], len(exceptions))
        self.assertIn("It is in `piles`, by length, and the sum gives its volume.", exceptions[0])
        self.assertIn("If the documents neither print nor draw any size of it, it goes with the thing it holds",
                      exceptions[2])

    def test_steps_are_in_order(self):
        self.assertEqual([place(self, self.steps, words) for words in (
            "A rule names the code", "It lies over the heads of piles, bearing or sheet",
            "The documents give the concrete itself a member's name.", "It has no such name.")], [0, 1, 2, 3])
        self.assertEqual(self.steps[1], "It lies over the heads of piles, bearing or sheet (they end inside it with its concrete "
                         "above them, or it sits on top of them), and the documents call it a cap or a beam, or give it no "
                         "member's name: `concrete_footing`. Concrete only round the sides of a pile, even level with its "
                         "top, does not fit here.")

    def test_the_names_are_the_codes_own_words(self):
        """The whole set for each code, so that no name can be dropped, added or moved."""
        words = {part["code"]: part["words"].lower() for part in json.loads(
            (ROOT / "rules" / "lump_sum_parts.json").read_text(encoding="utf-8"))["parts"]}

        def names(text):
            return {name.rstrip("s") for name in re.split(r", | and ", text.strip().lower())}

        named = [(code, names(text)) for text, code in re.findall(r"([A-Za-z ,]+) are `(concrete_\w+)`", self.steps[2])]
        self.assertEqual(named, [
            (code, names(text.removeprefix("cast-in-place concrete ").removesuffix(" above the footing")))
            for code, text in words.items() if code.startswith("concrete_")])
        self.assertIn("If two names give two codes, the first of these wins.", self.steps[2])

    def test_plates_and_the_worked_line(self):
        thick, high, long, times, a, limit, b, c, code = find(
            self, r"one body with no name, " + NUM + r" m thick, " + NUM + r" m high and " + NUM + r" m long, is cast round six "
            r"upright vent pipes that run on above and below it, clear of the ground\. (\d+) × " + NUM + r" = " + NUM + r" m, and " + NUM + r" and " + NUM + r" are both over it, so it is `(\w+)`", PARTS)
        self.assertEqual((int(times), a, D(limit), b, c), (self.times, thick, self.times * D(thick), high, long))
        self.assertEqual(self.shape(thick, high, long, upright=True), code)
        for thick, sizes, upright, want in (  # invented
                ("0.9", ("4", "0.9"), True, "concrete_frame"), ("0.15", ("5", "8"), False, "concrete_slab"),
                ("0.5", ("2.0", "9"), True, "concrete_frame"), ("0.5", ("2.01", "9"), True, "concrete_wall")):
            with self.subTest(thick=thick, sizes=sizes):
                self.assertEqual(self.shape(thick, *sizes, upright=upright), want)


class FillThatCarriesOn(unittest.TestCase):
    """A part taken out of an old element whose fill goes on past the old face as new work."""

    def setUp(self):
        self.limit = D(find(self, r"such a part stays in the repair unless it covers over " + NUM + r" m2 by itself\.", PARTS))
        self.assertIn("Where nothing else on that face is repaired, the part is never a repair, however small.", flat(PARTS))
        self.face = {"larger": max, "smaller": min}[find(
            self, r"judge each face on its own, and count the repair on the face where the repaired area is (\w+)\.", PARTS)]
        self.bend = int(find(self, r"in the same line or plane, a bend of under (\d+) degrees included\.", PARTS))

    def one_face(self, cut, member):
        """Repaired area on one face, and whether the member's part stays in the repair."""
        stays = cut > member and member <= self.limit
        return (cut if stays else cut - member), stays

    def test_a_different_member_runs_in(self):
        wide, high, out, deep, a, b, c, gone, d, e, long, pedestal, w, h, part, f, g, patch, i, j, short, cut_back = find(
            self, r"a pedestal " + NUM + r" × " + NUM + r" m, " + NUM + r" m long above an old machine base, runs " + NUM + r" m into it\. "
            r"In a pocket cut to its own size, " + NUM + r" × " + NUM + r" × " + NUM + r" = " + NUM + r" m3 is "
            r"`removal_concrete`, the pedestal is " + NUM + r" × " + NUM + r" × " + NUM + r" = " + NUM + r" m3, and there is no "
            r"repair\. In a pocket " + NUM + r" × " + NUM + r" m, filled round the pedestal to the old face, the pedestal's " + NUM +
            r" m2 stays in the repair: " + NUM + r" × " + NUM + r" = " + NUM + r" m2 of `repair_concrete`, no "
            r"`removal_concrete`, and a pedestal of " + NUM + r" × " + NUM + r" × " + NUM + r" = " + NUM + r" m3", PARTS)
        self.assertEqual((a, b, c, d, e, f, g, i, j, short), (wide, high, deep, wide, high, w, h, wide, high, out))
        member = D(wide) * D(high)
        self.assertEqual(D(part), member)
        self.assertEqual(self.one_face(member, member), (0, False))
        self.assertEqual((four(member * D(deep)), D(long)), (gone, D(out) + D(deep)))
        self.assertEqual(four(member * D(long)), pedestal)
        area, stays = self.one_face(D(w) * D(h), member)
        self.assertEqual((four(area), stays), (patch, True))
        self.assertEqual(four(member * D(out)), cut_back)

    def test_a_cut_right_through_with_a_member_in_part_of_its_depth(self):
        for cut, member, deep, repair, gone in (  # invented: front face has the member, the back is all filled
                ("3.0", "1.4", "0.25", "3.0", "0.35"), ("0.20", "0.20", "0.25", "0.20", "0.05"),
                ("3.0", "1.0", "0.25", "3.0", "0")):
            with self.subTest(cut=cut, member=member):
                front, stays = self.one_face(D(cut), D(member))
                back, _ = self.one_face(D(cut), D(0))
                self.assertEqual(self.face(front, back), D(repair))
                self.assertEqual(0 if stays else D(member) * D(deep), D(gone))
        self.assertIn("The member's part is outside the repair's outline: it is `removal_concrete`, by volume, unless it "
                      "stays in the repair on its own face.", flat(PARTS))

    def test_the_same_element_needs_both_points(self):
        self.assertIn("it is the same element only if both of these are true: the new work outside would take the concrete "
                      "code for the old element's kind of member; and it is a layer on the old element's face, or goes on from its end, edge or "
                      "top in the same line or plane", flat(PARTS))

        def put_back(old, new, bend):
            return old == new and bend < self.bend

        self.assertTrue(put_back("concrete_wall", "concrete_wall", 0))
        self.assertTrue(put_back("concrete_wall", "concrete_wall", 44))
        self.assertFalse(put_back("concrete_wall", "concrete_wall", 45))
        self.assertFalse(put_back("concrete_wall", "concrete_frame", 0))


class NamesInTheDocuments(unittest.TestCase):
    """What a clause's name reaches, and which printed words name a whole."""

    def test_a_name_must_be_the_same_or_narrower(self):
        sewer, kind, broad, name = find(
            self, r"\"([^\"]+)\" is a (\w+)\. - \*Neither\*, so the thing does not count: a broader name, such as \"(\w+)\" for "
            r"\"([^\"]+)\"", LINES)
        clause, heading, drawn = find(
            self, r"So \"label all (cables)\" under \"(Fibre Cables)\" does not reach a (copper cable)\.", LINES)
        kinds = {"sewer": {"pipe"}}  # what the documents' own words make certain

        def words(text):
            found = {word.rstrip("s") for word in text.lower().split()}
            return found.union(*(kinds.get(word, set()) for word in found))

        def passes(clause, printed, limit=""):
            return words(clause) | words(limit) <= words(printed)

        self.assertTrue(passes(kind, sewer))
        self.assertFalse(passes(name, broad))
        self.assertTrue(passes(clause, drawn))
        self.assertFalse(passes(clause, drawn, heading))

    def test_a_place_with_nothing_of_that_name_is_unresolved(self):
        kind, out, zero = find(
            self, r"Where it passes by a named place, or as the job's own summary, and nothing there has such a name, its work is "
            r"still shown\. Unless the clause itself gives the quantity, the part is then (\w+) \(13\.7\), never (left out) and "
            r"never (zero)\.", LINES)
        row = {"item": "item_5/coating_concrete", "words": "coat masonry walls", "unit": "m2", "quantity": None,
               "kind": kind, "sheet": "section 09", "sum": "not measured: no masonry wall drawn there"}
        runs = example_runs(self)
        for run in runs:
            run["items"].append(dict(row))
        result = score(runs)
        self.assertEqual((kind, result["same"], result["for_a_person"]), ("unresolved", True, [row["item"]]))
        self.assertTrue(result["pass"])
        runs[1]["items"].pop()
        self.assertFalse(score(runs)["same"])  # left out
        runs[1]["items"].append(dict(row, kind="drawing", quantity="0", sum="0"))
        self.assertFalse(score(runs)["pass"])  # zero

    def test_which_words_name_a_whole(self):
        dropped = re.findall(r'"(\w+)"', find(self, r"In a title, first drop words such as (.+?), and any number or scale\.",
                                              PARTS))
        links = re.findall(r'"([\w ]+)"', find(self, r"A name followed by (.+?) or a colon and a list names a whole", PARTS))
        whole = find(self, r"names a whole: \"([^\"]+)\"", PARTS)
        only_list = find(self, r"are only a list: \"([^\"]+)\"", PARTS)
        ones = find(self, r"built or removed: \"one ([^\"]+)\", \"one ([^\"]+)\"\.", PARTS)
        group = find(self, r"a group of kinds such as \"(\w+)\"", PARTS)
        self.assertEqual((len(dropped), len(links)), (5, 4))

        def names_a_whole(words, pieces=()):
            words = " ".join(word for word in words.lower().split() if word not in dropped)
            name = re.split(r":| (?:%s) " % "|".join(sorted(links, key=len, reverse=True)), words)[0].strip()
            return not re.search(r",|/| and ", name) and group not in name and name not in pieces

        for words in (whole, *ones, "Typical Football Goal Detail", "Football goal: post, crossbar and net"):
            with self.subTest(words=words):
                self.assertTrue(names_a_whole(words))
        for words in (only_list, "Posts, Crossbars and Nets", "Miscellaneous Furniture"):
            with self.subTest(words=words):
                self.assertFalse(names_a_whole(words))
        self.assertFalse(names_a_whole("Crossbar Detail", pieces=("crossbar",)))


class DecidingSentences(unittest.TestCase):
    """The rest of what these points settle: each sentence stands once, in the rule that uses it."""

    SENTENCES = (
        # A clause, and what it is about
        (LINES, '"where encountered" and "as directed" do not.'),
        (LINES, "Neither does a clause that only says how such work is done, that leaves open whether it is done at all, or "
                "that only asks for paper, such as shop drawings;"),
        (LINES, '"At all locations" is not a named place, and neither is a part of the thing itself, such as "at the '
                'hinges".'),
        (LINES, "A clause in the job's own description or summary of the work always passes this point."),
        (LINES, "**Which drawn things count for the second point.** A clause that names no place passes by a thing only if "
                "at least one thing that it works on, is placed on, builds, installs or supplies is on the drawings, in a schedule "
                "or on the price form, under the same name or a narrower one."),
        (LINES, "*Same*: the noun matches, and so does every word for material, type, or old or new. Line type or a legend may "
                "show old or new. Plurals, other spellings and abbreviations match."),
        (LINES, "Another word matches only where the documents say the two mean the same."),
        (LINES, 'Words for condition or extent, such as "damaged", need not match: they leave only the quantity open.'),
        (LINES, "*Narrower*: all the documents' words for the thing, taken together, make it certain that it is one of that kind."),
        (LINES, "a different name, however alike the things look; a thing with no words; any doubt."),
        (LINES, "*Headings* over the clause, up to the section title, add to the name where they name a kind of thing or a "
                "material: the thing must be one of that kind, or be on or part of one."),
        (LINES, "A heading adds nothing if it names only work, a trade or a part of the specification, or names what the "
                "clause itself builds, installs or applies. This holds even where the contract says headings are only for "
                "convenience."),
        (LINES, "A clause that passes covers every thing with the same or a narrower name, in any place it names, and nothing "
                "else."),
        (LINES, "Cross it out and judge the words that are left. Size, number, product, method, layout or design left open "
                "changes neither point:"),
        (LINES, "Whether the work is done, left open, fails the first point. What it is done to, or where, left open, fails "
                "the second, if nothing else in the clause passes it."),
        (LINES, "Where a missing detail then stops the quantity, the part is unresolved (13.7). Where it does not, measure "
                "the part and name the detail in the sum."),
        (LINES, "Where different choices of it would give different codes, the work fits no code yet: it goes in "
                "`<line key>/open`, and the sum says what is missing."),
        # Counting
        (PARTS, "A schedule row is a row of a table with a column for at least a mark or a quantity. A callout, a legend name, "
                "or a number that only points to a note is not a mark, however often it is repeated."),
        (PARTS, "But where the documents name a whole or a set (below), first take out each piece with a mark of its own (step "
                "2). Among the rest, which have no mark of their own, the pieces that are joined to one another are one thing, "
                "and their number goes in the sum. Pieces that are not joined count one each."),
        (PARTS, "A callout of its own somewhere else does not take a piece out of the whole."),
        (PARTS, "Words that give the pieces together one name, as one item, wherever they are printed: a callout, note, "
                "legend, schedule, title, price form or specification."),
        (PARTS, 'Kinds joined by "and", commas or a slash, with no one name over them, are only a list:'),
        (PARTS, 'These name no whole: a structure, building or part of one, even before "with", a place, a pipe system or '
                'run, a group of kinds such as "furniture", a kind of work, a view, the name of just one of the pieces (a title that is also one '
                "piece's callout), and any words that leave it unclear."),
        (PARTS, "A title covers what its view draws. Other words cover the pieces they list, point to or bracket, or, if they "
                "do none of these, the pieces of that item wherever they are drawn. New and old pieces are never one whole. Of "
                "two wholes, one inside the other, use the larger."),
        (PARTS, "A piece that 13.3 tells apart, by place, as old and new or by stage, counts by itself. A piece that the "
                "documents neither say nor draw is fixed to another is not joined."),
        (PARTS, "**An accessory** of a thing this job puts in or takes out is part of that thing, however that thing is measured, and is never counted alone, "
                "even with its own name, tag or schedule row. An old manhole that stays, or a chamber cast in place, is "
                "no such thing: a new cover on it is 1."),
        (PARTS, "Neither are a sign, a gate or hatch in a weighed piece, supports for pipe, duct or cable, or anchors, bolts and dowels set in concrete or rock (below)."),
        (PARTS, "a beam, girder, column, prop, brace or truss;"),
        (PARTS, "Where a specification clause or a schedule gives one number of a kind of new thing and the drawings show "
                "another for the same place, count both by the steps above and use the larger, for each kind by itself."),
        # Pipe supports and scaffolding
        (PARTS, "A new support that carries only pipe, duct or cable goes by the documents' name for the whole of it, not "
                'its parts. With no name in the lists above or below, it is a post or frame if it stands on a floor, a '
                "roof or the ground, else a hanger or bracket, counted as one whole."),
        (PARTS, "Scaffolding stays one `open` row even with towers or bays numbered."),
        # Concrete round other things
        (PARTS, "A range for how far the pile goes in gives the level, at its smaller end (rule 2A): work the volume, and take "
                "off each pile's space only if it is over 0.05 m3."),
        (PARTS, "round a thing that is not cast-in-place concrete**, such as a pile, pipe, post or steel beam, is measured "
                "by itself, by volume, under a concrete code."),
        (PARTS, "An old thing that stays is included only if it is not concrete, such as steel, timber or masonry."),
        (PARTS, "An exception needs the other thing to have a row in this job, and an old one that stays has none."),
        (PARTS, "The other thing keeps its own code and quantity, and "
                "what lies inside the concrete comes off by the 0.05 m3 limit above. The order for counting pieces does not "
                "change this. Grout and mortar are not concrete here."),
        (PARTS, "Weigh a run with no hole on it as any other run, and work each of the rest by these steps:"),
        (PARTS, "Lengths coupled inside the hole are one piece, but separate bars side by side in one hole count as "
                "drawn or scheduled."),
        (PARTS, "Bars in it are still `reinforcing`. Outside the shell, or above the cut-off, it is measured by itself."),
        (PARTS, "what fills the hollow inside it, such as a pipe bollard, and the base and the shaped floor (benching) of a "
                "manhole, catch basin or chamber that is itself counted, such as a precast one."),
        (PARTS, "A chamber cast in place is not counted, so its base, walls and roof are concrete, each under its own code. Nor "
                "is a steel member measured by weight, so its fill is measured by itself. So is a plinth standing on a "
                "chamber's floor."),
        (PARTS, "concrete that only holds one counted thing, one fence or rail run, or one pipe in place"),
        (PARTS, "it goes with the thing it holds, and that thing's sum names it."),
        (PARTS, "A rule names the code, as rule 5 does for tubes cast into concrete in a trench and for a layer under a base."),
        (PARTS, "A block drawn to scale has sizes. If some sizes are given but not all, it is measured by itself and "
                "unresolved (13.7)."),
        (PARTS, "Judge it alone, as if the other thing's space were concrete too, by the first of these that fits:"),
        (PARTS, 'Words for the other thing do not count: in "column encasement", the column is the steel. Nor do words such as '
                "encasement, jacket, collar, surround, fill, infill, plug, block and base."),
        (PARTS, "If it rests on ground, rock, fill or granular material, and the other thing ends in it or stands on it, it is "
                "`concrete_footing`, and so is a block cast between a pipe or a pipe fitting and the ground. If not, an upright plate"),
        (PARTS, "Where a size varies, use its average. One continuous body of it is one member, however many things are "
                "inside. If rule 2A does not give a size the plate tests need, the code is `concrete_frame` and the volume is "
                "unresolved."),
        (PARTS, "none against earth, anything already there, or a new thing not cast in place, such as a pile, steel decking or a "
                "joint board."),
        # Bars with a drilled-in piece
        (PARTS, "L is the whole run, end to end. At an end in a hole it goes to the bottom of the bar there, with no cover "
                "taken off. Drilled-in pieces are counted in `anchors_dowels` and the rest is weighed in `reinforcing`. Where "
                "laps, or couplers at or outside the mouth of a hole, are drawn or scheduled on it, they split it into "
                "the pieces drawn, laps included, and each piece is a run of its own."),
        (PARTS, "Rule 2A gives the embedment, scaling included. If nothing gives it, work L without it. The count stands, and "
                "the weight is unresolved only if that leaves some to weigh."),
        (PARTS, "goes under its own code, at its full length, its lap included."),
        # Coatings and repairs
        (PARTS, "**Coatings**: area of the faces the documents require to be coated, a specification clause counting by 13.3's "
                "test; for steel, section perimeter × length."),
        (PARTS, "One continuous cut is one space. Judge it part by part, on the drawn face."),
        (PARTS, "The rest is every part of the space that is put back, whatever new work stands outside it."),
        (PARTS, "New concrete in a part that stays has no volume of its own there: a new member's volume then starts at the "
                "old face."),
        (PARTS, "If the size of the cut is not given, what needs it is unresolved, and the new concrete outside the old faces "
                "is not."),
        (PARTS, "**Where the fill carries on past the old face as other new work**, it is the same element only if"),
        (PARTS, "Where a cut goes right through and a new member is set into only part of its depth, judge"),
        (PARTS, "The part is then put back, and the new concrete starts at the old face. If either is not true, or the "
                "documents do not settle it, the new work is a different element running into the old one."),
        (PARTS, "Carry its drawn outline straight on from the old face into the space, or use its edges where they are drawn "
                "there. Inside that outline the part is not put back: unless the 1 m2 limit keeps it in the repair, the old "
                "concrete is `removal_concrete`, and the new member's volume runs on into the space. What is filled to the old "
                "face round it is put back."),
        (PARTS, "One placement or two makes no difference. But at a joint at the old face that is both drawn and labelled as "
                "one, the new work stops, and all that is filled inside is put back."),
    )

    def test_each_deciding_sentence_stands_once(self):
        for rule, sentence in self.SENTENCES:
            with self.subTest(sentence=sentence[:60]):
                self.assertEqual(flat(rule).count(sentence), 1)
                self.assertEqual(flat(TEXT).count(sentence), 1)

    def test_the_code_list_says_the_same(self):
        for code, words in (
                ("repair_concrete", "The space of a different new member run into the old element is a repair only where it "
                                    "stays in one by the 1 m2 limit."),
                ("repair_concrete", "Face area of the repair as drawn or scheduled, on one of the two opposite faces where it "
                                    "goes right through."),
                ("removal_other", "Otherwise count by rule 13.5's order for what counts as one thing. Count only symbols"),
                ("coating_concrete", "Net area of the surface the documents require to be treated, a specification clause "
                                     "counting by rule 13.3's test."),
                ("removal_concrete", "such as the space of a different new member run into it."),
                ("concrete_frame", "runs on into it, unless that part stays in a repair (rule 13.5)."),
                ("concrete_footing", "Concrete in, on or round any other new thing, or an old one that is not concrete, is "
                                     "measured by itself, with three exceptions, and its own name or shape picks the code (rule 13.5)."),
                ("formwork", "Faces cast against earth, anything already there or a new thing not cast in place get none."),
                ("reinforcing", "On a run with a drilled hole, the drilled-in pieces are counted in anchors_dowels, not weighed, and "
                                "come off before any laps are worked (rule 13.5)."),
                ("anchors_dowels", "and so is the rest of a run beyond its drilled-in piece (rule 13.5)."),
                ("piles", "with the volume of any concrete inside the shell between cut-off and toe: only that concrete goes with "
                          "the pile."),
                ("installed_unit", "Concrete that fills a counted unit goes with it, and so do the base and benching of a "
                                   "counted manhole or chamber.")):
            with self.subTest(code=code):
                self.assertIn(words, HOW[code])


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
