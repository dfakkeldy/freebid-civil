# Measuring rules

One way to measure a buried-pipe or site job, so two separate measurements of
the same drawings can be compared number by number. The code is
`freebid/measure.py`; the default values are in `rules/measuring_defaults.json`;
the standard items are in `rules/standard_items.json`; the part codes for
lump-sum lines and jobs without trenches are in `rules/lump_sum_parts.json`
(rule 13).

Each rule names its public source or says it is a FreeBid choice and why.
Where the Nova Scotia *Standard Specification for Municipal Services* (the
"Blue Book") would decide a figure, the rule says **waiting for the Blue
Book**: FreeBid has not bought it, so the figure shown is a public stand-in
and must be checked against the Blue Book, or the job's own specification,
before it prices anything.

## The trench in one picture

```
  |<--------- top width (sloped walls) ---------->|
  \  ground                                       /   ---
   \                                             /     ^
    \             backfill (native)             /      |
     \.............................................  - |  D = invert depth
      \  [ pipe zone: width W, height Z ]     /   Z  |    + bedding below
       \      cover above, pipe, bedding     /    -  v
        \___________________________________/        ---
        |<---------------- W -------------->|

  With vertical walls, top width = W and the sides go straight down.
```

Z = bedding below + OD + cover above: the pipe zone.

Words used below: **OD** is the pipe's outside diameter. **L** is the run's
length. **W** is the trench width at the bottom. **D** is the trench depth.
**Z** is the height of the pipe zone.

## 1. Trench width

W = the larger of the minimum width and OD + 2 × side clearance.

- Side clearance: 0.3 m a side. Table 2 of the [PPI Handbook, ch. 7][ppi]
  gives minimum widths in stable ground: 12 in for nominal sizes under 3 in,
  OD + 12 in (about 0.15 m a side) from 3 through 24 in, and OD + 24 in
  (0.3 m a side) above 24 through 63 in. It adds that the width may need to
  grow for compaction equipment, and that for pipe of 18 in and larger the
  clearance is typically 12 to 18 in (0.3 to 0.46 m) a side. FreeBid uses
  0.3 m a side for every size: one rule, the low end of that range. **Waiting
  for the Blue Book.**
- Pipe above 63 in nominal (about 1600 mm), or in unstable ground, is outside
  Table 2. Its width is a FreeBid choice made per job and written down,
  **waiting for the Blue Book**.
- Minimum width: 0.6 m. FreeBid choice: room for a person and a plate
  compactor. **Waiting for the Blue Book.**
- W is measured at the bottom. Sloped walls add width above it (rule 4).

## 2. Trench depth

D = invert depth + bedding below.

- Invert depth here is from the ground the trench is dug from to the
  underside of the pipe barrel. If a drawing gives the inside invert, add the
  wall thickness first. FreeBid choice: it keeps the pipe zone sitting on the
  trench bottom.
- The ground the trench is dug from is the existing ground on the drawings.
  Only when the job's drawings or sequence put site grading before the pipe
  is it the graded surface instead. The measurement writes down which one it
  used. FreeBid choice: site cut and fill are their own items (rule 12), so
  the trench must not quietly absorb or repeat them.
- **Where to read the ground level.** Take the first source in this list
  that the job gives at the spot, and start the sum with its tag:
  1. `ground: surface file`: an existing-ground surface supplied as a file
     (rule 12), read at the spot;
  2. `ground: spot level`: an existing spot level printed at the spot.
     **At the spot** means inside the plan outline of the bottom of the part
     being measured (a pit, a slab), its edge included, never the wider top
     of a sloped dig; for a run, within 1 m of its centre line and at the
     spot's station. A spot level is **at the spot's station** when it is
     within 1 m of it, measured along the run. This 1 m is only for spot
     levels: sources 3 and 4 are read at the exact station. Along and off the
     run are measured separately, so a level 1 m along and 1 m off counts. If
     two spot levels qualify, use the nearer one by straight-line plan
     distance; if they are equally near, use the higher;
  3. `ground: profile`: the existing ground line of the run's profile at
     the spot's station, as printed there, else scaled;
  4. `ground: section`: the existing ground line of a cross-section drawn
     through the spot, as printed there, else scaled;
  5. `ground: spot levels between`: existing spot levels printed elsewhere
     on the plan sheet that shows the spot. On a run, only spot levels
     within 5 m of the run's centre line count. Take the first of these steps
     that fits:
     - **One or more that count are at the spot's station:** use the nearest
       of them as printed; if equally near, the higher. Never skip it because
       a level further along the run is nearer, and never interpolate.
     - **There are levels on both sides of the spot's station:** pick one on
       each side, the nearest to the spot on that side. If two on the same
       side are equally near, pick the higher; if they are also equally high,
       the one nearer along the run. Then interpolate in a straight line
       between the two picked, by their stations. The two sides are never
       compared with each other.
     - **There are levels on one side only:** pick one the same way and use it
       as printed.

     Off any run (a pit on its own), use the nearest spot level; if equally
     near, the higher. Nearest always means by straight-line plan distance.
     Never average levels, and never carry a slope past the last level
     printed. For a pit, the spot is its centre: its station, and every
     straight-line distance, are taken from there. The 5 m limit is always
     measured from the run's centre line. In sources 3 to 5, a pit where runs
     meet belongs to the run with the largest pipe. If those are equal, take
     the first source that any of them gives; if more than one gives it, the
     higher level.

     Worked line (made up): a run spot at 0+060; spot levels 12.60 at 0+060,
     3 m off the centre line, 11.00 at 0+050 and 11.40 at 0+070, both on it.
     The 12.60 is at the spot's station and within 5 m, so the level is 12.60,
     not 11.20 between the other two. Worked line
     (made up): a run spot at 0+020; spot levels 10.00 at 0+010, 1 m off
     the centre line, 10.00 at 0+030, 2 m off, and 13.00 on a bank at
     0+021, 6 m off. The 13.00 is the nearest, but it is more than 5 m off,
     so it does not count: the level is 10.00 between 10.00 and 10.00.
     Worked line (made up), a pit on a run with no spot level inside its
     outline: spot levels 12.40 at station 0+000 and 11.60 at 0+040, both
     on the centre line, pit centre at 0+025:
     12.40 − (12.40 − 11.60) × 25 ÷ 40 = 11.90. The pit's level is 11.90;
  6. `ground: contours`: existing contours on the plan sheet that shows the
     spot. Interpolate in a straight line between the two contours on
     either side, along the shortest line through the spot that joins
     them. Outside the outermost contour, use that contour's level;
  7. `ground: rim level`: the rim or cover level printed for the structure
     at the spot, as a stand-in for existing ground;
  8. `ground: finished grade`: a finished-grade or top-of-pavement level
     printed at the spot, as a stand-in for existing ground;
  9. none of these: the depth is unresolved (rule 13.7), and so is every
     quantity that depends on it.

  When two sources of the same kind give different levels at the spot and
  nearness does not decide between them (two profiles, two sections, or the
  same point read on different sheets), use the higher level and write both
  in the sum. Two spot levels at different places are settled inside sources
  2 and 5, never by this paragraph. FreeBid
  choice: printed points come before drawn lines, lines before
  interpolation, and existing ground before finished levels, so the most
  direct reading wins; the higher of two levels nothing else separates
  makes the deeper dig, so the trench is never under-measured (as in
  rule 4).
- Depth is measured to the bottom of the bedding, not to the pipe.
- Where ground or invert changes along a run, split the run where it changes
  and measure each piece. Do not average the two ends of a long run that
  crosses a hill.

## 3. The pipe zone

Z = bedding below + OD + cover above, over the full width W.

- Bedding below: 150 mm. FreeBid choice: the upper end of the 4 to 6 in
  bedding layer in [PPI ch. 7][ppi], used for every pipe material although
  that guide is written for PE pipe. **Waiting for the Blue Book.**
- Cover above: 300 mm. FreeBid choice between PPI's embedment "to at least
  6 inches over the pipe" and its "at least one foot of cover over the pipe
  before compaction of the final backfill" by machine ([PPI ch. 7][ppi]).
  **Waiting for the Blue Book.**
- Bedding volume = pipe zone volume − the pipe's own volume (π × (OD/2)² × L).
- Backfill = excavation − pipe zone. It is native material put back above the
  pipe zone.
- The pipe zone must fit under the ground: OD + cover above may not be more
  than the invert depth. Equal is allowed. Otherwise the tool refuses the run
  (`cover_above_ground`).

## 4. Sloped walls, a trench box, and when support is required

- In Nova Scotia, a trench wall over 1.2 m high that a person may enter must
  be shored, braced or protected by a trench cage, unless it is cut in sound
  rock, sloped, or nobody goes within the wall's height of it
  ([N.S. Occupational Safety General Regulations, s. 166(1)][ns]).
- A sloped wall may be no steeper than 1 m rise to 1 m run unless an engineer
  certifies a steeper slope ([s. 166(1)(b) and (5)][ns]). Default
  `slope_h_per_v` is 1.0.
- Top width with sloped walls = W + 2 × D × slope. FreeBid slopes from the
  trench bottom, although the regulation lets the lowest 1.2 m stand
  vertical. FreeBid choice: it never under-measures, and a box in the bottom
  is a method the estimator can choose later.
- `needs_support` is true when D is over the support depth (1.2 m, from
  s. 166(1)) and the walls do not count as a safe slope: they are vertical,
  or they are sloped steeper than 1 m rise to 1 m run (`slope_h_per_v` under
  1). A steeper slope is allowed only when an engineer certifies in writing
  that it is stable ([s. 166(5)][ns]). FreeBid never assumes that
  certificate, so a steep slope still needs support. A trench box or shoring
  is then priced by the metre of trench (`trench_support`).
- **Which walls when the drawings are silent.** Where the drawings and
  specification give no wall slope and no support for a trench or pit, the
  walls are `sloped` at `slope_h_per_v` 1.0 from the bottom, so a deep dig
  needs no support. The one exception: if the top edge of that slope would
  cross something drawn to stay (a building, structure, pipe, pole or other
  utility shown to remain, a property line, a work-limit line, or open
  water), the walls are `vertical`, and support follows the test above.
  The top edge is drawn on the plan at the top width from the centre line,
  top width ÷ 2 each side (for a pit, the bottom outline moved out by D ×
  slope); it crosses a thing when any part of that thing lies inside it.
  Where it crosses for only part of a run, split the run where the crossing
  starts and stops, as in rule 2, and give each piece its own walls. A pit
  is one piece: any crossing makes its walls vertical.
  Pavement does not count as something to stay: its removal follows the top
  width (rule 5). The sum says `walls sloped, drawings silent` or `walls
  vertical, slope would cross <what>`. Where the drawings show a slope or
  support, use what they show. FreeBid choice: both ways are lawful under
  [s. 166(1)][ns]; sloping is the one that needs nothing drawn to choose it,
  and the exception hangs only on what is drawn.
- Spoil is kept at least 1 m from the trench edge ([s. 168][ns]). Allow for
  this in the working width when clearing.

## 5. Overlaps, so nothing is counted twice

- **Pavement cutback.** Pavement is cut back beyond each trench edge so the
  patch sits on undisturbed base: paving = (top width + 2 × cutback) × L, on
  paved runs only. Cutback 0.3 m a side. FreeBid choice; **waiting for the
  Blue Book**.
- **Rock.** Trench excavation counts all material, rock included. Rock found
  in the trench is measured as extra over trench excavation
  (`rock_excavation`): it pays only the extra cost of breaking and removing
  rock, and nothing is taken off `trench_excavation`. FreeBid choice: no
  cubic metre is counted twice, and the trench figure stays the same whether
  rock turns up or not.
- **Two runs that meet.** Measure the main run through the junction. Measure
  the branch from the main trench's centre line, less half the main trench's
  bottom width W. FreeBid choice: the small wedge left where sloped walls and
  pavement cuts overlap is counted twice, which errs on the safe side and is
  small.
- **Structures (manholes, catch basins, chambers).** A run has two lengths,
  and each item says which it uses:
  - **Pipe length**: centre to centre of structures, because that is how
    pipe is ordered and laid. Used by `pipe` and `testing_flushing`.
  - **Trench length**: the `length_m` given to `trench()`. It runs only
    between the edges of the structures' pits: pipe length less half of each
    end pit's length along the run. Used by every `trench()` output and by
    `trench_support`.
- **Pit size.** A pit's length along the run = the outside size of the
  base outline (below) from the drawing (diameter, or length for a box) + 2 × side clearance, the
  same working room as the trench (rule 1). Its depth runs to the bottom of
  the structure's base plus the bedding below, and its walls follow the same
  support rule as the trench (rule 4). The pit is part of the structure item,
  not trench excavation. FreeBid choice: each cubic metre belongs to exactly
  one item, and one working-room figure serves both.
- **Pit shape.** The pit takes the plan shape of the **base outline**: the
  base slab where it sticks out past the walls, else the structure. Size
  and shape both use this one outline, whatever the shape of the structure
  above it. A round outline gives a round pit of diameter outside
  diameter + 2 × side clearance; a rectangular outline gives a rectangular
  pit, each side outside size + 2 × side clearance. So a round structure on a round
  base, or with no base sticking out, gets a round pit, and a round
  structure on a square base gets a square pit. FreeBid choice: the pit
  bottom must clear the widest part, which is the base. Volume, with bottom
  area A1, top area A2 and depth D:
  - vertical walls: A1 × D;
  - sloped round pit (a cone with its tip cut off), bottom radius r, top
    radius R = r + D × slope: π × D ÷ 3 × (R² + R × r + r²);
  - sloped rectangular pit, square corners: D ÷ 6 × (A1 + 4 × Am + A2),
    where Am is the area halfway up.

  Worked line (made up): round base 1.2 m across, clearance 0.3, depth 2.0,
  slope 1.0: r = 0.9, R = 2.9; volume = π × 2.0 ÷ 3 × (8.41 + 2.61 + 0.81)
  = 24.7767 m3. A square pit round the same base would give 31.5467 m3, 27
  percent more, which is why the shape is fixed. Both formulas are exact for
  those shapes.
- **A run across a matchline is one run.** Where a run continues from one
  sheet to the next across a matchline, it is measured once, end to end:
  each sheet's piece stops at the matchline station, and the part drawn
  past the matchline on either sheet is never measured. A structure or
  fitting drawn on the matchline is counted once, on the first of the two
  sheets in the drawing list. Worked line (made up): a run from a structure
  at 0+000 on sheet C-1 to the matchline at 0+150, carrying on along C-2 to
  a structure at 0+230, is one run of 150 + 80 = 230 m, not two runs.
- **A pipe on plan and profile is counted once.** Its length comes from the
  plan, centre to centre of structures, read from the first of these: the
  plan stations of the two structure centres; else a dimension printed on
  the plan between them; else scaled from the plan (kind `measured`). The
  profile gives only levels: inverts, ground and depth. Any other length (a
  plan dimension when stations exist, a profile label) is a check: if it
  differs from the length used by more than 2 percent (rule 9's test), that
  is a finding for a person, and the length used stays. Worked line (made
  up): plan stations 0+010 to 0+055.5 give 45.5 m; a plan dimension says
  47 m; |47 − 45.5| ÷ 47 = 0.0319, over 2 percent, so 45.5 m is used and the
  difference is a finding. Stations come first because the plan and
  profile share them and they never need pieces added up.

  These two rules are FreeBid choices, approved 17 Dec 2026; no public
  source checked.

## 6. Waste and compaction

- Bedding to buy = bedding × (1 + compaction) × (1 + waste).
- Compaction 15 percent. FreeBid choice: [Caterpillar's density table][cat]
  gives dry sand and gravel at 1720 kg/m3 loose and 1930 kg/m3 in bank, about
  12 percent; compacted bedding is denser than bank, so FreeBid allows 15.
- Waste 5 percent. FreeBid choice: spill at the pile and in the bucket, and
  over-dig at the bottom.
- The item is paid on the neat bedding volume. The allowance changes what is
  bought, never the quantity shown on the bid.

## 7. Swell and truck loads

- Material hauled away is the pipe-zone volume: the bedding and pipe take its
  place, so that much native soil is surplus. Haul in bank = Z × W × L.
- Loose volume = bank × (1 + swell). Swell 25 percent: Caterpillar lists dry
  packed earth at a load factor of 0.80, and 1 / 0.80 = 1.25
  ([Caterpillar's table][cat]). Gravel and rock swell differently; change the
  figure when the soil is known.
- Truck loads = loose volume ÷ truck size, rounded **up** to a whole load,
  worked out on the unrounded volume. Truck size 10 m3. FreeBid choice: a
  common tandem dump body; ask the hauler.
- **When native material is unsuitable.** If a soils report or a person says
  the dug material cannot go back, the backfill volume becomes imported fill,
  and the same volume is added to the surplus haul. FreeBid choice: what is
  not put back must leave the site, and what replaces it must come in.
  Worked line, with example t01 (backfill 40.5000 m3, haul 33.7500 m3 bank,
  swell 0.25, 10 m3 trucks): imported fill = 40.5000 m3; haul in bank =
  33.7500 + 40.5000 = 74.2500 m3, which is the whole excavation; loose =
  74.2500 × 1.25 = 92.8125 m3; truck loads = 92.8125 ÷ 10 = 9.28, so 10.

## 8. Rounding

- Every input is decimal text (for example `"1.5"`). Floats, blanks, words,
  exponents and spaces are refused (`bad_number`). FreeBid choice: a number
  that was typed is a number that can be checked.
- The tool works on unrounded figures and rounds each output once, to 4
  decimals, half up. Truck loads are whole numbers, rounded up.
- The arithmetic is exact for every number the input rule allows: the truck
  ceiling and the 2 percent test never see a rounded figure. A volume that
  shows as 100.0000 m3 but is a hair over still takes an eleventh 10 m3 load.
- Round to the bid's units only at the very end, on the bid sheet. Never
  round a figure and then use it again.

## 9. Two measurements, and the 2 percent rule

FreeBid choice, and the heart of this file:

1. Two separate measurements are made of every quantity, from the drawings,
   without either seeing the other.
2. `same_items` first checks that both lists hold the same items. An item one
   measurement left out is a finding, not a zero.
3. `agree(a, b, "0.02")` compares the recorded quantities, which are the
   4-decimal figures each measurement wrote down, by design. It compares
   each quantity: difference = |a − b| ÷ the
   larger of the two. They agree at 2 percent or less.
4. Outside 2 percent, a person settles the number once, from the drawings,
   and writes down why. The tool keeps both measurements and the settled
   number. It never averages them away: an average hides a missed run or a
   wrong depth and makes it look half right.

Why 2 percent: it is tight enough to catch one missed manhole-to-manhole run
on a short job, and loose enough that two careful people reading the same
drawing at different scales still agree.

## 10. Defaults are never silent

Every param `trench()` takes has a default in
`rules/measuring_defaults.json`, with its unit, its source, and whether it is
a FreeBid choice or waiting for the Blue Book. `trench()` itself never fills
in a default: a missing param is refused (`missing_field`). A job that uses a
default must say which ones it took, so a reviewer can see what was assumed.

## 11. Standard items when there is no printed list

When a job has no printed list of items, use the list in
`rules/standard_items.json`. Each item has a stable lowercase code, words, a
unit, and either the `trench()` output that feeds it or the measurement that
does. Summary:

| Code | Words | Unit | Fed by |
|---|---|---|---|
| `mobilization` | Mobilization and demobilization | lump sum | one per job |
| `traffic_control` | Traffic control and signs | lump sum | traffic plan |
| `clearing` | Clearing and grubbing | m2 | measured area |
| `pavement_removal` | Saw cut and remove pavement | m2 | `paving_m2` |
| `trench_excavation` | Trench excavation, all material | m3 | `excavation_m3` |
| `rock_excavation` | Rock, extra over trench excavation, only if found | m3 | measured in place |
| `trench_support` | Trench box or shoring | m | trench length of runs with `needs_support` |
| `pipe` | Pipe by size (`pipe_300` and so on) | m | pipe length, centre to centre |
| `bedding` | Pipe bedding and cover | m3 | `bedding_m3` (buy `bedding_order_m3`) |
| `backfill` | Trench backfill, native | m3 | `backfill_m3` |
| `fittings` | Bends, tees, reducers, caps | each | count |
| `valves` | Valves and boxes | each | count |
| `manholes` | Manholes, with their pits | each | count |
| `catch_basins` | Catch basins and leads | each | count |
| `service_connections` | Service connections | each | count |
| `hydrants` | Hydrants with lead and valve | each | count |
| `trench_surplus_haul` | Haul surplus trench material | m3 loose | `haul_loose_m3`, `truck_loads` |
| `imported_fill` | Imported fill, if native is unsuitable | m3 | soils report or a person |
| `site_cut` | Site cut to grade | m3 | own source (rule 12) |
| `site_fill` | Site fill to grade | m3 | own source (rule 12) |
| `site_trucking` | Site trucking | m3 loose | own source (rule 12) |
| `topsoil_seeding` | Topsoil and seeding | m2 | measured area |
| `pavement_reinstatement` | Pavement reinstatement | m2 | `paving_m2` |
| `testing_flushing` | Testing, flushing, video | m | pipe length tested |

## 12. Site cut, fill and trucking need their own source

Two measurements that agree on the trench say nothing about site cut, site
fill or site trucking. Those come from grading drawings, not from pipe runs,
and a trench figure cannot stand in for them.

`coverage()` marks each of the three **supported** only when all of these
hold:

- there is exactly one entry for it;
- its quantity is a positive number;
- its source is a `drawing` or a `measured` take-off;
- the source names a sheet and shows the sum (for example `12.5 x 3.4`).
  A sheet or sum made only of spaces or invisible characters counts as blank.

The sum must be the item's own working, not a figure borrowed from the
trench. The tool cannot judge what a sum means, so a person checks it before
it counts.

Anything else is **unresolved** and left for a person: no entry, a zero, a
quantity that is not a number, a blank sheet or sum, or a source of any other
kind, such as a guess or a figure inferred from the trench. `coverage()` never
fills one in. Two entries for the same item, or an item word it does not know,
are refused.

**When the job supplies surfaces.** Where the job's documents include
digital surfaces (LandXML, or CAD with 3D surfaces) of both the existing
ground and the design formation, site cut, site fill and bulk excavation
(`excavation_bulk`, rule 13.5) come from those surfaces, not from the PDF
sections:

- volume = the volume between the two triangulated surfaces (surface to
  surface), cut and fill kept apart, inside the drawn work limit, or inside
  the design surface's outer edge where that is smaller;
- the source kind is `measured`; `sheet` names the surface files exactly as
  issued; `sum` names both surfaces and gives the cut and fill figures;
- PDF sections are only a check: a difference of more than 2 percent (rule
  9's test) is a finding for a person, and the surface figure stays;
- where only one of the two surfaces is supplied, or a file cannot be read,
  or the surfaces do not cover the area, that area is measured from the
  sections as usual, and the sum says why;
- a supplied existing-ground surface also gives the ground level for trenches
  and pits (rule 2). Trench and pit volumes still follow rules 1 to 5.

Worked line (made up): existing ground flat at 10.00 and design formation
flat at 9.00 over a 10 × 10 m area give a cut of 10 × 10 × 1.00 = 100 m3. If
the design surface is four triangles, each joining two corners at 9.00 to
the centre at 8.00, each triangle's volume is its plan area × the mean depth
of its three corners: 4 × 25 × (1 + 1 + 2) ÷ 3 = 133.3333 m3. Sections drawn
only along the edges show a depth of 1.00 everywhere and give 100 m3. The
surfaces win, because a supplied surface is the design itself, while a
section is a sample of it. FreeBid choice, approved 17 Dec 2026; no public
source checked.

## 13. Lump-sum items and jobs without trenches

Rules 1 to 12 are written for pipe and trench work. This rule covers a
printed price form with lump-sum lines, and jobs with no pipe trench at all
(for example concrete repair, structures, marine or building work). It exists
so two separate runs list the **same keys** without seeing each other: every
choice below is fixed, and none is left to judgement. FreeBid choice
throughout, except where a source is named.

### 13.1 Every run measures; a printed quantity is never a measurement

- Where the form prints a quantity, copy its number to `printed_quantity`
  as decimal text the scorer reads: digits with at most one decimal point,
  and no thousands separators, spaces or units (printed `1,000.5` is
  written `1000.5`). Copy the printed unit exactly as printed to
  `printed_unit`. When the quantity space holds a word, not a number (for
  example `LS`), leave `printed_quantity` out and copy the word to
  `printed_unit`. Then measure the item from the drawings as if nothing were
  printed.
- The run's own figure is `quantity`. A printed figure is never copied into
  it. A lump-sum line's own row always has quantity `1` (13.6): that 1 is
  fixed by this rule, not read from the form.
- What `freebid/score.py` does with a printed number: whether a row agrees,
  and whether the job passes, depend only on the runs' own quantities. The
  scorer gathers the printed numbers the runs copied, ignoring any run
  that left `printed_quantity` out, and compares them as text:
  - all the same text (one run's `1000`, with another run that copied
    nothing, counts as all the same): `printed` shows it, and the scorer
    compares the lowest and highest run quantities with it at 2 percent
    (rule 9's test) and reports the worse of the two as
    `against_printed`, for a person to read. It never changes the row's
    status or the pass;
  - different texts, even for the same number (`1000` and `1000.0`):
    `printed` shows `differs`, and there is no `against_printed`;
  - a line row with a printed number that every run marks unresolved:
    its status is `printed_only`, which, like any unresolved row, keeps
    the job from passing.

  Neither the printed number nor a run's quantity is ever changed to match
  the other.

### 13.2 Keying the lines of a printed form

1. Use the latest form issued, including every addendum. Lines an addendum
   adds without reissuing the form follow the form's last line, in the order
   the addenda were issued.
2. A **line** is a row of the form with its own space for a price (a unit
   price or an amount). Headings, notes, subtotals and totals are not lines.
   A sub-item with its own price space is a line; a heading over sub-items is
   not.
3. Number the lines 1, 2, 3 … top to bottom, page by page, across every
   schedule in the order they appear, counting numbered and unnumbered lines
   alike. This is the line's **position**.
4. A numbered line is keyed `item_` + its printed number, normalized: lower
   case, each run of characters other than `a`–`z` and `0`–`9` replaced by
   one `.`, with dots at either end removed. So `3` is `item_3`, `2.1` is
   `item_2.1`, `4 (b)` is `item_4.b` and `A-1` is `item_a.1`.
5. An unnumbered line is keyed `line_` + its position, for example `line_7`.
6. If any two lines on the form would get the same `item_` key (for example
   two schedules that each start at 1), every line on the form is keyed by
   position instead. One rule for the whole form keeps the two runs in step.
7. A form with a single price line is keyed by points 4 and 5 like any
   other: a numbered line stays `item_<number>` (a sole line printed `1` is
   `item_1`), and only an unnumbered one is `line_1`.

### 13.3 Which lines are broken into parts

- A **unit-price** line is measured as one quantity in its printed unit,
  under its own key, by rules 1 to 12 or by the `how` of the part code that
  fits it.
- A **lump-sum** line is broken into parts. Each part key is
  `<line key>/<part code>`, for example `item_5/concrete_wall`.
- Part codes come **only** from `rules/lump_sum_parts.json`. A run never
  invents a code, never adds a size or kind to one (`pipe`, not
  `pipe_300`), and lists each code at most once per line. Sizes, kinds and
  thicknesses go in the part's sum.
- Each code says what it excludes, so work fits one code. These pairs are
  settled outright:
  - all removal inside a concrete repair's outline, at any depth, and the
    repair's forming are `repair_concrete`, never `removal_pavement`,
    `removal_concrete` or `formwork`;
  - all sheet piling, temporary or permanent, is `sheet_piling`, never
    `excavation_support`;
  - `concrete_footing`, `concrete_wall`, `concrete_frame` and
    `concrete_slab` are cast-in-place only; precast concrete other than
    pipe and bearing piles is `installed_unit`;
  - bearing piles of any material, steel and precast concrete included, are
    always `piles`, never `steel` or `installed_unit`;
  - concrete pipe, precast or not, is always `pipe`, never
    `installed_unit`.
- If work still fits two codes, the code that comes **first** in the list
  wins. The list is ordered so the narrower code comes first.
- A part with nothing to measure is left out, with one exception: `general`,
  which every lump-sum line always holds (below). "Nothing to measure" means
  the drawings and specification show no work of that code on that line. A
  part whose work is shown but whose quantity cannot yet be found is never
  left out: it is written unresolved (13.7). Work that fits no code goes
  in `<line key>/open`, never under a code it does not fit.
- Every lump-sum line has exactly one `<line key>/general` part, quantity 1,
  whatever else it holds. It carries the line's share of work with nothing
  to measure (bonds, mobilization, overheads, an allowance). A line with
  nothing measurable holds only `general`. One rule, no judgement, so both
  runs always hold the key.
- **Which line drawn work belongs to.** In order:
  1. Work a line's printed words name belongs to that line. Work two lines
     both name belongs to the earlier line by position.
  2. Work no line names belongs to the **whole-job line**, if there is one.
     Only a lump-sum line can be the whole-job line: the only price line on
     the form when it is lump sum, or else the first lump-sum line whose
     words cover work not listed elsewhere (for example "all other work",
     "balance of the work", "complete the work"). A unit-price line never
     takes work it does not name, even when it is the only line.
  3. Only if there is no whole-job line does it go under the key
     `unlisted/<part code>`, and a person decides where it belongs. So a
     form with no lump-sum line puts unnamed drawn work in `unlisted`, and
     a form with a whole-job line never has `unlisted` keys.
- Each quantity belongs to exactly one key (as in rule 5).

### 13.4 Jobs without a printed form

- A pipe or trench job uses rule 11's standard items.
- A job with no pipe trench, or the part of a mixed job that rule 11's items
  do not cover, is one lump-sum line keyed `work`, broken into parts as
  above (`work/concrete_slab`, `work/general` and so on). With no form
  there is no form page, so the `work` row's `sheet` is the words `no form`,
  its `words` is `work`, and it has no `printed_quantity` or
  `printed_unit`; the rest of the row is as 13.6 says for any lump-sum line.

### 13.5 How each part is measured

The `how` of each code in `rules/lump_sum_parts.json` is the rule. In short:

- **Net in place, as drawn.** Every quantity is the finished work's size from
  the drawings, with no waste, swell or compaction in it. This follows the
  general rule of standard methods of measurement that work is measured net
  as fixed in position ([RICS NRM2][nrm2]; [CIQS method of
  measurement][ciqs]), both cited by title only. Waste and compaction
  change only what is bought (rule 6). **One exception:** `surplus_haul` is
  measured loose, bank volume × (1 + swell), as in rule 7, because haul is
  priced by the truck. Excavation stays in bank volume; fill and granular
  stay compacted in place.
- **Units.** m, m2 and m3 as in rules 1 to 12; `kg` for reinforcing; `t`
  for steel; `each` for counted things; `lump sum` with quantity 1 for work
  with nothing to measure. Each is spelled exactly as in rule 14. Rounding
  follows rule 8.
- **Earthwork.** Trenches by rules 1 to 5 (`excavation_trench`); pits by
  rule 5's pit size, shape and depth (`excavation_structure`): outside
  size of the base outline + 2 × side clearance, in that outline's plan
  shape, down to the underside
  of the structure's base plus the bedding below, the same bottom as rule 5.
  Ground level by rule 2's order; walls by rule 4, sloped 1 to 1 where the
  drawings are silent. A pit needs support (`excavation_support`, its
  bottom perimeter) by rule 4's test: deeper than 1.2 m with vertical walls
  or walls steeper than 1 to 1 (`slope_h_per_v` under 1). Bulk and
  underwater excavation between existing ground or the surveyed bottom and
  the formation drawn, with no overdredge (`excavation_bulk`): from supplied
  surfaces where rule 12 says so, else from sections or a grid. Rock is
  extra over, as in rule 5. Fill and granular material are compacted volume
  in place.
- **How finely to count (`each`).** Pieces joined to one another, directly
  or through other pieces of the same thing, count as one: a manhole with
  its base, barrels, frame and cover; a valve with its box; a sign on its
  post; a fence or rail run between two ends; a gate, single or double,
  with its posts. A fence run ends at a gate post, so a gate splits a fence
  into two runs. Pieces each fixed only to the ground or the structure, and
  not to each other, count one each, whether drawn as a pair, a row or a
  single callout such as `6 bollards at 2 m`: that is 6. Worked line (made
  up): 18 m of fence, a double gate, then 18 m of fence: 2 fence runs + 1
  gate = 3. Where a schedule's count differs
  from this rule (for example `1 set of 4 bollards`), this rule wins and the
  schedule's words go in the sum. FreeBid choice: whether pieces are joined
  is drawn, so both runs see it the same way.
- **Pieces given by spacing** (dowels, anchors, studs, fasteners). Count
  each face on its own, as rows × columns, never area ÷ spacing². In each
  direction, count = floor((length − 2 × edge distance) ÷ spacing) + 1, and
  never fewer than 1. The edge distance is as drawn; where none is drawn it
  is half the spacing, which makes the count floor(length ÷ spacing).
  Pieces along a line use one direction only. Worked line (made up): a face
  3.1 × 1.25 m, dowels at 0.3 m both ways, no edge distance drawn:
  floor(3.1 ÷ 0.3) = 10 and floor(1.25 ÷ 0.3) = 4, so 10 × 4 = 40 dowels.
  Area ÷ spacing² would give 3.875 ÷ 0.09 = 43.06. FreeBid choice: rows ×
  columns is how the pieces are set out, and it gives a whole number both
  runs reach.
- **A face that is not a rectangle.** Rows run parallel to the face's
  longest straight edge (if two are equally long, the lower one on the
  drawing, then the left one). The number of rows is the count above across
  the face's height, measured square to that edge, and the first row sits
  one edge distance from that edge, each next row one spacing further. Each
  row's count is the count above along the face's width on that row's line.
  Worked line (made up): a trapezoid 1.25 m high, narrowing from 4.25 m to
  1.75 m, at 0.3 m both ways, no edge distance drawn: 4 rows, at 0.15,
  0.45, 0.75 and 1.05 m from the 4.25 m edge, where the face is 3.95, 3.35,
  2.75 and 2.15 m wide; 13 + 11 + 9 + 7 = 40 pieces. Starting from the
  narrow edge would give 36, which is why the start is fixed.
- **Rows across an opening.** Where a row line crosses an opening, count
  each solid stretch of that line on its own with the count above, the
  opening's edges acting as the stretch's ends, and add them. A row line
  that only touches an opening's edge is solid. Worked line (made up): a
  wall 6.0 × 2.0 m at 0.3 m both ways, no edge distance drawn, with an
  opening 2.0 m wide and 1.0 m high, its sill 0.5 m up and 2.0 m of wall
  on each side: 6 rows, at 0.15, 0.45, 0.75, 1.05, 1.35 and 1.65 m; the 3
  rows at 0.75, 1.05 and 1.35 m cross the opening and get 6 + 6 = 12 each,
  the other 3 get 20 each; 3 × 20 + 3 × 12 = 96 pieces.
- **Concrete by element** (`concrete_footing`, `concrete_wall`,
  `concrete_frame`, `concrete_slab`): net volume from drawn sizes. Deduct
  openings and embedded items over 0.05 m3 each; do not deduct reinforcing or
  smaller voids. FreeBid choice: a fixed size threshold so two runs deduct
  the same voids, small enough that a missed void barely moves the total.
- **Formwork**: contact area of faces that need forming, including top faces
  steeper than 15 degrees; deduct openings over 1 m2; none against earth or
  existing concrete. FreeBid choice: fixed thresholds, so the same faces are
  counted.
- **Reinforcing bars**: kg = (run length L + n × lap) × the nominal mass
  per metre of the bar size in [CSA G30.18][csa] (cited by title only):

  | Bar | Nominal diameter, mm | kg/m |
  |---|---|---|
  | 10M | 11.3 | 0.785 |
  | 15M | 16.0 | 1.570 |
  | 20M | 19.5 | 2.355 |
  | 25M | 25.2 | 3.925 |
  | 30M | 29.9 | 5.495 |
  | 35M | 35.7 | 7.850 |

  Laps drawn or scheduled are counted as drawn. A run with no drawn lap is
  made of 12 m stock bars: the first covers 12 m and each further bar adds
  12 m − lap. So a run longer than 12 m gets n = ceil((L − 12) ÷ (12 −
  lap)) laps, and a run of 12 m or less gets none. The lap is the length in
  the general notes, or else 40 bar diameters. Worked line: a 24 m run of
  25M, lap 40 × 25.2 mm = 1.008 m: n = ceil(12 ÷ 10.992) = ceil(1.0917) =
  2 laps; length = 24 + 2 × 1.008 = 26.016 m; mass = 26.016 × 3.925 =
  102.1128 kg. Chairs and tie wire are not counted. FreeBid choice: 12 m
  stock and 40 diameters make an unstated lap the same in both runs.
- **Welded wire mesh**: kg = net area covered × the mass per m2 of the mesh
  style (maker's table, or worked from wire sizes and spacing). Laps drawn
  are counted; where none are drawn, none are added and the order waste
  carries them. FreeBid choice.
- **Steel and aluminium**: kg = section mass per metre × length as drawn,
  plus plates at area × thickness × density; t = kg ÷ 1000. Steel section
  masses from the [CISC Handbook of Steel Construction][cisc] (cited by
  title only) and steel plates at 7850 kg/m3; aluminium sections from the
  maker's table and aluminium plates at 2700 kg/m3. No deduction for holes
  or copes and no addition for welds or bolts. FreeBid choice: one
  published mass per section is the number both runs can read the same way;
  the two densities are the usual round figures for each metal.
- **Coatings**: area of the faces the drawings say are coated; for steel,
  section perimeter × length. Faces bearing on concrete or on each other are
  not counted. FreeBid choice.
- **Concrete repair**: face area of the repair as drawn or scheduled; where
  the drawings give a share of a surface, the area is that share × the
  surface area, written as the sum. It includes all removal inside its
  outline at any depth, and its forming. Cracks by length along the crack.
- **Removals**: pavement by plan area, whole concrete and masonry elements
  by volume in place before removal, everything else by count; never inside
  a repair outline.
- **Each removed thing is counted once**, under the removal code that fits
  and on the line found by 13.3's order. On one drawing, each symbol is a
  separate thing, however close it is to another: 2 bollards drawn 0.8 m
  apart on one sheet are 2. Across different documents (two sheets, or a
  sheet and the specification), symbols of the same kind whose centres are
  within 1 m of each other on plan, read from the grid or the stationing,
  are the same thing. The count is built in this order:
  1. every thing a drawing marks for removal is counted;
  2. a specification clause that says remove **all** of a kind in an area
     adds every thing of that kind shown on any drawing there that is not
     already counted;
  3. a specification clause that gives a **number** (`remove 3 signs in
     area A`): where no drawing marks any of them, the count is that
     number, never the drawings' larger count of what is there; where
     drawings mark some, the count is the larger of the marked count and
     the specification's number. The sum quotes both;
  4. a specification clause that names a removal with neither a number
     nor `all`, or says `all` where no drawing shows any: the part is
     unresolved (13.7), and the sum quotes the clause.

  A count taken from the specification's text has kind `drawing`, with
  `sheet` naming the specification section. For area and volume removals,
  the same order applies to the area or volume of the distinct things.
  Worked lines (made up), signs in area A, where the existing-conditions
  drawing shows 6 signs:
  - the specification says remove 3 signs, and no drawing marks any:
    the count is 3;
  - the specification says remove 2 signs, and the demolition drawing marks
    2 of the 6: the count is 2;
  - the specification says remove all signs, and the demolition drawing
    marks 2 of the 6: 2 marked, then 4 more by the all clause, so 6.

  FreeBid choice: what is marked always counts, `all` means everything
  shown, and a number is never replaced by a guess about which ones.
- **Overlaps**: each quantity belongs to one key. Pits belong to
  `excavation_structure`, not to the trench; bedding under riprap is
  `granular`; rock is extra over and takes nothing off the excavation code.

### 13.6 What a run writes, and what is compared

A run writes one **flat** list, `items`, in the run file that
`freebid/score.py` reads. Parts are never nested under their line: every
line and every part is its own row, and a part's key is `<line key>/<code>`.
Each row has these fields:

- `item`: the key;
- `words`: the printed words of the line, or the part's work in words;
- `unit`: spelled as in rule 14;
- `quantity`: decimal text, or `null` when nothing can be measured yet;
- `kind`: `drawing` when every figure in the sum is printed in the job's
  documents (a drawing, a schedule, or the specification's text),
  `measured` when any figure was scaled or computed from a file, and
  `unresolved` when 13.7 says so. These are the only three values the
  scorer takes;
- `sheet` and `sum`: where the figures came from and the working. The sum
  also carries the sizes, kinds and thicknesses the code leaves out;
- `printed_quantity` and `printed_unit` (13.1), on a line row only, where
  the form prints them.

A lump-sum line's own row always has quantity `1`, unit `lump sum` and kind
`drawing`; its sheet is the form page (or `no form`, 13.4) and its sum is
`1`.

The run file also holds `job` (the same text in every run of the job),
`run` (a name no other run of the job uses), `item_list` (`printed` when
the job has a form, else `standard`), `coverage` (rule 12's entries, which
may be an empty list) and `open` (notes for a person, which may be empty).
Example (made up): two runs of one job, which `freebid/score.py` reads as
written.

```
[{"job": "made-up job", "run": "r1", "item_list": "printed", "coverage": [], "open": [],
  "items": [
 {"item": "item_5", "words": "Retaining wall, complete", "unit": "lump sum",
  "quantity": "1", "kind": "drawing", "sheet": "form p. 2", "sum": "1",
  "printed_quantity": "1", "printed_unit": "LS"},
 {"item": "item_5/general", "words": "bonds, mobilization", "unit": "lump sum",
  "quantity": "1", "kind": "drawing", "sheet": "G-1", "sum": "1"},
 {"item": "item_5/concrete_wall", "words": "wall stem", "unit": "m3",
  "quantity": "12.3750", "kind": "drawing", "sheet": "S-2",
  "sum": "0.3 x 2.5 x 16.5"},
 {"item": "item_6", "words": "Pipe, all sizes", "unit": "m",
  "quantity": "985.0000", "kind": "drawing", "sheet": "C-1", "sum": "600 + 385",
  "printed_quantity": "1000", "printed_unit": "m"},
 {"item": "item_7", "words": "Topsoil and seed", "unit": "ha",
  "quantity": "1.2500", "kind": "drawing", "sheet": "L-1", "sum": "125 x 100 x 0.0001",
  "printed_quantity": "1.25", "printed_unit": "ha"}]},
 {"job": "made-up job", "run": "r2", "item_list": "printed", "coverage": [], "open": [],
  "items": [
 {"item": "item_5", "words": "Retaining wall, complete", "unit": "lump sum",
  "quantity": "1", "kind": "drawing", "sheet": "form p. 2", "sum": "1",
  "printed_quantity": "1", "printed_unit": "LS"},
 {"item": "item_5/general", "words": "bonds, mobilization", "unit": "lump sum",
  "quantity": "1", "kind": "drawing", "sheet": "G-1", "sum": "1"},
 {"item": "item_5/concrete_wall", "words": "wall stem", "unit": "m3",
  "quantity": "12.4000", "kind": "measured", "sheet": "S-2",
  "sum": "0.3 x 2.5 x 16.5333"},
 {"item": "item_6", "words": "Pipe, all sizes", "unit": "m",
  "quantity": "990.0000", "kind": "drawing", "sheet": "C-1", "sum": "600 + 390",
  "printed_quantity": "1000", "printed_unit": "m"},
 {"item": "item_7", "words": "Topsoil and seed", "unit": "ha",
  "quantity": "1.2500", "kind": "drawing", "sheet": "L-1", "sum": "125 x 100 x 0.0001",
  "printed_quantity": "1.25", "printed_unit": "ha"}]}]
```

The form printed item 6 as `1,000 m`, written `1000`. The wall is 0.3 ×
2.5 × 16.5 = 12.375, written 12.3750; the second run scaled the length and
got 12.4000, which differs by 0.0020 and agrees. The pipe runs differ by
0.0051 and agree; against the printed 1000 the worse is 985, 0.0150 off,
reported as `against_printed` only. Item 7 is printed in `ha`, which is
not in rule 14's table, so its unit stays `ha` (rule 14), and its sum works
the plan area in hectares.

- `same_items()` takes every row's key, line and part alike. A key one run
  has and the other lacks is a finding, as in rule 9.
- `agree()` compares each row's quantity at 2 percent, as in rule 9, except
  `open`: for `<line key>/open` only its presence is compared, and a person
  reads both runs' words.
- A row whose kind is `unresolved` is never compared by number. It keeps the
  job from passing until a person settles it once.

### 13.7 Parts partly measured, or waiting on another

A part is **unresolved** when any of its work cannot be measured: part of
it is not drawn, a level or size it needs is not given, or it depends on
another part that is unresolved (for example fill, surplus haul or support
that need an excavation depth that is not given). There is one form for
every such part, whatever the reason:

- kind `unresolved`;
- `quantity`: the subtotal of the work that can be measured, as decimal
  text, or `null` when none of it can;
- `sum`: the subtotal's working, if there is one, then `not measured:` and
  what is missing. When what is missing waits on another part, that is
  written `waits on <key>`, once for each key it waits on.

The part is never split, never left out, and never written as `measured`
with the gap in a note, so two runs that meet the same gap hold the same
key. Example (made up): fill behind a wall whose north end is not drawn and
whose depth waits on a pit, and haul that waits on the pit alone:

```
[{"item": "item_5/fill", "words": "fill behind wall", "unit": "m3",
  "quantity": "12.0000", "kind": "unresolved", "sheet": "C-1",
  "sum": "4 x 3 x 1; not measured: north end not drawn; waits on item_5/excavation_structure"},
 {"item": "item_5/surplus_haul", "words": "haul", "unit": "m3 loose",
  "quantity": null, "kind": "unresolved", "sheet": "",
  "sum": "not measured: waits on item_5/excavation_structure"}]
```

The scorer reports both rows as `unresolved_all` and never compares their
numbers, so the job cannot pass until a person settles each part once and
reads both runs' sums. FreeBid choice: the part's real total is not known,
so the scorer must not pass it; the subtotal is kept so the person who
settles it starts from it.

## 14. One spelling for each unit

Every `unit` a run writes for one of these units, and every item and part
unit in `rules/standard_items.json` and `rules/lump_sum_parts.json`, is
spelled exactly as in this table, in lower case, with no full stop and no plural.
`freebid/score.py` compares units as text, so `t` and `tonne` would be two
different units and the row would not agree.

| Unit | Means | Never written as |
|---|---|---|
| `m` | metre | lm, lin m, metres |
| `m2` | square metre | m², sq m, sm |
| `m3` | cubic metre, in place or bank | m³, cu m, cu.m |
| `m3 loose` | cubic metre, loose (haul only) | lcm, m3 (loose) |
| `kg` | kilogram | kgs, kilo |
| `t` | tonne, 1000 kg | tonne, tonnes, mt, MT |
| `each` | a count | ea, no., nos, unit, pcs |
| `lump sum` | the whole of something, quantity 1 | LS, L.S., lump |

A printed unit is never converted to another unit. A line row's `unit` is
the table's spelling when the printed unit is one of the table's units, in
any spelling (for example printed `M3`, `cu m` or `LS`). Otherwise it is the
printed unit in lower case, with a full stop at its end removed and its
spaces kept as printed: `ha` stays `ha`, and `Hr.` becomes `hr`. Parts
always use the table's units. `printed_unit` (13.1) is still copied exactly
as the form prints it. FreeBid choice: these are the spellings the rule
files already use, so nothing that exists changes, and a unit the table
does not hold is kept, not guessed into one it does.

## Sources

- [ns]: Nova Scotia, *Occupational Safety General Regulations*, Part 14,
  Excavations and Trenches, ss. 166 to 173 —
  https://novascotia.ca/just/regulations/regs/ohsgensf.htm
- [ppi]: Plastics Pipe Institute, *Handbook of PE Pipe*, chapter 7,
  Underground Installation of PE Piping —
  https://conduitcalc.plasticpipe.org/pdf/chapter07.pdf
- [cat]: Caterpillar, *Material Density Tables to Help Estimate Earthwork
  Volumes* —
  https://cat.com/en_US/articles/ci-articles/earthwork-volumes-reference-tables.html
- Nova Scotia *Standard Specification for Municipal Services* (the Blue Book):
  not bought. Every figure marked "waiting for the Blue Book" is a stand-in
  until it is.
- [nrm2]: Royal Institution of Chartered Surveyors, *RICS New Rules of
  Measurement 2 (NRM2): Detailed measurement for building works* —
  https://www.rics.org
- [ciqs]: Canadian Institute of Quantity Surveyors, *Method of Measurement of
  Construction Works* — https://www.ciqs.org
- [csa]: CSA Group, *CSA G30.18, Carbon steel bars for concrete
  reinforcement* — https://www.csagroup.org
- [cisc]: Canadian Institute of Steel Construction, *Handbook of Steel
  Construction* — https://www.cisc-icca.ca
- Part codes and the keying rule are FreeBid choices, written so two
  separate runs can be compared key by key.
- The matchline, plan-and-profile and supplied-surface rules (rules 5 and
  12): FreeBid choice, approved 17 Dec 2026; no public source checked.

[nrm2]: https://www.rics.org
[ciqs]: https://www.ciqs.org
[csa]: https://www.csagroup.org
[cisc]: https://www.cisc-icca.ca
[ns]: https://novascotia.ca/just/regulations/regs/ohsgensf.htm
[ppi]: https://conduitcalc.plasticpipe.org/pdf/chapter07.pdf
[cat]: https://cat.com/en_US/articles/ci-articles/earthwork-volumes-reference-tables.html
