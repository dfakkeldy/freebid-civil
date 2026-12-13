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
