# FreeBid Civil

A Python calculator for civil estimates, in development. Try the fictional
Brook Crossing haul with Python 3.11 or later from the project root.

```sh
python3 -m freebid
python3 -m unittest discover -s tests -v
```

Open [Progress.html](Progress.html) from your local copy to see the public
register and pull requests. The page reads GitHub directly without signing in
and refreshes every five minutes while visible. A failed read keeps the last
complete figures marked stale. The two counts cover registered work and all
pull requests separately.
Run `node tests/progress.mjs` to check the page offline.

The first examples cover [section P of the pricing contract](Contract.md#p--computation-and-independent-checks).
Figures are in Canadian dollars before tax. The [record guide](RECORD.md)
explains how to import an estimate and verify its history. The older design documents describe
proposals. Follow [progress and evidence](https://github.com/dfakkeldy/freebid-civil/issues/1)
for what has been tested.

**Public contributions must use invented jobs only.** Keep actual names,
tender identifiers, prices, rate books and client files outside this repository.
Review the [public file check](CONTRIBUTING.md) before pushing. [MIT licence](LICENSE).

## Price a fictional job

The [pricing examples](tests/pricing_examples.json) supply the inputs and
policy. Their settings are invented. The engine has no default rate table or
built-in forecast percentage.

```python
from pathlib import Path
from freebid.codec import decode
from freebid.pricing import price

examples = decode(Path("tests/pricing_examples.json").read_bytes())
job = dict(examples["jobs"]["job-c"]["inputs"], settings=examples["settings"])
result = price(job)
for name in ("our_cost", "form_total", "forecast"):
    print(name, result["totals"][name])
```

Each result gives low, likely and high. The form uses the issued quantity.
Cost uses the measured quantity when supplied. The forecast adjustment stays
off the form. A missing cost remains unknown even when the offer is known.

Keep the returned `state` and pass it to `price` on the next edit. Use
`bind_issued(job, draft)` to check the items and source revisions against
a [saved record](RECORD.md) first. Retain the unbound job for each new
revision. When a measurement is recorded, supply it as the likely value of
`our_quantity`. A missing or conflicting measurement stops binding.
Changing an issued item or its measurement needs repricing and separate
acceptance. Equivalent decimal spellings preserve the price on an unchanged
source revision. A new offer recalculates the draft for review.
Changing the whole scope revision reopens every item. A narrow range lists the items to revisit and
stays provisional. The caller must verify the sources, supply the policy and
decide who may accept a draft.

`final` describes the calculation only. Review `below_cost` separately.
It names each line where the likely payment we expect is less than the likely cost.
On a remeasured line that payment is the form rate times our measured quantity, so
a form amount below cost isn't a loss by itself.
A price below cost needs a loss acknowledgement before close, even after
the calculation has been accepted. No action here grants that permission,
files or publishes a bid.

## Build up a job

Use `freebid.buildup.price` when an item has no quoted rate and you build its
cost from crew, plant, materials and haul. Costs that are nobody's pay item,
such as supervision or a site hut, are spread over the items you list for them.
Their shares add up to the cent. They never get a row on the buyer's form.

This prices the invented twelve-item town job in the
[build-up examples](tests/build_up_examples.json).

```python
from pathlib import Path
from freebid.buildup import price
from freebid.codec import decode

examples = decode(Path("tests/build_up_examples.json").read_bytes())
result = price(examples["job"]["inputs"])
print("our cost", result["totals"]["our_cost"])
print("form total", result["totals"]["form_total"])
for row in result["buyer_form"]["rows"]:
    print(row["item"], row["words"], row["quantity"], row["unit"], row["form_rate"], row["form"], sep=" | ")
```

The example's `input_guide` describes every input. A blank input holds its line,
and `holds` says why. If its cost is unknown, every shared cost spread over it
waits, and so do the other lines that share it. A line held only for its words,
its pay quantity or the like has a known cost, so its neighbours keep their
prices. No form total appears until all of them are settled. An impossible input,
such as a negative rate, raises `ValueError` and prices nothing.

Waiting time sits beside crew hours and is charged only on stated terms with
a source. A haul needs a source for both the supply and the distance. Trial
distances show what another road would cost. They never set a price. Another
supply is shown for comparison and is never picked for you. An item that lists
another supply must have exactly one chosen supply, or it is held. `warnings` points out
delivered tonnes that differ from an item paid by the tonne.

Pass the returned `state` to the next call. An addendum holds the items it
changed until you call `price` with `reprice=[item]`, even if the old terms come
back first. So does an `allocation_id` that the state has not seen. A new pay item clears the check on every shared
list, and a new shared cost starts unchecked. Confirm each list again with
`recheck=[name]`. Then call once more with `accept=True`.

Acceptance covers the whole job as it stood, and only when nothing was held.
Change any input and `final` is false until someone accepts again, even if no
price moves. Only the order of rows and the spelling of a decimal, such as 40 and
40.0, may differ. A line that was held must be accepted again, even if its old
price comes back. Each line in `signoffs` still needs a person's signature.

The same cost typed in an item and in a shared cost keeps its price, but the job
is not final. `not_final` says `same_cost_twice` and `warnings` names both places.
Take one out. If they really are two costs, add `same_cost_reason` and
`"same_cost_reviewed": true` to each resource of the shared cost that is named.

An item and a shared cost match when one of these is equal on both sides in all
three columns:

- the quantity of goods at one rate, for one resource or added together
- the hours at one rate, worked or billed as waiting, for one resource or added together
- the dollars of one resource, of the goods or the hours at one rate added
  together, or of the whole item or shared cost

Dollars are compared as shown, after each resource is rounded to the cent.
Nothing else is found. A cost split between two items gives no warning, and
neither does one split into parts at different rates beside other costs.

Each item can say how the buyer pays with `pay_basis`. With `"remeasured"`
the buyer pays for the quantity actually laid, so the rate is the line's target
divided by our own measured quantity (`activity.quantity`, in the form's unit).
With `"fixed_quantity"` the buyer pays the printed quantity whatever is laid, so
the rate divides by the form's quantity. A line with no measurement, or one
measured in another unit, divides by the form's quantity either way. The form
always prints its own quantity and multiplies it by the rate. On a remeasured
line `variance` and `contribution` are worked on our measured quantity, because
that is what we expect to be paid for. Leave `pay_basis` out and the line still
prices when our measurement matches the form. When it differs, the line shows its
cost and holds with `missing_pay_basis`. A measurement with a blank column holds
a remeasured line with `missing_quantity` and a line with no `pay_basis` with
`missing_pay_basis`. A lump sum cannot be remeasured. The same rule divides an
imported all-in amount. Units match as [the measuring rules](rules/MEASURING.md)
spell them, so `M2.`, `m2` and `m²` are one unit, but `10³ m³` is not `103 m3`.

A job with no markup of the client's own (`markup_rate` left out, null or blank)
takes 10% overhead and profit. `totals.markup_source` then says `default`,
`warnings` lists `default_markup_used`, and the job can still become final. A
price made with the default must be shown before it is accepted, so a draft saved
while its markup held needs one call to show the new prices and another to accept
them. The same goes for any price that differs from the one the saved state showed. A client's markup always wins, even 0. A range with one blank column still
holds with `missing_markup`.

The [pay-basis examples](tests/pay_basis_examples.json) work both rules by hand.

All three calculators follow both rules: `freebid.buildup`, `freebid.pricing` and
`freebid.estimate`. They give the same reasons and round in the same order: the
line cost, then its markup, then the rate, then each extension. In
`freebid.pricing` our own measurement is `our_quantity`, and `markup: null` means
the client gave none. `settings.default_markup` may be left out; if it is given it
must be `0.10`, or the job is refused with `default_markup_not_ten`. A line held
there with `missing_pay_basis` still shows its cost. In `freebid.estimate` our own measurement is
`measured_quantity`, and a bad pay basis holds the line rather than refusing the
job. The [alignment examples](tests/alignment_examples.json) work these by hand.

In all three, a rate the form would show as $0.00 in any column holds the line
with `form_rate_rounds_to_zero`. In `freebid.estimate` a line may still go at $0.00
when its target is $0.00 and every resource on it is a reviewed zero with its
reason. There `margin_on_sale` is worked on what we expect to be paid, and a
`markup_rate` above 1 is refused with `not_a_fraction`.

An override in `freebid.estimate` counts only while the terms in its `bound_to`
are the line's own: `pay_quantity`, `unit`, `loaded_cost`, any `pay_basis` and
`measured_quantity` and, on a built-up line, `allocated_indirect` and the
`markup_rate` used, which is `0.10` when the client gave none. An imported line
names its `source_revision` instead of those last two. Any difference holds the
line with `stale_override`, with no total for the bid. `withdrawn_offer` still
shows what was offered. Reviews saved before `unit` and `markup_rate` were
recorded don't show what they covered, so they hold too. Review the offer again
under the present terms. Don't fill in the two fields without a review.

In `freebid.pricing` a blank column in `our_quantity` holds with
`missing_quantity`, a blank markup column holds a line that needs markup with
`missing_markup`, and a lump sum measured in its own unit holds with
`missing_pay_basis` like any other line. As in the other two, an item whose unit
is `lump sum` has a quantity of 1. On a `measured` item any other quantity is
refused with `lump_sum_quantity_must_be_one`, and on a `lump_sum` or `fixed_sum`
item with `sum_quantity_must_be_one`, whatever its unit. The
[round 2 examples](tests/alignment_round2_examples.json) work these by hand.

## Select a rate

Use `freebid.book.Book` with a separately checked rate table. The
[invented book](tests/book_examples.json) illustrates the row format.
Each row has a source, unit, location, inclusive start and end dates,
components and permission for paid work. Gaps remain visible. Two rates
covering the same date and scope invalidate the book.

One payroll percentage can cover several parts of a wage. List those parts in
`covers` and name the item for exactly the same parts in the wage's
`supplied_by`. It is charged once. It must be a percentage, with `of` naming
what it applies to. A machine that includes it by name already holds every part,
so an operator can't add it again. The
[combined example](tests/book_combined_examples.json) shows the format.

`pick()` identifies the applicable row. Use `cost()` to include any missing
components and check their permissions too. A row that includes an operator,
freight or a payroll cost does not incur that charge a second time.
Use a distinct name for each charge in a cost breakdown. Repeating a name
at another level, including the kind of the original item, refuses the total. Each zero
wage part, including the base, needs its own entry in `zero_parts` keyed by
part name with a nonblank `zero_rate_reason` and `zero_rate_reviewed: true`.
A provisional amount still needs confirmation. An unknown trade affiliation
uses the nonunion set with a warning. The caller supplies all rate data and
evidence of affiliation.

## Score measuring runs

Two or more people measure the same job on their own, following
[the measuring rules](rules/MEASURING.md). `freebid.score` compares their runs
item by item and never averages them.

```sh
python3 -m freebid.score RUN1.json RUN2.json --omit OMIT.json
```

It prints the result as JSON and exits 0 if the job passes, 1 if not and 2 on a
bad input. An item agrees when every run used the same unit and the quantities
are within 2 percent, or the `--tolerance` given. A part whose key ends in `/open` is never compared by
number: a person reads each run's words, so it keeps the job from passing.

The omit file maps an item to the reason it was left out, for example
`{"item_5/open": "Read both runs; same gate"}`. An omitted item makes no row.
An omitted `/open` part must still be in every run. If one run lacks it, that
run lists it in `missing_by_run` and the job fails. If every run has it,
`omitted_open` shows each run's words, so a reviewer can see what was settled.
If no run has it, `omitted_absent` lists it. Other omitted items are simply
dropped. `omitted` keeps every reason as given.

## Compare a sealed price with the posted result

`freebid.reality` checks a price that was sealed before a tender closed against
the result posted afterwards. It is a set of plain functions with no command
line yet. The caller reads the pages, keeps the files and passes in the clock.

- `check_card` refuses a card made after closing, for a client's job, or with an
  addendum, a run's log or the forecast setting missing.
  `check_receipt` checks that an outside service dated the card's fingerprint.
- `look` turns one reading of the tender's page into a result, or says why there
  is none. It refuses to run before closing. If the page prints a later closing
  time that hasn't come yet, the look is `waiting`: it gives the new time and
  takes no amount from the page.
- `score` gives the miss: likely price over posted amount, both before tax,
  minus one. `supersede` scores a later look and keeps the earlier score.
- `middle` and `status` count one set at a time. Two sets never share a number.

It can't prove everything it reports:

- A receipt shows that a fingerprint existed by a certain time. It doesn't show
  that the price was worked out well, or without help from the result.
- A clean leak check is the caller's word. This module never opens a run's log.
- When a page doesn't say whether tax is included, the basis is inferred or
  marked `not_stated`, or `unclear` for a federal award that isn't in whole
  dollars. The miss under the other reading is given too.
- The module can't see the sealed file. It notices a change only if the caller
  passes the file's fingerprints, read afresh.
- Only one kind of results page has a reader so far. A tender anywhere else gets
  `no_reader`, not a guess.
