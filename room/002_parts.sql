-- Change 2. Review a bid part by part. Apply after schema.sql, to an empty
-- database or to a room already in use. It only adds. No existing table,
-- record or draft is touched, and the Worker from before this change keeps
-- working on the changed database.
-- If it stops partway, apply the whole file again. A table already there is
-- kept with its rows. Views and triggers hold no rows, so they are made again.

-- Keep this first. While it is gone the new Worker answers no address.
DROP VIEW IF EXISTS schema_number;

DROP VIEW IF EXISTS part_names;
CREATE VIEW part_names (position, id, name) AS VALUES
  (1, 'documents', 'Documents'), (2, 'quantities', 'Quantities'), (3, 'price', 'Price'),
  (4, 'conflicts', 'Conflicts'), (5, 'schedule', 'Schedule'), (6, 'model', 'Model');

-- The parts this room holds. A new part is working.
CREATE TABLE IF NOT EXISTS parts (
  id TEXT PRIMARY KEY
    CHECK (id IN ('documents', 'quantities', 'price', 'conflicts', 'schedule', 'model')),
  state TEXT NOT NULL DEFAULT 'working' CHECK (state IN ('working', 'ready'))
) STRICT;

-- Our side's next version. Never shown.
CREATE TABLE IF NOT EXISTS staged_rows (
  part TEXT NOT NULL REFERENCES parts (id),
  position INTEGER NOT NULL,
  id TEXT NOT NULL CHECK (length(id) BETWEEN 1 AND 128
    AND id NOT GLOB '*[^a-zA-Z0-9_.:-]*' AND id NOT IN ('.', '..')),
  label TEXT NOT NULL,
  text TEXT NOT NULL,
  PRIMARY KEY (part, id)
) STRICT;

-- What was published, kept for good. WITHOUT ROWID, because a hidden row number
-- would be a second way for INSERT OR REPLACE to land on an old row.
CREATE TABLE IF NOT EXISTS part_versions (
  part TEXT NOT NULL REFERENCES parts (id),
  version INTEGER NOT NULL CHECK (version >= 1),
  published_at TEXT NOT NULL,
  PRIMARY KEY (part, version)
) STRICT, WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS part_rows (
  part TEXT NOT NULL,
  version INTEGER NOT NULL,
  position INTEGER NOT NULL,
  id TEXT NOT NULL,
  label TEXT NOT NULL,
  text TEXT NOT NULL,
  PRIMARY KEY (part, version, id),
  FOREIGN KEY (part, version) REFERENCES part_versions (part, version)
) STRICT, WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS part_rows_by_id ON part_rows (id);

-- Everything a client saves in a part: comments, marks and marks taken back.
-- One table, so one key can never save two things of any kind.
CREATE TABLE IF NOT EXISTS client_saves (
  seq INTEGER PRIMARY KEY CHECK (seq >= 1),
  id TEXT NOT NULL UNIQUE,
  actor TEXT NOT NULL,
  save_key TEXT NOT NULL,
  action TEXT NOT NULL CHECK (action IN ('comment', 'looks_right', 'taken_back')),
  part TEXT NOT NULL,
  version INTEGER NOT NULL,
  row_id TEXT,
  row_words TEXT,
  text TEXT,
  created_at TEXT NOT NULL,
  UNIQUE (actor, save_key),
  FOREIGN KEY (part, version) REFERENCES part_versions (part, version),
  CHECK ((row_id IS NULL) = (row_words IS NULL)),
  CHECK ((action = 'comment') = (text IS NOT NULL)),
  CHECK (action = 'comment' OR row_id IS NULL)
) STRICT;
CREATE INDEX IF NOT EXISTS client_saves_by_part ON client_saves (part, seq);

-- THE ONE VISIBILITY RULE. A part is open when it is ready, at its newest
-- version. Every view below that holds a row, a comment, a mark or a version
-- joins this one, and the Worker reads only those views. So a row in a working
-- part, an unpublished row and a dropped row are not there to be found.
-- The views start from it with CROSS JOIN, which SQLite never reorders. So a
-- part is known to be open before anything in it is read, and how much is
-- hidden in a working part can't make an answer slower.
DROP VIEW IF EXISTS open_parts;
CREATE VIEW open_parts (part, version) AS
  SELECT p.id, (SELECT max(v.version) FROM part_versions v WHERE v.part = p.id) FROM parts p
  WHERE p.state = 'ready' AND EXISTS (SELECT 1 FROM part_versions v WHERE v.part = p.id);

-- Every part in its set order. The version is null for a working part.
DROP VIEW IF EXISTS shown_parts;
CREATE VIEW shown_parts (position, id, name, version) AS
  SELECT n.position, p.id, n.name, o.version
  FROM parts p JOIN part_names n ON n.id = p.id LEFT JOIN open_parts o ON o.part = p.id;

DROP VIEW IF EXISTS shown_rows;
CREATE VIEW shown_rows (part, part_position, version, position, id, label, text) AS
  SELECT r.part, n.position, r.version, r.position, r.id, r.label, r.text
  FROM open_parts o CROSS JOIN part_rows r ON r.part = o.part AND r.version = o.version
  CROSS JOIN part_names n ON n.id = r.part;

-- The old addresses. Records in no part, and the shown rows of open parts.
DROP VIEW IF EXISTS shown_records;
CREATE VIEW shown_records (id, kind, value) AS
  SELECT id, kind, value FROM records UNION ALL SELECT id, 'part', text FROM shown_rows;

DROP VIEW IF EXISTS shown_saves;
CREATE VIEW shown_saves (seq, id, actor, save_key, action, part, part_position, version,
    row_id, row_words, text, created_at, row_removed) AS
  SELECT s.seq, s.id, s.actor, s.save_key, s.action, s.part, n.position, s.version,
    s.row_id, s.row_words, s.text, s.created_at,
    s.row_id IS NOT NULL AND NOT EXISTS (
      SELECT 1 FROM shown_rows r WHERE r.part = s.part AND r.id = s.row_id)
  FROM open_parts o CROSS JOIN client_saves s ON s.part = o.part
  CROSS JOIN part_names n ON n.id = s.part;

-- What a client can comment on or mark now: an open part, or a row in it.
DROP VIEW IF EXISTS shown_targets;
CREATE VIEW shown_targets (part, version, row_id, row_words) AS
  SELECT part, version, NULL, NULL FROM open_parts
  UNION ALL SELECT part, version, id, text FROM shown_rows;

-- Each person's newest mark in a part, unless they took it back.
DROP VIEW IF EXISTS held_marks;
CREATE VIEW held_marks (part, actor, version) AS
  SELECT mark.part, mark.actor, mark.version FROM shown_saves mark
  WHERE mark.action = 'looks_right' AND NOT EXISTS (
    SELECT 1 FROM shown_saves later WHERE later.part = mark.part AND later.actor = mark.actor
    AND later.action <> 'comment' AND later.seq > mark.seq);

-- Versions, comments and marks only ever gain rows.
DROP TRIGGER IF EXISTS part_versions_no_update;
CREATE TRIGGER part_versions_no_update BEFORE UPDATE ON part_versions
BEGIN SELECT RAISE(ABORT, 'A published version cannot change'); END;
DROP TRIGGER IF EXISTS part_versions_no_delete;
CREATE TRIGGER part_versions_no_delete BEFORE DELETE ON part_versions
BEGIN SELECT RAISE(ABORT, 'A published version cannot be removed'); END;
DROP TRIGGER IF EXISTS part_rows_no_update;
CREATE TRIGGER part_rows_no_update BEFORE UPDATE ON part_rows
BEGIN SELECT RAISE(ABORT, 'A published row cannot change'); END;
DROP TRIGGER IF EXISTS part_rows_no_delete;
CREATE TRIGGER part_rows_no_delete BEFORE DELETE ON part_rows
BEGIN SELECT RAISE(ABORT, 'A published row cannot be removed'); END;
DROP TRIGGER IF EXISTS client_saves_no_update;
CREATE TRIGGER client_saves_no_update BEFORE UPDATE ON client_saves
BEGIN SELECT RAISE(ABORT, 'A comment or mark cannot change'); END;
DROP TRIGGER IF EXISTS client_saves_no_delete;
CREATE TRIGGER client_saves_no_delete BEFORE DELETE ON client_saves
BEGIN SELECT RAISE(ABORT, 'A comment or mark cannot be removed'); END;

-- INSERT OR REPLACE takes the old row away without running the triggers above.
-- So a row that would land on an old one is stopped before it gets that far.
DROP TRIGGER IF EXISTS part_versions_no_replace;
CREATE TRIGGER part_versions_no_replace BEFORE INSERT ON part_versions
WHEN EXISTS (SELECT 1 FROM part_versions WHERE part = NEW.part AND version = NEW.version)
BEGIN SELECT RAISE(ABORT, 'A published version cannot change'); END;
DROP TRIGGER IF EXISTS part_rows_no_replace;
CREATE TRIGGER part_rows_no_replace BEFORE INSERT ON part_rows
WHEN EXISTS (SELECT 1 FROM part_rows WHERE part = NEW.part AND version = NEW.version AND id = NEW.id)
BEGIN SELECT RAISE(ABORT, 'A published row cannot change'); END;
-- This one drops the new row without an error, because a save sent twice is
-- normal. The Worker sees that nothing was saved and looks up the first one.
DROP TRIGGER IF EXISTS client_saves_no_replace;
CREATE TRIGGER client_saves_no_replace BEFORE INSERT ON client_saves
WHEN EXISTS (SELECT 1 FROM client_saves WHERE seq = NEW.seq)
  OR EXISTS (SELECT 1 FROM client_saves WHERE id = NEW.id)
  OR EXISTS (SELECT 1 FROM client_saves WHERE actor = NEW.actor AND save_key = NEW.save_key)
BEGIN SELECT RAISE(IGNORE); END;

-- An ID means one row for good. It cannot move to another part, be shared
-- with a record, or come back after it was dropped and pick up old comments.
DROP TRIGGER IF EXISTS part_rows_one_meaning;
CREATE TRIGGER part_rows_one_meaning BEFORE INSERT ON part_rows
WHEN EXISTS (SELECT 1 FROM records WHERE id = NEW.id)
  OR EXISTS (SELECT 1 FROM part_rows WHERE id = NEW.id AND part <> NEW.part)
  OR (EXISTS (SELECT 1 FROM part_rows WHERE id = NEW.id AND part = NEW.part)
    AND NOT EXISTS (SELECT 1 FROM part_rows
      WHERE id = NEW.id AND part = NEW.part AND version = NEW.version - 1))
BEGIN SELECT RAISE(ABORT, 'A row ID is already in use or was dropped. Use a fresh ID'); END;
DROP TRIGGER IF EXISTS records_one_meaning;
CREATE TRIGGER records_one_meaning BEFORE INSERT ON records
WHEN EXISTS (SELECT 1 FROM part_rows WHERE id = NEW.id)
BEGIN SELECT RAISE(ABORT, 'This record ID belongs to a row in a part'); END;

DROP TRIGGER IF EXISTS parts_ready_with_rows;
CREATE TRIGGER parts_ready_with_rows BEFORE UPDATE OF state ON parts
WHEN NEW.state = 'ready' AND NOT EXISTS (
  SELECT 1 FROM part_rows WHERE part = NEW.id
  AND version = (SELECT max(version) FROM part_versions WHERE part = NEW.id))
BEGIN SELECT RAISE(ABORT, 'A part with no rows cannot be made ready'); END;

-- Keep this last. It is there only when the whole change is.
CREATE VIEW schema_number (number) AS SELECT 2;
