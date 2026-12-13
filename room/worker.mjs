import { authorize } from './access.mjs';
import { page, policy, script, styles } from './page.mjs';

export const MAX_BODY_BYTES = 8192;
const json = 'application/json; charset=utf-8';

function reply(status, body, type = json) {
  return new Response(type === json ? JSON.stringify(body) : body, {
    status,
    headers: {
      'Content-Type': type,
      'Cache-Control': 'private, no-store',
      'Content-Security-Policy': policy,
      'Referrer-Policy': 'no-referrer',
      'Cross-Origin-Resource-Policy': 'same-origin',
      'Cross-Origin-Opener-Policy': 'same-origin',
      'X-Content-Type-Options': 'nosniff',
      'X-Frame-Options': 'DENY',
    },
  });
}

const deny = () => reply(403, { error: 'Access denied. Draft not saved.' });
const missing = () => reply(404, { error: 'Record unavailable. Draft not saved.' });
const refused = (status = 400) => reply(status, { error: 'Request refused. Draft not saved.' });

async function draftValue(request, origin) {
  const headers = request.headers;
  if (headers.get('Origin') !== origin || headers.get('Sec-Fetch-Site') !== 'same-origin' ||
      headers.has('Content-Encoding') ||
      !/^application\/json(?:\s*;\s*charset=utf-8)?$/i.test(headers.get('Content-Type') ?? '')) return null;
  const length = headers.get('Content-Length');
  if (length !== null && (!/^\d+$/.test(length) || Number(length) > MAX_BODY_BYTES)) return null;

  const reader = request.body?.getReader();
  if (!reader) return null;
  const bytes = new Uint8Array(MAX_BODY_BYTES);
  let used = 0;
  for (;;) {
    const chunk = await reader.read();
    if (chunk.done) break;
    if (used + chunk.value.byteLength > bytes.length) {
      await reader.cancel();
      return null;
    }
    bytes.set(chunk.value, used);
    used += chunk.value.byteLength;
  }
  if (length !== null && Number(length) !== used) return null;
  const text = new TextDecoder('utf-8', { fatal: true }).decode(bytes.subarray(0, used));
  // JSON.parse alone would silently collapse repeated fields. Require exactly
  // one string pair, including on the wire, then let JSON.parse decode escapes.
  if (!/^\s*\{\s*"(?:[^"\\]|\\.)*"\s*:\s*"(?:[^"\\]|\\.)*"\s*\}\s*$/.test(text)) return null;
  const body = JSON.parse(text);
  if (!Object.hasOwn(body, 'value') || !body.value.isWellFormed() || body.value.includes('\0')) return null;
  return body.value;
}

async function rows(database, query, ...parameters) {
  const statement = database.prepare(query);
  const result = await (parameters.length ? statement.bind(...parameters) : statement).all();
  if (result.success !== true || !Array.isArray(result.results)) throw new Error('Read unavailable');
  return result.results;
}

function records(found) {
  return Object.fromEntries(found.map(row => [row.id, row.value]));
}

async function read(database, url) {
  if (url.pathname === '/api/search') {
    const params = url.searchParams;
    if (params.size !== 1 || !params.has('q')) return refused();
    const found = await rows(database,
      'SELECT id, value FROM records WHERE instr(value, ?) > 0 ORDER BY id', params.get('q'));
    return reply(200, { records: records(found), count: found.length });
  }
  if (url.search) return refused();
  switch (url.pathname) {
    case '/': return reply(200, page, 'text/html; charset=utf-8');
    case '/room.css': return reply(200, styles, 'text/css; charset=utf-8');
    case '/room.js': return reply(200, script, 'text/javascript; charset=utf-8');
    case '/api/count': {
      const [row] = await rows(database, 'SELECT count(*) AS total FROM records');
      return reply(200, { count: row.total });
    }
    case '/api/records': {
      const found = await rows(database, 'SELECT id, kind, value FROM records ORDER BY id');
      const drafts = found.filter(row => row.kind === 'draft').map(row => row.id);
      return reply(200, { records: records(found), drafts });
    }
  }
  if (!url.pathname.startsWith('/api/records/')) return refused();
  const id = recordId(url.pathname.slice('/api/records/'.length));
  if (!id) return missing();
  const found = await rows(database, 'SELECT id, value FROM records WHERE id = ?', id);
  return found.length ? reply(200, { records: records(found) }) : missing();
}

function recordId(segment) {
  try {
    const id = decodeURIComponent(segment);
    return /^[A-Za-z0-9_.:-]{1,128}$/.test(id) && id !== '.' && id !== '..' ? id : null;
  } catch {
    return null;
  }
}

async function save(request, url, { database, actor, expires }) {
  if (!url.pathname.startsWith('/api/drafts/') || url.search) return refused();
  const id = recordId(url.pathname.slice('/api/drafts/'.length));
  if (!id) return missing();
  let value;
  try {
    value = await draftValue(request, url.origin);
  } catch {
    return refused();
  }
  if (value === null) return refused();
  if (Date.now() / 1000 >= expires) return deny();

  // Authorization to change the record is part of the update itself. No
  // insert, promotion or change to an already published row is possible.
  const result = await database.prepare(
    "UPDATE records SET value = ?, actor = ? WHERE id = ? AND kind = 'draft' " +
    'AND EXISTS (SELECT 1 FROM room WHERE singleton = 1 AND origin = ?)'
  ).bind(value, actor, id, url.origin).run();
  if (result.success === true && result.meta?.changes === 1) return reply(200, { saved: true });
  if (result.success !== true || result.meta?.changes !== 0) return refused(503);
  const found = await rows(database, 'SELECT id FROM records WHERE id = ?', id);
  return found.length ? refused() : missing();
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    let session;
    try {
      session = await authorize(request, env, url.origin);
    } catch {
      return deny();
    }
    if (!session) return deny();

    try {
      const owners = await rows(session.database, 'SELECT origin FROM room');
      if (owners.length !== 1 || owners[0].origin !== url.origin) return deny();
      if (Date.now() / 1000 >= session.expires) return deny();
      if (request.method === 'GET') return await read(session.database, url);
      if (request.method === 'PUT') return await save(request, url, session);
      return refused();
    } catch {
      return refused(503);
    }
  },
};
