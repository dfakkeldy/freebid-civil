# Measuring rules

One way to measure a buried-pipe or site job, so two separate measurements of
the same drawings can be compared number by number. The code is
`freebid/measure.py`; the default values are in `rules/measuring_defaults.json`;
the standard items are in `rules/standard_items.json`; the part codes for
lump-sum lines and jobs without trenches are in `rules/lump_sum_parts.json`
(rule 13).

Each rule names its public source or says it is a FreeBid choice and why. Nova
Scotia's *Standard Specification for Municipal Services* (the "Blue Book", 2026
edition) gives trench sizes only for payment. So FreeBid's trench width,
clearance, bedding and cover are its own choices, for the work. A job that
names the book takes its payment limits from the edition the tender names (rule
2A). These rules do not print them, so a run has to be given them. **Waiting
for the Blue Book** marks a figure not yet looked up in it: a public stand-in,
to be checked before it prices anything. Only the pavement cutback (rule 5) is
left.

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

Words used below:

- **OD** is the pipe's outside diameter. **L** is the run's length. **W** is
  the trench width at the bottom. **D** is the trench depth. **Z** is the
  height of the pipe zone.
- **Documents**: the job's drawings, schedules, specification, price form,
  supplied files and addenda.
- **Printed**: a figure written in the documents. **Scaled**: read off a view
  that states its scale or has a scale bar. Never scale a view marked "not to
  scale", or one that gives no scale.
- **Hole**: the full shape of a dig by rules 1 to 5, with nothing taken off.
  **Ground dug**: the hole less the buried things in it (rule 5).
- **Over 0.05 m3**: the limit for taking a thing's space off something else.
  Test each thing on its own, unrounded, by its outside volume with any hollow
  inside it included. Count only the part that lies inside the dig or the
  material. A pipe, duct or cable is one thing for its whole run inside that
  dig or material, however many lengths it is made of or pieces it is measured
  in. Exactly 0.05 is not over.
- **The run's `open` list**: short notes for a person, in the run file (rule
  13.6). Where a rule says something is a finding for a person, write it here
  in one line. Rule 13.3 also writes here. It is not a `<line key>/open` row.

## Order of use

Later steps need earlier ones, so work a job in this order:

1. Key the lines, and set the optional ones apart (rules 13.2 and 13.3).
2. Settle which work is in the job, its line and its code (rules 13.3 and
   13.5).
3. Find the sizes (rule 2A).
4. Work each hole on its own (rules 1 to 5).
5. Take off ground that two digs share, then things already in the ground (rule
   5).
6. Measure the finished work, the space things share, and the surfaces (rules
   3, 5 and 13.5).
7. Work the backfill (rule 3) and the haul (rule 7).
8. Do the counts and weights, and mark what is unresolved (rules 13.5, 14 and
   13.7).

## 1. Trench width

W = the larger of the minimum width and OD + 2 × side clearance.

- Side clearance: 0.3 m a side. Table 2 of the [PPI Handbook, ch. 7][ppi] gives
  minimum widths in stable ground: 12 in for nominal sizes under 3 in, OD + 12
  in (about 0.15 m a side) from 3 through 24 in, and OD + 24 in (0.3 m a side)
  above 24 through 63 in. It adds that the width may need to grow for
  compaction equipment, and that for pipe of 18 in and larger the clearance is
  typically 12 to 18 in (0.3 to 0.46 m) a side. FreeBid uses 0.3 m a side for
  every size: one rule, the low end of that range.
- Pipe above 63 in nominal (about 1600 mm), or in unstable ground, is outside
  Table 2. Its width is a FreeBid choice made per job and written down.
- Minimum width: 0.6 m. FreeBid choice: room for a person and a plate
  compactor.
- W is measured at the bottom. Sloped walls add width above it (rule 4).
- These figures, and those in rules 3 and 4, are defaults, for the work. What
  the documents give comes first (rule 2A).

## 2. Trench depth

D = invert depth + bedding below.

- Invert depth here is from the ground the trench is dug from to the
  underside of the pipe barrel. If a drawing gives the inside invert, add the
  wall thickness first. FreeBid choice: it keeps the pipe zone sitting on the
  trench bottom.
- The ground the trench is dug from is the existing ground on the drawings,
  with two exceptions. Inside a bulk dig it is the bottom of that dig (next
  point). Where the site is filled, it is the graded surface, but only when the
  job's drawings or sequence put the fill before the pipe. The measurement
  writes down which one it used. FreeBid choice: site cut and fill are their
  own items (rule 12), so the trench must not quietly absorb or repeat them.
- **Inside a bulk dig.** A bulk dig is anything measured as `excavation_bulk`
  or `site_cut`, on any line: the documents give the bottom of a dig over an
  area, by a formation or design level or a supplied design surface. A dig that
  only follows one structure's own base is a pit.
  - Inside the bulk dig's plan outline, a pit or trench that fits there (below)
    starts at the bottom of the bulk dig at that spot. That is the lowest dug
    surface, under any base layers, or for a run the drawn side slope where the
    spot is on the slope. Depth, walls, top width and rule 4's depth test all
    start there. The order of the work makes no difference, even where the pipe
    goes in first.
  - Read that level from the supplied design surface where rule 12 says so,
    else by rule 2A, and start the sum with `ground: formation`. The list of
    sources below is not used there. If the level is not given, the dig is
    unresolved.
  - Split a run where it crosses the edge of the bulk dig, and where the test
    for a run, next, changes. A pit is one piece. It starts at the bottom of
    the bulk dig only if the whole pit, sloped sides included, then lies inside
    that bottom. A piece of a run starts there only if its whole top width,
    worked from there, lies inside the bulk dig's plan outline. Any other pit
    or piece that reaches into the bulk dig is worked from the existing ground,
    and the bulk dig keeps the ground they share (rule 5).
  - Inside it, where the bulk dig's bottom is at or below the bottom of the pit
    or trench, there is no pit or trench dig and no pipe zone. A pipe there
    lies in the layers drawn, which give up its space (rule 13.5).
  - Ground cut away past the bulk dig's own surface so that a wall, beam or
    other member fits is a pit with its own row, `excavation_structure`, even
    where the words call it trimming. Where a section draws soil straight
    against the member, the member's faces are the sides of that pit: no
    working room there, and no forms. Trimming a floor or a slope to its drawn
    surface has no row.
  - Worked line (made up): existing ground 10.00, formation 8.80, pit bottom
    7.90. D = 8.80 − 7.90 = 0.90 m, so the pit needs no support. From existing
    ground D would be 2.10 m, and the bulk dig would be paid twice.

    Worked line (made up), a bulk dig too narrow for the trench: a run 20 m
    long, W 0.90 m, D 2.00 m from the existing ground, sides 1 to 1, lies under
    a walk whose own dig is 1.50 m wide and 0.30 m deep. From the bottom of the
    walk's dig the top width would be 0.90 + 2 × 1.70 = 4.30 m, over 1.50 m, so
    the trench is worked from the existing ground: (0.90 + 4.90) ÷ 2 × 2.00 ×
    20 = 116.0000 m3. The walk's dig keeps 1.50 × 0.30 × 20 = 9.0000 m3 of it,
    and the trench is 116.0000 − 9.0000 = 107.0000 m3. With a pipe zone of
    13.5000 m3 the trench's fill is 107.0000 − 13.5000 = 93.5000 m3: the walk
    is not in the trench's ground, so it does not come off again.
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
     printed. Only a long pit (below) has its own way. For a pit, the spot is
     its centre: its station, and every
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
- **A long pit.** Where the bottom of a pit is over 5 m long and not round,
  such as under a wall or a building, one level at its centre would miss the
  slope of the ground. Work it like this instead, with the tag `ground: corner
  levels`:
  1. Cut the bottom into rectangles, only where its underside steps and where
     it turns a corner. The longer arm keeps the square at a corner; if they
     are equal, the one on the earlier line or with the first name.
  2. The ground level of each piece is the mean of the levels at its four
     bottom corners. A corner takes the first of these: a surface file, read
     there; the nearest existing spot level printed on the sheet, by straight
     line, the higher if two are equally near; then sources 6, 4, 7 and 8.
  3. Where two pieces join, the cut between them is upright. Every other side
     stands or slopes by rule 4. The whole pit is one piece there, so one
     crossing anywhere makes all those sides vertical. The depth test takes
     each piece's own D, and support is counted along its sides that are not
     cuts. A1, Am and A2 (rule 5) follow from that. Ground that two sloped
     pieces share at an inside corner is dug once.

  Worked line (made up): a wall's pit is 20.6 × 2.6 m at the bottom, at 9.00,
  with sides 1 to 1. The nearest levels to its corners are 10.00 and 10.20 in
  front and 12.00 and 11.80 behind, so the ground is 44.00 ÷ 4 = 11.00 and D is
  2.00 m. The pit is 2.00 ÷ 6 × (53.56 + 4 × 22.6 × 4.6 + 24.6 × 6.6) =
  210.5867 m3. FreeBid choice: a wall on a slope is dug deep on one side and
  shallow on the other, and the mean is close to the ground really dug.
- Depth is measured to the bottom of the bedding, not to the pipe.
- Where ground or invert changes along a run, split the run where it changes
  and measure each piece. Do not average the two ends of a long run that
  crosses a hill.

## 2A. Where a size comes from

Use one order for every size, so that two people pick the same figure. A few
things have their own order and keep it: ground levels (rule 2), pipe run
lengths (rule 5), supplied surfaces (rule 12), and counts, edge distances and
reinforcing bars (rule 13.5).

**The order.** First settle which documents apply. Drop every sheet or page
that a later addendum or revision replaces. Where the documents say that an
amendment applies to this job, such as a supplementary section that changes a
standard one, its words take the place of the words they change, for the work
they name, and of nothing else. Where it is not clear that an amendment
applies, or to which work, it changes nothing until the buyer says: that is a
question for the buyer, in the run's `open` list. Then use the first of these
that gives the size:

1. printed for that member or that place;
2. worked only from printed figures, such as a string of dimensions added up,
   or one level taken from another;
3. printed as a general figure: a general note, a "typical" detail, or a
   standard the specification names;
4. read from a supplied drawing file that is drawn to scale;
5. scaled from a sheet;
6. a default, only for the items in `rules/measuring_defaults.json`;
7. none of these: the size is not given, and the work that needs it is
   unresolved (rule 13.7).

Where a printed size does not match the line as drawn, use the printed size.

**A PDF is a sheet**, however it is read. Two lines that look like one on the
page may come apart when it is enlarged, or in the line data inside the file.
That is still the drawing. It shows how many lines there are and where a
dimension line ends, and a size scaled from it is kind 5. Two lines so thick
that they overlap are still two. What is on a hidden layer, or lies wholly
under a patch that covers it, is not drawn. On a scanned sheet there is only
the picture.

**A printed size that names no face.** A view may draw a structure with an
inner and an outer line, and print a size that does not say which one it is. It
is the line that its dimension line ends on. A label is different: its leader
points at the thing and not at a face, so it does not show this, even where its
arrow ends on one of the two lines. If no dimension line shows it, scale both
lines, on any view that has a scale and where the two can be told apart, and
take the one that the whole size is nearer to. If there is no such view, take
the outer line, and that is a finding for a person. The size of the other line
then has its own place in the order: worked from a printed wall thickness, or
else scaled. Worked line (made up): a box is printed 1.50 × 1.50 m, and its
lines scale to 1.48 m and 1.79 m. So 1.50 m is the inside. With walls printed
0.15 m thick, the outside is 1.50 + 2 × 0.15 = 1.80 m. The same holds if 1.50 ×
1.50 m stands in a label, whichever line its leader ends on.

**Two figures of the same kind.** Read the documents together first: each adds
to the others. What one asks for and another does not mention is asked for, and
that is not a difference. The conflict test below applies only to requirements
printed directly (kinds 1 and 3). Keep the separate checks for calculated
dimensions and the rule that printed sizes govern over scaled lines.
Two figures conflict only when no one size meets both. These are compatible:

- a general figure and a member's own figure: the member's own is used. A
  general figure gives way like this unless it binds every member: it is a
  bound ("at least", "at most"), or the documents say in words that it holds
  for all of them, with no exception;
- a bound and a member's own figure that keeps inside it: the member's own;
- two bounds in the same direction: the stricter, so the larger "at least" or
  the smaller "at most".
- a compatible minimum and maximum form a range. Use the range rule below
  unless an applicable exact figure within it specifies the size.

Where no one size meets both, the figures conflict. This holds between kinds
too: a figure that binds every member conflicts with a named size outside it. A
conflict is a question for the buyer, whether or not the documents print an
order of precedence. Write both figures, and where each comes from, in one line
of the run's `open` list, whatever the difference between them. Until it is
answered, the run measures with a provisional figure. That is the one the
documents' own order of precedence gives, as amended for this job, even where
it is the lower kind. Where they print no order, or it does not separate the
two, the higher kind is used. Between two of the same kind, go down this list
until one is left:

1. specification, then schedule, then drawing;
2. between drawings, the view at the larger scale; a view with no scale, or
   marked "not to scale", comes last;
3. the sheet that comes first in the drawing list;
4. the larger figure.

An order of precedence chooses a figure. It does not change where the figure
came from: the figure used keeps its own kind and its own source. Where nothing
conflicts, nothing in this list, and no order of precedence, moves a figure
past a higher kind.

Worked line (made up): the contract says the specification governs over the
drawings. The specification says, as a general figure, that slabs are 0.20 m
thick (kind 3), and a drawing prints 0.25 m for one named slab (kind 1). The
two do not conflict, and that slab is 0.25 m thick.

Worked line (made up): the same contract. The specification says every wall is
0.30 m thick, with no exception (kind 3), and a drawing prints 0.35 m for one
named wall (kind 1). No one size meets both. The specification governs, so the
run measures that wall at 0.30 m as a provisional figure, still kind 3, and
writes both figures in the `open` list.

**A difference is a finding.** Compare the figure used only with printed
figures that should be the same: kinds 1 and 2 for the same member or place,
or, where a general figure is used, another general figure. If one differs by
more than 2 percent (rule 9's test), that is a finding for a person: write both
in one line of the run's `open` list. For two printed levels, any difference is
a finding: the 2 percent is only for sizes. The figure used stays, as a
provisional figure, until a person settles it. The 2 percent is for a figure
checked against one that is worked from other figures. Two figures that the
documents print for the same thing, and that no one size meets, are a conflict
(above): both are written whatever the difference. A member's own size that
differs from the typical one is not a finding.

**A size shown once holds for the whole member.** A member is the length with
one name or mark, between its drawn ends. A size printed at one place on it
holds from end to end, up to any drawn change. It also holds for other members
with the same mark, or that the documents call "typical" or "similar", and for
no others. A level of a member, such as the underside of a footing, works the
same way.

- **Two places, two sizes.** With a drawn step, each size runs to the step.
  With a drawn taper, go in a straight line between them. With neither, the
  stretch between the two places is unresolved, and beyond it each size runs to
  its own end of the member.
- **A drawn change with no figure.** Past the change, use the order above from
  kind 2 on. But use a general figure only if it changes the size the same way
  the drawing does. Worked line (made up): a wall is printed 0.40 m thick, then
  drawn thicker past a step, where it scales to 0.55 m. The general notes say
  walls are typically 0.30 m. Past the step it is 0.55 m: the drawing gets
  thicker, so the thinner typical figure does not apply.

**Drawn, with no printed size.** A layer or part drawn past another one, such
as gravel carried out past the back of a wall, is measured to its drawn edge,
scaled if no size is printed (kind 5). A missing dimension is never a reason to
leave it out. The dig goes out at least that far, and soil drawn over it inside
the dig, up to the underside of any imported topsoil, is `fill`. If no view of
it gives a scale, its work is unresolved.

**At least, at most, and ranges.** First combine compatible requirements as
above. A smaller default applies only to a lone maximum. For any size or spacing:

- "at least" a figure: measure with that figure, or with a larger one that the
  documents give for the same thing. It is still a minimum: where a run states
  what the documents require, it says "at least" that figure, and never that
  figure alone. A product named by a least grade or class is recorded the same
  way, as that least grade and not as a named product;
- "at most" a figure: measure with that figure, or with a smaller one that the
  documents give for the same thing, or the default if there is one and it is
  smaller; it is still a maximum. For counts,
  rule 13.5 says how to count pieces at a maximum spacing;
- a range: use its smaller end. For a spacing, use the larger end, as a plain
  spacing. For a wall slope, use rule 4.

**A default only fills a gap.** Each default gives way on its own, to any
figure of kinds 1 to 5. A printed bedding changes the bedding and nothing else.

- **Width.** A printed trench or pit width is W, in place of both the minimum
  width and OD + 2 × side clearance. A printed clearance goes into that sum,
  and the minimum width still applies unless the documents give one. The
  minimum width is for trenches: a pit has none. Worked line (made up): OD 0.40
  m and a printed clearance of 0.05 m a side give 0.40 + 2 × 0.05 = 0.50 m,
  under the minimum, so W = 0.60 m. Two trench sides drawn at a printed
  clearance only show that clearance: they give no width of their own, and W is
  still 0.60 m. With no width and no clearance printed, two sides drawn on a
  view that has a scale give W, read or scaled from it (kind 4 or 5), even
  under the minimum.
- **Working room** is measured from the face the documents name. If they name
  none, measure it from the pipe's outside or the base outline (rule 5).
- **Under a pipe or a structure.** Where a section or detail labels or hatches
  what is below, use it. The layers shown replace the default bedding, and the
  dig goes to the bottom of the lowest one. If soil, rock or existing concrete
  is shown straight below, the bedding is 0. If the section stops at the
  underside and shows nothing below, the documents are silent, and the default
  applies.
- **Over a pipe.** If native soil or other fill is shown straight on the pipe,
  the cover is 0. If nothing is shown, the default applies.
- **A limit for the dig.** A side or bottom of the dig that the documents draw
  or print is used in place of rules 1 to 5 for that side or bottom. For the
  two sides of a trench, **Width** says when the drawing gives W. A limit given
  only for payment follows **Payment limits**.

**Payment limits.** Some documents, or a standard they name, give dig sizes
only for payment: how much of a dig the buyer pays for, not the room the work
takes.

- **Where they count.** Only on a unit-price line paid by the volume, area or
  weight of a dig, of its haul, or of what fills or covers it. The parts of a
  lump-sum line, standard items, and support on every line use the sizes for
  the work, as if no payment limit were printed. The other points here are for
  those unit-price lines, except **In the sum**.
- **Trench.** Each payment figure takes the place of the one for the work: the
  width, the depth below the pipe, the height above it, the sides. If the sides
  go up straight and then slope, split the dig and its layers there (rule 4).
  "At most" a height straight up means that height, or the whole depth if that
  is less. With a payment width and no payment sides, the sides go straight up.
  Anything else with no payment figure takes the one for the work, such as the
  width for a pipe size that the standard leaves to drawings that give none.
  The pipe zone is the payment width all the way up.
- **Pit.** With no payment distance given, it is the pit for the work. Measure
  the one given from the face the documents name. The pit takes that face's
  plan shape, even where the base sticks out past it. Its sides go straight up,
  unless the documents give payment sides for pits: sides given for trenches do
  not count.
- **Over the dig.** Pavement is the top of the payment dig plus the cutback.
  Grass is the top alone.
- **Never mix the two.** Work the whole job once with the payment sizes and
  once with the sizes for the work. Trench lengths, shared ground and netted
  haul come from the row's own set. `trench()` cannot bend a side, so work such
  a dig by the formulas.
- **Sizes not to hand.** If the documents name a standard for payment and the
  run has not been given its sizes, the row is `null` and unresolved (13.7).
- **In the sum.** On a job with payment limits, those unit-price lines say
  `limits: payment`, and every other row worked from the size of a dig, parts
  and support included, says `limits: work`, after any `ground:` tag. A payment
  row ends with the other figure, such as `work limits: 116.0000 m3`. The cost
  comes from that one, so a person prices the row.

Worked line (made up): 20 m of pipe, OD 0.30 m, its underside 1.85 m down,
documents silent on walls. For payment they give 1.40 m wide, 0.25 m below the
pipe, and sides straight up for 1.00 m, then 0.5 across for each 1 up. D is
2.10 m, and the top is 1.40 + 2 × 1.10 × 0.5 = 2.50 m. A unit-price line for
digging is (1.40 × 1.00 + (1.40 + 2.50) ÷ 2 × 1.10) × 20 = 70.9000 m3. In a
lump-sum line it is (0.90 + 4.90) ÷ 2 × 2.00 × 20 = 116.0000 m3.

FreeBid choice: the job's own figures come before ours, and the least work that
meets the documents is what they ask for. Documents are read together where
they can be, and a real conflict is asked, not settled by us. Printed over
scaled, larger scale
over smaller, and later over earlier is the usual order in Canadian building
contracts ([CCDC 2][ccdc], cited by title only).

## 3. The pipe zone

Z = bedding below + OD + cover above, over the full width W. The zone is W wide
all the way up, with sloped walls too.

- Bedding below: 150 mm. FreeBid choice: the upper end of the 4 to 6 in bedding
  layer in [PPI ch. 7][ppi], used for every pipe material although that guide
  is written for PE pipe.
- Cover above: 300 mm. FreeBid choice between PPI's embedment "to at least 6
  inches over the pipe" and its "at least one foot of cover over the pipe
  before compaction of the final backfill" by machine ([PPI ch. 7][ppi]).
- A cable laid straight in the ground, not in a tube, has neither default. Its
  zone has only the layers that the documents draw or print: one drawn only
  under the cable stops at its underside, and the cable does not come off it.
  With none drawn, there is no pipe zone and no bedding, its dig goes to its
  underside, and the hole is filled round it. Worked line (made up): a cable
  0.03 m across, its underside 0.80 m down, lies alone in a trench 0.63 m wide
  with upright sides, 40 m long. The hole is 0.63 × 0.80 × 40 = 20.1600 m3. The
  cable is π × (0.03/2)² × 40 = 0.0283 m3, not over 0.05 m3, so all 20.1600 m3
  is filled back and nothing is hauled. FreeBid choice: both defaults come from
  a guide for pipe.
- Bedding volume = pipe zone volume − the pipe's own volume (π × (OD/2)² × L) −
  any other solid thing in the zone over 0.05 m3, new or left in place − any
  part of a new surface layer that reaches into the zone. The pipe and any such
  things on it or in its line fill one space: take it off once.
- The pipe zone must fit under the ground: OD + cover above may not be more
  than the invert depth. Equal is allowed. Otherwise the tool refuses the run
  (`cover_above_ground`).
- **Cover that is cut down to fit.** In three places the cover stops lower, so
  the run is not refused: inside a bulk dig (rule 2), at the level the trench
  starts from; under new surface layers, at the underside of the layers
  over the pipe's centre line; and where a pipe runs out of a bank to an open
  end, at the ground. The cover used, and given to `trench()` as
  `cover_above_m`, is the smaller of the cover given (printed or default) and
  the room left above the pipe. A layer with no thickness given changes nothing
  here. If any part of the pipe stands above that level, its digging is still
  measured, and its bedding, backfill and haul are unresolved, each `null`. The
  tool refuses such a run, so work its digging by the formulas. Worked line
  (made up): a pipe of OD 0.30 m with its underside 0.50 m below the formation
  has 0.50 − 0.30 = 0.20 m above it, so the cover is 0.20 m, not 0.30 m.
- **New surface layers.** The dig starts at the ground, so old pavement and
  topsoil are in the excavation. The new pavement, its base and imported
  topsoil come off the backfill, each by the volume of it that lies inside the
  hole. That holds even where a clause says to fill the hole to the ground beside
  it: the clause says what the fill is, and the layer drawn there is still laid.
  - *Trench.* Split the top of the hole into strips wherever the layers change
    across the width, with an upright line between strips. L is the trench
    length, and t is how deep the layers are in all. A strip ends over a slope
    when it ends less than t × slope from an edge.
    - The full width of the hole, or a strip along one edge that does not end
      over a slope, w wide at the top, takes t × (w − n × t × slope ÷ 2) × L.
      Here n is how many sloped walls it touches: 2 for the full width, 1 for a
      strip along one edge, and 0 with vertical walls.
    - A strip along one edge that is narrower than t × slope is a triangle:
      w² ÷ (2 × slope) × L.
    - Any other strip is the full width, at that strip's t, less the edge
      strips beside it: one if it runs from one edge and ends over the far
      slope, two if it touches neither edge.
  - *Pit.* The layers take t ÷ 6 × (a1 + 4 × am + a2), where a1, am and a2 are
    the plan areas they cover inside the hole at their bottom, middle and top.
    Split t wherever different edges start to bound that area.
  - Measure t down from the level the dig starts from. A layer above that
    level, in the cutback beyond the hole, or in ground that a bulk dig keeps
    (rule 5), takes nothing off.
  - Topsoil the documents say to save and put back is native material. It is
    part of the backfill, takes nothing off it, and needs no thickness. Without
    those words, topsoil is imported.

  Worked line (made up): W 0.9 m, D 2.0 m, slope 1.0, 10 m long, so the top
  width is 4.9 m. Layers 0.45 m deep over the full width take 0.45 × (4.9 − 2 ×
  0.45 × 1.0 ÷ 2) × 10 = 20.0250 m3. Over half the width, 2.45 m along one
  side, they take 0.45 × (2.45 − 1 × 0.45 × 1.0 ÷ 2) × 10 = 10.0125 m3. A strip
  only 0.30 m wide along that side is narrower than 0.45 × 1.0, so it takes
  0.30 × 0.30 ÷ (2 × 1.0) × 10 = 0.4500 m3. The strip from 0.30 to 2.45 m
  touches neither edge. It is the full width less the 0.30 m strip on one side
  and the 2.45 m strip on the other: 20.0250 − 0.4500 − 10.0125 = 9.5625 m3.

  Worked line (made up): a square pit 4.0 m across at the top, slope 1.0, with
  a layer 0.5 m deep on a strip 1.0 m wide along one side. The pit is 3.5 m
  across at 0.25 m down and 3.0 m at 0.5 m, so the strip is 0.75 m and then 0.5
  m wide. The layer takes 0.5 ÷ 6 × (3.0 × 0.5 + 4 × 3.5 × 0.75 + 4.0 × 1.0) =
  1.3333 m3.
- **Backfill** = hole − pipe zone − new surface layers − bedding or base layers
  under a structure − every other solid thing over 0.05 m3 in the hole when it
  is filled, new or left in place − any space the documents leave unfilled. It
  is never below zero. Take each space off once. A thing inside the pipe zone,
  a layer or a structure goes with it. All `granular` placed in the hole beside
  or round a structure, such as drainage stone, comes off too. Space that a new
  surface layer shares with the pipe zone goes with the layer. For a plain
  trench with no new surface layers this is excavation − pipe zone. If a new
  layer is required and its thickness is not given, the backfill and the haul
  are unresolved. A surface that has to be put back over the hole and that
  nothing names (rule 13.5) is such a layer. FreeBid choice: native soil cannot
  be where something else is.
- **Fill drawn above or below the level of a long pit** (rule 2). Behind a wall
  the fill may be drawn higher than that level, and in front of it lower. Take
  each side of the wall alone: a width × the length × the height between the
  drawn top of the fill and the dig's level. The drawn top is the mean of its
  levels at the two ends. Above the level, the width is that of the hole on
  that side at the dig's level. Below it, the width is the mean of the hole's
  widths on that side at the drawn top and at the dig's level, so that no
  ground outside a sloped hole is counted. Any layer or drainage stone drawn
  there comes off the width. A side above the level adds to the backfill, and a
  side below it takes off. Rule 7 takes the same amounts off the haul, or adds
  them.
  - The drawn top of the fill is the underside of any new surface layer drawn
    there, such as imported topsoil or the gravel of a walk. That layer is then
    not taken off a second time.
  - The length is the length of the wall's own face on that side. Work each
    piece of the pit alone. The square outside a corner and the ground past the
    ends of the wall are left at the dig's level.
  - Ground that two pieces share, as on the inside of a corner, is counted once.
    Leave out space that lies inside another hole, below the level that hole is
    dug from: its own fill has it already.

  Worked line (made up): the hole reaches 2.30 m behind a wall 20 m long at
  level 11.00, and the fill there is drawn up to 12.00 at one end and 11.60 at
  the other: 2.30 × 20 × 0.80 = 36.8000 m3 is added. Where a wall turns a
  corner, with outside faces 12 m and 4 m long, the hole reaching 1.50 m past
  them and the fill drawn 0.50 m above the dig's level, that side adds 1.50 ×
  (12 + 4) × 0.50 = 12.0000 m3. In front of the first wall, the fill is drawn
  down to 9.80, where the sloped hole is 1.10 m wide, and it is 2.30 m wide at
  11.00: (1.10 + 2.30) ÷ 2 × 20 × 1.20 = 40.8000 m3 comes off.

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
- Where the slope of a side changes part way up, for a trench or a pit, split
  the dig at that level, and any surface layer or shared ground that crosses
  it. Work each part alone, from its own bottom and top. That is for volumes
  and areas: the depth test takes the whole depth, and the walls are a safe
  slope only if every part is, leaving out an upright part at the bottom no
  more than 1.2 m high, which the regulation allows ([s. 166(1)(b)][ns]).
- **The depth test.** `needs_support` is true when D is over the support depth
  (1.2 m, from s. 166(1)) and the walls do not count as a safe slope: they are
  vertical, or they are sloped steeper than 1 m rise to 1 m run
  (`slope_h_per_v` under 1). A steeper slope is allowed only when an engineer
  certifies in writing that it is stable ([s. 166(5)][ns]). FreeBid never
  assumes that certificate, so a steep slope over that depth still needs
  support. A trench box or shoring is then priced by the metre of trench
  (`trench_support`). This test is only for a dig where the documents do not
  draw or plainly require support. It is for trenches and pits: a bulk dig has
  support only where the documents draw or plainly require it, by the length of
  edge supported.
- **What the documents say about a dig** settles its walls and its support. Use
  the first of these that fits:
  1. **Required.** They draw or plainly require support, or one kind of wall,
     for that dig: use it. Support they draw or plainly require is counted
     whatever the depth, and the walls are `vertical` unless a slope is given
     with it. This holds even where the kind of support is left open, as in
     "shore this trench with a box or timber shoring". Where they give only the
     walls, support follows the depth test. A detail made for that dig which
     draws its sides upright gives `vertical`, and one which draws them sloped
     gives `sloped`. A note that leaves the method to the contractor does not
     undo what that detail draws. "The contractor must design the shoring"
     plainly requires shoring. A wall or support drawn only as an option, or as
     one choice beside a slope, belongs to step 2, even if a detail draws it.
     But a part of a side that every choice draws the same way is not a choice:
     it stands as drawn, and step 2 settles only the rest. Where the drawn part
     is upright and at the bottom, the slope and the crossing test start from
     its top. If the rest comes out vertical, the whole side is vertical.
     Worked line (made up): a pit 2.00 m square and 2.00 m deep is drawn
     upright for the lowest 0.50 m, with a slope of 1.2 or timber bracing above
     that, and nothing is near it. It is 2.00 × 2.00 × 0.50 = 2.0000 m3, and
     above that 1.50 ÷ 6 × (4.00 + 4 × 14.44 + 31.36) = 23.2800 m3, so 25.2800
     m3, with no support.
  2. **Named, but left open.** They name a kind of wall or support, or more
     than one, but leave open which wall, or whether support is needed ("as
     required", "if necessary", "where needed", "as directed", "may", or a
     slope allowed in its place). The word "support" with no kind counts as a
     supported kind. Support follows the depth test. The kinds they name settle
     the walls:
     - every kind is sloped: the walls are `sloped`, with no crossing test;
     - every kind is vertical or supported: the walls are `vertical`;
     - some are sloped and some are not: use the crossing test. No crossing
       gives `sloped`. A crossing gives `vertical`.
  3. **Silent.** No detail draws the dig's sides, and the words say nothing
     about it, leave the method to the contractor and name neither a kind of
     wall nor support, or only point to the safety regulations. Use the crossing
     test. Support follows the depth test.

  Look at every section and detail of the dig before using step 3. A trench
  detail whose sides go straight up past the pipe draws them upright, with or
  without words, so it is step 1. For step 1 the sum names the detail or the
  clause, such as `walls vertical, drawn in 2/C-5`.

  Words on how to build the support, such as "to meet the safety regulations",
  do not leave open whether it is needed. "As required to meet the safety
  regulations" does: "as required" wins. A note speaks only for the digs it
  covers: one that says to shore digs over 1.5 m deep is silent about a 1.4 m
  dig.

  The sum says `support required` for step 1's support. For step 2 it says
  `walls sloped, choice given` or `walls vertical, choice given`, and adds
  `slope would cross <what>` where that decided it. Worked lines (made up), for
  a trench 1.0 m deep and one 2.0 m deep: "shore this trench" gives vertical
  walls and support for both, and so does "shore this trench with a box or
  timber shoring". "Shoring as required" gives vertical walls for both, and
  support only for the 2.0 m one. With no note and nothing in the way, both are
  sloped and neither has support. FreeBid choice: support the job asks for has
  to be priced, a note that names only shoring gives no leave to slope, and a
  slope allowed in place of support leaves the need open.
- **The crossing test.** The walls are `sloped` from the bottom, at the slope
  found below (1.0 if none is printed), so a deep dig needs no support. The one
  exception: if the top edge of that slope would cross something drawn to stay
  (a building, structure, pipe, pole or other utility shown to remain, a
  property line, a work-limit line, or open water), the walls are `vertical`.
  The top edge is drawn on the plan at the top width from the centre line, top
  width ÷ 2 each side (for a pit, the bottom outline moved out by D × slope);
  it crosses a thing when any part of that thing lies inside it. Only the
  things in that list count: not a fence, sign, tree, curb or walk, nor a pipe,
  duct or cable left in the ground out of use. A thing in the bottom of the dig
  on plan does not count, because upright walls would meet it too. It is in the
  bottom if it reaches 0.10 m or more inside the bottom outline, whether or not
  it goes right across. For a pit, the thing then does not count at all. For a
  run, it does not count along the stretch where it stays inside the top edge,
  if it is in the bottom anywhere on that stretch. A thing that reaches in less
  than 0.10 m counts as if it were outside. Worked line (made up): a pit 2.00 m
  square is 1.70 m deep, and a garden shed to stay is beside it. If the shed
  reaches 0.20 m inside the bottom, the walls are sloped and there is no
  support. If it reaches in 0.05 m, they are vertical, with 8.00 m of support.
  Where it crosses for only part of a run, split the run where the crossing
  starts and stops, as in rule 2, and give each piece its own walls. A pit is
  one piece: any crossing makes its walls vertical. Pavement does not count as
  something to stay: its removal follows the top width (rule 5). Where the
  documents are silent, the sum says `walls sloped, drawings silent` or
  `walls vertical, slope would cross <what>`. FreeBid choice: both ways are lawful
  under [s. 166(1)][ns]; sloping is the one that needs nothing drawn to choose
  it, and the exception hangs only on what is drawn.
- **Which slope.** Where the documents give a slope, or allow several, use the
  steepest one they allow for that dig that is no steeper than 1 to 1. If every
  slope they allow is steeper than 1 to 1, use the flattest, and support
  follows the depth test. If none is printed, use 1.0. Use the same slope for
  the crossing test and the volume. Worked line (made up): slopes from 1.0 to
  1.5 across for each 1 up are allowed, or a trench box. W is 0.90 m and D is
  2.40 m, and a pipe to stay runs 3.40 m from the centre line. At 1.0 the top
  edge is 0.90 ÷ 2 + 2.40 × 1.0 = 2.85 m out, so it does not cross, and the
  walls are sloped at 1.0.
- **Which support.** Support by any of the steps above, other than required
  sheet piling, is `trench_support`, or `excavation_support` in a lump-sum
  line. This holds even where sheet piling is the only vertical choice.
  `sheet_piling` is only for sheet piling the documents require. Sheet piling
  named "as required", or as one of two or more kinds, does not count as
  required.
- Spoil is kept at least 1 m from the trench edge ([s. 168][ns]). Allow for
  this in the working width when clearing.

## 5. Overlaps, so nothing is counted twice

- **Pavement cutback.** Pavement is cut back beyond each trench edge so the
  patch sits on undisturbed base: paving = (top width + 2 × cutback) × L, on
  existing pavement only, where L is the trench length. Cutback 0.3 m a side.
  FreeBid choice; **waiting for the Blue Book**.
  - Split a run where the pavement starts and stops along it. Where the
    pavement covers only part of the width, count only the part of that strip
    that lies on it, and stop at the pavement's edge.
  - A pit uses its top outline moved out by the cutback, on the pavement only.
  - Covers and other things standing in the pavement come off only where their
    plan area is over 1 m2 each.
  - Removal and new paving use the same area, unless the documents give
    another.
  - Pavement is cut only where a dig's own top outline, before the cutback,
    lies at least partly on it. Try the top outline of every dig, the small
    holes for new and old posts too, against each edge of pavement that stays,
    and split a run where that changes. A dig that only touches the pavement's
    edge, or comes near it, has no patch.
  - **What a patch is made of.** Use the layers the documents give for the
    patch or for the road it is in. If they give none, the job's own new
    pavement is the general figure (rule 2A): its asphalt or concrete over the
    whole patch, and its base layers only inside the hole. The part of them in
    the hole comes off the backfill (rule 3). If the job has no new pavement
    either, the thickness is not given. Worked line (made up): a trench 1.00 m
    wide with upright sides runs 6.00 m under a lane, and the job's new
    pavement is 0.08 m of asphalt on 0.30 m of base. The patch is (1.00 + 2 ×
    0.3) × 6.00 = 9.6000 m2, its base is 1.00 × 6.00 × 0.30 = 1.8000 m3, and
    1.00 × 6.00 × (0.08 + 0.30) = 2.2800 m3 comes off the backfill.
- **Rock.** Trench excavation counts all material, rock included. Rock found
  in the trench is measured as extra over trench excavation
  (`rock_excavation`): it pays only the extra cost of breaking and removing
  rock, and nothing is taken off `trench_excavation`. FreeBid choice: no
  cubic metre is counted twice, and the trench figure stays the same whether
  rock turns up or not.
- **Two runs that meet.** The main run is the one that carries straight on.
  Where none does, it is the one with the largest pipe, and if those are equal,
  the one with the deepest trench at the junction. The others are branches.
  Measure the main run through the junction. Measure the branch from the main
  trench's centre line, less half the main trench's bottom width W. FreeBid
  choice: the wedge of earth left where sloped walls overlap is counted twice,
  which errs on the safe side. The same wedge is counted twice where a run ends
  at a pit.
- **The surface is counted once.** Patches, and areas of grass or topsoil put
  back, never overlap. Draw the outline of each patch or top on the plan, at
  pits, branches and crossings too, and measure the ground they cover together.
  Where they are on two lines, the shared area stays with the dig that the
  order in **Other digs that overlap**, below, puts first: a new pit before a
  new trench. A strip along a run ends where its trench length ends. At a bend
  its area is its width × the length along the centre line, with nothing added
  for the corner. Worked line (made up): a trench with upright walls, 0.90 m
  wide, ends at an upright pit 2.00 m square, all under asphalt. The patch over
  the pit is 2.60 × 2.60 = 6.7600 m2. The strip is 1.50 m wide and starts at
  the side of the pit, so its first 0.30 m is in the pit's patch already. A
  trench 10.00 m long adds 1.50 × (10.00 − 0.30) = 14.5500 m2. FreeBid choice:
  one piece of ground has one surface.
- **Other digs that overlap.** Everywhere else, ground that two digs share is
  dug once: runs side by side, runs that cross, pits beside pits, and a pit
  beside a run that does not end at it. Ground the documents show filled, then
  dug again at a later stage for other work or to take something out, is not
  shared: it is dug twice, and each dig has its own fill and haul. Under a bulk
  dig, rule 2 decides instead.
  - Work each dig on its own first. Its width, walls, support and length stay
    as if the other were not there. Ground that neither dig covers is not dug,
    however thin the strip between them.
  - Then take the shared volume off one of them. The ground stays with the
    first of these: a bulk dig, a pit for new work, a trench for new work, a
    dig to take something out. Between two of the same kind, it stays with the
    one on the earlier line. Between two of the same kind on one line,
    a pit keeps it before a trench.
  - Shared volume = h ÷ 6 × (a1 + 4 × am + a2). The height h runs from the
    lowest level where they share any ground up to the lower of the two levels
    they start from. a1, am and a2 are the plan areas both digs cover at the
    bottom, middle and top of h. Split h wherever different edges start to
    bound the shared area. Split a run wherever its depth, ground or walls
    change.
  - Where the size or depth of one dig is not given, take nothing off the other
    for it. Only the dig with no size is unresolved. Name it in the other's sum.
  - Overlapping pavement areas, restored areas and pipe zones count once too,
    and stay with the same dig. Each pipe comes out of the zone it lies in.
  - The dig that keeps the shared ground also has the backfill in it.
    Everything put in that ground comes off that backfill, whichever line put
    it there. The other dig's backfill is only for the rest of its own hole,
    less what lies in that rest. Each dig still hauls for its own new things,
    and rule 7 nets the digs.

  Worked line (made up): two runs side by side, each W 1.0 m, D 2.0 m, slope
  1.0 and 10 m long, with centre lines 3.0 m apart. Each hole is 60 m3. The
  walls meet 1.0 m above the bottom, so h = 1.0, a1 = 0, am = 1.0 × 10 = 10 and
  a2 = 2.0 × 10 = 20. Shared volume = 1.0 ÷ 6 × (0 + 4 × 10 + 20) = 10.0000 m3,
  and the two digs together are 60 + 60 − 10 = 110 m3.

  Worked line (made up), the same two runs on two lines, each with a pipe zone
  of 8.5 m3 outside the shared ground. Line 1 keeps the shared ground: it digs
  60 m3 and fills 60 − 8.5 = 51.5 m3. Line 2 digs 60 − 10 = 50 m3 and fills
  50 − 8.5 = 41.5 m3. Each hauls its own 8.5 m3 in bank. If 2 m3 of line 2's
  pipe zone lay in the shared ground, it would come off line 1's fill: 51.5 −
  2 = 49.5 m3 for line 1 and 41.5 + 2 = 43.5 m3 for line 2, with the same haul.

  Worked line (made up), where h is split: the first run again, beside a run
  with vertical walls, W 0.6 m, D 1.0 m and 10 m long, with centre lines 1.8 m
  apart. Measured up from the first run's bottom, its slope reaches the second
  run's near bottom corner at 1.0 m and the far wall at 1.6 m, and the ground
  is at 2.0 m. From 1.6 m up, both walls of the second run bound the shared
  area, so split h there. Lower part = 0.6 ÷ 6 × (0 + 4 × 3 + 6) = 1.8 m3.
  Upper part = 0.4 ÷ 6 × (6 + 4 × 6 + 6) = 2.4 m3. Shared volume = 1.8 + 2.4 =
  4.2 m3. Not split, it would come out wrong, at 4.3333 m3.
- **Things already in the ground.** The excavation quantity is the ground dug:
  the hole less each existing pipe, structure or other buried thing over 0.05
  m3 in it, whether it stays or is taken out.
  - Soil, rock, pavement, base and topsoil are not taken off. They are part of
    the material dug.
  - Where no size is given for a buried thing (rule 2A), take nothing off,
    either here or from the backfill, and name it in the sum. Neither is
    unresolved for that.
  - Only the ground dug changes. The hole, its top width, walls, support and
    pavement area do not. So the backfill fills the space of a thing taken out,
    but not the space of a thing left in place (rule 3).
  - A thing in ground that two digs share comes off the dig that keeps the
    ground.
- **Digging to take something out.** Size it like a dig to put something in,
  with these differences:
  - The bottom is the underside of the thing, or the removal depth the
    documents give. Nothing is laid, so there is no bedding below and no pipe
    zone. In `trench()`, `bedding_below_m` and `cover_above_m` are `0`, and
    only the width, depth, top width, excavation, paving and support outputs
    are used. If the thing stands above the ground, so that the tool refuses
    the run, work the same formulas by hand.
  - A pipe, duct or cable run takes rule 1's width round its own outside
    diameter, and is `excavation_trench`. Anything else takes the pit size and
    shape below, round its own base outline, and is `excavation_structure`. But
    an old post footing of the shape in **Holes for posts**, below, comes out
    in its own outline: no ground round it is dug, so it has no digging row,
    and its space is filled. Rule 7 takes its space off the haul, even one not
    over 0.05 m3.
  - The hole is filled back to the level the dig started from, unless the
    documents show it left open or filled by other work.
  - If the size or depth of the thing this dig is made for is not given, the
    digging is unresolved. A removal that is only counted is not. A thing of
    unknown size met in a dig made for something else makes nothing unresolved:
    take nothing off for it, as above.

  Worked line (made up): an old pipe of OD 0.50 m, its underside 1.80 m down,
  taken out over 10 m: W = 0.50 + 2 × 0.3 = 1.10 m, D = 1.80 m and not 1.95 m,
  and the hole is (1.10 + 4.70) ÷ 2 × 1.80 × 10 = 52.2000 m3. The old pipe
  takes up π × (0.50/2)² × 10 = 1.9635 m3 of that, so the ground dug is 52.2000
  − 1.9635 = 50.2365 m3. The fill is the whole 52.2000 m3.
- **Structures (manholes, catch basins, chambers).** A run has two lengths,
  and each item says which it uses:
  - **Pipe length**: centre to centre of structures, because that is how pipe
    is ordered and laid. It follows the centre line on plan, straight through
    everything set in the line, with nothing taken off. A vertical drop or
    riser drawn on a section adds its drawn height. Used by `pipe` and
    `testing_flushing`.
  - **Trench length**: the `length_m` given to `trench()`. It is the run's
    length on plan, so a drop or riser adds nothing, less this at each end:
    - at a structure this job sets in a pit, half the pit's length along the
      run;
    - at a structure already there, half its outside size along the run. But
      where this job digs a pit there, at least as deep as the trench, and the
      edge of its bottom is farther out, it is the distance from the
      structure's centre to that edge. A pit whose size or depth is not given
      changes nothing here;
    - for a branch where it meets the main run, half the main trench's W;
    - at any other end, nothing.

    If that comes to zero or less, there is no trench there: no `trench()`
    call, pipe zone, support or paving. The pits share ground where they
    overlap, and the pipe keeps its length. It is then a solid thing in the
    pits (rules 3 and 7).

    Used by every `trench()` output and by `trench_support`. Worked line (made
    up): a run is 40 m between centres. At one end is a new manhole in a pit
    1.8 m across, at the other an existing chamber 2.4 m long. Trench length =
    40 − 1.8 ÷ 2 − 2.4 ÷ 2 = 37.9 m. Worked line (made up): a run is 25 m from
    its drawn open end to the centre of an old stone fountain, 1.60 m across
    outside. This job digs a pit 2.60 m long round the fountain, as deep as the
    trench. Trench length = 25 − 2.60 ÷ 2 = 23.7 m.
- **Where a run ends.** Going along the pipe, at whichever of these comes
  first:
  - the centre of a manhole, catch basin, chamber or vault it connects to;
  - for a branch, the point where its centre line meets the main run's;
  - the point drawn where it joins an existing pipe or a pipe of other work;
  - the work limit line;
  - the centre of a valve, hydrant, pump or cap it ends at;
  - the drawn end of the pipe, as at a headwall, building, tank or open outlet.
    At a flared end section or another end piece, that is where the pipe goes
    into the piece, not the far end of it.

  Nothing else ends a run: not a matchline, and not a valve, fitting, meter or
  any other thing set in the line part way along, whatever its length. Count
  such a thing as 13.5 says. Valves, hydrants, pumps, fittings and other things
  set in the pipe trench have no pit of their own, unless the documents draw a
  base or chamber for them. That base or chamber is then the structure, and the
  run ends at its centre.
- **Several tubes in one trench.** Where the documents draw tubes together in
  one trench, it is one trench with one trench length. Its W is the outside
  size across the whole group + 2 × side clearance, and not less than the
  minimum width. The depth goes to the bedding under the lowest tube. The pipe
  zone runs from there to the cover above the highest tube, and every tube's
  volume comes out of it. Work it by the formulas in these rules, because
  `trench()` takes one pipe. Tubes not drawn in one trench are separate runs.
  Worked line (made up): two ducts of OD 0.11 m side by side, 0.05 m apart, are
  0.27 m across, so W = 0.27 + 2 × 0.3 = 0.87 m.
- **Tubes cast into concrete** have no pipe zone. The concrete block is a solid
  thing in the trench, and its outside size takes the place of the group's: a
  block 0.60 m wide gives W = 0.60 + 2 × 0.3 = 1.20 m. What lies under it
  follows rule 2A. The rest of the hole round it is `fill`, unless the
  documents draw another material there. The digging is still
  `excavation_trench`, and the concrete is `concrete_footing`.
- **Pit size.** A pit's length along the run = the outside size of the base
  outline (below) from the drawing (diameter, or length for a box) + 2 × side
  clearance, the same working room as the trench (rule 1). Its depth runs to
  the bottom of the structure's base plus the bedding below, if any (rule 2A),
  and its walls follow the same support rule as the trench (rule 4). The layer
  under the base, default or drawn, is `granular`, or `concrete_footing` if it
  is concrete. It covers the whole bottom of the dig, straight up, unless the
  documents draw or print another size for it. A detail that draws the layer
  ending in line with the base, or a set way past it, has drawn its size: the
  rest of the bottom is filled back. On the standard list the pit is
  part of the structure item, not trench excavation. FreeBid choice: each cubic
  metre belongs to exactly one item, and one working-room figure serves both.
- **Holes for posts.** A concrete footing that only holds a fence, rail, gate,
  bollard, sign or pole, and is deeper than its longer side or its diameter, is
  cast straight against the ground. Its hole is the footing's own outline, with
  the sides straight up, down to its underside. It has no working room, default
  bedding or support, and no forms below the ground. Rule 4 does not apply to
  it.
  - Only the footing goes in the hole, so nothing is filled back, and all of
    the footing in the hole is hauled, with any layer drawn under it, even when
    they are not over 0.05 m3. Where its top is below the ground, the hole goes
    on up at the same size and is filled above it.
  - A layer drawn under the footing makes the hole that much deeper. A form,
    tube or fill round it below the ground makes it an ordinary pit, whether
    the documents draw it or only name it. It is named by one label, note,
    schedule row or clause about that footing or that kind of footing. A clause
    on formwork in general, or for all concrete or all footings, names none.
    Where nothing says how far down it goes, it goes to the underside. Where it
    stops part way down, the pit stops there too, with no bedding at that
    level, and the walls and support go by the pit's own depth. Below it, the
    footing stands in a hole of its own outline, as above, with no forms. The
    pit and that hole are one dig: all of the footing in it, with any layer
    drawn under it, comes off the fill and is hauled, even when it is not over
    0.05 m3. If the documents also say that the same part of the footing is
    cast against the ground, it is, and that is a finding for a person.
  - Everything else is as for a pit: `excavation_structure`, the level it
    starts from, the cutback round it, and ground shared with another dig.

  Worked line (made up): 8 sign posts stand in round footings 0.50 m across and
  1.40 m deep, with their tops at the ground. The holes are 8 × π × 0.25² ×
  1.40 = 2.1991 m3, and so is the concrete. The haul is 2.1991 × 1.25 = 2.7489
  m3 loose. FreeBid choice: such a hole is drilled, or dug to size, in one
  pass. Worked line (made up): a gate post footing is 0.50 × 0.50 m and 0.80 m
  deep, with its top at the ground and 0.10 m of gravel drawn under it. Its
  label says it is cast in a plywood box, and no box is drawn. The documents
  ask for upright walls. It is an ordinary pit: (0.50 + 2 × 0.30)² × 0.90 =
  1.0890 m3, with 4 × 0.50 × 0.80 = 1.6000 m2 of forms. With no form drawn or
  named, the hole is 0.50 × 0.50 × 0.90 = 0.2250 m3, with no forms. Worked line
  (made up): a rail post footing is 0.40 × 0.40 m and 1.20 m deep, with its top
  at the ground. A note puts a form round the top 0.50 m, and nothing is said
  about walls. The pit is 1.00 m square at the bottom and 2.00 m square at the
  top, 0.50 ÷ 6 × (1.00 + 4 × 2.25 + 4.00) = 1.1667 m3. The hole below it is
  0.40 × 0.40 × 0.70 = 0.1120 m3. The dig is 1.2787 m3, with 4 × 0.40 × 0.50 =
  0.8000 m2 of forms. The footing is 0.40 × 0.40 × 1.20 = 0.1920 m3, so the
  fill is 1.0867 m3 and the haul is 0.1920 × 1.25 = 0.2400 m3 loose.
- **A layer laid flat in the ground** with no structure on it, such as a riprap
  apron, a loose paver or a walk, is not a structure and has no pit. Its dig is
  the layer's own outline × the depth to the underside of it and of any bed
  drawn under it, with the sides straight up and no working room, and is
  `excavation_bulk`. It is a bulk dig like any other in rules 2, 5 and 7, and
  inside another bulk dig it starts at the bottom of that one. A patch over a
  dig, and topsoil or grass put back over one, are not such layers: rule 3
  covers them. Nothing lies under the layer but what is drawn. The edges of
  cast-in-place concrete laid this way, such as a walk, still need forms (rule
  13.5), because the neat outline only leaves a little digging out of the sum.
  Worked line (made up): an apron 5.00 × 2.00 m, its underside 0.40 m down, is
  5.00 × 2.00 × 0.40 = 4.0000 m3.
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
  plan, centre to centre of structures, read from the first of these: the plan
  stations of the two structure centres; else a dimension printed on the plan
  between them; else scaled from the plan (kind `measured`). Look for each of
  these on every plan that shows the run before going to the next. Where two
  plans give the same one, rule 2A's list for two figures of the same kind
  picks between them. A run across a matchline is worked this way sheet by
  sheet. The profile gives only levels: inverts, ground, depth, and the height
  of a drop or riser. Any other length (a plan dimension when stations exist, a
  profile label) is a check: if it differs from the length used by more than 2
  percent (rule 9's test), that is a finding for a person, and the length used
  stays. Worked line (made up): plan stations 0+010 to 0+055.5 give 45.5 m; a
  plan dimension says 47 m; |47 − 45.5| ÷ 47 = 0.0319, over 2 percent, so 45.5
  m is used and the difference is a finding. Stations come first because the
  plan and profile share them and they never need pieces added up.

  These two rules are FreeBid choices, approved 17 Dec 2026; no public
  source checked.
- **What `trench()` does not know.** It measures one plain trench, with
  pavement over its full width or none. It does not know what support the
  documents require, so a run that rule 4 gives support has it even where
  `needs_support` is false. Its outputs are only where the sum starts for a run
  with new surface layers, part-width pavement, buried things, shared ground,
  several tubes or a cable with no tube. For such a run do not use
  `excavation_m3`, `bedding_m3`, `backfill_m3`, the haul outputs, `truck_loads`
  or `paving_m2` as they come out. Make the changes in rules 3, 5 and 7, and
  show them in the sum.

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

- Haul from pits and trenches is worked from what goes into the hole, not from
  the backfill. For each dig, haul in bank =
  - the new things the dig was made for: the pipe zone with its pipe,
    structures over 0.05 m3 each, the layers under any structure, even a
    smaller one, and new surface layers (rule 3);
  - plus all `granular` placed beside or round a structure, such as drainage
    stone (rule 3);
  - plus any new solid thing over 0.05 m3 in the ground this dig keeps (rule 5)
    that no dig hauls for yet, such as a pipe past the end of its trench;
  - plus any space the documents leave unfilled;
  - less the part of any old thing over 0.05 m3 left in place inside those;
  - less the buried things over 0.05 m3 taken out of the ground this dig keeps
    (rule 5);
  - less the old pavement surface in that ground: the asphalt or concrete, not
    the base under it. Use its printed thickness, worked like a strip of
    surface layer in rule 3. If none is printed, take nothing off, and say so
    in the sum.

  Count only the part of each that is inside the hole, and each space once, as
  rule 3 does for the backfill. For a plain unpaved trench this is just the
  pipe zone: haul in bank = Z × W × L. Worked line (made up): a chamber of
  6.0000 m3 stands on a bed of 1.0000 m3, in a hole of 20.0000 m3, with 4.0000
  m3 of drainage stone round it. The backfill is 20.0000 − 6.0000 − 1.0000 −
  4.0000 = 9.0000 m3. The haul in bank is 6.0000 + 1.0000 + 4.0000 = 11.0000
  m3. FreeBid choice: the soil that must leave is the soil whose room something
  else now takes, and old pavement is already taken away in its own item.
- **Net before you haul or import.** A dig's figure below zero means it is
  short of soil.
  1. Put the digs in groups, bulk digs included. Digs are in one group if they
     are on the same line or share ground (rule 5), even only a wedge, directly
     or through other digs. A dig counts on the line that holds its digging. On
     the standard list all the trenches count as one line.
  2. In each group, add up the figures of each line.
  3. Fill the shortages from the surpluses, the earliest line first on both
     sides.

  What is left over is hauled, and what is still short is imported, each on the
  line that has it. Leave out optional lines and digs whose soil cannot go back
  (below). Leave out digs with no size given too. A dig with no size makes the
  haul of its own line unresolved, unless it is only dug and filled back:
  nothing goes into it, nothing but soil comes out of it, and that soil can go
  back. FreeBid choice: nobody trucks soil away and buys the same soil back.
- Imported fill stays in `fill` on a lump-sum line, and the sum gives the
  amount. On the standard list it moves from `backfill` to `imported_fill`.
- Worked lines (made up): a trench has a pipe zone of 15 m3, new surface layers
  of 10 m3 and old asphalt of 3 m3 in its hole: 15 + 10 − 3 = 22 m3 bank, or
  22 × 1.25 = 27.5000 m3 loose. An old tank of 6 m3 is taken out of a hole of
  20 m3, and nothing new goes in: 0 − 6 is below zero, so there is no haul, and
  6 m3 of the 20 m3 of fill is imported.

  Worked line (made up), a chain of three pits on three lines: line 1's pit
  shares ground with line 2's, and line 2's with line 3's. Line 1 puts in 4 m3
  and takes out an old tank of 9 m3, so it is 9 − 4 = 5 m3 short. Line 2 puts
  in 2 m3 and takes out 2 m3, so it is level. Line 3 puts in 8 m3, so it has 8
  m3 over. They are one group. Nothing is imported, and only line 3 hauls: 8 −
  5 = 3 m3 bank, or 3 × 1.25 = 3.7500 m3 loose.
- A bulk dig's haul is the bank volume dug and not put back, less the old
  pavement surface in its ground, by the same rule as for a pit or trench
  (above). That already covers everything put into the ground it shares with a
  pit or trench, so there the pit or trench hauls only for what lies outside
  the bulk dig.
- Loose volume = bank × (1 + swell). Swell 25 percent: Caterpillar lists dry
  packed earth at a load factor of 0.80, and 1 / 0.80 = 1.25
  ([Caterpillar's table][cat]). Gravel and rock swell differently; change the
  figure when the soil is known.
- Truck loads = loose volume ÷ truck size, rounded **up** to a whole load,
  worked out on the unrounded volume. Truck size 10 m3. FreeBid choice: a
  common tandem dump body; ask the hauler.
- **When native material is unsuitable.** If a soils report or a person says
  the dug material cannot go back, all the backfill becomes imported fill, and
  the haul is all the ground dug (rule 5), less the old pavement surface. Where
  only some of the soil cannot go back, such as one layer, none of the soil of
  a dig that meets it goes back. Topsoil is not such a layer: rule 3 covers it.
  A dig meets the layer unless the first of these that there is shows none of
  it between the level the dig starts from and its bottom: a section of that
  dig; the borehole or test pit log nearest to it on plan. Compare levels where
  the log gives them, and depths below the existing ground where it does not.
  If such a dig shares ground, directly or through other digs, with one whose
  soil can go back, the haul of them all is unresolved, and so are `backfill`
  and `imported_fill` on the standard list. FreeBid choice: what is not put
  back must leave the site, and what replaces it must come in; and the good and
  bad soil of one dig come up together. Worked line, with example t01 (backfill
  40.5000 m3, haul 33.7500 m3 bank, swell 0.25, 10 m3 trucks): imported fill =
  40.5000 m3; haul in bank = 33.7500 + 40.5000 = 74.2500 m3, which is the whole
  excavation; loose = 74.2500 × 1.25 = 92.8125 m3; truck loads = 92.8125 ÷ 10 =
  9.28, so 10.

## 8. Rounding

- Every input is decimal text (for example `"1.5"`). Floats, blanks, words,
  exponents and spaces are refused (`bad_number`). FreeBid choice: a number
  that was typed is a number that can be checked.
- The tool works on unrounded figures and rounds each output once, to 4
  decimals, half up. Truck loads are whole numbers, rounded up.
- The arithmetic is exact for every number the input rule allows: the truck
  ceiling never sees a rounded figure. Only the 2 percent test between two
  measurements uses the recorded 4-decimal figures (rule 9). A volume that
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

Every param `trench()` takes has a default in `rules/measuring_defaults.json`,
with its unit, its source, and whether it is a FreeBid choice or waiting for
the Blue Book. `trench()` itself never fills in a default: a missing param is
refused (`missing_field`). A default is used only where the documents give
nothing (rule 2A). A job that uses a default must say which ones it took, so a
reviewer can see what was assumed.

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
| `trench_support` | Trench box or shoring | m | trench length of runs that need support by rule 4 |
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
| `imported_fill` | Imported fill, if native is unsuitable or runs short | m3 | soils report, a person, or a shortage (rule 7) |
| `site_cut` | Site cut to grade | m3 | own source (rule 12) |
| `site_fill` | Site fill to grade | m3 | own source (rule 12) |
| `site_trucking` | Site trucking | m3 loose | own source (rule 12) |
| `topsoil_seeding` | Topsoil and seeding | m2 | measured area |
| `pavement_reinstatement` | Pavement reinstatement | m2 | `paving_m2` |
| `testing_flushing` | Testing, flushing, video | m | pipe length tested |

Work that no item here covers goes under rule 13.4.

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
  - a line row with a printed number that every run marks unresolved: the
    printed number settles nothing. It goes to a person like any other
    row that every run marks unresolved (13.6).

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

- A **unit-price** line is measured as one quantity in its printed unit, under
  its own key, by rules 1 to 12 or by the `how` of the part code that fits it.
  It never holds parts.
  - Some lines are there only in case: "if encountered", "as directed", "if
    ordered", "provisional", "allowance". Where the documents show no work for
    such a line, its quantity is `0.0000`, kind `drawing`, its sheet is the
    form page and its sum is `0, no work shown`. Where they show some, measure
    it. For a line for support, such as "Shoring, as directed", rule 4 decides
    which of the digs shown need support, and the line's own words count there
    as a note, so they settle the walls as well as the support. Measure those
    digs on the line; if none needs support, the line is zero. A line for work
    the job does require, but that cannot be measured, is unresolved (13.7).
- A **lump-sum** line is broken into parts. Each part key is
  `<line key>/<part code>`, for example `item_5/concrete_wall`.
- Part codes come **only** from `rules/lump_sum_parts.json`. A run never
  invents a code, never adds a size or kind to one (`pipe`, not
  `pipe_300`), and lists each code at most once per line. Sizes, kinds and
  thicknesses go in the part's sum.
- Each code says what it excludes, so work fits one code. These pairs are
  settled outright:
  - all removal inside a concrete repair's outline, at any depth, and all
    forming inside it are `repair_concrete`, never `removal_concrete` or
    `formwork`. Rule 13.5 says what counts as a repair;
  - all sheet piling the documents require, temporary or permanent, is
    `sheet_piling`, never `excavation_support`. Where they leave the need or
    the kind open, rule 4 decides;
  - `concrete_footing`, `concrete_wall`, `concrete_frame` and
    `concrete_slab` are cast-in-place only; precast concrete other than
    pipe and bearing piles is `installed_unit`;
  - bearing piles of any material, steel and precast concrete included, are
    always `piles`, never `steel` or `installed_unit`;
  - concrete pipe, precast or not, is always `pipe`, never
    `installed_unit`.
- If work still fits two codes, the code that comes **first** in the list wins.
  The list is ordered so the narrower code comes first. So a member the
  documents call both a footing and a slab is `concrete_footing`.
- A part with nothing to measure is left out, with one exception: `general`,
  which every lump-sum line always holds (below). "Nothing to measure" means
  the documents show no work of that code on that line. A part whose work is
  shown but whose quantity cannot yet be found is never left out: it is written
  unresolved (13.7). Work that fits no code goes in `<line key>/open`, never
  under a code it does not fit.
- **Work that no drawing shows.** A specification clause shows work only when
  both of these are true, wherever the clause sits:
  1. it requires the work. "If", "where required", "where encountered" and "as
     directed" do not. Neither does a clause that only says how such work is
     done, that leaves open whether it is done at all, or that only asks for
     paper, such as shop drawings;
  2. it says what the work is done to, or where, in this job: something the
     drawings show, a line of the price form, or a named place (a sheet,
     station, area or structure). "At all locations" is not a named place, and
     neither is a part of the thing itself, such as "at the hinges". A clause
     in the job's own description or summary of the work always passes this
     point.

  If a clause passes the first point and fails the second, and names work a
  part code would hold, write one short line in the run's `open` list. Write
  nothing about any other clause that fails. Three codes differ: `general` is
  always there, `environmental` needs only the first point, or its borehole
  test, and rule 4 alone decides `excavation_support`. FreeBid choice: standard
  specifications describe work many jobs do not have.

  **Which drawn things count for the second point.** A clause that names no
  place passes by a thing only if at least one thing that it works on, is
  placed on, builds, installs or supplies is on the drawings, in a schedule or
  on the price form, under the same name or a narrower one. FreeBid choice:
  printed names can be searched for, and looks cannot.
  - *Same*: the noun matches, and so does every word for material, type, or old
    or new. Line type or a legend may show old or new. Plurals, other spellings
    and abbreviations match. Another word matches only where the documents say
    the two mean the same. Words for condition or extent, such as "damaged",
    need not match: they leave only the quantity open.
  - *Narrower*: all the documents' words for the thing, taken together, make it
    certain that it is one of that kind. "300 PVC storm sewer" is a pipe.
  - *Neither*, so the thing does not count: a broader name, such as "wall" for
    "masonry wall"; a different name, however alike the things look; a thing
    with no words; any doubt.
  - *Headings* over the clause, up to the section title, add to the name where
    they name a kind of thing or a material: the thing must be one of that
    kind, or be on or part of one. So "label all cables" under "Fibre Cables"
    does not reach a copper cable. A heading adds nothing if it names only
    work, a trade or a part of the specification, or names what the clause
    itself builds, installs or applies. This holds even where the contract says
    headings are only for convenience.

  A clause that passes covers every thing with the same or a narrower name, in
  any place it names, and nothing else. Where it passes by a named place, or as
  the job's own summary, and nothing there has such a name, its work is still
  shown. Unless the clause itself gives the quantity, the part is then
  unresolved (13.7), never left out and never zero.

  **What a clause leaves to be settled later.** Cross it out and judge the
  words that are left. Size, number, product, method, layout or design left
  open changes neither point: "design and install props" requires props.
  Whether the work is done, left open, fails the first point. What it is done
  to, or where, left open, fails the second, if nothing else in the clause
  passes it. Where a missing detail then stops the quantity, the part is
  unresolved (13.7). Where it does not, measure the part and name the detail in
  the sum. Where different choices of it would give different codes, the work
  fits no code yet: it goes in `<line key>/open`, and the sum says what is
  missing.
- **"As needed" beside marked work.** Words such as "as needed", "where
  required", "as directed" or "if encountered" do not change what a drawing
  marks. Whether it is a removal, a repair or new work, measure all that is
  marked. The words add nothing to it, and take nothing from work the documents
  require elsewhere. Quote them in the sum and in the run's `open` list. An
  arrow marks the whole of a thing to remove or build, but not how much of it
  to repair. Where that, or a note that names only scattered pieces ("repair
  deteriorated areas" inside a hatched bay), leaves the extent unknown, the
  part is unresolved (13.7). A note that marks nothing is judged like a
  specification clause (above). Rule 4 still decides support and sheet piling,
  and `rock_extra` still needs a borehole log or site record, which a line of
  assumed rock is not.
- **A part or standard item that works out to zero** gets no row, and the sum
  of its excavation row says so (for example `no haul`). A line of the form
  always keeps its row, and so does a part that is unresolved.
- Every lump-sum line has exactly one `<line key>/general` part, quantity 1,
  whatever else it holds. It carries the line's share of work with nothing
  to measure (bonds, mobilization, overheads, an allowance). A line with
  nothing measurable holds only `general`. One rule, no judgement, so both
  runs always hold the key.
- **Which words name a line's work.** Two kinds count. *The form's words* are
  the line's own words and any heading over it. *The line's clause* is a clause
  or note, anywhere in the documents, that points to the line, alone or in a
  group, by its number or its words and says what it includes, leaves out or is
  paid for. A technical section that only describes work names no line. Neither
  does a clause that says the buyer pays nothing extra for some work.
- **Which line drawn work belongs to.** The first of these that fits. If two
  lines fit at the same step, the earlier by position takes the work. A line
  whose clause leaves the work out is passed over at every step. Where one
  clause or heading puts work in several lines, each of them holds the work on,
  or in support of, its own things. Work for several of them undivided, such as
  one dig, goes whole to the earliest of those it serves. Work for a thing on
  any other line stays out, unless the clause names that thing. Anything else,
  such as `environmental` for the whole site, goes to the earliest line
  covered. A clause for one line alone comes before a clause for a group,
  whether it puts the work in or leaves it out, and a line's own form words
  come before a heading.
  1. The line whose clause puts the work in.
  2. The line whose form words name the work.
  3. For supporting work only: the lump-sum line that holds the thing it
     supports (see **Supporting work**, below).
  4. The **whole-job line**, if there is one. Only a lump-sum line can be the
     whole-job line: the only price line on the form when it is lump sum, or
     else the first lump-sum line whose words cover work not listed elsewhere
     (for example "all other work", "balance of the work"). A unit-price line
     never takes work it does not name, even when it is the only line.
  5. If no line takes it, the key `unlisted/<part code>`, and a person decides
     where it belongs. So a form with no lump-sum line puts unnamed drawn work
     in `unlisted`. A form with a whole-job line has `unlisted` keys only for
     work that line's own clause leaves out.
- **Supporting work** is work that is there only so a thing can be built or
  taken out: its digging, support, bedding, fill, haul, forming, reinforcing
  and fixings, and cutting out and putting back the pavement over its dig.
  - A line for paving, for gravel or for removing pavement names the patch over
    another line's dig only where its words or its clause name the patch, the
    trench, or the road that is cut. Otherwise the patch, with its
    `removal_pavement`, `granular` and paving, is supporting work of the thing
    the dig is for, even where another line names the digging.
  - "Remove", "demolish", "supply", "install" and "complete" do not name
    digging. "Excavation" with no limit names all digging. "Excavation for the
    footings" names only that digging.
  - A line that names digging also names that dig's support and hauling away
    its surplus, unless another line names those. It does not name bedding or
    fill. Wherever a dig goes, its haul goes too, unless another line names it.
  - Supporting work, or `environmental`, that a unit-price line's words name
    gets no row, and the line's sum says `includes` and what. A unit-price line
    that names digging holds that dig's support and haul in the same way,
    whatever kind of line the supported thing is on. Supporting work that no
    line names, for a thing on a unit-price line, goes to step 4.

  Worked line (made up): line 1 is "Excavation" and line 2 is "Remove buried
  chamber", both lump sum. The chamber's dig, shoring and any haul are on
  line 1. The chamber and the fill are on line 2. Without line 1, all of it is
  on line 2. If line 1 is priced by the m3, its quantity is the ground dug, its
  sum says `includes` the shoring and any haul, and those have no rows.
- **Optional lines.** A line is optional when its words or its clause say the
  buyer may choose to take it as an extra or instead of other work: "optional",
  "option", "alternate", "alternative", "separate price". A line that is there
  only in case, such as "provisional", is an ordinary line.
  - Measure the other lines first, as if the optional lines did not exist. Work
    shown or named only for an option never goes on them.
  - Then measure each optional line alone and in full, as if the other optional
    lines did not exist. Nothing comes off because another line holds similar
    work, or because a dig or a space overlaps another line's. Rule 5's shared
    ground, and one key for each quantity, work inside one optional line or
    among the ordinary lines, never between them.
  - If the option replaces other work ("in place of", "alternative to"), both
    lines hold their own work in full. If not, work that both name is extra,
    and is on the optional line only.
  - If the documents do not show which work is the option's, a lump-sum option
    holds only `general` and a unit-price one is unresolved. Write one line in
    the run's `open` list. Other lines are not cut back to make room for it.
  - An optional line is never the whole-job line, and does not count when
    looking for one. Supporting work for a lump-sum option stays inside it. For
    a unit-price option it gets no row, unless an optional line names it: the
    option's sum says `includes`, with each piece of that work and its amount.
    It never goes to an ordinary line or to `unlisted`.

  FreeBid choice: the buyer may take the option or leave it, so each price has
  to stand on its own.
- Each quantity belongs to exactly one key (as in rule 5). Two drawings show
  one thing where they show the same kind of thing at the same place: within 1
  m on plan, matched as in 13.5, or at the same spot on one structure. They
  show two where the documents tell them apart: by tag, mark, schedule row or
  service, as old and new, as put in at different stages (temporary and final,
  say), or with one standing clear above the other. Things at different places
  are different things, however alike, unless the documents say they are the
  same one. One thing goes once, on the line the order above gives, and rule 2A
  picks between two sizes. Where two drawings show different stretches of one
  run or surface, each stretch counts once. A detail, section or other view
  with no place of its own describes the things the plans show, wherever they
  show them, and is not one more. Where nothing gives a place, two such views
  show one thing if they share a mark, or if they share a name and sizes and
  are not told apart as above, and otherwise two. The run's `open` list says
  so.

### 13.4 Jobs without a printed form

- A pipe or trench job uses rule 11's standard items.
- A job with no pipe trench, or the part of a mixed job that rule 11's items
  do not cover, is one lump-sum line keyed `work`, broken into parts as
  above (`work/concrete_slab`, `work/general` and so on). With no form
  there is no form page, so the `work` row's `sheet` is the words `no form`,
  its `words` is `work`, and it has no `printed_quantity` or
  `printed_unit`; the rest of the row is as 13.6 says for any lump-sum line.
- So on a job with no form, work that a standard item covers goes on that item,
  and any other work goes to `work/<part code>`, such as `work/sheet_piling`. A
  manhole, catch basin or chamber counted on a standard item already includes
  its pit (rule 5): the digging, support, bedding, fill and haul of that pit
  get no rows.

### 13.5 How each part is measured

The `how` of each code in `rules/lump_sum_parts.json` says how it is measured.
These points give the detail:

- **Net in place, as drawn.** Every quantity is the finished work's size from
  the documents (rule 2A picks the figure), with no waste, swell or compaction
  in it. This follows the general rule of standard methods of measurement that
  work is measured net as fixed in position ([RICS NRM2][nrm2]; [CIQS method of
  measurement][ciqs]), both cited by title only. Waste and compaction change
  only what is bought (rule 6). **One exception:** `surplus_haul` is measured
  loose, bank volume × (1 + swell), as in rule 7, because haul is priced by the
  truck. (Loose material only supplied stands as given.) Excavation stays in
  bank volume; fill and granular stay compacted in place.
- **Units.** m, m2 and m3 as in rules 1 to 12; `kg` for reinforcing; `t`
  for steel; `each` for counted things; `lump sum` with quantity 1 for work
  with nothing to measure. Each is spelled exactly as in rule 14. Rounding
  follows rule 8.
- **Earthwork.** Trenches by rules 1 to 5 (`excavation_trench`); pits by rule
  5's pit size, shape and depth (`excavation_structure`). Rule 4 says which
  digs have support (`excavation_support`): a trench counts its trench length,
  a pit its bottom perimeter, a bulk dig the length of edge supported. Bulk and
  underwater excavation is between existing ground or the surveyed bottom and
  the formation drawn, with no overdredge (`excavation_bulk`): from supplied
  surfaces where rule 12 says so, else from sections or a grid. Rock is extra
  over, as in rule 5. Fill and granular material are compacted volume in place.
- **Symbols.** Decide what a drawn symbol stands for by the first of these that
  fits:
  1. a number of things is printed beside it: count things;
  2. a volume, area, thickness or weight is printed beside it, or it has the
     name of a material (soil, sand, gravel, stone, riprap, rubble, asphalt,
     concrete, topsoil, grass): it is a material;
  3. it has a tag, or the name of a single object (sign, bollard, tree,
     boulder): each symbol is one thing;
  4. it has no words: the same mark repeated to fill an outline is a material;
     marks on a drawn line, such as the crosses on a fence line, are part of
     that one run; every other mark is one thing.

  Measure a material by the unit of the code that fits it, never by the number
  of marks. If its depth or area is not given, the part is unresolved. FreeBid
  choice: a stone pattern shows where the stone is, not how many stones there
  are.
  **Whose name a mark has.** A material's name belongs to a mark only where the
  words stand inside its outline, their leader or arrow ends in it, or a
  legend, note or clause ties the name to that mark or that place. The same
  mark then has that name on every sheet, unless a sheet gives it another.
  Words that only stand near an outline name nothing in it. A surface with no
  name is not taken as pavement (rule 5), grass or anything else.
- **Loose material taken out.** Existing soil, gravel, stone, riprap or rubble
  that is dug out is excavation, not `removal_other`. Inside a pit or trench it
  is part of that dig. Anywhere else it is `excavation_bulk`, by the depth the
  documents give.
- **How finely to count (`each`).** Only for things counted by `each`. A piece
  with its own line on the form is counted on that line. A fence or rail run
  between two ends is one thing (new steel or aluminium rails are weighed,
  below), and so is a gate, single or double, with its posts. A fence run ends
  at a gate post, so a gate splits a fence into two runs. A run also ends at a
  drawn gap or where its named type changes, but not at a bend, step or splice.
  For every other piece use the first of these that fits:
  1. **An accessory** of a thing this job puts in or takes out is part of that
     thing, however that thing is measured, and is never counted alone, even
     with its own name, tag or schedule row. An old manhole that stays, or a
     chamber cast in place, is no such thing: a new cover on it is 1. An
     accessory is joined to one thing, and only holds, covers, closes, connects
     or works that one thing, or only marks, protects or decorates it and has
     no use apart from it: a manhole's base, barrels, frame and cover; a
     valve's box or actuator; a sign's post; a platform's safety chain; a pin
     or stake driven into soil or asphalt. In words such as "a sign and post"
     or "frame and cover", one article or number in front of both, or none,
     says they are joined. A piece that serves two or more things is not an
     accessory. Neither are a sign, a gate or hatch in a weighed piece,
     supports for pipe, duct or cable, or anchors, bolts and dowels set in
     concrete or rock (below).
  2. **A piece with its own tag, mark or schedule row** is one thing, even when
     it is joined to others or is part of a larger named assembly. One mark
     shown at five places is five things. One mark or row given to a set is not
     the pieces' own mark. A schedule row is a row of a table with a column for
     at least a mark or a quantity. A callout, a legend name, or a number that
     only points to a note is not a mark, however often it is repeated.
  3. **A piece with its own callout or legend name** is one thing. But where
     the documents name a whole or a set (below), first take out each piece
     with a mark of its own (step 2). Among the rest, which have no mark of
     their own, the pieces that are joined to one another are one thing, and
     their number goes in the sum. Pieces that are not joined count one each. A
     callout of its own somewhere else does not take a piece out of the whole.
  4. **Pieces with no mark and no name** that are joined to one another,
     directly or through other such pieces, are one thing.

  Joined means one piece is fixed to the other: bolted, welded, threaded,
  flanged, socketed, glued, cast or grouted. Touching, resting on one another,
  or being fixed to the same ground, slab, wall, structure or pipe is not
  joined. So pieces each fixed only to the ground or the structure count one
  each, whether drawn as a pair, a row or a single callout such as `6 bollards
  at 2 m`: that is 6. Worked line (made up): 18 m of fence, a double gate, then
  18 m of fence: 2 fence runs + 1 gate = 3. Worked line (made up): pump P-1 is
  bolted to pump P-2, and P-1 has a tagged handwheel: 2 things. One schedule
  row for a set of 3 panels bolted together is 1, and one row for a set of 4
  separate bollards is 4. Where a schedule's count differs from this rule (for
  example `1 set of 4 bollards`), this rule wins and the schedule's words go in
  the sum. FreeBid choice: names and tags are printed, and buyers order by
  them, while nearly everything on a job is joined to something.

  **What names a whole or a set.** Words that give the pieces together one
  name, as one item, wherever they are printed: a callout, note, legend,
  schedule, title, price form or specification. With "one" in front, the name
  must read as one thing that is bought, built or removed: "one bike rack",
  "one set of goal posts". In a title, first drop words such as "detail",
  "typical", "plan", "section" or "view", and any number or scale. A name
  followed by "with", "complete with", "including", "consisting of" or a colon
  and a list names a whole: "rack with rails and hoops". Kinds joined by "and",
  commas or a slash, with no one name over them, are only a list: "rails and
  hoops". Unless one is the other's accessory, each kind in a list counts, even
  after "a" or "one", even if they are joined, and even where one outline is
  drawn for both: "a bench and bin" or "a bench/bin" is 2. A number in front
  counts for each kind, so "3 benches and bins" is 6. But where such a note
  sits beside the pieces drawn and each kind can be told apart, count the
  pieces drawn. An "and" inside the description of one thing makes no list, nor
  does a slash between words that share the noun after it: "a hot and cold tap"
  is 1, and so is "an umbrella/coat stand". A slash that can be read both ways
  makes a list. These name no whole: a structure, building or part of one, even
  before "with", a place, a pipe system or run, a group of kinds such as
  "furniture", a kind of work, a view, the name of just one of the pieces (a
  title that is also one piece's callout), and any words that leave it unclear.

  A title covers what its view draws. Other words cover the pieces they list,
  point to or bracket, or, if they do none of these, the pieces of that item
  wherever they are drawn. New and old pieces are never one whole. Of two
  wholes, one inside the other, use the larger. A piece that 13.3 tells apart,
  by place, as old and new or by stage, counts by itself. A piece that the
  documents neither say nor draw is fixed to another is not joined.
- **Two numbers for new things.** Where a specification clause or a schedule
  gives one number of a kind of new thing and the drawings show another for the
  same place, count both by the steps above and use the larger, for each kind
  by itself. The sum quotes both. Pieces given by spacing have their own order.
- **Pieces given by spacing** (dowels, anchors, studs, fasteners, reinforcing
  bars). A printed number of pieces comes first, then this count, then the
  pieces as drawn. Count each face on its own, as rows × columns, never area ÷
  spacing². In each direction, count = floor((length − 2 × edge distance) ÷
  spacing) + 1, and never fewer than 1. Where the spacing is given as a maximum
  ("max", "at most", "not more than"), round up: count = ceil((length − 2 ×
  edge distance) ÷ spacing) + 1. The pieces are then set out evenly from the
  first to the last, so the gap is (length − 2 × edge distance) ÷ (count − 1).
  The edge distance is as printed, or worked only from printed figures; where
  none is printed it is half the spacing, which makes a plain count
  floor(length ÷ spacing). Reinforcing bars have their own order for it (see
  **Counting bars at a spacing**, below). Never scale it, even from a view
  drawn to scale. Where the two ends differ, take off each end's own distance
  in place of 2 × the edge distance; an end with none printed has half the
  spacing. Worked line (made up): a line 3.0 m long at 0.4 m, with 0.10 m
  printed at one end only: floor((3.0 − 0.10 − 0.20) ÷ 0.4) + 1 = 7 pieces.
  Pieces along a line use one direction only. Worked line (made up): a face
  3.1 × 1.25 m, dowels at 0.3 m both ways, no edge distance drawn: floor(3.1 ÷
  0.3) = 10 and floor(1.25 ÷ 0.3) = 4, so 10 × 4 = 40 dowels. Area ÷ spacing²
  would give 3.875 ÷ 0.09 = 43.06. FreeBid choice: rows × columns is how the
  pieces are set out, and it gives a whole number both runs reach.
- **A face that is not a rectangle.** Rows run parallel to the face's longest
  straight edge (if two are equally long, the lower one on the drawing, then
  the left one). The number of rows is the count above across the face's
  height, measured square to that edge, and the first row sits one edge
  distance from that edge, each next row one spacing further, or for a maximum
  spacing one even gap further. Each row's count is the count above along the
  face's width on that row's line. Worked line (made up): a trapezoid 1.25 m
  high, narrowing from 4.25 m to 1.75 m, at 0.3 m both ways, no edge distance
  drawn: 4 rows, at 0.15, 0.45, 0.75 and 1.05 m from the 4.25 m edge, where the
  face is 3.95, 3.35, 2.75 and 2.15 m wide; 13 + 11 + 9 + 7 = 40 pieces.
  Starting from the narrow edge would give 36, which is why the start is fixed.
  Worked line (made up): the same face at 0.4 m max both ways, with 0.10 m
  printed at every edge: ceil((1.25 − 2 × 0.10) ÷ 0.4) + 1 = 4 rows, (1.25 −
  2 × 0.10) ÷ 3 = 0.35 m apart, so at 0.10, 0.45, 0.80 and 1.15 m, where the
  face is 4.05, 3.35, 2.65 and 1.95 m wide; 11 + 9 + 8 + 6 = 34 pieces. At 0.4
  m steps the last row would fall off the face.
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
- **Small work that goes with a slab, wall or paving**: joint filler, sealant,
  saw cuts, curing and tack coat have no row. The sum of that slab, wall or
  paving names them.
- **Concrete that meets concrete** is counted once. Old concrete that stays
  keeps its space: what lies inside a new member's drawn size comes off by the
  0.05 m3 limit above. It stays unless the documents show it cut or taken out,
  and a new member merely drawn into it shows no cut. New cast-in-place
  concrete that only thickens, lengthens or encases an old member takes the
  code for that kind of member. Any other takes the code of the member it is
  drawn as, even where it sits in an old one, or with no name the code by **The
  code for that concrete**, below, with the old one as the other thing. Where
  new members meet, the space goes in this order:
  1. a footing keeps its full drawn size, and everything else stops at it;
  2. a slab runs across the full thickness of every wall it meets, with one
     exception: a slab on the ground, such as a walk, an apron or a ground
     floor, stops at the near face of a wall that carries on both above and
     below it, and that wall keeps the space. At any other slab, a wall below
     stops at the slab's underside and a wall above starts at its top, whether
     or not the wall carries on past the slab. Only a joint that is both drawn
     and labelled as one (a construction, expansion, isolation, cold or bearing
     joint) changes this: each then stops at the joint. The line of a wall's
     face running through the junction is not a joint;
  3. a column, pier, beam or cap stops at the underside of the slab it meets,
     and at the face of a wall;
  4. for any other pair, the code that comes first in the list keeps the space.

  Where two things of the same code cross, such as two footings, the space they
  share is counted once, on the earlier line.

  Worked line (made up), clear of the ground: a slab 0.25 m thick meets a wall
  0.30 m thick and 10 m long that carries on above it. The 0.25 × 0.30 × 10 = 0.7500 m3 they share is
  `concrete_slab`.

  **The kind of an old element**, cast in place or precast, here and where fill
  carries on past an old face (below). A member's name from step 3 of **The
  code for that concrete** gives it. With no such name, use the first of these
  that fits its shape: an upright plate is a `concrete_wall`; a flat plate is a
  `concrete_slab`; one higher than both its plan sizes, or clear of the ground,
  is a `concrete_frame`; any other is a `concrete_footing`. Step 4 there says
  what a plate is. Resting on piles counts as resting on the ground, and what
  stands on the element makes no difference. If a size this needs is not given,
  or the element is masonry, it has no kind: new concrete on it is a member of
  its own, and new work past its face is a different element.
- **New concrete in, on or round a thing that is not cast-in-place concrete**,
  such as a pile, pipe, post or steel beam, is measured by itself, by volume,
  under a concrete code. The thing may be new, precast ones included, or put
  back, which counts as new here and for forms. An old thing that stays is
  included only if it is not concrete, such as steel, timber or masonry. An old
  precast one is an old element, as above. The other thing keeps its own code
  and quantity, and what lies inside the concrete comes off by the 0.05 m3
  limit above. The order for counting pieces does not change this. Grout and
  mortar are not concrete here. FreeBid choice: a volume stays in sight, not
  hidden in a count or a weight. An exception needs the other thing to have a
  row in this job, and an old one that stays has none. There are three
  exceptions and no others:
  1. *Inside a bearing pile's shell*, between its cut-off level and its toe,
     the concrete is part of the pile. It is in `piles`, by length, and the sum
     gives its volume. Bars in it are still `reinforcing`. Outside the shell,
     or above the cut-off, it is measured by itself.
  2. *Part of a thing counted by `each`*: what fills the hollow inside it, such
     as a pipe bollard, and the base and the shaped floor (benching) of a
     manhole, catch basin or chamber that is itself counted, such as a precast
     one. That thing's sum names it. A chamber cast in place is not counted, so
     its base, walls and roof are concrete, each under its own code. Nor is a
     steel member measured by weight, so its fill is measured by itself. So is
     a plinth standing on a chamber's floor.
  3. *A holding block with no size at all*: concrete that only holds one
     counted thing, one fence or rail run, or one pipe in place, such as a post
     footing or a thrust block. If the documents neither print nor draw any
     size of it, it goes with the thing it holds, and that thing's sum names
     it. A block drawn to scale has sizes. If some sizes are given but not all,
     it is measured by itself and unresolved (13.7).
- **The code for that concrete.** These steps are also for any other new
  cast-in-place concrete whose name is not in the list of codes. Judge it alone,
  as if the other thing's space were concrete too, by the first of these that
  fits:
  1. A rule names the code, as rule 5 does for tubes cast into concrete in a
     trench and for a layer under a base.
  2. It lies over the heads of piles, bearing or sheet (they end inside it with
     its concrete above them, or it sits on top of them), and the documents
     call it a cap or a beam, or give it no member's name: `concrete_footing`.
     Concrete only round the sides of a pile, even level with its top, does not
     fit here.
  3. The documents give the concrete itself a member's name. Footing, pile cap,
     grade beam and base slab are `concrete_footing`; wall, abutment, wing
     wall, upstand and curb are `concrete_wall`; column, pier, beam and cap are
     `concrete_frame`; slab, deck, landing, topping and concrete paving are
     `concrete_slab`. If two names give two codes, the first of these wins.
     Words for the other thing do not count: in "column encasement", the column
     is the steel. Nor do words such as encasement, jacket, collar, surround,
     fill, infill, plug, block and base.
  4. It has no such name. If it rests on ground, rock, fill or granular
     material, and the other thing ends in it or stands on it, it is
     `concrete_footing`, and so is a block cast between a pipe or a pipe
     fitting and the ground. If not, an upright plate with its height and its
     plan length both over 4 times its thickness is `concrete_wall`, a flat
     plate with both plan sizes over 4 times its depth is `concrete_slab`, and
     anything else is `concrete_frame`.

  Exactly 4 times is not over. Where a size varies, use its average. One
  continuous body of it is one member, however many things are inside. If rule
  2A does not give a size the plate tests need, the code is `concrete_frame`
  and the volume is unresolved. For step 2, concrete over the head of any one
  pile, however thin, brings in the whole body. Any view or words that show it
  will do, even a view not to scale, but printed levels come before a view. If
  nothing shows concrete over a head, step 2 does not fit. A pile shown
  carrying on above the concrete is in it for the concrete's own depth there.
  If the length inside cannot be found, the volume is `null` and unresolved,
  unless no level the documents allow puts over 0.05 m3 of the pile in the
  concrete. Then nothing comes off. A range for how far the pile goes in gives
  the level, at its smaller end (rule 2A): work the volume, and take off each
  pile's space only if it is over 0.05 m3. Worked line (made up): one body with
  no name, 0.25 m thick, 1.3 m high and 5.0 m long, is cast round six upright
  vent pipes that run on above and below it, clear of the ground. 4 × 0.25 =
  1.00 m, and 1.3 and 5.0 are both over it, so it is `concrete_wall`.
- **Loose materials by volume** (`granular`, `riprap`, `fill`) give up the
  space of every solid thing in them over 0.05 m3. A pipe always comes out of
  its own pipe zone, whatever its size. Each drawn layer keeps its own lines,
  and `fill` takes only what is left.
- **Formwork**: contact area of faces that need forming, including top faces
  steeper than 15 degrees; deduct openings over 1 m2; none against earth,
  anything already there, or a new thing not cast in place, such as a pile,
  steel decking or a joint board. A thing taken out before the concrete is cast
  is not there, and only the part of a face that touches is left out. But
  nothing comes off a face for a pipe, duct, fitting or bar that meets it or
  goes through it, unless that one thing covers over 1 m2 of the face. Where
  two new cast-in-place members meet, neither has forms on the part that
  touches, unless the documents show or ask for an upright joint there with no
  board in it. Then that part is formed once, on the line that comes first on
  the form. An edge beside a gap left open, or filled only with sealant, needs
  forms, however narrow the gap. FreeBid choice: fixed thresholds, so the same
  faces are counted.
- **Counting bars at a spacing.** Use the count for pieces at a spacing, for
  each layer and each direction. "Each face" is two layers. The length is the
  concrete's own size across the bars. Where two walls meet at a corner, the
  longer runs through and the shorter stops at its face, for upright bars and
  for the bars that tie the walls to a base. If they are equal, the one with
  the first name runs through, or with no names the upper one on the plan. The
  end that stops has no cover of its own: bars along the wall run to the face
  there, and for the count the edge distance is a printed distance to the first
  bar, or else half the spacing. At any other end the edge distance is the
  first of these: a printed distance to the first bar; the printed concrete
  cover at that edge; half the spacing. Ignore the bar's own thickness. Worked
  line (made up): a wall 4.1 m long with upright bars at 0.3 m on each face and
  0.05 m cover: floor((4.1 − 2 × 0.05) ÷ 0.3) + 1 = 14 a face, so 28 bars. Half
  the spacing would give 13 a face. At "0.3 m max" it is ceil((4.1 − 2 × 0.05)
  ÷ 0.3) + 1 = 15 a face.
- **Length of a bar.** The scheduled or printed length, even for a bar that
  meets an opening. Otherwise the concrete's size along the bar, less the
  printed cover at each end, plus hooks and bends with printed sizes. If the
  cover is not printed, find the bar's length by rule 2A, from kind 2 to
  kind 5. If that gives none, the part is unresolved. On a face that is not a
  rectangle, bars run like the rows above. A bar line that only touches an
  opening's edge is solid. Where a bar line crosses an opening, the bar stops
  at each edge of it, less the cover, and each solid stretch is its own bar.
  Extra bars round an opening count only where drawn.
- **A bar that runs right round an outline** and closes on itself, such as the
  edge bars of a slab, with no length, lap or hook drawn. L is the outline of
  the concrete moved in by the cover, the same for every bar of the set. It
  takes ceil(L ÷ (12 − lap)) laps. Worked line (made up): 2 bars run round a
  slab 5.10 × 3.10 m with 0.05 m cover and a lap of 0.60 m. L = 2 × (5.00 +
  3.00) = 16.00 m, and ceil(16.00 ÷ 11.40) = 2 laps, so the bars are 2 × (16.00
  + 2 × 0.60) = 34.40 m.
- **A closed tie, stirrup or hoop** has no lap, and no hook unless its size is
  printed. Its length is the outline of the concrete moved in by the cover.
  Worked line (made up): 20 ties in a column 0.45 × 0.35 m with 0.04 m cover
  are 20 × 2 × (0.37 + 0.27) = 25.60 m.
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
  102.1128 kg. A run with a drilled hole on it is worked as below. Chairs and
  tie wire are not counted. FreeBid choice: 12 m stock and 40 diameters make an
  unstated lap the same in both runs.
- **Dowels, anchors and bolts.** A bar cast into new concrete is `reinforcing`,
  by weight, even where it is called a dowel. A smooth one weighs its round
  area × length × 7850 kg/m3. A bar, anchor or bolt set in a hole drilled in
  concrete or rock is `anchors_dowels`, by count, and is not also weighed. So
  is a cast-in bolt. A drilled-in piece runs to its own end, or to the first
  coupler at or outside the mouth of its hole. Lengths coupled inside the hole
  are one piece, but separate bars side by side in one hole count as drawn or
  scheduled. What is lapped or coupled to the piece outside goes under its own
  code, at its full length, its lap included. One length held in a hole at each
  end, or passing right through, is one piece. Where the documents do not say
  which, a bar with an end in existing concrete is drilled in, and a bar with
  both ends in new concrete is cast in. Anchors and bolts are counted even when
  they hold a counted thing, such as a pole. But where the documents neither
  give nor draw how many hold it, they go with that thing and are not counted.
- **A bar run with a drilled hole on it.** L is the whole run, end to end. At
  an end in a hole it goes to the bottom of the bar there, with no cover taken
  off. Drilled-in pieces are counted in `anchors_dowels` and the rest is
  weighed in `reinforcing`. Where laps, or couplers at or outside the mouth of a
  hole, are drawn or scheduled on it, they split it into the pieces drawn, laps
  included, and each piece is a run of its own. P is the length of the piece in
  a hole: the one given, printed or worked only from printed figures, such as
  embedment + projection, or else a full stock bar, 12 m. An embedment alone
  does not give it. Weigh a run with no hole on it as any other run, and work
  each of the rest by these steps:
  1. Pick one hole: first those with a given piece length, the longer piece
     first; then a drilled end; then the hole whose middle is nearest to an end
     of the run. If two are equal, take the left one on the drawing, or the
     lower one if neither is farther left.
  2. If P is L or more, the run is one piece: count 1 and weigh nothing. So
     with no piece length given, a run of 12 m or less is one piece, even with
     both ends drilled. If P is less than L, count 1 and take the piece off. At
     a drilled end it starts at the bottom of the hole and leaves one run, L −
     P + lap long. At a hole the run passes through, it sits as the documents
     say, or else with its middle at the middle of the hole, or as near to that
     as keeps the whole piece inside the run. It leaves a run on each side,
     each with its own lap, and nothing on a side it reaches the end of. The
     lap to it is never more than what sticks out of its last hole on that
     side: if less sticks out, the rest starts at the mouth of the hole.
  3. Each run that is left is a run of its own. If a hole is still on it, start
     again at step 1. If not, weigh it as any other run. One piece counts once,
     however many holes it passes through, and those holes are then done with.

  Rule 2A gives the embedment, scaling included. If nothing gives it, work L
  without it. The count stands, and the weight is unresolved only if that
  leaves some to weigh. Where a hole is longer than its piece and the run goes
  on past it, nothing settles the run: both its rows are unresolved (13.7).
  FreeBid choice: a piece laid from the far end could be too short to reach its
  lap.

  Worked line (made up), lap 1.0 m, no piece length given: a 30 m run with both
  ends drilled leaves 30 − 12 + 1.0 = 19.0 m, then 19.0 − 12 + 1.0 = 8.0 m, so
  count 2 and weigh 8.0 m. Worked line (made up), lap 0.6 m, P 1.5 m: a 20 m
  run passes through a hole 0.50 m long whose middle is 4.0 m from one end.
  Only 0.75 − 0.25 = 0.50 m sticks out each side, so the sides are 4.0 − 0.25 =
  3.75 m and 16.0 − 0.25 = 15.75 m. The second is over 12 m and takes a lap, so
  count 1 and weigh 3.75 + 15.75 + 0.6 = 20.10 m.
- **Pipe** (`pipe`) is any tube supplied and laid as a line, whether or not it
  carries a fluid: pipe, culvert, drain, duct, conduit, casing. There is no
  smallest size or length. Rule 5 says how long a run is and where it ends.
  - Each tube counts its own length: 4 ducts in one bank 10 m long are 40 m.
  - Not counted: cable, a lining inside an existing pipe, existing pipe that
    stays where it is, a tube that is an accessory of a counted thing, and a
    sleeve or weep hole that only passes through one wall or slab. The last
    goes with the concrete, and its sum names it. A tube used as a post, rail,
    member or pile is never `pipe`.
  - Bends, tees, reducers, couplings and caps belong to `pipe` where they are
    joined to pipe this job lays, unless the form or a clause puts them on a
    line without it. Write their count in the sum of that pipe's row, even an
    unresolved one, or of its unit-price line, and give them no row. In a
    lump-sum line any other fitting is 1 in `installed_unit`, never weighed or
    `open`, such as one on an old pipe that stays or one only supplied. Where
    an old pipe that runs on both ways is cut and the documents ask for caps
    but give no number, each cut has two ends, and each end left in the ground
    that nothing new is joined to is 1 cap. Valves, hydrants, meters and pumps
    are `installed_unit`. On the standard list, fittings are their own item,
    and leads and service connections stay in `hydrants`, `catch_basins` and
    `service_connections`.
- **Welded wire mesh**: kg = its area × the mass per m2 of the mesh, worked from
  its wire sizes and spacing, or from the maker's table where no wire size is
  given. Its area is that of the slab or face it is drawn in, less openings
  over 1 m2, and no edge cover comes off. Laps drawn are counted; where none
  are drawn, none are added and the order waste carries them. FreeBid choice.
- **Which metal pieces are weighed.** The kind of piece decides, never what is
  known about it. An accessory goes with its thing (**How finely to count**),
  but a steel or aluminium one of a kind listed here is weighed where its thing
  is neither counted nor weighed, such as an edge angle on a new concrete curb.
  A whole goes by its own name: a "screen unit" is counted, an "access
  platform" is weighed. Reinforcing, anchors, piles and pipe keep their own
  codes, and scaffolding is `open`. A new piece of steel or aluminium is
  `steel`, by weight, even if it is bought ready-made, where it is one of
  these:
  - a beam, girder, column, prop, brace or truss;
  - a post or frame shown carrying a building, bridge, wall, floor, roof, pipe,
    duct, cable or machine, or another kind in this list;
  - a hanger or bracket shown carrying any of those but pipe, duct or cable;
  - a plate, sheet, angle, channel, bar or rod used as such;
  - a rail, handrail or guardrail with its posts, a grating or grate of any
    size with its frame, a ladder, stair, ramp, walkway or platform;
  - any other piece with no name, drawn as plain sections, bars or plates.

  A new support that carries only pipe, duct or cable goes by the documents'
  name for the whole of it, not its parts. With no name in the lists above or
  below, it is a post or frame if it stands on a floor, a roof or the ground,
  else a hanger or bracket, counted as one whole.

  Any other piece is `installed_unit`, by count: a gate, hatch, sign, bollard,
  light pole, cleat, rack, panel or machine, a hanger or bracket for pipe, duct
  or cable only, and any piece of another metal, such as cast iron. With no
  weight to be found, a weighed piece is unresolved, never counted. A weight
  printed for the piece comes before one worked from its sections. A counted
  piece is counted whole, whatever it is made of. Of a weighed one, weigh only
  the steel and aluminium, its accessories' included, and name its other
  accessories in the sum. Its other parts have no row if they only lie on or
  against the metal, such as a nosing, cap, gasket or pad, but not a sign.
  Parts that span or fill the space between the metal, such as treads, grating,
  infill panels, glass or a deck slab, are no accessories: they go under their
  own code, or in `open`. FreeBid choice: steel is bought by the tonne from a
  fabricator, or by the piece from a catalogue.
- **Steel and aluminium**: kg = section mass per metre × length as drawn, plus
  plates at area × thickness × density; t = kg ÷ 1000. Steel section masses
  from the [CISC Handbook of Steel Construction][cisc] (cited by title only)
  and steel plates at 7850 kg/m3; aluminium sections from the maker's table and
  aluminium plates at 2700 kg/m3. No deduction for holes or copes and no
  addition for welds or bolts. FreeBid choice: one published mass per section
  is the number both runs can read the same way; the two densities are the
  usual round figures for each metal.
- **Coatings**: area of the faces the documents require to be coated, a
  specification clause counting by 13.3's test; for steel, section perimeter ×
  length. Faces bearing on concrete or on each other are not counted. A face
  counts once, however many coats it gets and wherever they go on. FreeBid
  choice.
  - *How far on a wall.* Where the words coat a wall up or down to a limit,
    such as "below grade", the coat runs to that limit, over the edge of any
    slab or roof flush with the wall's face. With no limit it is the wall's own
    height. Either way it stops at the top of the footing or base slab under the
    wall, unless the words name that as well. Worked line (made up): walls 14.0
    m round and 1.75 m high stand on a base slab, with a roof slab over them
    flush with their outside. The base slab's top is 1.90 m below grade, and the
    roof's top is at grade. The coat is 14.0 × 1.90 = 26.6000 m2.
  - *Comes with the thing.* A new thing in `installed_unit`, `pipe`,
    `reinforcing` or `anchors_dowels`, or one that goes with another thing,
    comes with its finish. The finish has no row, and the thing's sum names it.
    Only a coat that the documents put on at the site, or after the thing is
    delivered, set or built, is measured. Only words for the place or time say
    that, such as "on site" or "after installation", not "apply", "provide",
    "supply", "fix" or "install", wherever the clause is printed.
  - *A solid layer is not a coat.* A coat is liquid, molten or powder when it
    goes on, such as paint, sealer or galvanizing. A layer made solid first,
    such as a sheet, film, board, pad, felt or tile, is part of its thing in
    `installed_unit`, new or put back, wherever, whenever and however it is
    fixed on: it has no row, and the thing's sum names it. The same goes for
    such a layer on a piece measured by weight. On anything else it goes by the
    rules for that thing and that material, or in `open`. But a sheet membrane
    or waterproofing on concrete, block or brick counts as a coat.
  - *Always measured*, in the shop or at the site: on `steel`, `piles`,
    `sheet_piling`, cast-in-place concrete, a new thing that fits no code, such
    as a block wall, and an old thing that stays or is put back.
  - *Part of the material.* Galvanizing, plating, anodizing and timber
    treatment done before a new thing is delivered have no row under any code.
    On an old thing put back they are measured. Touching up never has a row,
    and does not turn a shop finish into a site one.
  - *Code.* `coating_steel` on any metal, `coating_concrete` on concrete, block
    or brick, and `open` on anything else. With no area to be found, the first
    two are unresolved.
- **Concrete repair**: face area of the repair as drawn or scheduled; where the
  drawings give a share of a surface, the area is that share × the surface
  area, written as the sum. A printed repair area stands as it is. From any
  other outline or surface, take off each thing in it that is not repaired,
  such as an opening, a joint or another material, if it covers over 1 m2 there
  by itself. What comes off is outside the outline. A repair that goes right
  through runs between two opposite faces and counts on one of them, the one
  with the larger repaired area. Where a strip along any edge of a wall, or its
  end, is taken off through its thickness, those two are its side faces, never
  that edge or end. The repair includes all removal inside its outline at any
  depth, and all forming there. Cracks by length along the crack.
- **What counts as a repair.** The kind of work decides, never the name. For
  each piece of concrete work use the first of these that fits:
  1. *A pavement, sidewalk or slab on grade taken out to its full thickness*,
     whole or in part: `removal_pavement`. A new slab or concrete paving there
     is `concrete_slab`, and new asphalt is `paving_asphalt`.
  2. *A whole element taken out, so that none of it stays*: `removal_concrete`,
     and concrete put in its place is new concrete. An element runs between its
     own drawn ends or edges, through its full thickness. An expansion or
     isolation joint is an end. A construction or control joint is not.
  3. *Part of an element taken out and put back to its old faces*, as part of
     that same element, in concrete, mortar or grout, at any depth:
     `repair_concrete`.
  4. *Part of an element taken out and not put back*, such as an opening cut in
     a wall: `removal_concrete`, by the volume removed. A hole broken or cored
     in an existing structure only to bring in a pipe, duct or cable, and made
     good round it, is one `open` row instead.

  One continuous cut is one space. Judge it part by part, on the drawn face. A
  part is put back where the same element fills it out to the old face again,
  even if the part beside it is left off. Any other part is not, such as an
  opening, a space filled by a different element, or concrete short of the old
  face. New concrete there is measured by volume. Where the rest of the space
  is repaired, such a part stays in the repair unless it covers over 1 m2 by
  itself. The rest is every part of the space that is put back, whatever new
  work stands outside it. New concrete in a part that stays has no volume of
  its own there: a new member's volume then starts at the old face. Where
  nothing else on that face is repaired, the part is never a repair, however
  small. Concrete that stands outside the old faces is new concrete, by volume,
  even inside a repair outline. The outline's area still counts once as repair,
  and all forming inside the outline stays in `repair_concrete`, the forming
  for this new concrete included. If the added thickness is not given, the new
  concrete is unresolved and the repair is not. If the size of the cut is not
  given, what needs it is unresolved, and the new concrete outside the old
  faces is not. Roughening or cleaning old concrete to take new, with no depth
  printed, is not counted; name it in the new concrete's sum. Worked line (made
  up): a repair outline 4.0 × 2.0 m is patched to the old face, then built out
  0.15 m: 8.0 m2 of `repair_concrete` and 4.0 × 2.0 × 0.15 = 1.2000 m3 of
  `concrete_wall`, with no `formwork`.

  **Where the fill carries on past the old face as other new work**, it is the
  same element only if both of these are true: the new work outside would take
  the concrete code for the old element's kind of member; and it is a layer on
  the old element's face, or goes on from its end, edge or top in the same line
  or plane, a bend of under 45 degrees included. The part is then put back, and
  the new concrete starts at the old face. If either is not true, or the
  documents do not settle it, the new work is a different element running into
  the old one. Carry its drawn outline straight on from the old face into the
  space, or use its edges where they are drawn there. Inside that outline the
  part is not put back: unless the 1 m2 limit keeps it in the repair, the old
  concrete is `removal_concrete`, and the new member's volume runs on into the
  space. What is filled to the old face round it is put back. One placement or
  two makes no difference. But at a joint at the old face that is both drawn
  and labelled as one, the new work stops, and all that is filled inside is put
  back.

  Where a cut goes right through and a new member is set into only part of its
  depth, judge each face on its own, and count the repair on the face where the
  repaired area is larger. The member's part is outside the repair's outline:
  it is `removal_concrete`, by volume, unless it stays in the repair on its own
  face.

  Worked line (made up): a pedestal 0.65 × 0.40 m, 0.9 m long above an old
  machine base, runs 0.12 m into it. In a pocket cut to its own size, 0.65 ×
  0.40 × 0.12 = 0.0312 m3 is `removal_concrete`, the pedestal is 0.65 × 0.40 ×
  1.02 = 0.2652 m3, and there is no repair. In a pocket 0.95 × 0.70 m, filled
  round the pedestal to the old face, the pedestal's 0.26 m2 stays in the
  repair: 0.95 × 0.70 = 0.6650 m2 of `repair_concrete`, no `removal_concrete`,
  and a pedestal of 0.65 × 0.40 × 0.9 = 0.2340 m3.
- **Removals**: pavement by plan area, concrete and masonry elements, whole or
  part, by volume in place before removal, everything else by count; never
  inside a repair outline, meaning the outline of work that counts as a repair
  by the test above. A concrete footing or base that only holds one thing taken
  out follows the rule for a holding block, above. With no size at all it goes
  with that thing, whose sum names it. With any size it is `removal_concrete`.
- **Each removed thing is counted once**, under the removal code that fits and
  on the line found by 13.3's order. Count only symbols that stand for things
  (above). On one drawing, each symbol is a separate thing, however close it is
  to another: 2 bollards drawn 0.8 m apart on one sheet are 2. Across different
  documents (two sheets, or a sheet and the specification), symbols of the same
  kind whose centres are within 1 m of each other on plan, read from the grid
  or the stationing, are the same thing, unless 13.3 tells them apart. Match
  them one to one, the nearest pair first: a symbol matches at most one on
  another sheet. If two pairs are equally near, choose the pairing that leaves
  the fewest things. A specification clause counts here only if it shows work
  by 13.3's test. The count is built in this order, for each kind of thing by
  itself:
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
- **Things taken off and put back** count twice, once each way.
  - *Off.* A thing taken off whole and kept is `removal_other`, by count,
    whatever it is made of, precast concrete included. The sum says `kept`.
    Concrete or masonry that is broken out is `removal_concrete`, even if the
    rubble is used again.
  - *Back.* Pipe laid again is `pipe`, by length, concrete pipe included.
    Anything else is the same count in `installed_unit`, and never also in
    `steel` or another code. Either way it may go in the same place or a new
    one, and the sum says `reinstalled, not supplied`. New material set with it
    goes where it would with a new thing: the base, benching and cover of a
    manhole with its count, named in the sum, and the dig, bedding, fill and
    concrete round it under their own codes.
  - Soil, stone, topsoil and other loose or laid material is not a thing to
    count. Taking it up is excavation or the code for that surface, and putting
    it back goes under the code for that material, by volume or area.
  - A thing kept and handed to the owner is counted only as taken off. A thing
    counts both ways only where the documents call for it. Each half goes on
    the line that names it.

  Worked line (made up): 4 precast barriers lifted out, stored and reset are 4
  in `removal_other` and 4 in `installed_unit`, with nothing in
  `removal_concrete`.
- **Things only supplied**, such as a spare, stock for the owner, or a thing
  others will install, are measured as if set in place: same code, same unit,
  and the same row as what is installed. The sum says `supplied, not installed`
  and how many.
  - Use the size supplied: a length, weight, area or volume, or a pile's whole
    length. Add nothing for laps, digging, bedding, fill or testing. Loose
    material given by volume stands as given. Given by weight, divide it by the
    density the documents print, the loose one if they print two. With no size,
    number or density given, the part is unresolved.
  - A spare is not an accessory of the thing it is a spare for: a spare
    handwheel is 1 in `installed_unit`. So is a kit, box or tin of small parts.
  - Loose or liquid material measured by the area it covers, such as paint,
    sealer, seed, topsoil or asphalt mix, has no area yet. It goes in `open`.
- **Temporary work.** A thing that only helps other work, and is taken away
  again, goes under the code that fits it and is measured each time it is set
  in place, whether by count, length, area or volume. But the documents must
  require it, name the thing itself (a platform, ramp, prop, barrier, pipe or
  piling), and draw it or say where it goes (13.3's second point). A drawing
  note and a specification clause are judged the same way. Anything less is in
  `general`, with no row: a thing not drawn and left "as required", a choice of
  means ("scaffolding or other means"), a thing drawn only as an option, or
  words for a purpose only ("access", "protection", "support"). Where those
  last words name a place, write one line in the run's `open` list.
  - In a lump-sum line these are always `general`, even named or drawn:
    machines, vehicles, vessels and tools, with what they lift or pull with;
    offices, toilets, stores, power and water for the people on the job; signs,
    cones, signals and flaggers that guide traffic. A unit-price line for any
    of them is measured in its own unit.
  - Rule 4 decides the support of a dig, and `environmental` has its own test
    (13.3). Props and falsework that hold up forms are part of `formwork`.
  - Something put together or spread out on the site that fits no code, such as
    scaffolding of any material, a timber ramp, mats or a cover, is one `open`
    row, however it is drawn. But where the documents print how many ready-made
    pieces there are ("6 timber mats"), count them in `installed_unit`.
    Scaffolding stays one `open` row even with towers or bays numbered. A
    missing size or number never moves a thing to `general`: the part is
    unresolved.
  - Taking a temporary thing away is part of the same work and gets no row,
    unless the form has a line for it, which then measures it each time it is
    taken up. A dig needed to reach it is a dig like any other (rule 5). The
    sum says `temporary` and how much is brought in. Removal codes are
    otherwise for what was there before the job.
- **Surfaces put back** (`topsoil_seeding` and the like). A drawn or printed
  limit always wins. Where the documents require grass, topsoil or another
  surface over a dig and give no limit, the area is the top of the dig: top
  width × trench length for a run, the top outline for a pit. Take off any part
  where pavement is put back (rule 5), and any other thing standing at the
  surface with a plan area over 1 m2. Exactly 1 is not over, and nothing
  smaller comes off. The area beside the dig is not added. Where the surface is
  not over a dig and no limit is given, it is unresolved. Where the surface has
  to be put back and nothing names it (**Symbols**, above), it fits no code
  yet: it goes in `<line key>/open` (13.3), and no surface code has a row for
  it. But if every surface it could be has the same code, use that code. Where
  nothing requires a surface, there is no part.
- **Overlaps**: each quantity belongs to one key. Digging, fill and concrete at
  the same place are different work, and each is counted. Pits belong to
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
  documents (a drawing, a schedule, or the specification's text) or worked only
  from such figures, `measured` when any figure was scaled or computed from a
  file, and `unresolved` when 13.7 says so. A default or a figure fixed by
  these rules does not change the kind. These are the only three values the
  scorer takes;
- `sheet` and `sum`: where the figures came from and the working. The sum
  also carries the sizes, kinds and thicknesses the code leaves out;
- `printed_quantity` and `printed_unit` (13.1), on a line row only, where
  the form prints them.

A lump-sum line's own row always has quantity `1`, unit `lump sum` and kind
`drawing`; its sheet is the form page (or `no form`, 13.4) and its sum is `1`.

A `<line key>/open` row always has quantity `1`, unit `each` and kind
`drawing`, however many works it holds. Nothing missing makes it unresolved
(13.7). Its sheet names where the work is shown, and its sum lists each work in
words, with the amounts the documents give and what is missing.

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
- Any other row whose kind is `unresolved` is never compared by number. Where
  every run marks it unresolved in the same unit, the runs agree that the
  documents do not give it: it goes on the list `for_a_person`, a person settles
  it once, and it does not fail the job. Where only some runs do, it fails.

### 13.7 Parts partly measured, or waiting on another

A part is **unresolved** when any of its work cannot be measured: part of it is
not drawn, a level or size it needs is not given, or it depends on another part
that is unresolved (for example fill or surplus haul that needs an excavation
depth that is not given). This holds however small the missing piece is. A size
that rule 2A finds is given. Support, pavement or any other part that is needed
only if a depth not given turns out large enough has no row. The sum of the
digging names it. That is for a row with nothing else in it. Where another dig
in the same row needs the part anyway, the row is unresolved: that dig gives
the subtotal, and the sum names the one whose depth is not given. Where a rule
says what to do without a figure, such as half the spacing for an edge
distance, or nothing taken off for a buried thing of unknown size met in
another dig (rule 5), the work can be measured. There is one form for every
such part, whatever the reason:

- kind `unresolved`;
- `quantity`: the subtotal of the work that can be measured, as decimal text,
  or `null` when there is none (below);
- `sum`: the subtotal's working, if there is one, then `not measured:` and
  what is missing. When what is missing waits on another part, that is
  written `waits on <key>`, once for each key it waits on.

**The subtotal.** Work it for each dig, run or member on its own, then add
those up, leaving out any that is `null`.

- An unknown amount that would be added is left out, and the subtotal is the
  rest. If the rest is not above zero, it is `null`.
- An unknown amount that would be taken off makes it `null`: nobody knows how
  much would be left.

Worked line (made up): a hole of 60 m3 has a pipe zone of 15 m3 and required
new pavement of unknown thickness. The pavement would come off the fill, so the
fill is `null`. It would be added to the haul, so the haul's subtotal is 15 ×
1.25 = 18.7500 m3 loose. With a second dig on the line that has 40 m3 of fill,
the fill's subtotal is 40.0000 m3. Both parts are unresolved either way.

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

Where every run writes a row like these, the scorer reports it as
`unresolved_all`, never compares the numbers, and lists its key in
`for_a_person`. The row's `runs` holds each run's subtotal, words and sum. A
person settles it once. It does not fail the job, unless a checked key is used
and does not also call the row unresolved in the same unit.
FreeBid choice: an honest gap that every run finds is agreement, not a difference.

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

**A line priced by weight.** Where a unit-price line's unit is a weight, its
quantity is, for fittings and other things counted by `each`, the count × the
weight printed for one. Anything else is the volume in place (or area ×
thickness) × the density the documents give, found by rule 2A. 1000 kg is 1 t.
Rule 13.5's own masses and densities for reinforcing, mesh, steel and aluminium
stay. If a density is needed and the documents give none, or only a range, the
line is unresolved: its quantity is `null`, its unit is the line's own, and its
sum gives the volume, then `not measured: density not given`. A counted thing
with no printed weight is the same, but its sum gives the count, then `not
measured: weight not given`. Never use a density from anywhere else. Worked
line (made up): asphalt 500 m2 × 0.05 m at a printed 2.4 t/m3 is 60.0000 t.
Parts always use their code's unit, so they are never turned into a weight.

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
- Nova Scotia *Standard Specification for Municipal Services* (the Blue Book),
  2026 edition, page 256: trench sizes for payment only.
- [nrm2]: Royal Institution of Chartered Surveyors, *RICS New Rules of
  Measurement 2 (NRM2): Detailed measurement for building works* —
  https://www.rics.org
- [ciqs]: Canadian Institute of Quantity Surveyors, *Method of Measurement of
  Construction Works* — https://www.ciqs.org
- [csa]: CSA Group, *CSA G30.18, Carbon steel bars for concrete
  reinforcement* — https://www.csagroup.org
- [cisc]: Canadian Institute of Steel Construction, *Handbook of Steel
  Construction* — https://www.cisc-icca.ca
- [ccdc]: Canadian Construction Documents Committee, *CCDC 2, Stipulated Price
  Contract*, general conditions, order of priority of documents (from public
  summaries of it) — https://www.ccdc.org
- Part codes and the keying rule are FreeBid choices, written so two
  separate runs can be compared key by key.
- The matchline, plan-and-profile and supplied-surface rules (rules 5 and
  12): FreeBid choice, approved 17 Dec 2026; no public source checked.

[nrm2]: https://www.rics.org
[ciqs]: https://www.ciqs.org
[csa]: https://www.csagroup.org
[cisc]: https://www.cisc-icca.ca
[ccdc]: https://www.ccdc.org
[ns]: https://novascotia.ca/just/regulations/regs/ohsgensf.htm
[ppi]: https://conduitcalc.plasticpipe.org/pdf/chapter07.pdf
[cat]: https://cat.com/en_US/articles/ci-articles/earthwork-volumes-reference-tables.html
