# FreeBid Civil

**Open heavy civil estimating** for small contractors and solo bid preparers.

A culvert job still calls for 1,200 m³ of excavation. An addendum changes where the soil goes. The old price is $4,344. Would you keep it?

[**Read the illustrated plan**](Plan.pdf) · [Acceptance tests and architecture](Contract.md) · [Rust evaluation](Language.md) · [Live progress](https://github.com/dfakkeldy/freebid-civil/issues/1)

The fictional example shows why seven trucks matter, why a $125 cost change can add $120 to a bid, and what happens when a second estimator submits an old quote. All figures are illustrative.

For the correction workflow see pages 3, 14 and 15. Pages 17–18 show how a corrected schedule invalidates an offer, how the desk catches a new assignment and what would justify changing the pricing engine. The proposed starting point is React and TypeScript with a shared pricing library. Rust remains a candidate under the [measurement and adoption rules](Language.md#when-to-change-course).

## Engineering design

[22-page illustrated design](Design.pdf) · [Offline HTML](Design.html) · [Detailed engineering reference](Engineering.md)

Follow one supplier reply through two editors, review, protected export and recovery on sheets 5–9 and 16. Sheet 17 separates release gates from the later model, simulation and workflow replacement. Keep Design.pdf beside the downloaded HTML for printing. This separate design leaves the proposal review open. No implementation or measured results.

## What we want to build

- Let anyone try a complete example without signing in, uploading a file or booking a demonstration.
- Price a civil schedule from crews, production, equipment, materials and quotes. Trace each figure to a source and an assumption.
- Bring in spreadsheet work and reconcile a documented HeavyBid component export. Preserve unknowns.
- Run a [daily bid desk](Desk.md) with assigned work, source decisions and a Model Context Protocol (MCP) server. Grant agents specific permissions up to internal closeout and protected export. External submission stays outside.
- Let two estimators work safely on the same job. Keep a separate local path for one person.
- Make a changed clause, late quote or missing decision visible before the final price leaves the desk.

## Where things stand

This repository contains the plan and the criteria for testing it. There is no application to install, working importer or hosted service yet. The examples are original and synthetic. HeavyBid and Document Crunch are independent products. No affiliation is implied.

[Download the offline HTML guide](Plan.html) and keep [Plan.pdf](Plan.pdf) beside it for the print link. The [progress rules](Progress.md) apply to every pull request, including documentation and reverts.

Feedback on the example is welcome. Please use invented quantities and prices in public discussions. Keep real tender files, quotes and contact details private.

[MIT licence](LICENSE) · The licence covers this project’s own material.

## Where to start

FreeBid Civil aims to offer small Maritime spreadsheet teams and solo preparers a wider alternative to HeavyBid. The first release centres on the bid desk. Active project operations come later.

For a blind exercise give the estimator **only page 32 or 33** before showing this guide. Keep page 34 for the observer. In the [print guide](Plan.pdf), see history and supplier replies on pp. 19–21, estimating priorities on p. 22, traffic costs and close on pp. 23–24, then the shared model, yard alternatives and optional traffic plugin on pp. 25–28. The [revision map](Progress.md) ties each workflow to its proof.

## Beyond the bid desk

The longer-term goal is to replace the entire tender workflow, from source coverage to outcome, with reproducible decisions in FreeBid. Pages 29–31 show the proposed transition. Existing tools can remain as connectors. [Replacement checks](Contract.md#shadow-replacement) govern any later decision. There is no parity claim or cutover.
