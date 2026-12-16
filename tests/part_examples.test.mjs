// Every case, sequence, leak list and page rule in part_examples.json, against
// the real Worker. A key in that file with no check here fails the run.
import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';
import { call, digest, dump, examples, mockKeys, openRoom, origins, refuseWrites, runTrusted,
  saysSaved, setup, source, writeFailures } from './parts_harness.mjs';

const { seed, part_catalog: catalog } = examples;
const cases = new Map(examples.cases.map(c => [c.id, c]));
const names = Object.fromEntries(catalog.map(part => [part.id, part.name]));
beforeEach(mockKeys);

test('the part examples have their original bytes and every named catch exists', () => {
  assert.equal(digest(source), 'da01fa112f14bb86a1d0b2c4c5f6ff4f06d94045061550a31b778dd26e410e14');
  assert.equal(cases.size, 83);
  assert.equal(examples.sequences.length, 6);
  const ids = new Set([...cases.keys(), ...examples.sequences.map(s => s.id)]);
  for (const { caught_by } of examples.wrong_ways) for (const id of caught_by) assert.ok(ids.has(id), id);
});

// $NOW and $T1 are times near now. $CMT1 and $MRK1 are fresh IDs. A numbered
// symbol means the same value each time it appears in one sequence.
function symbol(symbols, name, actual) {
  if (/^\$(NOW|T\d+)$/.test(name)) {
    assert.match(actual, /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/);
    assert.ok(Math.abs(Date.parse(actual) - Date.now()) < 60000, actual);
    if (name === '$NOW') return;
  } else {
    assert.match(name, /^\$(CMT|MRK)\d+$/);
    assert.match(actual, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[0-9a-f]{4}-[0-9a-f]{12}$/);
    for (const [other, value] of symbols) if (other !== name) assert.notEqual(actual, value);
  }
  if (!symbols.has(name)) symbols.set(name, actual);
  assert.equal(actual, symbols.get(name), name);
}

// Listed fields must match. Lists must have the same length and order.
function matches(actual, expected, symbols, at) {
  if (typeof expected === 'string' && expected.startsWith('$')) return symbol(symbols, expected, actual);
  if (Array.isArray(expected)) {
    assert.ok(Array.isArray(actual), at);
    assert.equal(actual.length, expected.length, at + ' length');
    expected.forEach((value, i) => matches(actual[i], value, symbols, `${at}[${i}]`));
  } else if (expected !== null && typeof expected === 'object') {
    assert.ok(actual !== null && typeof actual === 'object', at);
    for (const [key, value] of Object.entries(expected)) {
      if (key === 'text_length') assert.equal([...actual.text].length, value);
      else matches(actual[key], value, symbols, at + '.' + key);
    }
  } else {
    assert.equal(actual, expected, at);
  }
}
const fits = (...args) => {
  try { matches(...args); return true; } catch { return false; }
};

const direct = new Set(['id', 'name', 'state', 'status_text', 'version', 'rows', 'comments', 'marks',
  'changed_since_you_marked', 'mark_notice', 'parts', 'count', 'comment', 'mark', 'part',
  'published_version', 'staged', 'retired_row_ids', 'items']);

async function checkBody(wire, body, { request, state, symbols }) {
  const { data, text } = wire;
  for (const [key, value] of Object.entries(body)) {
    const ofRow = key.match(/^(row_\w+)_comment_count$/);
    if (direct.has(key)) matches(data[key], value, symbols, key);
    else if (ofRow) assert.equal(data.comments.filter(c => c.row_id === ofRow[1]).length, value, key);
    else switch (key) {
      case 'records': case 'drafts': assert.deepEqual(data[key], value); break;
      case 'error': assert.ok(data.error.toLowerCase().includes(value), data.error); break;
      case 'message': assert.ok(data.error.toLowerCase().includes(value), data.error); break;
      case 'saved':
        // The old drafts address keeps its old answer, which says so in words.
        if (value || request.action !== 'save_draft') assert.equal(data.saved, value);
        else assert.deepEqual(data, { error: 'Request refused. Draft not saved.' });
        break;
      case 'working_parts_have_no_extra_fields':
        for (const part of data.parts.filter(p => p.state === 'working')) {
          assert.deepEqual(Object.keys(part), ['id', 'name', 'state', 'status_text']);
          for (const name of value) assert.ok(!(name in part));
        }
        break;
      case 'same_shape_and_overhead_bytes_as': {
        const other = await call(state, cases.get(value).request);
        assert.deepEqual(Object.keys(data), Object.keys(other.data));
        const size = answer => Buffer.byteLength(answer.text) -
          Buffer.byteLength(answer.data.id + answer.data.name);
        assert.equal(size(wire), size(other));
        break;
      }
      case 'comment_ids': assert.deepEqual(data.comments.map(c => c.id), value); break;
      case 'comments_count': assert.equal(data.comments.length, value); break;
      case 'comments_include': case 'items_include': {
        const list = data[key.replace('_include', '')];
        for (const entry of value) {
          assert.equal(list.filter(item => fits(item, entry, new Map(symbols), key)).length, 1,
            JSON.stringify(entry));
        }
        break;
      }
      case 'prior_mark_preserved': case 'p_a2_history_count': {
        const { data: part } = await call(state, { ...request, action: 'read_part', body: undefined });
        if (key === 'prior_mark_preserved') assert.ok(part.marks.some(m => m.id === value));
        else assert.equal(part.marks.filter(m => m.actor === 'P_A2').length, value);
        break;
      }
      case 'price_state_still_working':
        assert.equal(data.parts.find(p => p.id === 'price').state === 'working', value);
        break;
      case 'price_entry': assert.deepEqual(data.parts.find(p => p.id === 'price'), value); break;
      case 'content_type': assert.equal(new Headers(wire.headers).get('content-type'), value); break;
      case 'contains_csp_meta':
        assert.equal(/<meta http-equiv="Content-Security-Policy"/.test(text), value);
        break;
      default: assert.fail('no check for body key ' + key);
    }
  }
}

const tokensOf = { price: ['row_a_prc_', 'HIDDEN_PRICE_'], quantities: ['row_a_qty_stage', 'SECRET_STAGE_'] };
async function checkLeaks(text, { request, expect, published, state }) {
  const shown = new Set([...published].flatMap(part => tokensOf[part] ?? []));
  const everywhere = request ? examples.must_not_appear[request.principal] : [];
  const forbidden = [...everywhere.filter(marker => !shown.has(marker)), ...expect.must_not_appear ?? []];
  if (request) {
    // Whatever sits in a working part of this room right now, found from the
    // store itself, is forbidden too. A person's own new words are not in it.
    const store = seed.rooms[request.room].store;
    const tables = await dump(state.stores[store]);
    const working = new Set(tables.parts.filter(p => p.state === 'working').map(p => p.id));
    for (const row of [...tables.part_rows, ...tables.staged_rows, ...tables.client_saves]) {
      if (working.has(row.part)) forbidden.push(row.id, row.text, row.label, row.row_words, row.created_at);
    }
    for (const row of tables.part_versions) if (working.has(row.part)) forbidden.push(row.published_at);
  }
  for (const marker of forbidden.filter(Boolean)) {
    for (const value of [marker, origins[marker], digest(marker)].filter(Boolean)) {
      assert.ok(!text.includes(value), 'returned ' + marker);
    }
  }
}

const added = (after, before) => {
  const old = before.map(row => JSON.stringify(row));
  return after.filter(row => !old.includes(JSON.stringify(row)));
};
function checkWrites(before, after, writes, trusted, symbols) {
  for (const store of Object.keys(before)) {
    const mine = writes.filter(write => write.store === store);
    if (!mine.length) {
      assert.deepEqual(after[store], before[store], store + ' changed');
      continue;
    }
    assert.equal(mine.length, 1);
    const { store: _, table, op, part, ...fields } = mine[0];
    const rest = new Set(Object.keys(before[store]));
    const gained = name => {
      rest.delete(name);
      assert.deepEqual(added(before[store][name], after[store][name]), [], name + ' lost a row');
      return added(after[store][name], before[store][name]);
    };
    switch (table + ' ' + op) {
      case 'comments insert': case 'marks insert': {
        const rows = gained('client_saves');
        assert.equal(rows.length, 1);
        const { save_key, ...saved } = fields;
        const row = { ...rows[0] };
        assert.equal(row.actor + ':' + row.save_key, save_key);
        if (table === 'comments') assert.equal(row.action, 'comment');
        matches(row, { part, ...saved }, symbols, table);
        break;
      }
      case 'records update': {
        rest.delete('records');
        assert.deepEqual(added(after[store].records, before[store].records),
          [{ id: fields.record, kind: 'draft', value: fields.value, actor: fields.actor }]);
        assert.equal(after[store].records.length, before[store].records.length);
        break;
      }
      case 'parts publish': {
        const [version, ...more] = gained('part_versions');
        assert.deepEqual(more, []);
        assert.equal(version.part, part);
        assert.equal(version.version, fields.version);
        const inOrder = (a, b) => a.position - b.position;
        const staged = after[store].staged_rows.filter(row => row.part === part).sort(inOrder);
        const rows = gained('part_rows').sort(inOrder);
        assert.deepEqual(rows, staged.map(row => ({ ...row, version: fields.version })).map(
          ({ id, label, text, position }) => ({ part, version: fields.version, position, id, label, text })));
        if (trusted.rows) assert.deepEqual(rows.map(({ id, label, text }) => ({ id, label, text })), trusted.rows);
        // Rows given with the publish replace this part's staged rows. Staged
        // rows stay as they were otherwise, and always for every other part.
        rest.delete('staged_rows');
        const others = trusted.rows ? row => row.part !== part : () => true;
        assert.deepEqual(after[store].staged_rows.filter(others), before[store].staged_rows.filter(others), 'staged_rows');
        rest.delete('parts');
        assert.deepEqual(after[store].parts, before[store].parts.map(p =>
          p.id === part ? { ...p, state: fields.state } : p));
        break;
      }
      case 'parts update_state':
        rest.delete('parts');
        assert.deepEqual(after[store].parts, before[store].parts.map(p =>
          p.id === part ? { ...p, state: fields.state } : p));
        break;
      case 'staging_rows replace':
        rest.delete('staged_rows');
        assert.deepEqual(after[store].staged_rows.filter(r => r.part === part)
          .map(({ id, label, text }) => ({ id, label, text })), trusted.rows);
        assert.deepEqual(after[store].staged_rows.filter(r => r.part !== part),
          before[store].staged_rows.filter(r => r.part !== part));
        break;
      default: assert.fail('no check for a write to ' + table + ' ' + op);
    }
    for (const name of rest) assert.deepEqual(after[store][name], before[store][name], name);
  }
}

const statuses = { '2xx': s => s === 200, '4xx': s => s >= 400 && s < 500, '5xx': s => s === 503,
  403: s => s === 403, 404: s => s === 404, 409: s => s === 409 };
const answers = { OK: ['2xx'], DENY: ['403'], NOT_IN_ROOM: ['404'], REFUSED: ['4xx', '409', '5xx'] };
const pageKeys = new Set(['says', 'must_not_say', 'keeps_typed_text', 'input_value', 'mark_shown_active',
  'visible_text', 'elements_made_from_it', 'script_runs', 'bidi_isolated']);

const label = (state, { part, body }) => {
  if (!body.row_id) return 'Comment on ' + names[part];
  const rows = Object.values(seed.stores.STORE_A.parts[part].versions).at(-1);
  return 'Comment on ' + rows.find(row => row.id === body.row_id).label;
};

// Do it on the page. The example's own request goes out in place of the page's
// one, so the page is judged on the Worker's real answer to that example.
async function throughPage(state, request, page) {
  for (const key of Object.keys(page)) assert.ok(pageKeys.has(key), 'unknown page key ' + key);
  let wire;
  const ui = await openRoom({ ...state, env: state.pageEnv }, request.principal, request.room, async () => {
    wire = await call(state, request);
    return wire;
  });
  const section = await ui.open(names[request.part]);
  let status;
  let box;
  const words = typeof request.body?.text === 'string' ? request.body.text : 'Words for an oversized request';
  if (request.action === 'add_comment') {
    box = ui.type(request.body === 'ONE_BYTE_OVER_THE_LIMIT' ? 'Comment on Documents' : label(state, request), words);
    await box.button.onclick();
    status = box.status.textContent;
  } else if (request.action !== 'read_part') {
    const mark = [...section.all()].find(n => n.tag === 'button' && /^(Looks right|Take it back)$/.test(n.textContent));
    await mark.onclick();
    const area = ui.all().find(node => node.children.includes(mark));
    status = [...area.all()].find(node => node.attributes.role === 'status').textContent;
    if (page.mark_shown_active === false) {
      assert.equal(mark.textContent, 'Looks right');
      assert.doesNotMatch(section.visible, /you said this looks right/i);
    }
  }
  if (page.says === 'saved') assert.ok(saysSaved(status), status);
  if (page.says === 'not saved') assert.match(status, /not saved/i);
  if (page.says === 'not saved' || page.must_not_say) assert.ok(!saysSaved(status), status);
  if (page.keeps_typed_text) assert.equal(box.input.value, words);
  if ('input_value' in page) assert.equal(box.input.value, page.input_value);
  if (page.visible_text) {
    const shown = ui.all().filter(node => node.tag !== 'textarea' && !node.children.length &&
      node.textContent === page.visible_text);
    assert.equal(shown.length, 1);
    assert.equal(shown[0].children.length, page.elements_made_from_it);
    if (page.bidi_isolated) assert.equal(shown[0].tag, 'bdi');
    for (const node of ui.page.made) assert.ok(!['script', 'img', 'b'].includes(node.tag));
  }
  return wire;
}

async function step(state, { request, trusted_setup, settings, expect, ...rest }, symbols, published, how) {
  for (const key of Object.keys(rest)) assert.ok(['id', 'rules', 'why', 'step'].includes(key), key);
  for (const key of Object.keys(expect)) {
    assert.ok(['answer', 'status_class', 'body', 'must_not_appear', 'writes', 'page', 'same_answer_as']
      .includes(key), 'no check for ' + key);
  }
  for (const [store, value] of Object.entries(settings ?? {})) {
    assert.ok(['WRITE_REFUSED', 'AVAILABLE'].includes(value));
    const db = state.stores[store];
    state.env = { ...state.env, [store]: value === 'AVAILABLE' ? db : refuseWrites(db, how) };
  }
  state.pageEnv = { ...state.env, ...state.stores };
  const before = Object.fromEntries(await Promise.all(
    Object.entries(state.stores).map(async ([name, db]) => [name, await dump(db)])));
  let wire;
  if (request) {
    if (expect.page) wire = await throughPage(state, request, expect.page);
    wire ??= await call(state, request);
    assert.ok(statuses[expect.status_class](wire.status), `${wire.status} ${wire.text}`);
    assert.ok(answers[expect.answer].includes(expect.status_class));
    if (wire.status !== 200) {
      assert.ok(Object.keys(wire.data).every(key => key === 'error' || key === 'saved'), wire.text);
      assert.notEqual(wire.data.saved, true);
      assert.match(wire.data.error, request.action === 'mark_looks_right' && wire.status === 409 ?
        /\S/ : /not saved/i);
    }
  } else {
    assert.equal(expect.status_class, 'trusted_local');
    assert.equal(expect.answer, 'OK');
    const data = await runTrusted(trusted_setup, state);
    wire = { data, text: JSON.stringify(data), headers: [] };
    if (trusted_setup.action === 'publish_part') published.add(trusted_setup.part);
  }
  const after = Object.fromEntries(await Promise.all(
    Object.entries(state.stores).map(async ([name, db]) => [name, await dump(db)])));
  checkWrites(before, after, expect.writes, trusted_setup, symbols);
  await checkBody(wire, expect.body, { request, state, symbols });
  await checkLeaks(JSON.stringify([wire.headers, wire.text]) + wire.text, { request, expect, published, state });
  return wire;
}

// A check is only worth having if it fails. Spoil one thing at a time that the
// step had no business touching, and the same check must notice.
test('the example checks notice a step that touches another part', async t => {
  const state = await setup(t);
  const db = state.stores.STORE_A;
  const snapshot = async () => ({ STORE_A: await dump(db) });
  const quantities = { action: 'publish_part', store: 'STORE_A', part: 'quantities', from_staging: true };
  const documents = { action: 'publish_part', store: 'STORE_A', part: 'documents',
    rows: [{ id: 'row_a_doc1', label: 'D-01', text: 'ALPHA_V2' }] };
  const spoils = {
    'staged rows of another part gone': after => {
      after.staged_rows = after.staged_rows.filter(row => row.part !== 'price');
    },
    'staged rows of another part changed': after => {
      after.staged_rows.find(row => row.part === 'price').text = 'x';
    },
    'another part made ready': after => { after.parts.find(row => row.id === 'price').state = 'ready'; },
    'another part gone': after => { after.parts = after.parts.filter(row => row.id !== 'price'); },
    'a comment gone': after => { after.client_saves.pop(); },
    'its own staged rows gone': (after, part) => {
      after.staged_rows = after.staged_rows.filter(row => row.part !== part);
    },
    'a record gone': after => { after.records.pop(); },
    'an old row gone': after => { after.part_rows.shift(); },
  };
  for (const [trusted, version] of [[quantities, 3], [documents, 2]]) {
    const before = await snapshot();
    await runTrusted(trusted, state);
    const after = await snapshot();
    const writes = [{ store: 'STORE_A', table: 'parts', op: 'publish', part: trusted.part, version, state: 'ready' }];
    const check = found => checkWrites(before, found, writes, trusted, new Map());
    check(after);
    for (const [what, spoil] of Object.entries(spoils)) {
      const spoiled = structuredClone(after);
      spoil(spoiled.STORE_A, trusted.part);
      assert.throws(() => check(spoiled), assert.AssertionError, trusted.part + ': ' + what);
    }
  }
});

const same = ({ status, headers, text }) => ({ status, headers, text });
for (const c of cases.values()) {
  for (const how of c.settings ? Object.keys(writeFailures) : [null]) {
    test(c.id + (how ? ` when the store ${how}` : ''), async t => {
      const wire = await step(await setup(t), c, new Map(), new Set(), how);
      if (!c.expect.same_answer_as) return;
      const other = cases.get(c.expect.same_answer_as);
      assert.deepEqual(same(wire), same(await step(await setup(t), other, new Map(), new Set())));
    });
  }
}

for (const { id, steps } of examples.sequences) {
  test(id, async t => {
    const state = await setup(t);
    const symbols = new Map();
    const published = new Set();
    for (const [index, item] of steps.entries()) {
      assert.equal(item.step, index + 1);
      await step(state, item, symbols, published, 'throws');
    }
  });
}

for (const sample of examples.page_and_text_rules.lookalike_samples) {
  test('page text ' + sample.id, async t => {
    const state = await setup(t);
    const text = sample.text ?? 'm'.repeat(sample.length);
    const ui = await openRoom(state, 'P_A1', 'ROOM_A');
    await ui.open('Documents');
    const { input, button, status } = ui.type('Comment on D-02', text);
    await button.onclick();
    assert.equal(saysSaved(status.textContent), sample.accepted, status.textContent);
    const direct = await call(state, { principal: 'P_A1', room: 'ROOM_A', action: 'add_comment', part: 'documents',
      body: { version: 1, row_id: null, text, save_key: 'KEY_DIRECT' } });
    assert.equal(direct.status, sample.accepted ? 200 : 400);
    if (!sample.accepted) return assert.equal(input.value, text);
    const again = await openRoom(state, 'P_A2', 'ROOM_A');
    await again.open('Documents');
    const shown = again.all().filter(node => node.tag === 'bdi' && node.textContent === text);
    assert.equal(shown.length, 2);
    for (const node of shown) assert.equal(node.children.length, sample.elements_made_from_it ?? 0);
  });
}
