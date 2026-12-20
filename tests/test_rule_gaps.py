"""Made-up checks for the measuring rules that close the gaps two runs fell into.

Every worked line in rules/MEASURING.md is read back from the text, its
inputs and figures parsed, and the figure worked again: from the formula
as written where the text gives one, else from the rule's own steps. The
run examples are read from the text and scored as written. So changing a
rule, a formula or an example breaks a test.
"""

import json
import re
import unittest
from decimal import ROUND_HALF_UP, Decimal, localcontext
from math import floor
from pathlib import Path

from freebid.measure import MeasureError, agree, trench
from freebid.score import score

ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / "rules" / "MEASURING.md").read_text(encoding="utf-8")
PARTS = json.loads((ROOT / "rules" / "lump_sum_parts.json").read_text(encoding="utf-8"))["parts"]
HOW = {part["code"]: part["how"] for part in PARTS}
ITEMS = json.loads((ROOT / "rules" / "standard_items.json").read_text(encoding="utf-8"))["items"]
DEFAULTS = json.loads((ROOT / "rules" / "measuring_defaults.json").read_text(encoding="utf-8"))
CODES = set(HOW)
UNITS = {"m", "m2", "m3", "m3 loose", "kg", "t", "each", "lump sum"}
PI = Decimal("3.14159265358979323846264338327950288")
NUM = r"(\d+(?:\.\d+)?)"


def flat(text):
    return re.sub(r"\s+", " ", text)


def section(heading):
    """One rule's text, from its heading to the next heading of the same or a higher level."""
    level = len(heading.split(" ", 1)[0])
    start = TEXT.index(heading)
    after = re.compile(r"\n#{1,%d} " % level).search(TEXT, start + len(heading))
    return TEXT[start:after.start()] if after else TEXT[start:]


def find(case, pattern, text):
    """The groups of the one place `pattern` matches in the whitespace-flattened text."""
    found = re.findall(pattern, flat(text))
    case.assertEqual(len(found), 1, pattern)
    return found[0]


def blocks(text):
    return [json.loads(block) for block in re.findall(r"```\n(.*?)\n```", text, re.DOTALL)]


def four(value):
    return str(Decimal(value).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


def formula(text, **values):
    """Work a formula exactly as MEASURING.md writes it: π, ×, ÷, ² and named values."""
    code = text.replace("π", "PI").replace("×", "*").replace("÷", "/").replace("²", "**2")
    names = "|".join(sorted(values, key=len, reverse=True))
    code = re.sub(r"\b(%s)\b" % names, lambda m: "values[%r]" % m.group(1), code)
    if not re.fullmatch(r"[\w\[\]'\s.*/+()-]+", code):
        raise ValueError(text)
    with localcontext() as ctx:
        ctx.prec = 40
        return eval(code, {"PI": PI, "values": values})  # noqa: S307 - text from this repo


def worked_sum(text):
    """A run's sum such as `0.3 x 2.5 x 16.5` or `600 + 385`, worked exactly."""
    total = Decimal(0)
    for term in text.split("+"):
        product = Decimal(1)
        for factor in term.split("x"):
            product *= Decimal(factor.strip())
        total += product
    return total


def example_runs(case):
    """The two runs in rule 13.6's example, read fresh from the text each time."""
    found = blocks(section("### 13.6 What a run writes, and what is compared"))
    case.assertEqual(len(found), 1)
    return found[0]


def surface_volume(triangles):
    """Volume between two surfaces on one triangulation: plan area x mean depth, per triangle."""
    total = Decimal(0)
    for (x1, y1, d1), (x2, y2, d2), (x3, y3, d3) in triangles:
        area = Decimal(abs((x2 - x1) * (y3 - y1) - (x3 - x1) * (y2 - y1))) / 2
        total += area * (d1 + d2 + d3) / 3
    return total


class GroundAndWalls(unittest.TestCase):
    RULE = section("## 2. Trench depth")

    def test_ground_level_order_is_strict(self):
        steps = re.findall(r"^  (\d+)\. `ground: ([^`]+)`", self.RULE, re.MULTILINE)
        self.assertEqual(steps, [
            ("1", "surface file"), ("2", "spot level"), ("3", "profile"), ("4", "section"),
            ("5", "spot levels between"), ("6", "contours"), ("7", "rim level"),
            ("8", "finished grade")])
        self.assertIn("9. none of these: the depth is unresolved", self.RULE)
        self.assertIn("use the higher level and write both in the sum", flat(self.RULE))
        which = find(self, r"Take the (\w+) source in this list", self.RULE)
        picks = {"first": lambda tags: tags[0], "last": lambda tags: tags[-1]}
        self.assertIn(which, picks)
        order = [tag for _, tag in steps]
        given = [tag for tag in order if tag in {"contours", "profile", "rim level"}]
        self.assertEqual(picks[which](given), "profile")

    def test_spot_levels_near_the_run(self):
        self.assertIn("for a run, within 1 m of its centre line and at the spot's station.",
                      flat(self.RULE))
        self.assertIn("If two spot levels qualify, use the nearer one by straight-line plan "
                      "distance; if they are equally near, use the higher;", flat(self.RULE))
        limit = int(find(self, r"only spot levels within (\d+) m of the run's centre line count",
                         self.RULE))
        spot, *rest, result = find(
            self, r"a run spot at 0\+(\d+); spot levels " + NUM + r" at 0\+(\d+), (\d+) m off the "
            r"centre line, " + NUM + r" at 0\+(\d+), (\d+) m off, and " + NUM + r" on a bank at "
            r"0\+(\d+), (\d+) m off\..*? the level is " + NUM + r" between", self.RULE)
        spot = int(spot)
        levels = [(Decimal(rest[i]), int(rest[i + 1]), int(rest[i + 2])) for i in (0, 3, 6)]

        def distance(level):
            return Decimal((level[1] - spot) ** 2 + level[2] ** 2).sqrt()

        self.assertEqual(min(levels, key=distance), levels[2])  # the bank level is nearest
        counted = [level for level in levels if level[2] <= limit]
        low = min((level for level in counted if level[1] < spot), key=distance)
        high = min((level for level in counted if level[1] > spot), key=distance)
        value = low[0] + (high[0] - low[0]) * (spot - low[1]) / (high[1] - low[1])
        self.assertEqual(value, Decimal(result))

    def test_two_spot_levels_have_one_answer(self):
        """Nearness alone picks between two qualifying spot levels; 'higher' only breaks a tie.

        The reviewer's case: a pit with spot levels 10.20 (0.3 m from its centre) and
        10.80 (0.9 m away), both inside its outline. Exactly one reading may follow.
        """
        rule = flat(self.RULE)
        source2 = find(self, r"2\. `ground: spot level`: (.*?) 3\. `ground: profile`", self.RULE)
        first, tie = find(self, r"If two spot levels qualify, use the (\w+) one by straight-line "
                          r"plan distance; if they are equally near, use the (\w+);", source2)
        higher, kinds = find(self, r"When two sources of the same kind give different levels at "
                             r"the spot and nearness does not decide between them \(([^)]*)\), "
                             r"use the (\w+) level", self.RULE)[::-1]
        self.assertNotIn("spot level", kinds)
        self.assertIn("Two spot levels at different places are settled inside sources 2 and 5",
                      rule)
        nearness = {"nearer": lambda d: d, "farther": lambda d: -d}
        level = {"higher": lambda v: -v, "lower": lambda v: v}

        def pick(spots):  # (level, distance), ordered as the text says
            return min(spots, key=lambda s: (nearness[first](s[1]), level[tie](s[0])))[0]

        self.assertEqual(pick([(Decimal("10.20"), Decimal("0.3")),
                               (Decimal("10.80"), Decimal("0.9"))]), Decimal("10.20"))
        self.assertEqual(pick([(Decimal("10.20"), Decimal("0.5")),
                               (Decimal("10.80"), Decimal("0.5"))]), Decimal("10.80"))
        self.assertEqual(higher, tie)

    def test_ground_level_worked_line(self):
        source5 = find(self, r"5\. `ground: spot levels between`: (.*?) 6\. `ground: contours`",
                       self.RULE)
        self.assertIn("a pit on a run with no spot level inside its outline", source5)
        a, s1, b, s2, spot, shown, result = find(
            self, r"spot levels " + NUM + r" at station 0\+(\d+) and " + NUM + r" at 0\+(\d+), "
            r"both on the centre line, pit centre at 0\+(\d+): (.+?) = " + NUM + r"\. ",
            source5)
        run, step = int(spot) - int(s1), int(s2) - int(s1)
        self.assertEqual(shown, "%s − (%s − %s) × %d ÷ %d" % (a, a, b, run, step))
        level = Decimal(a) - (Decimal(a) - Decimal(b)) * run / step
        self.assertEqual(level, Decimal(result))

    def test_walls_when_silent_slope_and_need_no_support(self):
        rule = flat(section("## 4. Sloped walls"))
        self.assertIn("walls are `sloped` from the bottom, at the slope found below (1.0 if none is printed)",
                      rule)
        self.assertIn("split the run where the crossing starts and stops", rule)
        self.assertIn("A pit is one piece: any crossing makes its walls vertical.", rule)
        params = {name: row["value"] for name, row in DEFAULTS["params"].items()}
        dig = {"od_mm": "300", "invert_depth_m": "2.5", "length_m": "20", "surface": "unpaved"}
        silent = trench(dict(dig, walls="sloped"), params)
        crossing = trench(dict(dig, walls="vertical"), params)
        self.assertIs(silent["needs_support"], False)
        self.assertIs(crossing["needs_support"], True)


class SpotLevels(unittest.TestCase):
    """Made-up cases, read with the limits, choices and step order the rule text states."""

    RULE = flat(section("## 2. Trench depth"))
    CASES = json.loads((ROOT / "tests" / "spot_level_examples.json").read_text("utf-8"))["cases"]
    NEAR = {"nearest": 1, "nearer": 1, "farthest": -1, "farther": -1}
    HIGH = {"higher": -1, "lower": 1}
    STEPS = ["One or more that count are at the spot's station:",
             "There are levels on both sides of the spot's station:",
             "There are levels on one side only:"]

    def setUp(self):
        source2 = find(self, r"2\. `ground: spot level`: (.*?) 3\. `ground: profile`", self.RULE)
        source5 = find(self, r"5\. `ground: spot levels between`: (.*?) 6\. `ground: contours`",
                       self.RULE)
        self.source2, self.source5 = source2, source5
        self.at_line = Decimal(find(self, r"for a run, within (\d+) m of its centre line and at "
                                    r"the spot's station\.", source2))
        self.at_station = Decimal(find(
            self, r"\*\*at the spot's station\*\* when it is within (\d+) m of it, measured along "
            r"the run\.", source2))
        self.band = Decimal(find(self, r"only spot levels within (\d+) m of the run's centre line "
                                 r"count\. Take the first of these steps that fits:", source5))
        self.tags = re.findall(r"\d\. `(ground: [^`]+)`", self.RULE)
        self.steps = re.findall(r"- \*\*([^*]+)\*\*", source5)
        # For each pick: nearness first, then height, then (on a side) nearness along the run.
        self.at_spot = find(self, r"use the (\w+) one by straight-line plan distance; if they are "
                            r"equally near, use the (\w+);", source2)
        self.own = find(self, r"use the (\w+) of them as printed; if equally near, the (\w+)\.",
                        source5)
        self.side = find(
            self, r"pick one on each side, the (\w+) to the spot on that side\. If two on the same "
            r"side are equally near, pick the (\w+); if they are also equally high, the one (\w+) "
            r"along the run\.", source5)
        self.off_run = find(self, r"Off any run \(a pit on its own\), use the (\w+) spot level; if "
                            r"equally near, the (\w+)\. Nearest always means by straight-line plan "
                            r"distance\.", source5)

    def pick(self, levels, words):
        near, high, along = (*words, "nearer")[:3]
        return min(levels, key=lambda v: (
            self.NEAR[near] * (v[1] ** 2 + v[2] ** 2), self.HIGH[high] * v[0],
            self.NEAR[along] * abs(v[1])))

    def own_station(self, levels):
        here = [v for v in levels if abs(v[1]) <= self.at_station]
        return self.pick(here, self.own)[0] if here else None

    def both_sides(self, levels):
        sides = [v for v in levels if v[1] < 0], [v for v in levels if v[1] > 0]
        if not all(sides):
            return None
        (a, s1, _), (b, s2, _) = (self.pick(side, self.side) for side in sides)
        return a + (b - a) * -s1 / (s2 - s1)

    def one_side(self, levels):
        return self.pick(levels, self.side)[0]

    def read(self, case):
        spot = {k: Decimal(v) for k, v in case["spot"].items() if k != "kind"}
        kind = case["spot"]["kind"]
        along, off = ("x_m", "y_m") if kind == "off_run" else ("station_m", "offset_m")
        levels = [(Decimal(row["level"]), Decimal(row[along]) - spot[along],
                   Decimal(row[off]) - spot.get(off, 0)) for row in case["levels"]]
        if kind == "run":
            at = [v for v in levels if abs(v[1]) <= self.at_station and abs(v[2]) <= self.at_line]
        elif "radius_m" in spot:
            at = [v for v in levels if v[1] ** 2 + v[2] ** 2 <= spot["radius_m"] ** 2]
        else:
            at = [v for v in levels
                  if abs(v[1]) <= spot["half_station_m"] and abs(v[2]) <= spot["half_offset_m"]]
        found = {"ground: " + name: Decimal(case[name]) for name in ("profile", "section")
                 if name in case}
        if at:
            found["ground: spot level"] = self.pick(at, self.at_spot)[0]
        # The band is measured from the centre line, not from a pit's centre.
        counted = levels if kind == "off_run" else [
            v for v in levels if abs(v[2] + spot.get(off, 0)) <= self.band]
        if counted and kind == "off_run":
            found["ground: spot levels between"] = self.pick(counted, self.off_run)[0]
        elif counted:
            steps = dict(zip(self.STEPS, (self.own_station, self.both_sides, self.one_side)))
            values = (steps[step](counted) for step in self.steps)
            found["ground: spot levels between"] = next(v for v in values if v is not None)
        return next(((tag, found[tag]) for tag in self.tags if tag in found), (None, None))

    def test_every_case_has_the_expected_answer(self):
        self.assertEqual(len(self.CASES), 18)
        self.assertEqual(self.steps, self.STEPS)
        for case in self.CASES:
            with self.subTest(case["id"]):
                want = case["expected"]
                level = None if want["level"] is None else Decimal(want["level"])
                self.assertEqual(self.read(case), (want["source"], level))
                self.assertNotEqual((want["source"], want["level"]),
                                    (case["wrong"]["source"], case["wrong"]["level"]))

    def test_same_side_tie_in_height_takes_the_nearer_station(self):
        """The fault hunt's case: 10.00 twice, 5 m from the spot, at stations 96 and 95."""
        case = {"spot": {"kind": "run", "station_m": "100"}, "levels": [
            {"level": "10.00", "station_m": "95", "offset_m": "0"},
            {"level": "10.00", "station_m": "96", "offset_m": "3"},
            {"level": "19.00", "station_m": "105", "offset_m": "0"}]}
        self.assertEqual(self.read(case), ("ground: spot levels between", Decimal("14.00")))

    def test_the_band_is_from_the_centre_line_for_a_pit_off_it(self):
        """The re-check's case: 5.5 m off the line, but 4.5 m from a pit centred 1 m off it."""
        case = {"spot": {"kind": "pit_on_run", "station_m": "100", "offset_m": "1", "radius_m": "1.5"},
                "levels": [{"level": "16.00", "station_m": "100", "offset_m": "5.5"},
                           {"level": "12.00", "station_m": "96", "offset_m": "0"},
                           {"level": "14.00", "station_m": "104", "offset_m": "0"}]}
        self.assertEqual(self.read(case), ("ground: spot levels between", Decimal("13.00")))

    def test_what_the_steps_must_not_do(self):
        for words in (
            "Along and off the run are measured separately, so a level 1 m along and 1 m off counts.",
            "(a pit, a slab), its edge included, never the wider top of a sloped dig;",
            "This 1 m is only for spot levels: sources 3 and 4 are read at the exact station.",
        ):
            self.assertIn(words, self.source2)
        for words in (
            "Never skip it because a level further along the run is nearer, and never interpolate.",
            "The two sides are never compared with each other.",
            "pick one the same way and use it as printed.",
            "Never average levels, and never carry a slope past the last level printed. Only a long pit (below) "
            "has its own way.",
            "For a pit, the spot is its centre: its station, and every straight-line distance, are "
            "taken from there. The 5 m limit is always measured from the run's centre line.",
            "In sources 3 to 5, a pit where runs meet belongs to the run with the largest pipe. If "
            "those are equal, take the first source that any of them gives; if more than one gives "
            "it, the higher level.",
        ):
            self.assertIn(words, self.source5)

    def test_own_station_worked_line(self):
        spot, *near, off, a, s1, b, s2, level, wrong = find(
            self, r"a run spot at 0\+(\d+); spot levels " + NUM + r" at 0\+(\d+), (\d+) m off the "
            r"centre line, " + NUM + r" at 0\+(\d+) and " + NUM + r" at 0\+(\d+), both on it\..*? "
            r"so the level is " + NUM + r", not " + NUM + r" between the other two", self.source5)
        case = {"spot": {"kind": "run", "station_m": spot}, "levels": [
            {"level": near[0], "station_m": near[1], "offset_m": off},
            {"level": a, "station_m": s1, "offset_m": "0"},
            {"level": b, "station_m": s2, "offset_m": "0"}]}
        self.assertEqual(self.read(case), ("ground: spot levels between", Decimal(level)))
        case["levels"].pop(0)
        self.assertEqual(self.read(case)[1], Decimal(wrong))


class PitShape(unittest.TestCase):
    RULE = section("## 5. Overlaps")
    CONE = "π × D ÷ 3 × (R² + R × r + r²)"
    PRISMOID = "D ÷ 6 × (A1 + 4 × Am + A2)"

    def test_formulas_as_written(self):
        rule = flat(self.RULE)
        self.assertIn("vertical walls: A1 × D", rule)
        self.assertIn("radius R = r + D × slope: " + self.CONE, rule)
        self.assertIn("square corners: " + self.PRISMOID + ",", rule)
        # The prismoid gives A x D when top and bottom are the same.
        same = Decimal("3.24")
        self.assertEqual(four(formula(self.PRISMOID, D=Decimal(2), A1=same, Am=same, A2=same)),
                         four(same * 2))

    def test_round_pit_worked_line(self):
        across, clearance, depth, slope, r_shown, top_shown, depth_shown, squares, cone_shown, \
            square_shown, more = find(
                self, r"round base " + NUM + r" m across, clearance " + NUM + r", depth " + NUM +
                r", slope " + NUM + r": r = " + NUM + r", R = " + NUM + r"; volume = π × " + NUM +
                r" ÷ 3 × \(([^)]+)\) = " + NUM + r" m3\. A square pit round the same base would "
                r"give " + NUM + r" m3, (\d+) percent more", self.RULE)
        self.assertEqual(Decimal(depth_shown), Decimal(depth))
        r = (Decimal(across) + 2 * Decimal(clearance)) / 2
        top = r + Decimal(depth) * Decimal(slope)
        self.assertEqual((r, top), (Decimal(r_shown), Decimal(top_shown)))
        self.assertEqual([Decimal(x) for x in squares.split(" + ")], [top * top, top * r, r * r])
        cone_text, prismoid_text = find(
            self, r"radius R = r \+ D × slope: (.+?); - sloped rectangular pit, square corners: "
            r"(.+?), where Am", self.RULE)
        cone = formula(cone_text, D=Decimal(depth), R=top, r=r)
        bottom, upper = (2 * r) ** 2, (2 * top) ** 2
        square = formula(prismoid_text, D=Decimal(depth), A1=bottom, A2=upper,
                         Am=(r + top) ** 2)
        self.assertEqual((four(cone), four(square)), (cone_shown, square_shown))
        self.assertEqual(round((square / cone - 1) * 100), int(more))

    def test_shape_follows_the_base_outline(self):
        rule = flat(self.RULE)
        self.assertIn("Size and shape both use this one outline, whatever the shape of the "
                      "structure above it.", rule)
        self.assertIn("a round structure on a square base gets a square pit", rule)
        self.assertNotIn("Never a square pit", TEXT)
        how = HOW["excavation_structure"]
        self.assertIn("whatever the structure above it", how)
        self.assertIn("a square outline a square pit", how)


class CountedOnce(unittest.TestCase):
    RULE = section("## 5. Overlaps")

    def test_matchline_worked_line(self):
        self.assertIn("the part drawn past the matchline on either sheet is never measured",
                      flat(self.RULE))
        start, line, end, first, second, total = find(
            self, r"a run from a structure at 0\+(\d+) on sheet \S+ to the matchline at "
            r"0\+(\d+), carrying on along \S+ to a structure at 0\+(\d+), is one run of "
            r"(\d+) \+ (\d+) = (\d+) m, not two runs\.", self.RULE)
        pieces = [int(line) - int(start), int(end) - int(line)]
        self.assertEqual(pieces, [int(first), int(second)])
        self.assertEqual(sum(pieces), int(total))

    def test_plan_length_worked_line(self):
        self.assertIn("read from the first of these: the plan stations of the two structure "
                      "centres; else a dimension printed on the plan between them; else scaled",
                      flat(self.RULE))
        start, end, stations, dimension, a, b, c, difference, used = find(
            self, r"plan stations 0\+" + NUM + r" to 0\+" + NUM + r" give " + NUM +
            r" m; a plan dimension says " + NUM + r" m; \|(\S+) − (\S+)\| ÷ (\S+) = " + NUM +
            r", over 2 percent, so " + NUM + r" m is used", self.RULE)
        length = Decimal(end) - Decimal(start)
        self.assertEqual(length, Decimal(stations))
        self.assertEqual(Decimal(used), length)
        self.assertEqual((a, b, c), (dimension, stations, dimension))
        self.assertEqual(agree(dimension, stations, "0.02"),
                         {"agree": False, "difference": difference})

    def test_surface_worked_line(self):
        rule = section("## 12. Site cut")
        self.assertIn("come from those surfaces, not from the PDF sections", flat(rule))
        self.assertIn("FreeBid choice, approved 17 Dec 2026; no public source checked.",
                      flat(rule))
        existing, design, width, length, flat_cut = find(
            self, r"existing ground flat at " + NUM + r" and design formation flat at " + NUM +
            r" over a (\d+) × (\d+) m area give a cut of \S+ × \S+ × \S+ = " + NUM + r" m3",
            rule)
        corner, centre, dished, sections = find(
            self, r"each joining two corners at " + NUM + r" to the centre at " + NUM +
            r", .*? = " + NUM + r" m3\. Sections drawn only along the edges .*? give " + NUM +
            r" m3", rule)
        w, h, top = int(width), int(length), Decimal(existing)
        corners = [(0, 0), (w, 0), (w, h), (0, h)]
        depth = top - Decimal(design)
        level = [((0, 0, depth), (w, 0, depth), (w, h, depth)),
                 ((0, 0, depth), (w, h, depth), (0, h, depth))]
        self.assertEqual(surface_volume(level), Decimal(flat_cut))
        middle = (w // 2, h // 2, top - Decimal(centre))
        edge = top - Decimal(corner)
        four_triangles = [((x1, y1, edge), (x2, y2, edge), middle)
                          for (x1, y1), (x2, y2) in zip(corners, corners[1:] + corners[:1])]
        self.assertEqual(four(surface_volume(four_triangles)), dished)
        self.assertEqual(Decimal(sections), edge * w * h)
        self.assertFalse(agree(sections, dished, "0.02")["agree"])


class HowFinely(unittest.TestCase):
    RULE = section("### 13.5 How each part is measured")

    def counter(self):
        """The per-direction count exactly as the rule writes it."""
        times, plus = find(self, r"count = floor\(\(length − (\d+) × edge distance\) ÷ "
                                 r"spacing\) \+ (\d+), and never fewer than 1\.", self.RULE)
        self.assertIn("The edge distance is as printed, or worked only from printed figures; where "
                      "none is printed it is half the spacing", flat(self.RULE))

        def count(length, spacing, edge=None):
            spacing = Decimal(spacing)
            edge = spacing / 2 if edge is None else Decimal(edge)
            return max(1, floor((Decimal(length) - int(times) * edge) / spacing) + int(plus))
        return count

    def test_rectangle_worked_line(self):
        count = self.counter()
        along, up, spacing, n1, n2, total, area, square, ratio = find(
            self, r"a face " + NUM + r" × " + NUM + r" m, dowels at " + NUM + r" m both ways, "
            r"no edge distance drawn: .*? so (\d+) × (\d+) = (\d+) dowels\. Area ÷ spacing² "
            r"would give " + NUM + r" ÷ " + NUM + r" = " + NUM + r"\.", self.RULE)
        self.assertEqual((count(along, spacing), count(up, spacing)), (int(n1), int(n2)))
        self.assertEqual(int(n1) * int(n2), int(total))
        self.assertEqual(Decimal(along) * Decimal(up), Decimal(area))
        self.assertEqual(Decimal(spacing) ** 2, Decimal(square))
        self.assertEqual(round(Decimal(area) / Decimal(square), 2), Decimal(ratio))

    def test_trapezoid_worked_line(self):
        count = self.counter()
        self.assertIn("Rows run parallel to the face's longest straight edge", flat(self.RULE))
        high, wide, narrow, spacing, rows, places, widths, terms, total, other = find(
            self, r"a trapezoid " + NUM + r" m high, narrowing from " + NUM + r" m to " + NUM +
            r" m, at " + NUM + r" m both ways, no edge distance drawn: (\d+) rows, at "
            r"([\d., and]+) m from the \S+ m edge, where the face is ([\d., and]+) m wide; "
            r"([\d +]+) = (\d+) pieces\. Starting from the narrow edge would give (\d+),",
            self.RULE)
        numbers = lambda text: [Decimal(x) for x in re.split(r", | and ", text)]  # noqa: E731
        high, wide, narrow, spacing = map(Decimal, (high, wide, narrow, spacing))

        words = {"one": 1, "two": 2, "three": 3}
        first, step = find(self, r"the first row sits (\w+) edge distances? from that edge, each "
                                 r"next row (\w+) spacings? further", self.RULE)

        def pieces(start, end):
            edge = spacing / 2
            lines = [words[first] * edge + words[step] * spacing * k
                     for k in range(count(high, spacing))]
            sizes = [start + (end - start) * y / high for y in lines]
            return lines, sizes, [count(size, spacing) for size in sizes]

        lines, sizes, counts = pieces(wide, narrow)
        self.assertEqual(len(lines), int(rows))
        self.assertEqual((lines, sizes), (numbers(places), numbers(widths)))
        self.assertEqual(counts, [int(x) for x in terms.split(" + ")])
        self.assertEqual(sum(counts), int(total))
        self.assertEqual(sum(pieces(narrow, wide)[2]), int(other))

    def test_joined_pieces_count_as_one(self):
        rule = flat(self.RULE)
        self.assertIn("the pieces that are joined to one another are one thing, and their number "
                      "goes in the sum. Pieces that are not joined count one each.", rule)
        self.assertIn("**Pieces with no mark and no name** that are joined to one another, directly "
                      "or through other such pieces, are one thing.", rule)
        self.assertIn("`6 bollards at 2 m`: that is 6", rule)
        self.assertIn("this rule wins and the schedule's words go in the sum", rule)

    def test_removals_worked_lines(self):
        rule = flat(self.RULE)
        near = int(find(self, r"symbols of the same kind whose centres are within (\d+) m of each "
                              r"other on plan", self.RULE))
        bollards, apart, counted = find(
            self, r"On one drawing, each symbol is a separate thing, however close it is to "
            r"another: (\d+) bollards drawn " + NUM + r" m apart on one sheet are (\d+)\.",
            self.RULE)

        def same_thing(gap, same_drawing):
            return not same_drawing and Decimal(gap) <= near

        self.assertEqual(int(bollards) - same_thing(apart, True), int(counted))
        self.assertTrue(same_thing(apart, False))  # on two documents they would be one

        def count(marked, shown, clause):
            if clause == "all":
                return marked + (shown - marked)
            return clause if marked == 0 else max(marked, clause)

        shown = int(find(self, r"existing-conditions drawing shows (\d+) signs:", self.RULE))
        number, result = find(self, r"the specification says remove (\d+) signs, and no drawing "
                                    r"marks any: the count is (\d+);", self.RULE)
        self.assertEqual(count(0, shown, int(number)), int(result))
        self.assertLess(int(result), shown)  # never the drawings' larger count
        number, marked, of, result = find(
            self, r"the specification says remove (\d+) signs, and the demolition drawing marks "
            r"(\d+) of the (\d+): the count is (\d+);", self.RULE)
        self.assertEqual(int(of), shown)
        self.assertEqual(count(int(marked), shown, int(number)), int(result))
        marked, of, first, more, result = find(
            self, r"the specification says remove all signs, and the demolition drawing marks "
            r"(\d+) of the (\d+): (\d+) marked, then (\d+) more by the all clause, so (\d+)\.",
            self.RULE)
        self.assertEqual((int(of), int(first), int(more)), (shown, int(marked), shown - int(marked)))
        self.assertEqual(count(int(marked), shown, "all"), int(result))
        self.assertIn("never the drawings' larger count of what is there", rule)
        how = HOW["removal_other"]
        for words in ("On one drawing each symbol is a separate thing, however close",
                      "within 1 m of each other on plan are one thing",
                      "else the larger of the marked count and that number"):
            self.assertIn(words, how)

    def test_specification_only_count_has_a_kind(self):
        rule = flat(self.RULE)
        self.assertIn("A count taken from the specification's text has kind `drawing`", rule)
        kinds = flat(section("### 13.6 What a run writes, and what is compared"))
        self.assertIn("printed in the job's documents (a drawing, a schedule, or the "
                      "specification's text)", kinds)

    def test_fence_and_gate(self):
        self.assertIn("A fence run ends at a gate post, so a gate splits a fence into two runs.",
                      flat(self.RULE))
        first, second, runs, gates, total = find(
            self, r"(\d+) m of fence, a double gate, then (\d+) m of fence: (\d+) fence runs \+ "
            r"(\d+) gate = (\d+)\.", self.RULE)
        drawn = ["fence"] * int(first) + ["gate"] + ["fence"] * int(second)  # one entry a metre
        fence_runs = len([1 for k, piece in enumerate(drawn)
                          if piece == "fence" and (k == 0 or drawn[k - 1] != "fence")])
        self.assertEqual((fence_runs, drawn.count("gate")), (int(runs), int(gates)))
        self.assertEqual(fence_runs + drawn.count("gate"), int(total))
        self.assertIn("fence, gate, fence is 3", HOW["removal_other"])

    def test_rows_across_an_opening(self):
        count = self.counter()
        self.assertIn("A row line that only touches an opening's edge is solid.", flat(self.RULE))
        (width, height, spacing, hole_wide, hole_high, sill, side, rows, places, crossing, at,
         left, right, each, others, full, a, b, c, d, total) = find(
            self, r"a wall " + NUM + r" × " + NUM + r" m at " + NUM + r" m both ways, no edge "
            r"distance drawn, with an opening " + NUM + r" m wide and " + NUM + r" m high, its "
            r"sill " + NUM + r" m up and " + NUM + r" m of wall on each side: (\d+) rows, at "
            r"([\d., and]+) m; the (\d+) rows at ([\d., and]+) m cross the opening and get "
            r"(\d+) \+ (\d+) = (\d+) each, the other (\d+) get (\d+) each; (\d+) × (\d+) \+ "
            r"(\d+) × (\d+) = (\d+) pieces\.", self.RULE)
        numbers = lambda text: [Decimal(x) for x in re.split(r", | and ", text)]  # noqa: E731
        width, height, spacing, hole_wide, sill, side = map(
            Decimal, (width, height, spacing, hole_wide, sill, side))
        self.assertEqual(2 * side + hole_wide, width)
        lines = [spacing / 2 + spacing * k for k in range(count(height, spacing))]
        self.assertEqual((len(lines), lines), (int(rows), numbers(places)))
        top = sill + Decimal(hole_high)
        cut = [y for y in lines if sill < y < top]
        self.assertEqual((len(cut), cut), (int(crossing), numbers(at)))
        per_row = [count(side, spacing) + count(side, spacing) if y in cut else count(width, spacing)
                   for y in lines]
        self.assertEqual((count(side, spacing), count(side, spacing)), (int(left), int(right)))
        self.assertEqual(int(left) + int(right), int(each))
        self.assertEqual((len(lines) - len(cut), count(width, spacing)), (int(others), int(full)))
        self.assertEqual((a, b, c, d), (others, full, crossing, each))
        self.assertEqual(sum(per_row), int(total))


class RunFile(unittest.TestCase):
    RULE = section("### 13.6 What a run writes, and what is compared")

    def runs(self):
        return example_runs(self)

    def test_example_scores_as_written(self):
        runs = self.runs()
        result = score(runs)
        self.assertTrue(result["pass"])
        rows = {row["item"]: row for row in result["rows"]}
        self.assertEqual({key: row["status"] for key, row in rows.items()},
                         dict.fromkeys(rows, "agree"))
        text = flat(self.RULE)
        wall, pipe = rows["item_5/concrete_wall"], rows["item_6"]
        self.assertIn("which differs by %s and agrees" % wall["difference"], text)
        self.assertIn("The pipe runs differ by %s and agree" % pipe["difference"], text)
        self.assertIn("the worse is %s, %s off, reported as `against_printed` only"
                      % (format(Decimal(pipe["low"]).normalize(), "f"), pipe["against_printed"]["difference"]), text)
        self.assertIn("The form printed item 6 as `1,000 m`, written `1000`.", text)

    def test_every_sum_gives_its_quantity(self):
        for run in self.runs():
            for row in run["items"]:
                with self.subTest(run=run["run"], item=row["item"]):
                    self.assertNotIn("parts", row)
                    if "printed_unit" in row:
                        self.assertEqual(row["unit"], unit_for(row["printed_unit"]))
                    else:
                        self.assertIn(row["unit"], UNITS)
                    self.assertEqual(four(worked_sum(row["sum"])), four(row["quantity"]))
                    if "/" in row["item"]:
                        line, code = row["item"].split("/")
                        self.assertIn(line, {other["item"] for other in run["items"]})
                        self.assertIn(code, CODES)
                        self.assertNotIn("printed_quantity", row)
                    elif row["unit"] == "lump sum":
                        self.assertEqual((row["quantity"], row["kind"], row["sum"]),
                                         ("1", "drawing", "1"))

    def test_printed_number_is_plain_decimal_text(self):
        self.assertIn("printed `1,000.5` is written `1000.5`", flat(section(
            "### 13.1 Every run measures")))
        runs = self.runs()
        runs[0]["items"][-1]["printed_quantity"] = "1,000"
        with self.assertRaises(MeasureError):
            score(runs)

    def test_runs_that_copy_different_printed_numbers(self):
        rule = flat(section("### 13.1 Every run measures"))
        self.assertIn("`printed` shows `differs`, and there is no `against_printed`", rule)
        one, other = find(self, r"different texts, even for the same number \(`(\d+)` and "
                                r"`([\d.]+)`\)", section("### 13.1 Every run measures"))
        self.assertEqual(Decimal(one), Decimal(other))
        runs = self.runs()
        runs[0]["items"][3]["printed_quantity"] = one
        runs[1]["items"][3]["printed_quantity"] = other
        row = {row["item"]: row for row in score(runs)["rows"]}["item_6"]
        self.assertEqual((row["status"], row["printed"]), ("agree", "differs"))
        self.assertNotIn("against_printed", row)

    def test_a_run_that_copied_nothing(self):
        self.assertIn("ignoring any run that left `printed_quantity` out", flat(
            section("### 13.1 Every run measures")))
        runs = self.runs()
        del runs[1]["items"][3]["printed_quantity"]
        row = {row["item"]: row for row in score(runs)["rows"]}["item_6"]
        self.assertEqual(row["printed"], "1000")
        self.assertEqual(row["against_printed"]["difference"], "0.0150")

    def test_printed_and_all_unresolved(self):
        self.assertIn("It goes to a person like any other row that every run marks unresolved (13.6).",
                      flat(section("### 13.1 Every run measures")))
        self.assertIn("Where every run marks it unresolved in the same unit, the runs agree that the documents do not give it: "
                      "it goes on the list `for_a_person`, a person settles it once, and it does not fail the job. Where only "
                      "some runs do, it fails.", flat(self.RULE))
        runs = self.runs()
        for run in runs:
            run["items"][3].update(kind="unresolved", quantity=None)
        result = score(runs)
        row = {row["item"]: row for row in result["rows"]}["item_6"]
        self.assertEqual((row["status"], row["printed"]), ("unresolved_all", "1000"))
        self.assertEqual((result["pass"], result["for_a_person"]), (True, ["item_6"]))
        runs[0]["items"][3].update(kind="drawing", quantity="985.0000")
        result = score(runs)
        self.assertEqual((result["pass"], result["for_a_person"]), (False, []))

    def test_open_is_still_presence_only(self):
        self.assertIn("for `<line key>/open` only its presence is compared", flat(self.RULE))
        runs = self.runs()
        for run, quantity in zip(runs, ("1", "3")):
            run["items"].append({"item": "item_5/open", "words": "odd thing", "unit": "each",
                                 "quantity": quantity, "kind": "drawing", "sheet": "S-2",
                                 "sum": quantity})
        row = {row["item"]: row for row in score(runs)["rows"]}["item_5/open"]
        self.assertEqual(row["status"], "open_present")

    def test_job_with_no_form(self):
        self.assertIn("the `work` row's `sheet` is the words `no form`, its `words` is `work`",
                      flat(section("### 13.4 Jobs without a printed form")))
        work = {"item": "work", "words": "work", "unit": "lump sum", "quantity": "1",
                "kind": "drawing", "sheet": "no form", "sum": "1"}
        general = dict(work, item="work/general", words="mobilization", sheet="G-1")
        runs = [{"job": "made-up job", "run": name, "item_list": "standard", "coverage": [],
                 "open": [], "items": [work, general]} for name in ("r1", "r2")]
        self.assertTrue(score(runs)["pass"])


class Unresolved(unittest.TestCase):
    RULE = section("### 13.7 Parts partly measured, or waiting on another")

    def rows(self):
        found = blocks(self.RULE)
        self.assertEqual(len(found), 1)
        return found[0]

    def test_one_form(self):
        self.assertIn("There is one form for every such part, whatever the reason",
                      flat(self.RULE))
        for row in self.rows():
            with self.subTest(item=row["item"]):
                self.assertEqual(row["kind"], "unresolved")
                done, missing = row["sum"].split("not measured: ")
                for key in re.findall(r"waits on (\S+)", missing):
                    self.assertIn(key.split("/")[1], CODES)
                if row["quantity"] is None:
                    self.assertEqual(done, "")
                else:
                    self.assertEqual(four(worked_sum(done.rstrip("; "))), row["quantity"])

    def test_two_runs_that_follow_it_hold_the_same_keys(self):
        runs = example_runs(self)
        for run in runs:
            run["items"] += self.rows()
        result = score(runs)
        self.assertTrue(result["same"])
        self.assertTrue(result["pass"])
        self.assertEqual(result["for_a_person"], sorted(row["item"] for row in self.rows()))
        statuses = {row["item"]: row["status"] for row in result["rows"]}
        for row in self.rows():
            self.assertEqual(statuses[row["item"]], "unresolved_all")
        self.assertIn("the scorer reports it as `unresolved_all`, never compares the numbers, and lists its key in "
                      "`for_a_person`. The row's `runs` holds each run's subtotal, words and sum.", flat(self.RULE))
        self.assertIn("It does not fail the job, unless a checked key is used and does not also call the row unresolved in "
                      "the same unit.", flat(self.RULE))
        key = {row["item"]: {"quantity": row["low"], "unit": row["units"][0]} for row in result["rows"] if "low" in row}
        gaps = {row["item"]: {"quantity": None, "unit": row["unit"], "kind": "unresolved"} for row in self.rows()}
        self.assertTrue(score(runs, reference={**key, **gaps})["pass"])
        gaps[self.rows()[0]["item"]].update(quantity="15.0000", kind="drawing")
        self.assertFalse(score(runs, reference={**key, **gaps})["pass"])

    def test_leaving_one_out_would_break_the_key_match(self):
        runs = example_runs(self)
        runs[0]["items"] += self.rows()
        runs[1]["items"] += self.rows()[:1]
        self.assertFalse(score(runs)["same"])



def unit_table():
    """Rule 14's table: each unit with the spellings it is never written as."""
    rule = section("## 14. One spelling for each unit")
    rows = re.findall(r"^\| `([^`]+)` \| [^|]+ \| ([^|]+) \|$", rule, re.MULTILINE)
    return {unit: [other.strip().lower() for other in others.split(", ")] for unit, others in rows}


def unit_for(printed):
    """A line's unit from its printed unit, as rule 14 says: never converted."""
    key = printed.strip().lower()
    for unit, others in unit_table().items():
        if key == unit or key in others:
            return unit
    return re.sub(r"\.$", "", printed.lower())


class Units(unittest.TestCase):
    def test_printed_units_outside_the_table(self):
        rule = section("## 14. One spelling for each unit")
        for printed in find(self, r"printed `([^`]+)`, `([^`]+)` or `([^`]+)`\)", rule):
            with self.subTest(printed=printed):
                self.assertIn(unit_for(printed), UNITS)
        stays, kept = find(self, r"`([^`]+)` stays `([^`]+)`", rule)
        self.assertEqual(unit_for(stays), kept)
        printed, unit = find(self, r"`([^`]+)` becomes `([^`]+)`", rule)
        self.assertEqual(unit_for(printed), unit)
        self.assertIn("A printed unit is never converted to another unit.", flat(rule))
        self.assertNotIn("cm", unit_table()["m3"])  # a centimetre must never become m3

    def table(self):
        rule = section("## 14. One spelling for each unit")
        return {match.group(1) for match in re.finditer(r"^\| `([^`]+)` \|", rule, re.MULTILINE)}

    def test_table_is_the_fixed_list(self):
        self.assertEqual(self.table(), UNITS)

    def test_rule_files_use_only_those_spellings(self):
        for part in PARTS:
            with self.subTest(code=part["code"]):
                self.assertIn(part["unit"], UNITS)
        for item in ITEMS:
            with self.subTest(item=item["code"]):
                self.assertIn(item["unit"], UNITS)

    def test_never_tonne(self):
        self.assertIn("| `t` | tonne, 1000 kg | tonne, tonnes, mt, MT |", TEXT)
        units = {part["unit"] for part in PARTS} | {item["unit"] for item in ITEMS}
        self.assertTrue(units.isdisjoint({"tonne", "tonnes", "LS", "ea", "m²", "m³"}))


if __name__ == "__main__":
    unittest.main()
