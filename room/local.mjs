// Node-only D1 adapter. Supply a dedicated SQLite file for each room.
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';

const schema = readFileSync(new URL('./schema.sql', import.meta.url), 'utf8');

export function openLocal(filename, seed) {
  const sqlite = new DatabaseSync(filename);
  try {
    if (seed) {
      sqlite.exec('BEGIN');
      sqlite.exec(schema);
      sqlite.prepare('INSERT INTO room (singleton, origin) VALUES (1, ?)').run(seed.origin);
      const insert = sqlite.prepare('INSERT INTO records (id, kind, value) VALUES (?, ?, ?)');
      for (const [id, row] of Object.entries(seed.records)) insert.run(id, row.kind, row.value);
      sqlite.exec('COMMIT');
    }
    return {
      prepare(query) {
        const statement = sqlite.prepare(query);
        function bind(...parameters) {
          return {
            bind,
            async all() {
              return { success: true, results: statement.all(...parameters) };
            },
            async run() {
              const { changes } = statement.run(...parameters);
              return { success: true, meta: { changes } };
            },
          };
        }
        return bind();
      },
      close() { sqlite.close(); },
    };
  } catch (error) {
    sqlite.close();
    throw error;
  }
}
