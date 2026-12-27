// All routing information lives in the Worker bindings. A request can only
// address an origin that was explicitly configured for this program.
export function validOrigin(origin) {
  if (typeof origin !== 'string') return false;
  const url = new URL(origin);
  return url.protocol === 'https:' && url.origin === origin &&
    url.hostname.split('.').every(label => /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label));
}

function identifier(value) {
  return typeof value === 'string' && /^[A-Za-z0-9._:-]{1,256}$/.test(value);
}

function roomFor(env, origin) {
  if (!Array.isArray(env.ROOMS)) return null;
  const origins = new Set();
  const audiences = new Set();
  const stores = new Set();
  const databases = new Set();
  let selected;
  for (const config of env.ROOMS) {
    const { store, audience, members } = config;
    if (Object.keys(config).sort().join(',') !== 'audience,members,origin,store' ||
        !validOrigin(config.origin) || origins.has(config.origin) ||
        typeof audience !== 'string' || !/^[a-f0-9]{64}$/.test(audience) ||
        audiences.has(audience) ||
        !Array.isArray(members) || !members.length || !members.every(identifier) ||
        new Set(members).size !== members.length ||
        typeof store !== 'string' || !/^STORE_[A-Z0-9_]+$/.test(store) ||
        stores.has(store) || !Object.hasOwn(env, store)) return null;

    const database = env[store];
    if (typeof database?.prepare !== 'function' || databases.has(database)) return null;
    origins.add(config.origin);
    audiences.add(audience);
    stores.add(store);
    databases.add(database);
    if (config.origin === origin) selected = { database, audience, members };
  }
  return selected;
}

function bytes(segment) {
  if (!/^[A-Za-z0-9_-]+$/.test(segment)) throw new Error('Invalid encoding');
  const decoded = atob(segment.replaceAll('-', '+').replaceAll('_', '/'));
  return Uint8Array.from(decoded, c => c.charCodeAt(0));
}

function decode(segment) {
  return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes(segment)));
}

const rsa = { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' };

async function verify(token, issuer) {
  const parts = token.split('.');
  if (parts.length !== 3 || parts.some(part => !part)) return null;
  const [header, payload, signature] = parts;
  const { alg, kid, crit } = decode(header);
  if (alg !== 'RS256' || !identifier(kid) || crit !== undefined) return null;

  // Never follow a key location supplied by a visitor or a redirect.
  const response = await fetch(issuer + '/cdn-cgi/access/certs', { redirect: 'manual' });
  if (!response.ok) return null;
  const { keys } = await response.json();
  const matches = keys.filter(key => key.kid === kid);
  const key = matches[0];
  if (matches.length !== 1 || key.kty !== 'RSA' ||
      (key.alg !== undefined && key.alg !== alg) ||
      (key.use !== undefined && key.use !== 'sig')) return null;
  const verifier = await crypto.subtle.importKey('jwk', key, rsa, false, ['verify']);
  const input = new TextEncoder().encode(header + '.' + payload);
  if (!await crypto.subtle.verify(rsa, verifier, bytes(signature), input)) return null;
  return decode(payload);
}

export async function authorize(request, env, origin) {
  const issuer = env.ACCESS_ISSUER;
  const token = request.headers.get('Cf-Access-Jwt-Assertion');
  if (typeof issuer !== 'string' || !/^https:\/\/[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.cloudflareaccess\.com$/.test(issuer) ||
      !token || token.length > 16384) return null;
  const room = roomFor(env, origin);
  if (!room) return null;

  const claims = await verify(token, issuer);
  if (!claims || claims.iss !== issuer || !identifier(claims.sub) ||
      !room.members.includes(claims.sub)) return null;
  const audiences = Array.isArray(claims.aud) ? claims.aud : [claims.aud];
  if (!audiences.every(identifier) || !audiences.includes(room.audience)) return null;
  const now = Math.floor(Date.now() / 1000);
  if (!Number.isSafeInteger(claims.exp) || claims.exp <= now ||
      (claims.nbf !== undefined && (!Number.isSafeInteger(claims.nbf) || claims.nbf > now))) return null;

  return { database: room.database, actor: claims.sub, expires: claims.exp };
}
