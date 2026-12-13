-- Apply once to an empty database. The trusted initializer supplies the
-- one origin and the initial records. The request handler never creates them.
CREATE TABLE room (
  singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
  origin TEXT NOT NULL
) STRICT;

CREATE TABLE records (
  id TEXT PRIMARY KEY CHECK (length(id) BETWEEN 1 AND 128
    AND id NOT GLOB '*[^a-zA-Z0-9_.:-]*' AND id NOT IN ('.', '..')),
  kind TEXT NOT NULL CHECK (kind IN ('draft', 'published')),
  value TEXT NOT NULL,
  actor TEXT
) STRICT;
