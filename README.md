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
A price below cost needs a loss acknowledgement before close, even after
the calculation has been accepted. No action here grants that permission,
files or publishes a bid.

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
