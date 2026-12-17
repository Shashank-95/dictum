// Sign-in session: a signed cookie, no database lookups on normal page loads.
import { SignJWT, jwtVerify } from 'jose';

const COOKIE = 'dictum_session';
const DAYS = 30;
const secret = () => new TextEncoder().encode(process.env.SESSION_SECRET);

export function cookies(request) {
  const out = {};
  for (const part of (request.headers.get('cookie') || '').split(';')) {
    const i = part.indexOf('=');
    if (i > 0) out[part.slice(0, i).trim()] = decodeURIComponent(part.slice(i + 1).trim());
  }
  return out;
}

export function origin(request) {
  const host = request.headers.get('x-forwarded-host') || request.headers.get('host');
  const proto = request.headers.get('x-forwarded-proto') || 'https';
  return `${proto}://${host}`;
}

export function setCookie(name, value, maxAge) {
  return `${name}=${encodeURIComponent(value)}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=${maxAge}`;
}

export async function startSession(user) {
  const token = await new SignJWT({ name: user.name, email: user.email, picture: user.picture })
    .setProtectedHeader({ alg: 'HS256' })
    .setSubject(user.sub)
    .setIssuedAt()
    .setExpirationTime(`${DAYS}d`)
    .sign(secret());
  return setCookie(COOKIE, token, DAYS * 86400);
}

export const endSession = () => setCookie(COOKIE, '', 0);

// The signed-in user, or null.
export async function currentUser(request) {
  const token = cookies(request)[COOKIE];
  if (!token || !process.env.SESSION_SECRET) return null;
  try {
    const { payload } = await jwtVerify(token, secret(), { algorithms: ['HS256'] });
    return { sub: payload.sub, name: payload.name, email: payload.email, picture: payload.picture };
  } catch {
    return null;
  }
}

export const redirect = (location, extraHeaders = []) => {
  const headers = new Headers({ Location: location, 'Cache-Control': 'no-store' });
  for (const [k, v] of extraHeaders) headers.append(k, v);
  return new Response(null, { status: 302, headers });
};
