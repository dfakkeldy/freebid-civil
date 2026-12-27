// What a signed-in person can read and save in the parts of a bid.
// Every query here reads only the shown_ views (and held_marks, built on them).
// The rule for what is shown lives in one place, open_parts in 002_parts.sql.
const MAX_CHARACTERS = 4000;
const notice = 'changed since you said it looks right';

async function batch(database, ...statements) {
  const results = await database.batch(statements.map(([query, ...values]) =>
    values.length ? database.prepare(query).bind(...values) : database.prepare(query)));
  if (!Array.isArray(results) || results.length !== statements.length ||
      !results.every(result => result.success === true && Array.isArray(result.results))) {
    throw new Error('Read unavailable');
  }
  return results.map(result => result.results);
}

// A working part is its name and one line. Nothing else may be added here.
function describe({ id, name, version, marked }) {
  if (version === null) return { id, name, state: 'working', status_text: 'still working on it' };
  const changed = marked !== null && marked < version;
  return { id, name, state: 'ready', version, you_marked: marked === version,
    changed_since_you_marked: changed, ...changed ? { mark_notice: notice } : {} };
}

const partsFor = actor => ['SELECT p.position, p.id, p.name, p.version, h.version AS marked ' +
  'FROM shown_parts p LEFT JOIN held_marks h ON h.part = p.id AND h.actor = ?', actor];
const only = ([query, ...values], condition, ...more) => [`${query} WHERE ${condition}`, ...values, ...more];
const saves = 'SELECT id, part, action, actor, created_at, version, row_id, row_words, text, row_removed FROM shown_saves';

// The same words whether it was just saved or sent a second time.
const receipt = ({ id, part, action, actor, created_at, version, row_id, row_words, text }) =>
  action === 'comment' ?
    { comment: { id, part, row_id, actor, mine: true, created_at, version, row_words, text } } :
    { mark: { id, part, action, actor, mine: true, created_at, version } };

const comment = actor => row => ({
  id: row.id, part: row.part, row_id: row.row_id, row_removed: row.row_removed === 1,
  ...row.row_removed === 1 ? { removed_label: 'row removed' } : {},
  actor: row.actor, mine: row.actor === actor, created_at: row.created_at,
  version: row.version, row_words: row.row_words, text: row.text,
});

/** Answer one read. Path is the address after /api, split. Null is a missing record. */
export async function readPart(database, actor, [kind, id, inner, row, ...rest]) {
  if (rest.length) return null;
  if (kind === 'comments') {
    if (inner !== undefined) return null;
    if (id === undefined) {
      const [found] = await batch(database,
        [`${saves} WHERE action = 'comment' ORDER BY part_position, seq`]);
      return { comments: found.map(comment(actor)), count: found.length };
    }
    const [[found]] = await batch(database, [`${saves} WHERE action = 'comment' AND id = ?`, id]);
    return found ? { comment: comment(actor)(found) } : null;
  }
  if (id === undefined) {
    const [parts] = await batch(database, [`${partsFor(actor)[0]} ORDER BY p.position`, actor]);
    return { parts: parts.map(describe) };
  }
  if (inner === 'rows' && row !== undefined) {
    const [[found]] = await batch(database,
      ['SELECT part, version, id, label, text FROM shown_rows WHERE part = ? AND id = ?', id, row]);
    return found ? { row: found } : null;
  }
  if (row !== undefined || (inner !== undefined && inner !== 'comments')) return null;

  // One batch is one moment. The rows always match the version beside them.
  const [[part], rows, saved] = await batch(database,
    only(partsFor(actor), 'p.id = ?', id),
    ['SELECT id, label, text FROM shown_rows WHERE part = ? ORDER BY position', id],
    [`${saves} WHERE part = ? ORDER BY seq`, id]);
  if (!part) return null;
  const comments = saved.filter(save => save.action === 'comment').map(comment(actor));
  if (inner === 'comments') return part.version === null ? null : { comments };
  if (part.version === null) return describe(part);
  const marks = saved.filter(save => save.action !== 'comment').map(
    ({ id, action, actor: who, created_at, version }) => ({ id, action, actor: who, mine: who === actor, created_at, version }));
  return { ...describe(part), rows, comments, marks };
}

/**
 * Find these exact words in records, shown rows and comments. One batch, so a
 * publish can't land between them and mix two versions in one answer.
 */
export async function searchRoom(database, actor, words) {
  const [found, rows, comments] = await batch(database,
    ['SELECT id, value FROM shown_records WHERE instr(value, ?) > 0 ORDER BY id', words],
    ['SELECT part, id, label, text FROM shown_rows WHERE instr(text, ?) > 0 ORDER BY part_position, position', words],
    [`${saves} WHERE action = 'comment' AND instr(text, ?) > 0 ORDER BY part_position, seq`, words]);
  return { found, rows, comments: comments.map(comment(actor)) };
}

export const actions = { comments: 'comment', 'looks-right': 'looks_right', 'take-back': 'taken_back' };

// The whole body must be one flat object holding exactly these fields, once.
function fields(text, names) {
  const body = JSON.parse(text);
  if (body === null || typeof body !== 'object' || Array.isArray(body) ||
      Object.keys(body).sort().join() !== names) return null;
  // JSON.parse keeps the last of two fields with one name. Count them instead.
  const written = [...text.matchAll(/"[^"\\]*(?:\\.[^"\\]*)*"\s*(:?)/g)].filter(found => found[1]).length;
  return written === Object.keys(body).length ? body : null;
}

const readable = value => typeof value === 'string' && value.isWellFormed() && !value.includes('\0');

/** Check a save before looking at any part, so the check says nothing about one. */
export function checkSave(action, text) {
  const body = fields(text, action === 'comment' ? 'row_id,save_key,text,version' : 'save_key,version');
  if (!body || !Number.isSafeInteger(body.version) || body.version < 1 ||
      typeof body.save_key !== 'string' || !/^[A-Za-z0-9_.:-]{1,128}$/.test(body.save_key)) return null;
  if (action !== 'comment') return { ...body, row_id: null, text: null };
  if ((body.row_id !== null && !readable(body.row_id)) || !readable(body.text) ||
      !body.text.trim() || [...body.text].length > MAX_CHARACTERS) return null;
  return body;
}

const changed = {
  comment: 'This part has changed. Look again before you comment. Your comment is not saved.',
  looks_right: 'This part has changed. Look again before you mark it. Your mark is not saved.',
  taken_back: 'This part has changed, so there is no mark on it to take back. Not saved.',
};
const twice = {
  looks_right: 'You already said this looks right.',
  taken_back: 'You have no mark here to take back. Not saved.',
};

/**
 * Save one comment or mark, with its key, in one statement. The statement
 * itself checks that the part is open at that version, the row is in it and
 * the mark makes sense, so nothing can change between the check and the save.
 * Gives { saved } or { refused: a reason }. Null is a missing record.
 */
export async function savePart(database, { actor, origin, action, part, version, row_id, text, save_key }) {
  const held = 'SELECT 1 FROM held_marks h WHERE h.part = ? AND h.version = ? AND h.actor = ?';
  const result = await database.prepare(
    'INSERT INTO client_saves (id, actor, save_key, action, text, created_at, part, version, row_id, row_words) ' +
    'SELECT ?, ?, ?, ?, ?, ?, t.part, t.version, t.row_id, t.row_words FROM shown_targets t ' +
    'WHERE t.part = ? AND t.version = ? AND t.row_id IS ? ' +
    'AND EXISTS (SELECT 1 FROM room WHERE singleton = 1 AND origin = ?) ' +
    `AND CASE ? WHEN 'looks_right' THEN NOT EXISTS (${held}) WHEN 'taken_back' THEN EXISTS (${held}) ELSE 1 END ` +
    'ON CONFLICT DO NOTHING ' +
    'RETURNING id, part, action, actor, created_at, version, row_id, row_words, text'
  ).bind(crypto.randomUUID(), actor, save_key, action, text, new Date().toISOString(),
    part, version, row_id, origin, action, part, version, actor, part, version, actor).all();
  if (result.success !== true || !Array.isArray(result.results)) throw new Error('Save not confirmed');
  if (result.results.length === 1) return { saved: receipt(result.results[0]) };

  // Nothing was saved. Say why, using only what this person can see now.
  const [[shown], [before], [target], [mark]] = await batch(database,
    ['SELECT version FROM shown_parts WHERE id = ?', part],
    [`${saves} WHERE actor = ? AND save_key = ?`, actor, save_key],
    ['SELECT 1 FROM shown_targets t WHERE t.part = ? AND t.version = ? AND t.row_id IS ?', part, version, row_id],
    [held, part, version, actor]);
  if (!shown || shown.version === null) return null;
  if (before) {
    const same = before.action === action && before.part === part && before.version === version &&
      before.row_id === row_id && before.text === text;
    return same ? { saved: receipt(before) } :
      { refused: 'This was already sent with other words. These words are not saved.' };
  }
  if (version < shown.version) return { refused: changed[action] };
  if (version > shown.version) return { refused: null };
  if (!target) return null;
  if (action !== 'comment' && (mark !== undefined) === (action === 'looks_right')) return { refused: twice[action] };
  return { refused: 'This could not be saved. Not saved. Try again.' };
}

// One snapshot of client-facing material. A published title opts a set of
// records into the directory. Only "current" owns the room's editable review.
export async function readProjects(database) {
  const [records, parts, rows] = await batch(database,
    ["SELECT id, value FROM shown_records WHERE kind = 'published' AND id GLOB 'project:*' ORDER BY id"],
    ['SELECT id, name, version FROM shown_parts ORDER BY position'],
    ['SELECT part, label, text FROM shown_rows ORDER BY part_position, position']);
  const projects = new Map();
  for (const { id, value } of records) {
    const match = /^project:([a-z0-9-]+):([a-zA-Z0-9_-]+)$/.exec(id);
    if (!match) continue;
    const [, key, field] = match;
    if (!projects.has(key)) projects.set(key, { key, title: '', sources: [] });
    const project = projects.get(key);
    if (field === 'title') project.title = value.trim();
    else project.sources.push({ label: field.replaceAll('_', ' '), text: value });
  }
  const current = projects.get('current') ?? { key: 'current', title: '', sources: [] };
  if (parts.length) {
    current.title ||= 'Current bid';
    projects.set('current', current);
  }
  for (const part of parts) {
    if (part.version === null) {
      current.sources.push({ label: part.name, text: 'still working on it' });
      continue;
    }
    for (const row of rows.filter(row => row.part === part.id)) {
      current.sources.push({ label: part.name + ' · v' + part.version + ' · ' + row.label, text: row.text });
    }
  }
  return [...projects.values()].filter(project => project.title);
}
