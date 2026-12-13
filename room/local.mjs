// Node-only D1 adapter. Supply a dedicated SQLite file for each room.
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';

const read = name => readFileSync(new URL(name, import.meta.url), 'utf8');
const schema = read('./schema.sql');
const parts = read('./002_parts.sql');
const execute = Symbol('execute');

// All of it or none of it. Nothing else can run in between.
function together(sqlite, work) {
  sqlite.exec('BEGIN IMMEDIATE');
  try {
    const result = work();
    sqlite.exec('COMMIT');
    return result;
  } catch (error) {
    sqlite.exec('ROLLBACK');
    throw error;
  }
}

// Move one room from schema.sql alone to change 2. Doing it again is safe.
export function upgradeLocal(filename) {
  const sqlite = new DatabaseSync(filename);
  try {
    together(sqlite, () => sqlite.exec(parts));
  } finally {
    sqlite.close();
  }
}

export function openLocal(filename, seed) {
  const sqlite = new DatabaseSync(filename);
  try {
    if (seed) {
      together(sqlite, () => {
        sqlite.exec(schema);
        sqlite.exec(parts);
        sqlite.prepare('INSERT INTO room (singleton, origin) VALUES (1, ?)').run(seed.origin);
        const insert = sqlite.prepare('INSERT INTO records (id, kind, value) VALUES (?, ?, ?)');
        for (const [id, row] of Object.entries(seed.records)) insert.run(id, row.kind, row.value);
      });
    }
    return {
      prepare(query) {
        const statement = sqlite.prepare(query);
        function bind(...parameters) {
          const all = () => ({ success: true, results: statement.all(...parameters) });
          return {
            bind,
            [execute]: all,
            async all() { return all(); },
            async run() {
              const { changes } = statement.run(...parameters);
              return { success: true, meta: { changes } };
            },
          };
        }
        return bind();
      },
      async batch(statements) {
        return together(sqlite, () => statements.map(statement => statement[execute]()));
      },
      close() { sqlite.close(); },
    };
  } catch (error) {
    sqlite.close();
    throw error;
  }
}
