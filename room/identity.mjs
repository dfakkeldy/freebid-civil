const isId = value => typeof value === 'string' && value.trim().length > 0;
const isRecord = value => value !== null && typeof value === 'object' && !Array.isArray(value);

// Keep one row index across sections. Record both ends of a duplicate so the
// caller can highlight every occurrence, including the first, in reading order.
function indexDocument(source, previous) {
  if (!Array.isArray(source)) return { reason: 'invalid_document', at: [] };
  const live = { section: new Map(), row: new Map() };
  const entries = [];
  const pending = [];

  function visit(kind, value, at) {
    const item = { ...value };
    const entry = { kind, item, at };
    entries.push(entry);
    const index = live[kind];
    if (!isRecord(value) || (kind === 'section' && !Array.isArray(item.rows))) {
      entry.reason = `invalid_${kind}`;
    } else if (Object.hasOwn(item, 'new')) {
      if (previous && item.new === true && !Object.hasOwn(item, 'id')) {
        pending.push(entry);
      } else {
        entry.reason = `invalid_new_${kind}`;
      }
    } else if (!isId(item.id)) {
      entry.reason = `missing_${kind}_id`;
    } else if (index.has(item.id)) {
      entry.reason = `repeated_${kind}_id`;
      index.get(item.id).reason = entry.reason;
    } else if (previous && !previous[kind].has(item.id)) {
      entry.reason = `unknown_${kind}_id`;
    } else {
      index.set(item.id, entry);
    }
    return item;
  }

  const document = Array.from(source, (value, i) => {
    const section = visit('section', value, { section: i + 1 });
    if (Array.isArray(section.rows)) {
      section.rows = Array.from(section.rows, (row, j) =>
        visit('row', row, { section: i + 1, row: j + 1 }));
    }
    return section;
  });
  const reason = entries.find(entry => entry.reason)?.reason;
  if (reason) {
    return { reason, at: entries.filter(entry => entry.reason === reason).map(entry => entry.at) };
  }
  return { document, live, pending };
}

function commentTarget(live, { kind, id }) {
  const target = live[kind].get(id)?.item;
  if (!target) return { id, removed: true };
  if (kind === 'section') return { id, title: target.title ?? null };
  return { id, label: target.label ?? null, text: target.text ?? null };
}

/**
 * Save a complete proposed document for one review. Start with { document: [] }.
 * Persist document (sections with rows), comments (key -> { kind, id, ... })
 * and retired_ids together. Pass that saved state back on each edit. Comments
 * bind to a saved 'row' or 'section' and stay bound after removal.
 *
 * Keep existing IDs verbatim. Only additions carry new: true and omit id.
 * Supply nextId(kind), e.g. () => crypto.randomUUID(), for fresh strings.
 * It runs after validation, in display order, once per addition.
 *
 * For JSON inputs, returns a detached snapshot with result 'saved' and
 * comments_on for display, or 'refused' with the prior state, reason and
 * one-based locations for that reason. Invalid stored state throws TypeError.
 */
export function saveReview({ document, comments = {}, retired_ids = [] }, after, nextId) {
  const before = indexDocument(document);
  if (before.reason || !isRecord(comments) || !Array.isArray(retired_ids) ||
      !retired_ids.every(isId)) {
    throw new TypeError('Invalid saved review');
  }
  const retired = new Set(retired_ids);
  for (const target of Object.values(comments)) {
    if (!isRecord(target) || (target.kind !== 'row' && target.kind !== 'section') ||
        (!before.live[target.kind].has(target.id) && !retired.has(target.id))) {
      throw new TypeError('Invalid saved comment target');
    }
  }

  const refuse = (reason, at) => structuredClone({
    result: 'refused', reason, at, document, comments, retired_ids,
  });
  const proposed = indexDocument(after, before.live);
  if (proposed.reason) return refuse(proposed.reason, proposed.at);

  // An omitted ID stays reserved even during the edit that removes it.
  const reserved = new Set(retired);
  for (const kind of ['section', 'row']) {
    for (const id of before.live[kind].keys()) {
      reserved.add(id);
      if (!proposed.live[kind].has(id)) retired.add(id);
    }
  }
  for (const { kind, item, at } of proposed.pending) {
    const id = nextId(kind);
    if (!isId(id) || reserved.has(id)) return refuse('invalid_fresh_id', [at]);
    reserved.add(id);
    delete item.new;
    item.id = id;
  }

  const comments_on = Object.fromEntries(Object.entries(comments).map(([key, target]) =>
    [key, commentTarget(proposed.live, target)]));
  return structuredClone({
    result: 'saved', document: proposed.document, comments, retired_ids: [...retired], comments_on,
  });
}
