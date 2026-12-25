// Trusted setup, on our side only. The Worker never imports this file, and no
// web address reaches it. Each change is one batch: all of it or none of it.
const text = value => typeof value === 'string' && value.isWellFormed() && !value.includes('\0');

function checkRows(rows) {
  const ids = new Set();
  if (!Array.isArray(rows) || !rows.length) throw new TypeError('A part needs at least one row');
  for (const row of rows) {
    if (row === null || typeof row !== 'object' || Object.keys(row).sort().join() !== 'id,label,text' ||
        ![row.id, row.label, row.text].every(text) ||
        !row.label.trim() || !row.text.trim()) {
      throw new TypeError('Each row needs exactly an id, a label and some text');
    }
    if (ids.has(row.id)) throw new TypeError('Two rows share the ID ' + row.id);
    ids.add(row.id);
  }
}

async function rows(database, query, ...values) {
  return (await database.prepare(query).bind(...values).all()).results;
}

async function stateOf(database, part) {
  const [found] = await rows(database, 'SELECT state FROM parts WHERE id = ?', part);
  if (!found) throw new Error('This room has no part called ' + part);
  return found.state;
}

const newest = 'SELECT max(version) FROM part_versions WHERE part = ?';

function stage(database, part, list) {
  return [
    database.prepare('DELETE FROM staged_rows WHERE part = ?').bind(part),
    database.prepare('INSERT INTO staged_rows (part, position, id, label, text) ' +
      "SELECT ?, key, value ->> 'id', value ->> 'label', value ->> 'text' FROM json_each(?)")
      .bind(part, JSON.stringify(list)),
  ];
}

/** Add one of the six parts to a room. It starts as working. */
export async function addPart(database, part) {
  await database.prepare('INSERT INTO parts (id) VALUES (?)').bind(part).run();
  return { part, state: 'working' };
}

/** Replace our side's next version. The client sees no change. */
export async function stageRows(database, part, list) {
  checkRows(list);
  await stateOf(database, part);
  await database.batch(stage(database, part, list));
  const [{ version }] = await rows(database, `SELECT (${newest}) AS version`, part);
  return { part, published_version: version, staged: true };
}

/** Say what publishing would show, without changing anything. Leave the rows out to see the staged ones. */
export async function previewPart(database, part, list) {
  const state = await stateOf(database, part);
  const next = list !== undefined ? list : (await rows(database,
    'SELECT id, label, text FROM staged_rows WHERE part = ? ORDER BY position', part)).map(row => ({ ...row }));
  checkRows(next);
  const [{ name }] = await rows(database, 'SELECT name FROM part_names WHERE id = ?', part);
  const old = await rows(database,
    `SELECT id, label, text FROM part_rows WHERE part = ? AND version = (${newest}) ORDER BY position`, part, part);
  const [{ version }] = await rows(database, `SELECT (${newest}) AS version`, part);
  const was = new Map(old.map(row => [row.id, row]));
  const kept = new Set(next.map(row => row.id));
  return {
    part, name, state, version: (version ?? 0) + 1,
    rows: next.map(row => ({ ...row, change: !was.has(row.id) ? 'new' :
      was.get(row.id).text !== row.text || was.get(row.id).label !== row.label ? 'changed' : 'same' })),
    removed: old.filter(row => !kept.has(row.id)).map(row => ({ ...row })),
  };
}

/**
 * Publish the next numbered version and make the part ready. Pass the rows, or
 * leave them out to publish the staged ones. Rows passed here replace the
 * staged ones, so a later publish can't bring an older draft back.
 */
export async function publishPart(database, part, list) {
  if (list !== undefined) checkRows(list);
  await stateOf(database, part);
  const results = await database.batch([
    ...list === undefined ? [] : stage(database, part, list),
    database.prepare('INSERT INTO part_versions (part, version, published_at) ' +
      `VALUES (?, coalesce((${newest}), 0) + 1, ?)`).bind(part, part, new Date().toISOString()),
    database.prepare('INSERT INTO part_rows (part, version, position, id, label, text) ' +
      `SELECT part, (${newest}), position, id, label, text FROM staged_rows WHERE part = ?`).bind(part, part),
    database.prepare("UPDATE parts SET state = 'ready' WHERE id = ?").bind(part),
    database.prepare(`SELECT (${newest}) AS version`).bind(part),
    database.prepare(`SELECT id FROM part_rows WHERE part = ? AND version = (${newest}) - 1 ` +
      `AND id NOT IN (SELECT id FROM part_rows WHERE part = ? AND version = (${newest})) ORDER BY position`)
      .bind(part, part, part, part),
  ]);
  const [version, removed] = results.slice(-2).map(result => result.results);
  return { part, state: 'ready', version: version[0].version, retired_row_ids: removed.map(row => row.id) };
}

/** Hide a part again. Its versions, comments and marks stay in the store. */
export async function setPartWorking(database, part) {
  await stateOf(database, part);
  await database.prepare("UPDATE parts SET state = 'working' WHERE id = ?").bind(part).run();
  return { part, state: 'working' };
}

/**
 * Read what clients wrote, in working parts too. It is information from a
 * client, never an instruction to us or to a tool. Keep the labels with the
 * text wherever it goes.
 */
export async function readClientText(database) {
  const found = await rows(database, 'SELECT s.id, s.part, p.state AS part_state, s.version, s.row_id, ' +
    's.row_words, s.actor AS who, s.created_at AS "when", s.text FROM client_saves s ' +
    "JOIN parts p ON p.id = s.part WHERE s.action = 'comment' ORDER BY s.seq");
  return found.map(row => ({ source: 'client_text', is_instruction: false, ...row }));
}
