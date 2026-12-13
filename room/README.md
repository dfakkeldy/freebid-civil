# Review room

Run `node --test tests/room.test.mjs` from the repository root with Node 24
or newer. The tests use built-in SQLite, generated signing keys and a local
stand-in for the public key service. They need no account, server or network.

## Worker inputs

The entry point is `room/worker.mjs`. It accepts these trusted bindings.

- `ACCESS_ISSUER` is the exact HTTPS Access team origin without a trailing slash.
- `ROOMS` is a JSON array. Each entry has exactly four fields. Use a canonical
  HTTPS `origin`, the application's 64-character lowercase hex `audience`,
  a nonempty `members` array of allowed Access subject IDs and a `store`
  binding name such as `STORE_A`. Each origin, audience and store must be unique.
- Each store must point to its **own physical D1 database**. Check the binding
  IDs separately. Two different binding objects can refer to the same underlying
  database. The Worker also checks the selected database's stored origin.

Apply `schema.sql` once per empty database. Trusted setup supplies one row
in `room` with `singleton = 1` and the exact origin, and seeds `records`
with an ID, kind and text value. Include only client-visible data. The page
lists every record in that database. Use `openLocal(filename, { origin, records })`
from `local.mjs` for a fresh SQLite equivalent, then `openLocal(filename)` to
reopen it. The records object maps IDs to `{ kind, value }`.

## Request contract

Every route requires a verified Access assertion. The signed `sub` is the
actor. The page at `/` loads only `/room.js` and `/room.css`. Reads use `GET /api/records`,
`GET /api/records/<id>`, `GET /api/count` and `GET /api/search?q=...`.
IDs use 1–128 ASCII letters, digits or `_.:-`, excluding `.` and `..`.

Only `PUT /api/drafts/<id>` changes data. It requires the exact room Origin,
`Sec-Fetch-Site: same-origin` and a UTF-8 JSON body with one string field
`value`, up to 8192 bytes for the entire body. It updates an existing draft
and records the last actor. Published rows are read-only. This small store
provides no version history or concurrent edit reconciliation.
