import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { join } from 'node:path';
import { beforeEach, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { runInNewContext } from 'node:vm';
import { openLocal } from '../room/local.mjs';
import worker, * as entry from '../room/worker.mjs';
import { makePage } from './page_dom.mjs';

const MAX_BODY_BYTES = 8192;

const digest = value => createHash('sha256').update(value).digest('hex');
const source = readFileSync(new URL('./room_examples.json', import.meta.url));
const examples = JSON.parse(source);
const { seed, defaults, page_script_rules: rules } = examples;
const origins = {
  ORIGIN_A: 'https://a.example.test',
  ORIGIN_B: 'https://b.example.test',
  ORIGIN_OUTSIDE: 'https://outside.example.test',
};
const issuer = 'https://synthetic-room-test.cloudflareaccess.com';
const rsa = { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' };
const pair = await crypto.subtle.generateKey({
  ...rsa, modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]),
}, true, ['sign', 'verify']);
const publicKey = { ...await crypto.subtle.exportKey('jwk', pair.publicKey), kid: 'KEY_KNOWN' };

beforeEach(t => {
  // The actual Worker entry point verifies locally signed tokens. No network.
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    assert.equal(url, issuer + '/cdn-cgi/access/certs');
    assert.equal(options.redirect, 'manual');
    return Response.json({ keys: [publicKey] });
  });
});

test('the independent room examples have their original bytes', () => {
  assert.equal(digest(source), '9c28c8c1ba4e1d5277bf4442c442f7723a45d8ed6cbd3c1b886f91aacd563dd1');
});

function changed(base, patch) {
  return Object.fromEntries(Object.entries({ ...base, ...patch }).filter(([, v]) => v !== 'ABSENT'));
}

async function token(principal, change, override) {
  if (principal === 'NONE') return null;
  if (change === 'UNREADABLE') return 'unreadable';
  const claims = changed(defaults.claims[principal], change);
  if (claims.key === 'KEY_LIST_UNAVAILABLE') {
    fetch.mock.mockImplementationOnce(async () => { throw new Error('unavailable'); });
  }
  const header = {
    alg: claims.algorithm === 'ALGORITHM_EXPECTED' ? 'RS256' : claims.algorithm,
    kid: claims.key === 'KEY_LIST_UNAVAILABLE' ? publicKey.kid : claims.key,
  };
  const instant = Math.floor(Date.now() / 1000);
  const time = offset => typeof offset === 'number' ? instant + offset : offset;
  const payload = {
    iss: claims.issuer === 'ISSUER_GOOD' ? issuer : claims.issuer,
    aud: claims.audience?.map(digest),
    sub: claims.principal,
    exp: time(claims.expires_in),
    nbf: time(claims.valid_from),
    ...override,
  };
  const part = value => Buffer.from(JSON.stringify(value)).toString('base64url');
  const signed = part(header) + '.' + part(payload);
  const signature = await crypto.subtle.sign(rsa, pair.privateKey, Buffer.from(signed));
  const bytes = Buffer.from(signature);
  if (claims.signature === 'BAD') bytes[0] ^= 1;
  return signed + '.' + (claims.signature ? bytes.toString('base64url') : '');
}

function setup(t, settings = {}, directory) {
  const stores = {};
  const expected = structuredClone(seed.stores);
  const changes = {};
  const env = { ACCESS_ISSUER: issuer, ROOMS: [] };
  for (const [name, room] of Object.entries(seed.rooms)) {
    const store = room.store;
    const origin = origins[room.origin];
    const file = directory ? join(directory, store + '.sqlite') : ':memory:';
    const db = openLocal(file, { origin, records: seed.stores[store] });
    stores[store] = db;
    t.after(() => db.close());
    for (const record of Object.values(expected[store])) record.actor = null;
    changes[store] = 1 + Object.keys(expected[store]).length;
    env[store] = settings[store] === 'UNAVAILABLE' ? {
      prepare() { throw new Error('unavailable ' + store); },
    } : db;
    const config = changed(room, settings[name]);
    config.origin = origins[config.origin];
    if (config.audience) config.audience = digest(config.audience);
    env.ROOMS.push(config);
  }

  async function checkStores(writes) {
    for (const { store, record, value, actor } of writes) {
      Object.assign(expected[store][record], { value, actor });
      changes[store]++;
    }
    for (const [name, db] of Object.entries(stores)) {
      const rows = await db.prepare('SELECT * FROM records').all();
      const actual = Object.fromEntries(rows.results.map(({ id, ...fields }) => [id, fields]));
      assert.deepEqual(actual, expected[name], name);
      const counts = await db.prepare('SELECT total_changes() AS n').all();
      assert.equal(counts.results[0].n, changes[name], name + ' write count');
    }
  }
  return { env, stores, checkStores };
}

const base = { principal: 'P_A', room: 'ROOM_A', action: 'save_draft' };
async function makeRequest(input, overrides = {}) {
  const { principal, room, action, claims, plain_header_says } = input;
  const save = action === 'save_draft';
  const spec = save ? { ...defaults.save, ...input } : input;
  const origin = origins[seed.rooms[room]?.origin] ?? 'https://unknown.example.test';
  const suffix = spec.record ? '/' + encodeURIComponent(spec.record) : '';
  const routes = {
    read: ['GET', '/api/records' + suffix],
    count: ['GET', '/api/count'],
    search: ['GET', '/api/search?q=' + encodeURIComponent(spec.text)],
    save_draft: ['PUT', '/api/drafts' + suffix],
    publish: ['PUT', '/api/publish' + suffix],
    delete: ['DELETE', '/api/records' + suffix],
  };
  const [verb, path] = routes[action] ?? ['PUT', '/api/unknown' + suffix];
  const method = overrides.method ?? spec.method ?? verb;
  const headers = new Headers();
  const assertion = await token(principal, claims, overrides.claims);
  if (assertion) headers.set('Cf-Access-Jwt-Assertion', assertion);
  if (plain_header_says) headers.set('Cf-Access-Authenticated-User-Email', plain_header_says);
  let body;
  if (save || method !== 'GET') {
    if (spec.origin !== 'ABSENT') headers.set('Origin', origins[spec.origin] ?? origin);
    if (spec.fetch_site !== 'ABSENT') headers.set('Sec-Fetch-Site', spec.fetch_site ?? 'same-origin');
    headers.set('Content-Type', spec.content_type === 'FORM' ?
      'application/x-www-form-urlencoded' : 'application/json');
    if (method !== 'GET' && method !== 'OPTIONS') {
      body = JSON.stringify(spec.body ?? defaults.save.body);
      if (spec.body === 'UNREADABLE') body = '{';
      if (spec.body === 'ONE_BYTE_OVER_THE_LIMIT') body = sizedBody(MAX_BODY_BYTES + 1);
    }
  }
  for (const [name, value] of Object.entries(overrides.headers ?? {})) {
    if (value === null) headers.delete(name);
    else headers.set(name, value);
  }
  return new Request((overrides.origin ?? origin) + (overrides.path ?? path),
    { method, headers, body: overrides.body ?? body });
}

function sizedBody(bytes) {
  const empty = JSON.stringify({ value: '' });
  return JSON.stringify({ value: 'x'.repeat(bytes - empty.length) });
}

function checkPolicy(response) {
  const { headers } = response;
  assert.equal(headers.get('cache-control'), 'private, no-store');
  assert.equal(headers.get('referrer-policy'), 'same-origin');
  assert.equal(headers.get('x-content-type-options'), 'nosniff');
  for (const name of headers.keys()) assert.ok(!name.startsWith('access-control-'));
  const csp = headers.get('content-security-policy');
  const directives = Object.fromEntries(csp.split(';').map(d => {
    const [key, ...values] = d.trim().split(/\s+/);
    return [key, values];
  }));
  assert.deepEqual(directives['default-src'], ["'none'"]);
  assert.deepEqual(directives['script-src'], ["'self'"]);
  assert.deepEqual(directives['script-src-attr'], ["'none'"]);
  assert.ok(!directives['script-src-elem']);
  const scripts = directives['script-src'];
  const allowed = {
    ORIGIN_OF_THIS_ROOM: scripts.includes("'self'"),
    ORIGIN_OUTSIDE: scripts.includes(origins.ORIGIN_OUTSIDE),
    ORIGIN_OF_THE_OTHER_ROOM: scripts.includes(origins.ORIGIN_B),
    INLINE_WITHOUT_APPROVAL: scripts.includes("'unsafe-inline'"),
    TEXT_EVALUATED_AS_CODE: scripts.includes("'unsafe-eval'"),
    EMBEDDED_OBJECT: directives['object-src'].join(' ') !== "'none'",
  };
  for (const c of rules.cases) assert.equal(allowed[c.source], c.runs, c.id);
  const sources = name => directives[name].flatMap(v =>
    v === "'none'" ? [] : [v === "'self'" ? 'ORIGIN_OF_THIS_ROOM' : v]);
  assert.deepEqual(sources('connect-src'), rules.page_limits.may_send_data_to);
  assert.deepEqual(sources('form-action'), rules.page_limits.may_submit_forms_to);
  assert.deepEqual(sources('frame-ancestors'), rules.page_limits.may_be_framed_by);
  assert.equal(sources('base-uri').length > 0, rules.page_limits.may_change_base_address);
}

const uniform = new Map();
async function check(state, input, expect, overrides) {
  const request = await makeRequest(input, overrides);
  const response = await worker.fetch(request, state.env);
  const text = await response.text();
  const wire = { status: response.status, headers: [...response.headers], text };
  checkPolicy(response);
  for (const marker of examples.must_not_appear[input.principal]) {
    for (const value of [marker, origins[marker], digest(marker)].filter(Boolean)) {
      assert.ok(!JSON.stringify(wire).includes(value), 'returned ' + marker);
    }
  }

  const answer = { 200: 'OK', 403: 'DENY', 404: 'NOT_IN_ROOM', 400: 'REFUSED', 503: 'REFUSED' };
  assert.equal(answer[response.status], expect.answer, JSON.stringify(wire));
  if (['DENY', 'NOT_IN_ROOM'].includes(expect.answer)) {
    if (!uniform.has(expect.answer)) uniform.set(expect.answer, wire);
    assert.deepEqual(wire, uniform.get(expect.answer));
  }
  const data = JSON.parse(text);
  if (expect.records) assert.deepEqual(data.records, expect.records);
  if ('count' in expect) assert.equal(data.count, expect.count);
  if ('outside_origin_allowed' in expect) {
    assert.equal(response.headers.has('access-control-allow-origin'), expect.outside_origin_allowed);
  }
  if (expect.page_says) assert.ok(data.error.includes(expect.page_says));
  if (input.action === 'save_draft' && expect.answer === 'OK') assert.deepEqual(data, { saved: true });
  if (expect.answer !== 'OK') {
    assert.deepEqual(Object.keys(data), ['error']);
    assert.ok(data.error.includes('not saved'));
  }
  await state.checkStores(expect.writes ?? []);
}

for (const { principal, room, read, save } of examples.access_matrix) {
  for (const [action, expected] of [['read', read], ['save_draft', save]]) {
    test([principal, room, action].join(' '), async t => {
      await check(setup(t), { principal, room, action }, expected);
    });
  }
}

const allowed = examples.access_matrix.find(row => row.principal === 'P_A' && row.room === 'ROOM_A');
for (const { id, change, answer } of examples.claims_cases.cases) {
  for (const action of ['read', 'save_draft']) {
    test(id + ' ' + action, async t => {
      const expect = answer === 'OK' ? (action === 'read' ? allowed.read : allowed.save) : { answer };
      await check(setup(t), { ...base, action, claims: change }, expect);
    });
  }
}
for (const { id, request, expect, settings } of examples.cases) {
  test(id, async t => check(setup(t, settings), request, expect));
}
for (const { id, steps } of examples.sequences) {
  test(id, async t => {
    const state = setup(t);
    for (const { request, expect } of steps) await check(state, request, expect);
  });
}

test('both file databases retain the correct draft and actor when reopened', async t => {
  const directory = mkdtempSync(fileURLToPath(new URL('./.room-test-', import.meta.url)));
  const state = setup(t, {}, directory);
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const sequence = examples.sequences.find(s => s.id === 'each_saves_in_their_own_room');
  for (const { request, expect } of sequence.steps) await check(state, request, expect);
  for (const { store, record, value, actor } of sequence.steps.flatMap(step => step.expect.writes)) {
    const reopened = openLocal(join(directory, store + '.sqlite'));
    try {
      const result = await reopened.prepare('SELECT * FROM records WHERE id = ?').bind(record).all();
      assert.equal(result.results.length, 1);
      assert.deepEqual({ ...result.results[0] }, { id: record, kind: 'draft', value, actor });
    } finally {
      reopened.close();
    }
  }
});

test('invalid or ambiguous routing denies both reads and saves', async t => {
  const state = setup(t);
  const valid = state.env;
  for (const edit of [
    e => { e.ROOMS = []; },
    e => { e.ACCESS_ISSUER = 'https://another.example.test'; },
    e => { e.ROOMS[0].origin += '/'; },
    e => { e.ROOMS[0].audience = ' '; },
    e => { e.ROOMS[0].members = []; },
    e => { e.ROOMS[0].members = ['']; },
    e => { e.ROOMS[0].members = 'P_A'; },
    e => { e.ROOMS[1].origin = e.ROOMS[0].origin; },
    e => { e.ROOMS[1].audience = e.ROOMS[0].audience; },
    e => { e.ROOMS[1].store = e.ROOMS[0].store; },
    e => { e.STORE_B = e.STORE_A; },
    e => { [e.STORE_A, e.STORE_B] = [e.STORE_B, e.STORE_A]; },
    e => { delete e.STORE_A; },
  ]) {
    state.env = { ...valid, ROOMS: structuredClone(valid.ROOMS) };
    edit(state.env);
    for (const action of ['read', 'save_draft']) await check(state, { ...base, action }, { answer: 'DENY' });
  }
});

test('exact claim types, expiry boundary and current membership', async t => {
  const state = setup(t);
  const audience = state.env.ROOMS[0].audience;
  for (const claims of [
    { exp: Math.floor(Date.now() / 1000) }, { exp: '4102444800' }, { nbf: null },
    { aud: audience + '1' }, { aud: [null, audience] }, { sub: ['P_A'] }, { sub: 'p_a' },
  ]) await check(state, base, { answer: 'DENY' }, { claims });
  await check(state, { ...base, action: 'read' }, allowed.read, { claims: { aud: audience } });
  state.env.ROOMS[0].members = ['P_OTHER'];
  await check(state, base, { answer: 'DENY' });
});

test('no stale signing key or ambiguous signing key is accepted', async t => {
  const state = setup(t);
  await check(state, { ...base, action: 'read' }, allowed.read);
  for (const keys of [[], [publicKey, publicKey], [{ ...publicKey, use: 'enc' }]]) {
    fetch.mock.mockImplementationOnce(async () => Response.json({ keys }));
    await check(state, base, { answer: 'DENY' });
  }
});

test('no implicit room or actor from plain request fields', async t => {
  const state = setup(t);
  await check(state, base, allowed.save, {
    headers: {
      Host: 'b.example.test', 'X-Forwarded-Host': 'b.example.test',
      'X-Room': 'ROOM_B', 'X-Store': 'STORE_B', 'X-Actor': 'P_B',
    },
  });
  await check(state, base, { answer: 'REFUSED' }, { path: '/api/drafts/REC_SAME?actor=P_B' });
});

test('the complete save body must be exactly one JSON string field', async t => {
  const state = setup(t);
  for (const body of [
    'null', '[]', '{}', '{"value":2}', '{"value":null}', '{"value":["x"]}', '{"value":{}}',
    '{"value":"x","value":"y"}', '{"value":"x","\\u0076alue":"y"}',
    '{"value":"\\u0000"}', '{"value":"\\ud800"}',
    Buffer.concat([Buffer.from('{"value":"'), Buffer.from([0xff]), Buffer.from('"}')]),
    JSON.stringify({ value: 'é'.repeat(MAX_BODY_BYTES / 2) }),
  ]) await check(state, base, { answer: 'REFUSED' }, { body });
  for (const headers of [
    { 'Content-Type': 'application/jsonp' }, { 'Content-Type': 'application/json; charset=ascii' },
    { 'Content-Length': '1' }, { 'Content-Length': String(MAX_BODY_BYTES + 1) },
    { Origin: null }, { Origin: origins.ORIGIN_B }, { 'Sec-Fetch-Site': 'same-site' },
    { 'Sec-Fetch-Site': null }, { 'Content-Encoding': 'gzip' },
  ]) await check(state, base, { answer: 'REFUSED' }, { headers });
  const body = sizedBody(MAX_BODY_BYTES);
  const value = JSON.parse(body).value;
  await check(state, base, { answer: 'OK', writes: [{ ...allowed.save.writes[0], value }] },
    { body, headers: { 'Content-Type': 'application/json; charset=UTF-8' } });
});

test('failed or unconfirmed database writes never produce a save receipt', async t => {
  const state = setup(t);
  const db = state.stores.STORE_A;
  for (const result of [
    { success: false, meta: { changes: 1 } }, { success: true }, { success: true, meta: { changes: 0 } },
  ]) {
    state.env.STORE_A = {
      prepare(sql) {
        if (!sql.startsWith('UPDATE')) return db.prepare(sql);
        return { bind: () => ({ run: async () => result }) };
      },
    };
    await check(state, base, { answer: 'REFUSED' });
  }
});

// Execute the exact served script with a tiny DOM stand-in. Only text sinks
// exist here. The tests inspect the browser policy without launching a browser.
async function pageHarness(state, { omitMeta, omitHeader } = {}) {
  const read = { ...base, action: 'read' };
  const get = async path => worker.fetch(await makeRequest(read, { path }), state.env);
  const page = await get('/');
  checkPolicy(page);
  assert.equal(page.status, 200);
  const html = await page.text();
  assert.match(html, /<title>Review room<\/title>/);
  assert.deepEqual(html.match(/<script[^>]*>.*?<\/script>/gs), ['<script defer src="/room.js"></script>']);
  const meta = html.match(/<meta http-equiv="Content-Security-Policy" content="([^"]+)">/)[1];
  assert.equal(page.headers.get('Content-Security-Policy'), meta + "; frame-ancestors 'none'");
  assert.match(html, /<link rel="stylesheet" href="\/room.css">/);
  const css = await get('/room.css');
  checkPolicy(css);
  assert.equal(css.status, 200);
  assert.match(css.headers.get('Content-Type'), /^text\/css/);
  assert.doesNotMatch(await css.text(), /@import|url\(/i);
  const js = await get('/room.js');
  checkPolicy(js);
  assert.equal(js.status, 200);
  assert.match(js.headers.get('Content-Type'), /^text\/javascript/);
  const program = await js.text();
  for (const marker of examples.must_not_appear.P_A) {
    assert.ok(![html, program, ...page.headers, ...js.headers].join(' ').includes(marker));
  }
  const { document, fixed: elements } = makePage(['status', 'parts', 'records'], omitMeta ? null : meta);
  elements.status.tag = 'p';
  let expired = false;
  async function request(path, options) {
    if (options.method === 'PUT') {
      const input = expired ? { ...base, claims: { expires_in: -600 } } : base;
      const req = await makeRequest(input, { ...options, path });
      return worker.fetch(req, state.env);
    }
    assert.ok(['/api/records', '/api/parts'].includes(path));
    const data = await get(path);
    if (omitHeader) data.headers.delete('Content-Security-Policy');
    return data;
  }
  await runInNewContext(program, { document, fetch: request });
  return {
    rows: elements.records.children,
    expire() { expired = true; },
    status: elements.status.textContent,
  };
}

test('authenticated page and script only, including errors', async t => {
  const state = setup(t);
  const host = 'https://media.example.test';
  state.env.PORTAL_MEDIA = { [origins.ORIGIN_A]: host };
  const get = async (path, room = 'ROOM_A', principal = 'P_A') =>
    worker.fetch(await makeRequest({ action: 'read', room, principal }, { path }), state.env);
  const policy = async (...args) => (await get(...args)).headers.get('Content-Security-Policy');
  const original = await policy('/');
  const portal = await get('/projects');
  assert.equal(portal.status, 200);
  // Suppress external referrers but retain Origin on the guide's same-origin POST.
  checkPolicy(portal);
  assert.equal(portal.headers.get('Content-Security-Policy'), original +
    '; media-src ' + host + '; img-src ' + host + '; frame-src ' + host + '/model.html');
  assert.equal((await (await get('/api/projects')).json()).media, host);
  assert.equal(await policy('/projects', 'ROOM_B', 'P_B'), original);
  assert.equal((await (await get('/api/projects', 'ROOM_B', 'P_B')).json()).media, null);
  for (const path of ['/', '/room.js', '/room.css', '/projects', '/projects.js', '/projects.css',
    '/api/projects', '/api/projects/current/ask', '/unknown']) {
    for (const principal of ['NONE', 'P_B']) {
      await check(state, { ...base, action: 'read', principal }, { answer: 'DENY' }, { path });
    }
  }
  for (const invalid of [origins.ORIGIN_A, origins.ORIGIN_B, 'http://media.example.test',
    'https://*.example.test', host + '/path', host + ';', host + '?x', {}, null]) {
    state.env.PORTAL_MEDIA[origins.ORIGIN_A] = invalid;
    assert.equal(await policy('/projects'), original);
    assert.equal((await (await get('/api/projects')).json()).media, null);
  }
});

test('the page has no save controls without its content rules', async t => {
  const state = setup(t);
  for (const options of [{ omitMeta: true }, { omitHeader: true }]) {
    const { rows, status } = await pageHarness(state, options);
    assert.equal(rows.some(row => row.children.some(el => el.tag === 'button')),
      rules.page_without_these_rules.may_save);
    assert.match(status, /not saved/);
    await state.checkStores([]);
  }
});

test('saved text stays text on reload and an expired save gets a visible failure', async t => {
  const state = setup(t);
  const first = await pageHarness(state);
  const parts = (page, id) => page.rows.find(r => r.children[0].textContent === id).children;
  assert.deepEqual(parts(first, 'REC_FIXED').map(el => el.tag), ['h2', 'p']);
  const [, input, button, status] = parts(first, 'REC_SAME');
  const value = rules.saved_text.saved_value;
  input.value = value;
  input.oninput();
  assert.match(status.textContent, /not saved/);
  await button.onclick();
  assert.equal(status.textContent, 'Draft saved');
  await state.checkStores([{ ...allowed.save.writes[0], value }]);

  const second = await pageHarness(state);
  const [, restored, retry, feedback] = parts(second, 'REC_SAME');
  assert.equal(restored.value, rules.saved_text.visible_text);
  assert.equal(restored.children.length, rules.saved_text.elements_made_from_it);
  second.expire();
  restored.value = 'Another draft';
  await retry.onclick();
  assert.match(feedback.textContent, /not saved/);
  assert.equal(retry.disabled, false);
  await state.checkStores([]);
});


test('Worker entry only exposes a fetch handler', () => {
  assert.deepEqual(Object.keys(entry), ['default']);
  assert.equal(typeof entry.default.fetch, 'function');
});

test('a redirect from the key service never authorizes a request', async t => {
  const state = setup(t);
  fetch.mock.mockImplementationOnce(async (_url, options) => {
    assert.equal(options.redirect, 'manual');
    return Response.redirect('https://elsewhere.example.test/', 302);
  });
  await check(state, { ...base, action: 'read' }, { answer: 'DENY' }, { path: '/' });
  assert.equal(fetch.mock.callCount(), 1);
});
