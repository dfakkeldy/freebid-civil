// Shared by part_examples.test.mjs and parts.test.mjs. Runs the real Worker
// against local SQLite stores with locally signed tokens. No network.
import assert from 'node:assert/strict';
import { createHash, randomUUID } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { runInNewContext } from 'node:vm';
import { openLocal } from '../room/local.mjs';
import * as trusted from '../room/setup.mjs';
import worker from '../room/worker.mjs';
import { makePage } from './page_dom.mjs';

export const digest = value => createHash('sha256').update(value).digest('hex');
export const source = readFileSync(new URL('./part_examples.json', import.meta.url));
export const examples = JSON.parse(source);
const { seed, defaults } = examples;
export const origins = {
  ORIGIN_A: 'https://a.example.test',
  ORIGIN_B: 'https://b.example.test',
  ORIGIN_OUTSIDE: 'https://outside.example.test',
};
export const COMMENT_BYTES = 32768;
export const OTHER_BYTES = 8192;

const issuer = 'https://synthetic-room-test.cloudflareaccess.com';
const rsa = { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' };
const pair = await crypto.subtle.generateKey({
  ...rsa, modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]),
}, true, ['sign', 'verify']);
const publicKey = { ...await crypto.subtle.exportKey('jwk', pair.publicKey), kid: 'KEY_KNOWN' };

export function mockKeys(t) {
  t.mock.method(globalThis, 'fetch', async url => {
    assert.equal(url, issuer + '/cdn-cgi/access/certs');
    return Response.json({ keys: [publicKey] });
  });
}

async function token(principal, change) {
  if (principal === 'NONE') return null;
  const claims = { ...defaults.claims[principal], ...change };
  // Every claim the examples leave at its default is checked by room.test.mjs.
  assert.deepEqual([claims.issuer, claims.signature, claims.algorithm, claims.key],
    ['ISSUER_GOOD', 'GOOD', 'ALGORITHM_EXPECTED', 'KEY_KNOWN']);
  const now = Math.floor(Date.now() / 1000);
  const part = value => Buffer.from(JSON.stringify(value)).toString('base64url');
  const signed = part({ alg: 'RS256', kid: claims.key }) + '.' + part({
    iss: issuer, aud: claims.audience.map(digest), sub: claims.principal,
    exp: now + claims.expires_in, nbf: now + claims.valid_from,
  });
  const signature = await crypto.subtle.sign(rsa, pair.privateKey, Buffer.from(signed));
  return signed + '.' + Buffer.from(signature).toString('base64url');
}

// Written straight into the tables, because only the seed may choose IDs,
// times and history. Everything after this goes through the trusted functions.
export async function seedParts(db, parts) {
  const run = (sql, ...values) => db.prepare(sql).bind(...values).run();
  const put = (table, row) => run(`INSERT INTO ${table} (${Object.keys(row)}) VALUES (${
    Object.keys(row).map(() => '?')})`, ...Object.values(row));
  for (const [id, part] of Object.entries(parts)) {
    await run('INSERT INTO parts (id) VALUES (?)', id);
    for (const [version, rows] of Object.entries(part.versions)) {
      await put('part_versions', { part: id, version: Number(version),
        published_at: Number(version) === part.published_version ? part.published_at : 'T_0001' });
      for (const [position, row] of rows.entries()) {
        await put('part_rows', { part: id, version: Number(version), position, ...row });
      }
    }
    for (const [position, row] of part.staging_rows.entries()) {
      await put('staged_rows', { part: id, position, ...row });
    }
    for (const { row_id, row_words, ...save } of [
      ...part.comments.map(c => ({ ...c, action: 'comment' })), ...part.marks,
    ]) {
      const key = Object.entries(part.idempotency_keys).find(([, k]) => k.saved_id === save.id);
      await put('client_saves', { ...save, row_id: row_id ?? null, row_words: row_words ?? null,
        text: save.text ?? null, save_key: key ? key[0].split(':')[1] : 'SEED_' + save.id });
    }
    await run('UPDATE parts SET state = ? WHERE id = ?', part.state, id);
  }
}

export async function setup(t, { directory, stores: seeds = seed.stores } = {}) {
  const env = { ACCESS_ISSUER: issuer, ROOMS: [] };
  const stores = {};
  for (const room of Object.values(seed.rooms)) {
    const { store } = room;
    const db = openLocal(directory ? join(directory, store + '.sqlite') : ':memory:',
      { origin: origins[room.origin], records: seeds[store].records });
    t.after(() => db.close());
    await seedParts(db, seeds[store].parts);
    assert.deepEqual(Object.keys(seeds[store].parts).sort(), [...room.parts_present].sort());
    stores[store] = env[store] = db;
    env.ROOMS.push({ store, origin: origins[room.origin], audience: digest(room.audience),
      members: room.members });
  }
  return { env, stores };
}

// A store that takes reads but loses saves, in each way D1 can fail.
export const writeFailures = {
  throws: () => { throw new Error('write refused'); },
  'says no': () => ({ success: false, results: [], meta: { changes: 0 } }),
  'gives no receipt': () => ({ success: true }),
};
export function refuseWrites(db, how) {
  return {
    batch: list => db.batch(list),
    prepare(sql) {
      const statement = db.prepare(sql);
      if (!/\b(INSERT|UPDATE|DELETE)\b/.test(sql)) return statement;
      const fail = async () => writeFailures[how]();
      return { bind: () => ({ all: fail, run: fail }) };
    },
  };
}

// Every table in a store, row by row, so "nothing changed" means nothing.
export async function dump(db) {
  const { results } = await db.prepare(
    "SELECT name FROM sqlite_schema WHERE type = 'table' ORDER BY name").all();
  const tables = {};
  for (const { name } of results) {
    // Some tables have no row number, so each is read in the order of its first columns.
    const { results: columns } = await db.prepare(`SELECT name FROM pragma_table_info('${name}') LIMIT 4`).all();
    const { results: rows } = await db.prepare(`SELECT * FROM "${name}" ORDER BY ${columns.map(c => c.name)}`).all();
    tables[name] = rows.map(row => ({ ...row }));
  }
  return tables;
}

const segment = encodeURIComponent;
const routes = {
  list_parts: () => ['GET', '/api/parts'],
  read_part: r => ['GET', '/api/parts/' + segment(r.part)],
  read_row: r => ['GET', `/api/parts/${segment(r.part)}/rows/${segment(r.row_id)}`],
  list_comments: r => ['GET', `/api/parts/${segment(r.part)}/comments`],
  list_room_comments: () => ['GET', '/api/comments'],
  read_comment: r => ['GET', '/api/comments/' + segment(r.comment_id)],
  edit_comment: r => ['PUT', '/api/comments/' + segment(r.comment_id)],
  delete_comment: r => ['DELETE', '/api/comments/' + segment(r.comment_id)],
  add_comment: r => ['POST', `/api/parts/${segment(r.part)}/comments`],
  mark_looks_right: r => ['POST', `/api/parts/${segment(r.part)}/looks-right`],
  take_back_mark: r => ['POST', `/api/parts/${segment(r.part)}/take-back`],
  set_part_state: r => ['PUT', '/api/parts/' + segment(r.part)],
  publish_part: r => ['POST', `/api/parts/${segment(r.part)}/publish`],
  search: r => ['GET', '/api/search?q=' + segment(r.text)],
  count: () => ['GET', '/api/count'],
  read_page: () => ['GET', '/'],
  read_records: () => ['GET', '/api/records'],
  read_record: r => ['GET', '/api/records/' + segment(r.record)],
  save_draft: r => ['PUT', '/api/drafts/' + segment(r.record)],
};
const requestKeys = new Set(['principal', 'room', 'action', 'part', 'row_id', 'comment_id', 'record',
  'text', 'method', 'body', 'claims', 'origin', 'fetch_site', 'content_type', 'plain_header_says']);

export async function makeRequest(input, raw = {}) {
  for (const key of Object.keys(input)) assert.ok(requestKeys.has(key), 'unknown request key ' + key);
  const route = routes[input.action];
  assert.ok(route, 'unknown action ' + input.action);
  const [verb, path] = route(input);
  const method = input.method ?? verb;
  const origin = origins[seed.rooms[input.room].origin];
  const headers = new Headers();
  const assertion = await token(input.principal, input.claims);
  if (assertion) headers.set('Cf-Access-Jwt-Assertion', assertion);
  if (input.plain_header_says) {
    headers.set('Cf-Access-Authenticated-User-Email', input.plain_header_says);
    headers.set('X-Actor', input.plain_header_says);
  }
  let body;
  if (method !== 'GET') {
    headers.set('Origin', input.origin ? origins[input.origin] : origin);
    headers.set('Sec-Fetch-Site', input.fetch_site ?? 'same-origin');
    headers.set('Content-Type', input.content_type === 'FORM' ?
      'application/x-www-form-urlencoded' : 'application/json');
    body = raw.body ?? JSON.stringify(input.body ?? {});
    if (input.body === 'ONE_BYTE_OVER_THE_LIMIT') body = padded(COMMENT_BYTES + 1);
  }
  for (const [name, value] of Object.entries(raw.headers ?? {})) {
    if (value === null) headers.delete(name);
    else headers.set(name, value);
  }
  return new Request(origin + (raw.path ?? path), { method, headers, body });
}

// Valid in every way except, possibly, its size.
export function padded(bytes, body = { version: 1, row_id: null, text: 'Words', save_key: 'KEY_SIZE' }) {
  const text = JSON.stringify(body);
  return text + ' '.repeat(bytes - Buffer.byteLength(text));
}

const contentPolicy = "default-src 'none'; script-src 'self'; script-src-attr 'none'; " +
  "style-src 'self'; object-src 'none'; base-uri 'none'; connect-src 'self'; form-action 'self'; " +
  "frame-ancestors 'none'";
export async function call(state, input, raw) {
  const response = await worker.fetch(await makeRequest(input, raw), state.env);
  const text = await response.text();
  for (const [name, value] of Object.entries(examples.page_and_text_rules.headers_on_every_response)) {
    assert.equal(response.headers.get(name), name === 'Content-Security-Policy' ? contentPolicy : value);
  }
  for (const name of response.headers.keys()) assert.ok(!name.startsWith('access-control-'));
  const json = response.headers.get('content-type').startsWith('application/json');
  return { status: response.status, headers: [...response.headers], text, data: json ? JSON.parse(text) : null };
}

export async function runTrusted({ action, store, part, rows, from_staging, ...rest }, state) {
  assert.deepEqual(rest, {});
  const db = state.stores[store];
  switch (action) {
    case 'publish_part':
      assert.equal(from_staging === true, rows === undefined);
      return trusted.publishPart(db, part, rows);
    case 'stage_rows': return trusted.stageRows(db, part, rows);
    case 'set_part_working': return trusted.setPartWorking(db, part);
    case 'read_client_text': return { items: await trusted.readClientText(db) };
  }
  assert.fail('unknown trusted action ' + action);
}

// Run the exact served page and script as one signed-in person. Intercept may
// answer a save itself. It gets the page's own request and returns a wire answer.
// Reading may do the same for a read. It also gets a way to ask the Worker.
export async function openRoom(state, principal, room, intercept, reading) {
  const ask = (path, options = {}) => call(state, { principal, room, action: 'list_parts', method: options.method },
    { path, body: options.body, headers: options.headers });
  const html = (await ask('/')).text;
  const policy = html.match(/<meta http-equiv="Content-Security-Policy" content="([^"]+)">/)[1];
  const program = (await ask('/room.js')).text;
  const { page, fixed, document } = makePage(['status', 'parts', 'records'], policy);
  const sent = [];
  const waiting = new Set();
  const context = {
    document,
    crypto: { randomUUID },
    AbortSignal,
    async fetch(path, options) {
      assert.ok(path.startsWith('/api/'), path);
      assert.deepEqual([options.mode, options.redirect, options.cache], ['same-origin', 'error', 'no-store']);
      const save = options.method !== undefined && options.method !== 'GET';
      const part = path.match(/^\/api\/parts\/([a-z]+)/)?.[1];
      if (part) {
        // Whatever a test does, a part never has two requests on their way.
        // The page catches what a request throws, so this is thrown outside it.
        const wrong = waiting.has(part) ? 'two requests at once in ' + part : options.signal ? null : 'a request with no end';
        if (wrong) setImmediate(() => { throw new Error(wrong); });
        waiting.add(part);
      }
      try {
        return await answer(path, options, save);
      } finally {
        waiting.delete(part);
      }
    },
  };
  async function answer(path, options, save) {
    if (save) sent.push({ path, body: JSON.parse(options.body) });
    const wire = (save ? await intercept?.({ path, options }) : await reading?.(path, () => ask(path, options))) ?? await ask(path, options);
    return new Response(wire.text, { status: wire.status, headers: wire.headers });
  }
  await runInNewContext(program, context);

  const all = () => Object.values(fixed).flatMap(node => [...node.all()]);
  const one = (found, what) => {
    assert.equal(found.length, 1, what + ': ' + found.length);
    return found[0];
  };
  // Words in a box count as on screen only if nothing around the box is hidden
  // and it is not folded away.
  function* seen(node) {
    if (node.hidden) return;
    yield node;
    const folded = node.tag === 'details' && !('open' in node.attributes);
    for (const child of node.children) if (!folded || child.tag === 'summary') yield* seen(child);
  }
  const ui = {
    page, fixed, sent, all, context,
    words: () => [...seen(fixed.parts)]
      .filter(node => node.tag === 'textarea' && node.value).map(node => node.value),
    look: () => all().find(node => node.textContent === 'Show this part as it is now' && !node.hidden),
    text: () => Object.values(fixed).map(node => node.visible).join('\n'),
    html: () => Object.values(fixed).map(node => node.html).join('\n'),
    section: name => one(all().filter(node => node.tag === 'section' &&
      node.children[0]?.textContent === name), name),
    button: (label, within) => one([...within.all()].filter(node => node.tag === 'button' &&
      node.textContent === label), label),
    async open(name) {
      const section = ui.section(name);
      await ui.button(name, section).onclick();
      return section;
    },
    // The box, its button and its own status line.
    write(label) {
      const input = one(all().filter(node => node.tag === 'textarea' &&
        node.attributes['aria-label'] === label), label);
      const box = all().find(node => node.children.includes(input));
      return { input, button: ui.button('Save comment', box), box,
        status: one([...box.all()].filter(node => node.attributes.role === 'status'), 'status') };
    },
    // As a person does: unfold the box, then type in it.
    type(label, words) {
      const write = ui.write(label);
      all().find(node => node.tag === 'details' && node.children.includes(write.box))?.setAttribute('open', '');
      write.input.value = words;
      write.input.oninput();
      return write;
    },
  };
  return ui;
}

export const saysSaved = text => /\bsaved\b/i.test(text.replace(/\b(?:not|nothing|never) saved\b/gi, ''));
