// Step 2 of Google sign-in: Google sends the browser back here with a code.
import { createRemoteJWKSet, jwtVerify } from 'jose';
import { cookies, origin, redirect, setCookie, startSession } from '../../lib/session.js';
import { recordSignIn } from '../../lib/users.js';

const googleKeys = createRemoteJWKSet(new URL('https://www.googleapis.com/oauth2/v3/certs'));
const failed = () => redirect('/download?error=signin', [['Set-Cookie', setCookie('dictum_state', '', 0)]]);

export async function GET(request) {
  const params = new URL(request.url).searchParams;
  const code = params.get('code');
  const state = params.get('state');
  if (!code || !state || state !== cookies(request).dictum_state) return failed();

  try {
    const reply = await fetch('https://oauth2.googleapis.com/token', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({
        code,
        client_id: process.env.GOOGLE_CLIENT_ID,
        client_secret: process.env.GOOGLE_CLIENT_SECRET,
        redirect_uri: `${origin(request)}/api/auth/callback`,
        grant_type: 'authorization_code',
      }),
    });
    const tokens = await reply.json();
    if (!reply.ok || !tokens.id_token) return failed();

    const { payload } = await jwtVerify(tokens.id_token, googleKeys, {
      issuer: ['https://accounts.google.com', 'accounts.google.com'],
      audience: process.env.GOOGLE_CLIENT_ID,
    });
    if (!payload.email || payload.email_verified === false) return failed();

    const user = { sub: payload.sub, name: payload.name || '', email: payload.email, picture: payload.picture || '' };
    try {
      await recordSignIn(user);
    } catch (e) {
      console.error('could not store sign-in record', e);
    }
    return redirect('/download', [
      ['Set-Cookie', await startSession(user)],
      ['Set-Cookie', setCookie('dictum_state', '', 0)],
    ]);
  } catch (e) {
    console.error('sign-in failed', e);
    return failed();
  }
}
