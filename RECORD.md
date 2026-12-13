# Price records

One job keeps its identity across copies of a notice, reposts and later stages.
Each save adds a numbered snapshot of the whole job. A draft may have missing
information. It cannot present a guess as a verified fact or a stale price as
current.

## What stays together

| Part | Contents |
| --- | --- |
| Notices | The original identifiers, the relationship to this job and any unresolved match |
| Documents | Stable identifiers, SHA-256 fingerprints and any addenda |
| Facts | The statement, page, evidence label, reader and checker |
| Pay items | Issued number, words, unit, quantity, scope revision, separate measurement and price basis |
| Pricing | Low, likely and high amounts, build-up, rate references, crew outputs and costs shared between items |
| Review | Both sides of a conflict, their pages, price effect, question and answer, plus requirements and quotes |
| History | Job identifier, consecutive version, previous digest, complete data and this entry’s digest |

A source points to a document and a page or other precise location. A JSON
pointer serves as the location for imported fields. A fact uses one of
`VERIFIED`, `CLAIMED`, `INFERRED`, `ASSUMPTION`, `NOT FOUND` or `PLACEHOLDER`.
A placeholder also records the basis for that choice. A source says where an
amount came from. It does not establish permission to reuse the amount.

## Changing an item

Keep the original issued quantity and a separate calculation of any measured
quantity. A price depends on the issued words, unit, quantity, scope and
source revision. Changing those inputs requires a fresh basis. For example,
if a 100 m line becomes 200 m, dividing the previous total by 200 would halve
the offered rate without checking the work. The old estimate stays available
in history. Record fresh evidence before pricing the revised line.

## Importing an earlier estimate

Keep the original UTF-8 JSON and its digest alongside a structured view of
items, cost lines, rates and summaries. This preserves unknown fields, exact
decimal spelling, Unicode and the distinction between a blank and zero. A
rate label alone does not identify a rate row. Leave unresolved links and
missing issued dimensions unknown. An imported estimate is historical evidence,
with no automatic approval or permission to price a new job.

## Checking history

Keep the last accepted digest somewhere independent of the job directory.
Supply it again when reopening the job or adding a version. The chain catches
changed entries and broken links. The independent digest also detects removal
of the last entry or a rewrite of the whole chain. A digest stored beside the
same editable files cannot establish that history is complete.

Use a dedicated local directory for each job outside the source tree. Only
invented examples belong in this repository. No identity service, backup or
external submission is involved in a local save.

## Try a round trip

Run this from the repository root. It reads only the invented example, saves
a version in a temporary directory, reopens it with the returned head and checks
every byte. The temporary directory is removed on exit.

```python
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from freebid.history import history, save
from freebid.legacy import export_estimate, import_estimate

examples = json.loads(Path("tests/record_examples.json").read_text(encoding="utf-8"))
original = json.dumps(examples["legacy_job"]["input"], ensure_ascii=False).encode()
with TemporaryDirectory() as folder:
    record = import_estimate("demo", original)
    head = save(folder, "demo", record, None)
    reopened = history(folder, "demo", head)[-1]["data"]
    assert export_estimate(reopened) == original
    print(head.version, len(reopened["items"]), len(reopened["lines"]))
```

For an ongoing job, keep both fields of the returned `Head` (version and digest)
in a separate trusted location. Supply that exact pair for the next save. A
missing head only works for the first save to an empty directory. A newer file
than the supplied head needs reconciliation too. File digests identify the
contents a reader used. Recheck external files against their digests before
using them again.

The original export is a read-only snapshot. Numeric projections allow up
to 309 whole digits and 1,074 decimal places, covering finite binary64 exports
while limiting the expansion of exponents. Blank rate sources stop import.
The `differences` list records each saved amount minus its components without
altering either. A historical date can be partial or unknown. Draft rate rows
require a full calendar date and a separate paid-use decision.

## Checking an earlier estimate against the calculator

`freebid.saved.check(record)` prices an unchanged import with the build-up
calculator. Each saved cost line becomes one direct cost of its pay item. The
saved overhead and profit rate becomes the markup. The check then compares each
cost line, each item, the direct cost, overhead and profit, and the price before
tax in all three columns. It never changes a number to agree.

The old file has no overhead or price for a single item. The check works both
out at the saved rate and marks those rows `derived`. It does not rebuild tax,
so `agrees` says nothing about tax. `import_differences` still lists every
difference found at import, including one in the total after tax.

The import has no unit or quantity, so each item is priced as one lump sum.
`lump_sums` lists those items. A line with a zero in any column needs a reason
from the caller, in words: `zero_reasons={"line-2": "Left out of this invented job"}`.
`zero_lines` shows the reason given beside the old note, which is never used as
the reason. Without one the item is held. Its other lines are still compared.

Each row in `rows` has the saved amount minus the rebuilt amount, split by cause:

| Cause | Meaning |
| --- | --- |
| `import/...` | Follows from that entry in the import’s own `differences`. Together these are the `known` part |
| `overhead_not_at_saved_rate` | The saved amount is not the saved rate times the saved direct cost |
| `rounding` | Each line and each item’s overhead rounds half up to a cent |
| `unexplained` | None of the above. Treat it as a fault until someone finds the reason |

`differences` lists every row with a cause that is not zero, even when its causes
cancel, and every row the calculator held. `agrees` is true only when that list
is empty.

The check stops and names the first cost line, item, direct cost, overhead rate
or amount, or price before tax with more than 15 whole digits or 12 decimals. It
does not test the digits of tax, the total after tax, security or the rate list.

## Building a draft

Start with `freebid.record.draft(job, scope_revision)`. The
[example draft](tests/test_record.py) has one row for each table. Quantities
and prices are decimal strings. Ranges follow low, likely, high. References
use a source ID, revision and page. Include the source fingerprint even when
the original document is stored elsewhere. An addendum is its own source.
A possible match stays unresolved until a person settles it.

A draft can record an explicit `null` unit or quantity on an unpriced item.
An unchecked fact has a `null` checker. A verified fact needs a checker
distinct from its reader. Use separate reader and checker identifiers even
when both use the same tool. Only an included quote with a date and range
can supply a cost line.

A direct cost references one `item`. A shared cost references a nonempty
`items` list of distinct pay item IDs and names the allocation method.
All referenced items need a unit and quantity. This record preserves the
allocation choice. The calculator is responsible for distributing the cost.

Call `price_basis(record, table, row)` when making a new cost line or shared cost.
Set `table` to `"lines"` or `"shared_costs"`.
Store the result as the row’s `basis`. The fingerprint covers the row itself,
its table, facts, conflicts and shared pricing inputs. It covers each item’s
ID and, once both dimensions are known, its issued terms, measurement and
match. Editing the description of an item that still lacks a unit or quantity
does not invalidate other prices. Completing the item does.

Keep the original fingerprint when saving or reopening a job. Equivalent
decimal quantities such as 40 and 40.0 are the same. A change to a covered
field, source, rate, crew, quote or setting invalidates the old calculation. A binding compares
content. Restoring all the same inputs, including the revision, gives the same
fingerprint. Advance the revision for a new issue of the same scope.

Validation checks evidence structure and consistency. A person must still
check the evidence itself. The local history has no signing key, and it
does not guard against someone who can also replace the trusted head.
