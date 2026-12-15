# Measuring rules

One way to measure a buried-pipe or site job, so two separate measurements of
the same drawings can be compared number by number. The code is
`freebid/measure.py`; the default values are in `rules/measuring_defaults.json`;
the standard items are in `rules/standard_items.json`.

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
- **Pit size.** A pit's length along the run = the structure's outside size
  from the drawing (diameter, or length for a box) + 2 × side clearance, the
  same working room as the trench (rule 1). Its depth runs to the bottom of
  the structure's base plus the bedding below, and its walls follow the same
  support rule as the trench (rule 4). The pit is part of the structure item,
  not trench excavation. FreeBid choice: each cubic metre belongs to exactly
  one item, and one working-room figure serves both.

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

[ns]: https://novascotia.ca/just/regulations/regs/ohsgensf.htm
[ppi]: https://conduitcalc.plasticpipe.org/pdf/chapter07.pdf
[cat]: https://cat.com/en_US/articles/ci-articles/earthwork-volumes-reference-tables.html
