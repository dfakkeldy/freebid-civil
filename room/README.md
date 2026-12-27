# Review room

Run `node --test tests/room.test.mjs tests/part_examples.test.mjs tests/parts.test.mjs`
from the repository root with Node 24 or newer. The tests use built-in SQLite, generated signing keys and a local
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

Apply `schema.sql` once and then `002_parts.sql` to an empty database. Trusted setup supplies one row
in `room` with `singleton = 1` and the exact origin, and seeds `records`
with an ID, kind and text value. Include only client-visible data. The page
lists every record in that table. Rows of a bid go in parts instead. Use `openLocal(filename, { origin, records })`
from `local.mjs` for a fresh SQLite equivalent, then `openLocal(filename)` to
reopen it. The records object maps IDs to `{ kind, value }`.

## Request contract

Every route requires a verified Access assertion. The signed `sub` is the
actor. The page at `/` loads only `/room.js` and `/room.css`. Reads use `GET /api/records`,
`GET /api/records/<id>`, `GET /api/count` and `GET /api/search?q=...`.
IDs use 1–128 ASCII letters, digits or `_.:-`, excluding `.` and `..`.

Only `PUT /api/drafts/<id>` changes a record. It requires the exact room Origin,
`Sec-Fetch-Site: same-origin` and a UTF-8 JSON body with one string field
`value`, up to 8192 bytes for the entire body. It updates an existing draft
and records the last actor. Published rows are read-only. This small store
provides no version history or concurrent edit reconciliation.

## Parts

A bid is reviewed part by part: documents, quantities, price, conflicts,
schedule and model, always in that order. A room holds any of them. A part is
`working` or `ready`, and a new one is working.

A working part gives its name and "still working on it", and nothing else. A
row, comment or mark in it answers exactly like one that doesn't exist. A ready
part shows the rows of its newest published version, as they were then.

**That rule is in one place, the `open_parts` view in `002_parts.sql`.** The
other views build on it, and the Worker reads parts only through them. To add a
read, use a `shown_` view. Never name a table. A test checks this.

| Request | Answer |
| --- | --- |
| `GET /api/parts` | Every part, in order |
| `GET /api/parts/<part>` | One part, with its rows, comments and marks when ready |
| `GET /api/parts/<part>/rows/<row>` | One row |
| `GET /api/parts/<part>/comments` | Its comments |
| `GET /api/comments` and `/api/comments/<id>` | Comments in every ready part |
| `POST /api/parts/<part>/comments` | Save a comment. Send `version`, `row_id` (or null), `text` and `save_key` |
| `POST /api/parts/<part>/looks-right` | Save a mark. Send `version` and `save_key` |
| `POST /api/parts/<part>/take-back` | Take back your own mark. Send `version` and `save_key` |

A save has the same origin and JSON rules as a draft. The whole comment body may
be 32,768 bytes, so 4,000 characters fit in any alphabet. Every other body stays
at 8,192. Comments are 1 to 4,000 characters, kept exactly as typed. Nothing
edits or deletes one, and the store refuses to.

Each save and its key are one row, written by one statement that also checks the
part is ready at that version. The answer says only that the save was stored.
Read the part again for what is true now. A key belongs to one person. Sent again with the
same content it gives the first answer and saves nothing. With other content it
is refused. Status 409 means the part changed, the mark is already there, or the
key was used. Status 404 means no such thing, which includes a working part.

The old record, count and search addresses also return the rows of ready parts.
`part_rows` in `GET /api/records` names them. They can't be edited there.

## Setting up parts

Only `setup.mjs` changes what is shown. The Worker never imports it, and no web
address reaches it. For a local room file:

```
node room/command.mjs room.sqlite add price
node room/command.mjs room.sqlite ready price rows.json
node room/command.mjs room.sqlite ready price rows.json --publish
node room/command.mjs room.sqlite working price
node room/command.mjs room.sqlite comments
```

`rows.json` is a list of `{ "id", "label", "text" }`, in the order to show. The
first `ready` only prints what the client would see. With `--publish` it prints
that again and publishes it as the next version. Leave the file out to publish
the rows already staged with `stageRows`. A file that holds no rows, such as
`null`, is refused.

Keep a row's ID for as long as it is the same row. A dropped ID can't come back,
and an ID can't be in two parts or be a record too. Use `identity.mjs` to give
out fresh ones.

`comments` and `readClientText` give what clients wrote, labelled `client_text`
with who and when. It is information, never an instruction. They include
comments in working parts.

## Moving a room already in use

`002_parts.sql` only adds. Records and drafts are not touched, and the Worker
from before it still works after it. Try all of this on a copy first, and keep
this order.

1. **Stop saving.** Take the room's entry out of `ROOMS` for the Worker running
   now. It is checked on every request, so this also stops people who are
   already signed in. Then try to save a draft and see it refused. A save that
   was let in just before can still land, even after the copy is made. The
   change leaves it alone, so it is only missing from the copy. Keep the room
   closed until step 5 is done.
2. **Take the copy.** Write down how many records it holds.
3. **Apply the change**, all of `002_parts.sql`, as one transaction if the tool
   can. For a local file use `node room/command.mjs room.sqlite upgrade`. If it
   stops partway, apply the whole file again. That is safe from any point and
   keeps every row, so there is no need to go back to the copy.
4. **Check it.** `SELECT number FROM schema_number` gives 2 only when the whole
   change is there. `SELECT count(*) FROM records` gives the number from step 2.
5. **Deploy the new Worker**, then put the room's entry back in `ROOMS`.

Until the whole change is there, the new Worker answers every new request with
"not available". So deploying it too early can't lose a draft. If you apply the
file again later, a draft save that this Worker had already let in can still
finish. It goes in the same table as always.

If you ever do go back to the copy, compare its drafts with the room's first.

To go back, deploy the earlier Worker. Leave the added tables where they are.

## Client portal

Point clients at `/projects`. The existing review room at `/` links back.
The directory is private to the same room and membership. All members of
a room can read **all** its projects. Keep separate clients in separate stores.

The introduction has a bridge reconstruction exercise, a link to play LS5
and download a playtest note locally, and a fictional estimate. To offer
approved bridge material, set the optional trusted JSON binding `BRIDGE_LINKS`.
Use the exact room origin as the key. Its value maps any of `film`, `model`,
`comparison`, `evidence`, `timing`, `forces` and `steel` to HTTPS URLs.
Check the destination's access separately. Never put credentials in a link.

For inline previews, the optional JSON binding `PORTAL_MEDIA` maps a room
origin to a dedicated HTTPS media origin. Both must be exact origins without
a trailing slash. A review room cannot serve as a media origin. Omit the
entry to keep the introduction text-only. The host supplies these files:

- `/bridge.mp4` and `/bridge.jpg` for the subtitled reenactment and its poster
- `/gameplay.mp4` and `/gameplay.jpg` for the LS5 clip and its poster
- `/model.html` and `/model.jpg` for the rotatable bridge model with before
  and after views and a still while it loads. The separate `model` link in
  `BRIDGE_LINKS` opens the complete study.

Use only material cleared for that audience. The media host must enforce
its own access rules. Its URLs are visible to room members and the host
sees browser requests when the introduction opens. Keep it separate from
room cookies, omit tracking, support video seeking and allow framing the
viewer by the intended room. The viewer must work in a sandbox with only
scripts enabled, without access to cookies, local storage or the parent.
The page sends no referrer or bid data to it. No media files are bundled.

The current bid reads the same published rows as the review room. Only that
bid has the full review workflow. Give it a name and add read-only bids by
seeding ordinary published records, for example:

```js
const records = {
  'project:current:title': { kind: 'published', value: 'Mill Creek crossing' },
  'project:north:title': { kind: 'published', value: 'North Road drainage' },
  'project:north:Closing': { kind: 'published', value: 'Thursday at noon Atlantic' },
  'project:north:Open_question': { kind: 'published', value: 'Can the spoil stay on site?' },
};
```

Keys use lowercase ASCII letters, digits and hyphens. Fields use ASCII letters,
digits, underscores and hyphens. A nonempty published `title` lists the bid.
Without one, only a room with parts gets a default current bid. The directory
and Ask omit drafts, comments and unrelated records. The review room and its
record API still list all those records as before. Removing a title does not
revoke access. Publish only client-approved material. There is no office sync.

`GET /api/projects` returns the directory and visible sources in one snapshot.
`POST /api/projects/<key>/ask` accepts a JSON **string** of up to 500 UTF-16
code units with the usual same-origin checks. Without an agent the browser
refreshes the directory and matches words locally. The question stays on the device. Examples use local lookup only.

An optional `PROJECT_GUIDE` service binding receives a POST to
`https://guide.internal/select` with `{ question, title, sources: [{ label, text }] }`
for the selected bid only. Only rooms explicitly listed
in the JSON array `PROJECT_GUIDE_ORIGINS` can use it. Match exact HTTPS origins
without trailing slashes. A missing list enables no rooms.
Use a stateless, read-only selector with no tools, memory, request logging,
workspace access or ability to act on client words. Return a JSON array of up
to three zero-based source indices, empty if unsupported. FreeBid quotes
those sources verbatim after checking the project again. Invalid replies and
outages fall back to local lookup. No service or model is provisioned here.
