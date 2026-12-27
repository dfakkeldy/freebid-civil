import { authorize, validOrigin } from './access.mjs';
import { page, policy, script, styles } from './page.mjs';
import { actions, checkSave, readPart, readProjects, savePart, searchRoom } from './parts.mjs';
import { projectPage, projectScript, projectStyles } from './projects.mjs';

const MAX_BODY_BYTES = 8192;
// Room for 4,000 characters of any alphabet. Only the comment address has it.
const MAX_COMMENT_BYTES = 32768;
const json = 'application/json; charset=utf-8';

function reply(status, body, type = json) {
  return new Response(type === json ? JSON.stringify(body) : body, {
    status,
    headers: {
      'Content-Type': type,
      'Cache-Control': 'private, no-store',
      'Content-Security-Policy': policy,
      'Referrer-Policy': 'same-origin',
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
// One answer for every address while the store is missing any of its change.
const unavailable = () => reply(503, { error: 'This room is not available now. Draft not saved.' });
const partRefused = (status, why) => reply(status, { saved: false, error: why ?? 'Request refused. Not saved.' });

// The addresses for parts, split after /api/. Null for every other address.
function partPath({ pathname }) {
  if (!/^\/api\/(?:parts|comments)(?:\/|$)/.test(pathname)) return null;
  const [kind, ...ids] = pathname.slice('/api/'.length).split('/');
  return [kind, ...ids.map(recordId)];
}

// The exact text of a save from this room's own page, or null.
async function bodyText(request, origin, limit) {
  const headers = request.headers;
  if (headers.get('Origin') !== origin || headers.get('Sec-Fetch-Site') !== 'same-origin' ||
      headers.has('Content-Encoding') ||
      !/^application\/json(?:\s*;\s*charset=utf-8)?$/i.test(headers.get('Content-Type') ?? '')) return null;
  const length = headers.get('Content-Length');
  if (length !== null && (!/^\d+$/.test(length) || Number(length) > limit)) return null;

  const reader = request.body?.getReader();
  if (!reader) return null;
  const bytes = new Uint8Array(limit);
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
  return new TextDecoder('utf-8', { fatal: true }).decode(bytes.subarray(0, used));
}

async function draftValue(request, origin) {
  const text = await bodyText(request, origin, MAX_BODY_BYTES);
  if (text === null) return null;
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

function guideFor(env, origin) {
  const allowed = env.PROJECT_GUIDE_ORIGINS;
  return Array.isArray(allowed) && allowed.includes(origin) ? env.PROJECT_GUIDE : null;
}

// A guide can select source numbers only. It gets no cookies, credentials,
// draft text or other projects, and cannot supply new words or links.
async function askProject(request, url, session, guide, key) {
  if (url.search) return refused();
  let question;
  try {
    question = JSON.parse(await bodyText(request, url.origin, MAX_BODY_BYTES));
  } catch {
    return refused();
  }
  if (typeof question !== 'string' || !question.trim() || question.length > 500 ||
      !question.isWellFormed() || question.includes('\0')) return refused();
  const find = async () => (await readProjects(session.database)).find(p => p.key === key);
  const project = await find();
  if (Date.now() / 1000 >= session.expires) return deny();
  if (!project) return missing();
  let matches = null;
  if (guide && project.sources.length) {
    try {
      const response = await guide.fetch('https://guide.internal/select', {
        method: 'POST', redirect: 'manual', signal: AbortSignal.timeout(8000),
        headers: { 'Content-Type': json },
        body: JSON.stringify({ question, title: project.title, sources: project.sources }),
      });
      const selected = response.ok && await response.json();
      if (Array.isArray(selected) && selected.length <= 3 && selected.every(i =>
        Number.isInteger(i) && i >= 0 && i < project.sources.length)) matches = [...new Set(selected)];
    } catch {
      // Local matching remains available if the guide is offline.
    }
    const latest = await find();
    if (Date.now() / 1000 >= session.expires) return deny();
    if (!latest) return missing();
    if (JSON.stringify(project) !== JSON.stringify(latest)) return reply(409, { error: 'Project changed.' });
  }
  return reply(200, { project, matches });
}

// Only trusted, explicitly configured HTTPS destinations are offered.
function bridgeLinks(config) {
  const links = {};
  for (const key of ['film', 'model', 'comparison', 'evidence', 'timing', 'forces', 'steel']) {
    const address = config?.[key];
    if (typeof address !== 'string' || !URL.canParse(address)) continue;
    const url = new URL(address);
    if (url.protocol === 'https:' && !url.username && !url.password) links[key] = url.href;
  }
  return links;
}

// Preview files live on a dedicated host, never on a review room. A
// malformed binding leaves the text introduction and review routes intact.
function mediaFor(env, origin) {
  const host = env.PORTAL_MEDIA?.[origin];
  if (typeof host !== 'string' || !URL.canParse(host) || !validOrigin(host) ||
      env.ROOMS.some(room => room.origin === host)) return null;
  return host;
}

function introductionPage(media) {
  const response = reply(200, projectPage, 'text/html; charset=utf-8');
  if (media) {
    response.headers.set('Content-Security-Policy', policy +
      '; media-src ' + media + '; img-src ' + media + '; frame-src ' + media + '/model.html');
  }
  return response;
}

async function read({ database, actor }, url, env) {
  if (url.pathname === '/api/search') {
    const params = url.searchParams;
    if (params.size !== 1 || !params.has('q')) return refused();
    const { found, ...parts } = await searchRoom(database, actor, params.get('q'));
    return reply(200, { records: records(found), ...parts, count: found.length });
  }
  const path = partPath(url);
  if (path) {
    if (url.search || Object.hasOwn(actions, path[2]) && path[2] !== 'comments') return partRefused(400);
    const found = path.includes(null) ? null : await readPart(database, actor, path);
    return found ? reply(200, found) : missing();
  }
  if (url.search) return refused();
  switch (url.pathname) {
    case '/projects': return introductionPage(mediaFor(env, url.origin));
    case '/projects.js': return reply(200, projectScript, 'text/javascript; charset=utf-8');
    case '/projects.css': return reply(200, projectStyles, 'text/css; charset=utf-8');
    case '/api/projects': return reply(200, {
      projects: await readProjects(database), guide: !!guideFor(env, url.origin),
      links: bridgeLinks(env.BRIDGE_LINKS?.[url.origin]), media: mediaFor(env, url.origin),
    });
    case '/': return reply(200, page, 'text/html; charset=utf-8');
    case '/room.css': return reply(200, styles, 'text/css; charset=utf-8');
    case '/room.js': return reply(200, script, 'text/javascript; charset=utf-8');
    case '/api/count': {
      const [row] = await rows(database, 'SELECT count(*) AS total FROM shown_records');
      return reply(200, { count: row.total });
    }
    case '/api/records': {
      const found = await rows(database, 'SELECT id, kind, value FROM shown_records ORDER BY id');
      const drafts = found.filter(row => row.kind === 'draft').map(row => row.id);
      const part_rows = found.filter(row => row.kind === 'part').map(row => row.id);
      return reply(200, { records: records(found), drafts, part_rows });
    }
  }
  if (!url.pathname.startsWith('/api/records/')) return refused();
  const id = recordId(url.pathname.slice('/api/records/'.length));
  if (!id) return missing();
  const found = await rows(database, 'SELECT id, value FROM shown_records WHERE id = ?', id);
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
  const found = await rows(database, 'SELECT id FROM shown_records WHERE id = ?', id);
  return found.length ? refused() : missing();
}

async function saveInPart(request, url, path, { database, actor, expires }) {
  const [kind, part, name, ...rest] = path;
  if (kind !== 'parts' || url.search || rest.length || !Object.hasOwn(actions, name ?? '')) return partRefused(400);
  const action = actions[name];
  let body = null;
  try {
    const text = await bodyText(request, url.origin, action === 'comment' ? MAX_COMMENT_BYTES : MAX_BODY_BYTES);
    if (text !== null) body = checkSave(action, text);
  } catch {
    body = null;
  }
  if (!body) return partRefused(400);
  if (Date.now() / 1000 >= expires) return deny();
  const result = part && await savePart(database, { ...body, actor, action, part, origin: url.origin });
  if (!result) return missing();
  if (result.saved) return reply(200, { saved: true, ...result.saved });
  return result.refused ? partRefused(409, result.refused) : partRefused(400);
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

    // The store must hold this room and the whole of change 2. The view
    // schema_number is the last thing that change makes.
    let owners;
    try {
      owners = await rows(session.database, 'SELECT origin, (SELECT number FROM schema_number) AS number FROM room');
    } catch {
      return unavailable();
    }
    if (owners.length !== 1 || owners[0].origin !== url.origin) return deny();
    if (owners[0].number !== 2) return unavailable();

    try {
      if (Date.now() / 1000 >= session.expires) return deny();
      if (request.method === 'GET') return await read(session, url, env);
      const question = /^\/api\/projects\/([a-z0-9-]+)\/ask$/.exec(url.pathname);
      if (question && request.method === 'POST') {
        return await askProject(request, url, session, guideFor(env, url.origin), question[1]);
      }
      const path = partPath(url);
      if (path) return request.method === 'POST' ? await saveInPart(request, url, path, session) : partRefused(400);
      if (request.method === 'PUT') return await save(request, url, session);
      return refused();
    } catch {
      return partPath(url) ? partRefused(503) : refused(503);
    }
  },
};
