# Project progress

**Planning only.** No released version. The maintainer owns this register. The pull request author supplies evidence. Each pull request is its own live record, including documentation, setup, fixes, reverts, abandoned and external contributions.

## Work and proof

| Stage | Owner | State | Evidence or next proof |
| --- | --- | --- | --- |
| 0 · Proposal | Maintainer | Written | [18-page guide](Plan.pdf), [acceptance contract](Contract.md) and [language decision](Language.md) |
| 1 · Local pricing | Pricing lead | Awaiting authorization | Local P vectors and U/R. Measure the language baseline before any switch. |
| 2 · Imports and source links | Migration lead | Awaiting evidence | M and D with an approved layout and zero unexplained cents |
| 3 · Team job | Service lead | Awaiting authorization | C, I and team R on two real sessions |
| 3b · Desk and MCP | Service and interface leads | Awaiting authorization | [Desk and agent gates](Desk.md) on the actual transports, including revoked closeout |
| 4 · Joined trial | Integration lead | Awaiting 1–3 | Full P including service and XLSX, both U/R paths, every other gate, second job and observed repeat use |
| Release | Maintainer | Held | Reviewed release candidate, separate release decision and public receipt |

## Every pull request

Use the repository’s **Pull requests → All** list as the index, including closed requests. The maintainer owns the [Progress and evidence](https://github.com/dfakkeldy/freebid-civil/issues/1) issue. Its initial row covers repository creation, even when the empty repository needs a first commit before pull requests are possible. Add a dated row for every pull request at opening, link the live review and checks at each new head, then record the exact reviewed head and disposition before considering it complete. Include a dated note for a reopened request. The register lives in the issue so updating it creates no recursive pull request.

| PR or event | Stage and owner | Status | Evidence | Next |
| --- | --- | --- | --- | --- |
| Initial planning package | 0 · Maintainer | [Live setup record](https://github.com/dfakkeldy/freebid-civil/issues/1) | [Plan](Plan.pdf) · [Contract](Contract.md) | Record the verified public commit and later PRs in that issue |

Each row needs a public link, responsible person or role, UTC date, exact current head, change and stage, review, test receipt or reason skipped, blockers and next step. For a merge add the merge commit and base result. For closure add the reason and any successor. Record release and deployment separately. Never paste private links, user data or credentials. Cite a synthetic reproduction when real evidence is private.

Before merge check that the tracker matches the latest head and that the affected acceptance tests have evidence. At first use reconcile all PR numbers. Then page through all PRs changed since the last completed UTC checkpoint, including closed and reopened work. Overlap the boundary and deduplicate by number. Check still-open entries and advance the checkpoint only after a complete pass. Rebuild from full history if the checkpoint is missing. GitHub owns transient check states. Backfill missing records with their actual date and state. A missing row holds the next merge. No automation runs during planning.
