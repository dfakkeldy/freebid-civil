# Engineering reference · design 01

[Illustrated specification](Design.pdf) · [Offline edition](Design.html) · [Proposal](Plan.pdf) · [Release gates](Progress.md) · [Register](https://github.com/dfakkeldy/freebid-civil/issues/1)

Proposed contracts for the drawings. All names, messages and calculations below are synthetic. The names describe operations, not installed commands. No executable examples or product compatibility claims.

[Records](#records) · [Transitions](#transitions) · [Graph](#graph) · [Intake](#intake) · [Rights](#rights) · [Scene exchange](#scene-exchange) · [Adapter receipts](#adapter-receipts) · [Proof sets](#proof-sets)

## Records

Use [canonical identity](Language.md#same-record-same-result). Let W mean workspace, J job, V a pair of immutable ID and version, H a SHA-256 digest and T a UTC instant. Each J reference carries W. Each job-local V carries both. Cross-job history returns scoped references. A target job adopts a copy with a provenance link, never a mutable pointer. Use composite foreign keys and database row policies in addition to command checks. Run the application as a role that cannot bypass those policies. Bind scope for the transaction only. Exercise connection reuse across clients.

| Relation | Key and fields | Constraint |
|---|---|---|
| NoticeVersion | W, notice V, issuer, external ID, lot, observed T, issued T?, due T?, original zone, source V | One job cites one or more reviewed notice versions. Keep alternative dates until resolved. |
| ScheduleMap | W, J, old issue, new issue, group ID, old item IDs, new IDs, allocated quantities, evidence V, decision V | Every input row has one disposition. No positional match. Keep removals, splits and combinations. |
| SourceOccurrence | W, J, occurrence ID, parent?, ordinal, original H, type, length, source V, access policy V | No source identity inferred from a filename. Each occurrence retains its own rights. |
| Observation | W, J, event ID, transaction ID, kind, prior?, source V, locator, raw, normalized value, unit, basis, known T, effective T, reviewer? | Only accepted versions enter comparisons. Corrections append. A withdrawn offer cannot supply a current quote. |
| RequestScope | W, J, request V, line, branch, product V, site, quantity interval, delivery interval, exclusions H, currency, tax basis, freight basis, placeholder V | Compare typed dimensions and exact terms. Unknown never equals unknown for matching. |
| Selection | W, J, scope ID, contribution ID, predecessor V, quote V, affected allocation IDs, removed freight IDs, active flag | Unique active selection per scope. Perform deactivation and replacement in one transaction. Derive current flags from version history. |
| Review | W, J, price H, contribution, reviewer, sponsor?, kind, reason, signed variance?, rule V, signed T | Check required kinds individually. One signature cannot acknowledge two different variances. |
| Receipt | W, J, operation ID, principal, request H, event interval, price revision, outcome, resulting H | Unique operation in job. No historical success grants a new read. |
| Barrier | W, J, close epoch, price H, authority epoch, task lease, eligible sessions, clean acknowledgements, expires T | One live barrier. Accept acknowledgements only for the recorded epoch and journal head. |
| Snapshot | W, J, seal ID, price H, sorted reviews H, close epoch, audit cutoff, previous seal? | Never edit or recycle. File digest belongs to a separate binding. |
| Attempt | W, J, lot, attempt ID, seal, file H, channel, observed T, receipt evidence?, supersedes? | An internal export creates no submission event. A confirmation must match revision, destination and time. |
| Result | W, J, lot, attempt?, status, award evidence?, amount?, basis, observed T | Separate award, revision, final contract and actual-cost observations. Do not count unknowns as losses. |

For rate validity use a half-open interval. A date-only valid-through term expires at the next midnight in the job zone unless an earlier cutoff applies. Require a reviewed open end if the upper bound is absent. Keep time-zone rules pinned for replay. Reject ambiguous local times until the offset is specified. Recheck at adoption, evaluation, approval, freeze, export and retrieval. A historical replay uses its original basis. A live eligibility check cannot backdate authority.

## Transitions

[Two-editor rules](Contract.md#c--two-editors-under-a-deadline) · [Reply rules](Contract.md#h2--a-reply-changes-a-draft) · [Workspace feed](Desk.md#resuming-across-jobs)

Illustrative operation names use version 1. Mutations carry operation, workspace, job, session, base revision, target and expected dependencies. The authority adds authenticated identity and policy context. Bind all retained preview hashes. A response contains only fields allowed at response time.

| Command and intent | Accepted effect | Failure to inject |
|---|---|---|
| SaveVerifiedTerms K17, J1, A3, 9, R9/1, Q17@2, E8@1, V4 | DraftQuoteReplaced at seq 72, v10, with review task and predecessor in its effect payload | Repeat K17 after disconnect. Same receipt, no new drop. Alter freight under K17 and reject. |
| EditDrop K18, B1, 9, Q17@2, CAD 110 | ConflictOpened at 73, v11 on overlap. Return 409 with authorized base, latest and proposed terms. | A disjoint note may serialize without conflict. A changed shared pool dependency must be rechecked. |
| ResolveConflict K19, A3, 11, keep Q22@1, reason “delivery included” | ConflictResolved at 74, v12. Preserve B’s patch as rejected history. | Repeat against an intervening grade change. Never overwrite it. |
| ReviewContribution K20, B1, digest D12, named A contributions | CoverageRecorded at 75, v12 | Try an author as reviewer. Deny and retain the hold. |
| AcceptVariance K21, B1, D12, item 0007, +0.27 CAD, reason “owner precision” | VarianceSigned at 76, v12 | Remove either signature, reverse arrival order, then alter one cent. No mixed digest may seal. |
| BeginClose K22, D12, grant G8, operation handle O8 | BarrierStarted with epoch C4 and deadline. Each session acknowledgement has its own event. | A flush reports an unsent edit. Cancel C4 and preserve the draft. |
| Freeze K23, C4, D12 | SnapshotSealed, immutable S1, sorted approvals and audit cutoff | Renewing the task cannot extend the barrier or grant. |
| Export K24, S1, owner schedule, vault | PublicationPrepared then FileBound to one hash with the export use consumed | Crash after primary bind. Deny retrieval until the independent binding and consumption agree. |

The sequence numbers assume no intervening effects. New events take the next sequence even if v12 remains unchanged. For a restricted client the server performs substeps inside one operation. K22–K24 describe internal idempotency keys, never extra tools that client must hold.

On each mutation authenticate, lock and reauthorize before looking up a receipt. Validate input sizes, types and identity. Return a matching historical receipt under current rights. Otherwise compare the complete read set including schedule, evidence, validity, rate, allocation membership, conflicts and policy. Serialize a disjoint edit against current state. Apply the stricter exact-base rule for signed previews and close. A rejected 422 input creates no price change. A persisted overlap is a substantive effect despite the 409 response. Retry a serialization failure under the same operation key. Do not retry a stale business decision automatically.

Use a workspace counter locked until commit. Install the command effects, versions, intent and feed entries together. The publisher reads committed rows only. Apply revocations and safety holds immediately even while ordinary reads wait for the durable prefix. If access cannot be proved, deny. Return pending without a success claim until the independent record is complete. Reopen a feed from its last authorized snapshot if a cursor expires or membership changes. Do not expose hidden positions as activity counts.

## Graph

[Pricing checks](Contract.md#p--computation-and-independent-checks) · [Measured edit classes](Language.md#which-edits-must-stay-fast)

Node identity comprises kind, stable scope ID, alternative set and rule version. The cache key also includes the normalized input digest and ordered predecessor digests. Persist the accepted input and result trace, not a dependency on a warm cache. Derive both forward and reverse edges from the selected recipe. A prior quote edge must be removed after invalidating its old descendants. Evaluate an excluded alternate separately. Reject a selected set that needs unsupported cross-alternate dependencies.

| Change | Required invalidation | Independent oracle |
|---|---|---|
| 1,200 bank m³, 100 bank m³/h, 8 h paid shifts | Production, crew and shift-dependent rentals | 12 productive hours. Only a whole-shift basis charges 16. Reject a loose-volume rate without an approved conversion. |
| 15 m³ payload, 1,200 comparable m³, 60 min cycle, 100 m³/h | Loads and fleet requirement, haul and fees | 80 loads. Ceiling of 100/15 gives seven trucks. Recalculate if cycle changes. |
| Pool 5 cents over 100, 200, 300 direct cents | All three members, markup, offered rates, extensions, total | Exact shares 5/6, 10/6, 15/6 cents. Floors 0,1,2. Final 1,2,2. |
| Six charged days with a seven-day minimum, then another two days | Rental, moves, labour and any shared pool | Seven billed days become eight. Moving a device is a separate event. Never bill a duplicate move from a stage overlay. |
| Quote relevant to closing but same amount | Hold, disposition, authority epoch, approvals and seal eligibility | No amount change. A new price digest and new approvals remain mandatory. |

For an exact positive fraction n/d expressed in cents, half-up cents equal floor((2n+d)/(2d)). Keep intermediate fractions until a specified rounding boundary. All sums use selected extensions. Missing costs remain tagged unknown. Price-only imports may contribute sales but cannot support total margin. Separate markup on loaded cost from (sales minus loaded cost) divided by positive sales.

## Intake

[Input identity](Contract.md#import-identity) · [History](Contract.md#h1--whole-folder-history) · [Comparison rules](Contract.md#h3--comparable-evidence)

Choose bundled PDF text extraction, local OCR with fixed language data, a MIME reader and a strict OOXML cell reader. Run one bounded job at a time on a small host. A browser worker alone is not a trust boundary. Use a sandboxed, origin-isolated document context with no storage or network capabilities and a narrow message channel. For team readers use a disposable unprivileged process with a read-only input, scratch quota, no credentials and no egress. If isolation cannot be established, refuse that format. Offer manual transcription with source review.

Proposed secondary bounds are eight nested containers, 20 million raster pixels per page and 512 MiB per reader. Stop before allocation. These are design defaults to validate alongside the stricter cumulative Contract limits. Keep native cells, display scale and formulas as evidence. Never trust cached formula results as values-only imports. Inventory unsupported children too. On cancellation leave unprocessed siblings pending. Reconcile enumerated occurrences to accepted, duplicate, excluded, quarantined and pending counts.

Index the event ID and normalized dimensions separately from extracted full text. Join authorization before sorting or aggregation. A revocation invalidates cursor, retained report access, hit snippets, thumbnails and cached aggregates. Test a second client with the same source hash and supplier name. Return no evidence of its existence. If a pinned source is deleted under policy, deny dependent decisions and mark replay incomplete rather than fabricating a replacement.

## Rights

[Authority contract](Desk.md#configurable-autonomy) · [Tool boundaries](Desk.md#tool-contract-without-implementation)

Default off. Distinguish inspect, propose, apply, verify evidence, sign, begin close, freeze, export, retrieve and grant administration. Each action requires current scope. Grant administration alone gives no price access. The first release reserves supplier verification, RFQ comparison and variance acceptance for people. A machine rule check cannot satisfy those decisions. A different grant governs sending any excerpt to a model destination.

For a single-line synthetic exercise, set G8 to job J1, digest D12, full selected cap CAD 2,000, one use, operation O8, vault only and 13:30 local expiry. The CAD 1,930 offer fits. A CAD 100 alternate would breach the cap and change the digest. Test cap enforcement separately with a fresh matching digest. Permit receipt ID, status and total only. Deny a copied handle, wrong audience, new client version, expired task, changed sponsor, new evidence and changed destination. Never expose the total on denial.

Prepare the private file and publication record independently before binding. Under lock recheck live authority, current seal, inspection, holds and exact staged hash. Bind and consume in one primary transaction. Replicate both together and verify before the vault serves any bytes. A crash before binding leaves an inaccessible candidate. A crash after binding cannot mint a second use. Require the separate current retrieval right even on retry.

At 13:55 for a 14:00 deadline, let a relevant reply arrive after sealing but before retrieval. The materials estimator classifies it and the closer blocks delivery. Try retrieval with the old grant, then record a same-price disposition. Require new authority and fresh eligibility before retrieval. If scope changed, supersede and restart instead. Without enough time, record a missed deadline or unknown external outcome according to evidence. Do not infer either from an internal file.

## Scene exchange

[Model acceptance](Contract.md#future-model-and-plugin) · [Desk model rights](Desk.md#later-model-tools)

Use separate non-executable scene manifests and binary geometry buffers. A manifest lists job and source revisions, grid, transforms, object versions, material classes, bounds, asset hashes, renderer version, generation recipe, rights and dependency digests. The registry reserves each object identity for a job and logical feature. A new reconstruction resolves the feature to its existing ID. An ambiguous match returns a question. A proposed revision may reference an earlier object but cannot allocate a second meaning for the same ID.

| Proposed port | Arguments and answer | Required refusal |
|---|---|---|
| ReadScene | Approved job, manifest hash, stage, allowed layers, bounds, level of detail → scoped tiles, source map and missing coverage | Deny forbidden layers and mixed revisions. Never fall back to a global asset. |
| ProposeGeometry | Expected manifest, assigned IDs, typed dimensions, evidence locators, transform, recipe → proposed diff and affected takeoffs | Reject absent control points, invalid axes, collisions or retired objects. |
| ProposeOverlay | Base scene digest, stage, work interval, barrier and signal IDs, pose, moves → staged asset ledger | A proposal cannot resolve a conflict or post a rental charge. |
| RunScenario | Pinned scene and overlay, time step, engine digest, vehicle, lane direction, density, random seed, camera, duration → replay record and event frames | Reject unknown IDs, out-of-range time, unauthorized assets and changed model identity. |
| CompareViews | Render manifest, expected object set, view hash and printed crop → comparison evidence | Check orientation, visible parts, cut plane and labels even if the image dimensions match. |

For a sweep, retain alignment stations and ordered profile rings with explicit holes and end caps. Compute analytic quantities where possible. For approved closed triangle solids check winding and manifold edges before summing signed tetrahedra around a local origin. Record tolerance and method. An open terrain surface needs a boundary and comparison surface for cut and fill. Compare alternate triangulations under the approved tolerance. Never substitute a simplified render mesh.

Store camera position, target, up vector, projection, clip planes and selected IDs per view. Build spatial tiles from job bounds, with smaller tiles around detailed works. Load a coarse context first and evict least recently used unpinned tiles under memory pressure. A measurement uses the canonical object. For a printed view pin all required levels of detail and wait for every expected object. A missing tile means an incomplete view. Invalidate thumbnails, reports and runs when any referenced evidence or access version changes.

For the optional yard exercise keep equal base construction, procurement quantity and unchanged installation out of both incremental comparisons. Recheck those assumptions if staging changes. Account for each trip, permit, move, minimum and obstruction explicitly. Do not present a simulated clearance as permission to perform work.

## Adapter receipts

[Replacement contract](Contract.md#shadow-replacement) · [Reader separation](Desk.md#beyond-the-desk--reproducible-handoffs)

Adapters accept a versioned request with an authorized scope, input manifest, profile digest, expected slot or revision, effective clock and attempt key. Return a typed receipt containing adapter and schema versions, source coverage, output hashes, exceptions, observed time, permitted destination class and any predecessor. No adapter can grant itself a new audience. Shadow mode has no external writer capability.

| Port | Stable identity | Compare before replacement |
|---|---|---|
| Observe | Source, region, slot, attempt | Page boundaries, terminal evidence, original IDs, first sight, changed terms, missing lanes and actual import. |
| Screen | Notice version, private profile, as-of time | Eligibility, vetoes, evidence, runway, capacity, reservation uniqueness and unresolved routes. |
| Assemble | Job, lot, issue, amendment list | Inventory, precedence, securities, walk-through evidence, questions and notices. |
| Price | Job revision, scenario, policy and calibration vintage | All charged rows, unknown exposure, low/likely/high cases, included taxes, owner scale, alternatives and workbook readback. |
| PlanWork | Bundle identity, canonical graph, calendar | Each edge, early and late times, constraints, visibility, baseline and reset. |
| Package | Job, audience, revision, approved content set | Printed labels, audience fields, dates, selected views, actual links and attachment list. |
| Stage | Audience, bundle digest, prior pointer | Inspect isolated output before an atomic pointer change. Revoke stale access. Never publish from a shadow. |
| Reconcile | Attempt, evidence type, receipt identity | Keep delivery, acknowledgement, buyer submission, award, subsequent changes and payment separate. |

Use an affected-output manifest to propagate an addendum. A changed unit invalidates the source map, takeoff link, affected prices, scenario workbook, checked owner form and recipient build. A date-only change can invalidate eligibility, delivery and schedule without changing quantities. In either case recheck the original decision dependencies. Do not roll back a genuine external receipt when restoring an earlier local view.

## Proof sets

[Trial protocol](Contract.md#trial-protocol) · [Rust decision](Language.md#when-to-change-course) · [Progress](Progress.md)

- At each release stage retain input identity, independent expected facts, actual outputs, failures, observer, supported versions and recovery evidence. Keep a withheld case out of calibration. Do not evaluate the blind trial with an exposed answer.
- At both schedule sizes record each endpoint and each edit class separately. Five trials × three classes × 100 edits × two sizes gives 3,000 positions per configuration. Stop a timed-out trial at five seconds. Record missing positions and fail it. Do not pool trials. Measure worker, render, network, database, object verification and durable receipt latency separately.
- Replay a duplicate, changed payload, disjoint edit, overlap, stale clock, independent-store outage, restored revocation and crash at every publication boundary. Verify both historical bytes and live access decisions. Test solo restore with an empty browser cache and team restore without the original primary.
- For the future transition use two complete consecutive cycles per function on both jobs, including all adverse cases in each cycle. Preserve the original evidence and the disposition of every difference. A switch requires a separate decision even after a passing comparison.
