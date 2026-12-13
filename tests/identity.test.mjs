import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { saveReview } from '../room/identity.mjs';

const { base, cases } = JSON.parse(
  readFileSync(new URL('./identity_examples.json', import.meta.url), 'utf8')
);

function ids(document) {
  return document.map(({ id, rows }) => [id, rows.map(row => row.id)]);
}

function noNewId() {
  assert.fail('Unexpected ID allocation');
}

for (const { id, given, expect } of cases) {
  test(id, () => {
    const saved = {
      document: given.before === 'BASE' ? base.document : given.before,
      comments: given.comments === 'BASE' ? base.comments : given.comments,
      retired_ids: given.retired_ids ?? [],
    };
    const after = given.after === 'BASE' ? base.document : given.after;
    const original = structuredClone({ saved, after });
    const issued = [];
    const result = saveReview(saved, after, () => {
      const fresh = `fresh_${issued.length + 1}`;
      issued.push(fresh);
      return fresh;
    });

    assert.deepEqual({ saved, after }, original);
    assert.equal(result.result, expect.result);
    assert.deepEqual(result.comments, saved.comments);
    if (expect.result === 'refused') {
      assert.equal(result.reason, expect.reason);
      assert.deepEqual(result.at, expect.at);
      assert.deepEqual(result.document, saved.document);
      assert.deepEqual(result.retired_ids, saved.retired_ids);
      assert.deepEqual(issued, []);
      return;
    }

    assert.equal(issued.length, expect.new_ids);
    const resolve = value => value.startsWith('$N') ? issued[Number(value.slice(2)) - 1] : value;
    assert.deepEqual(ids(result.document), expect.ids.map(([section, rows]) =>
      [resolve(section), rows.map(resolve)]));
    assert.deepEqual(result.retired_ids, expect.retired_ids ?? []);
    assert.deepEqual(result.comments_on, expect.comments_on);

    // Check the complete edit, including unnumbered rows and quantities.
    const expected = structuredClone(after);
    for (const section of expected) {
      for (const item of [section, ...section.rows]) {
        if (item.new) {
          delete item.new;
          item.id = issued.shift();
        }
      }
    }
    assert.deepEqual(result.document, expected);
    const again = saveReview(result, result.document, noNewId);
    assert.deepEqual(again, result);
  });
}

test('all 92 row comments survive a middle insertion and renumbering of 55 labels', () => {
  const rows = Array.from({ length: 92 }, (_, i) => ({
    new: true, text: `Example line ${i + 1}`, ...(i < 55 ? { label: String(i + 1) } : {}),
  }));
  const page = [0, 23, 46, 69].map(start => ({
    new: true, title: 'Sample group', rows: rows.slice(start, start + 23),
  }));
  let serial = 0;
  const first = saveReview({ document: [] }, page, () => `entry_${++serial}`);
  assert.equal(first.result, 'saved');
  const before = first.document.flatMap(section => section.rows);
  assert.equal(before.length, 92);
  assert.equal(before.filter(row => row.label).length, 55);
  assert.equal(new Set(ids(first.document).flat(2)).size, 96);
  const comments = Object.fromEntries(before.map(({ id }) => [id, { kind: 'row', id }]));
  const after = structuredClone(first.document);
  after[1].rows.splice(5, 0, { new: true, label: '29', text: 'Extra line' });
  const all = after.flatMap(section => section.rows);
  for (const [i, row] of all.entries()) {
    if (row.label) row.label = String(i + 1);
  }
  const result = saveReview({ ...first, comments }, after, () => 'extra');
  assert.equal(result.result, 'saved');
  const expected = ids(first.document);
  expected[1][1].splice(5, 0, 'extra');
  assert.deepEqual(ids(result.document), expected);
  for (const [i, { id, text }] of before.entries()) {
    const label = i < 55 ? String(i < 28 ? i + 1 : i + 2) : null;
    assert.deepEqual(result.comments_on[id], { id, label, text });
  }
});

test('removing a section retires its remaining rows and keeps moved rows live', () => {
  const [a, b] = base.document;
  const after = [{ ...a, rows: [...a.rows, b.rows[0]] }];
  const saved = saveReview(base, after, noNewId);
  assert.equal(saved.result, 'saved');
  assert.deepEqual(new Set(saved.retired_ids), new Set([b.id, b.rows[1].id]));
  assert.deepEqual(saved.comments_on.C3, { id: b.rows[1].id, removed: true });
  assert.deepEqual(saved.comments_on.C4, { id: b.id, removed: true });
  const empty = saveReview(saved, [], noNewId);
  assert.equal(empty.retired_ids.length, 7);
  const copy = saveReview(empty, [{ new: true, title: b.title, rows: [] }], () => 'copy');
  assert.deepEqual(copy.retired_ids, empty.retired_ids);
  assert.deepEqual(copy.comments_on, empty.comments_on);
  assert.deepEqual(copy.comments, base.comments);
  assert.equal(saveReview(copy, base.document, noNewId).result, 'refused');
});

test('reject invalid edits before allocating even the first new ID', () => {
  const [section] = base.document;
  for (const row of [{ id: '  ' }, { id: 1 }, { id: 'unknown' }, { id: section.id },
    { new: true, id: section.rows[0].id }, { new: 'true' }, null]) {
    const result = saveReview(base, [{ ...section, rows: [{ new: true }, row] }], noNewId);
    assert.equal(result.result, 'refused');
    assert.deepEqual(result.at, [{ section: 1, row: 2 }]);
    assert.deepEqual(result.document, base.document);
    assert.deepEqual(result.comments, base.comments);
  }
  for (const after of [null, [null], [{ id: section.id }], [{ new: true, id: 'x', rows: [] }]]) {
    assert.equal(saveReview(base, after, noNewId).result, 'refused');
  }
});

test('every occurrence of each repeated ID is reported in reading order', () => {
  const [a, b] = base.document;
  const [one, two] = a.rows;
  const result = saveReview(base, [{ ...a, rows: [two, one, one] }, { ...b, rows: [two, one] }], noNewId);
  assert.equal(result.reason, 'repeated_row_id');
  assert.deepEqual(result.at, [
    { section: 1, row: 1 }, { section: 1, row: 2 }, { section: 1, row: 3 },
    { section: 2, row: 1 }, { section: 2, row: 2 },
  ]);
});

test('a bad allocation cannot reuse live, deleted, retired or freshly issued IDs', () => {
  const saved = { ...base, retired_ids: ['retired'] };
  const [a, b] = base.document;
  const after = [a, { new: true, rows: [{ new: true }] }];
  for (const bad of [a.id, b.id, b.rows[0].id, 'retired', 'fresh', '', null]) {
    const pool = ['fresh', bad];
    const result = saveReview(saved, after, () => pool.shift());
    assert.equal(result.result, 'refused');
    assert.deepEqual(result.document, saved.document);
    assert.deepEqual(result.retired_ids, saved.retired_ids);
    assert.deepEqual(result.comments, saved.comments);
  }
});

test('comment keys and target IDs are opaque and the target kind matters', () => {
  const document = [{ id: 'same', title: 'Group', rows: [{ id: 'same', text: 'Line' }] }];
  const comments = {
    ['__proto__']: { kind: 'row', id: 'same', body: 'Check this line' },
    constructor: { kind: 'section', id: 'same' },
  };
  const saved = saveReview({ document, comments }, document, noNewId);
  assert.deepEqual(saved.comments_on.__proto__, { id: 'same', text: 'Line', label: null });
  assert.deepEqual(saved.comments_on.constructor, { id: 'same', title: 'Group' });
  assert.deepEqual(saved.comments, comments);
  const removed = saveReview(saved, [{ ...document[0], rows: [] }], noNewId);
  assert.deepEqual(removed.comments_on.__proto__, { id: 'same', removed: true });
  assert.deepEqual(removed.comments_on.constructor, saved.comments_on.constructor);
  assert.deepEqual(saveReview(removed, removed.document, noNewId), removed);
});

test('reject ambiguous saved IDs and invalid comment targets before allocating', () => {
  const [section] = base.document;
  const { id } = section.rows[0];
  const after = [{ new: true, rows: [] }];
  for (const document of [[section, section], [{ ...section, rows: [{ id }, { id }] }]]) {
    assert.throws(() => saveReview({ document }, after, noNewId), /Invalid saved review/);
  }
  for (const target of [
    { kind: 'row', id: 'never_saved' }, { kind: 'section', id },
    { kind: 'label', id }, { kind: ['row'], id }, null,
  ]) {
    const saved = { ...base, comments: { note: target } };
    assert.throws(() => saveReview(saved, after, noNewId), /Invalid saved comment target/);
  }
});
