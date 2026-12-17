// Step 1 of Google sign-in: send the browser to Google.
import { origin, redirect, setCookie } from '../../lib/session.js';

export function GET(request) {
  const state = crypto.randomUUID();
  const url = new URL('https://accounts.google.com/o/oauth2/v2/auth');
  url.search = new URLSearchParams({
    client_id: process.env.GOOGLE_CLIENT_ID,
    redirect_uri: `${origin(request)}/api/auth/callback`,
    response_type: 'code',
    scope: 'openid email profile',
    state,
    prompt: 'select_account',
  }).toString();
  return redirect(url.toString(), [['Set-Cookie', setCookie('dictum_state', state, 600)]]);
}
