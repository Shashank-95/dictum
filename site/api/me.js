// Tells the download page whether someone is signed in.
import { currentUser } from '../lib/session.js';

export async function GET(request) {
  const user = await currentUser(request);
  const body = user ? { signedIn: true, name: user.name, email: user.email, picture: user.picture } : { signedIn: false };
  return new Response(JSON.stringify(body), {
    headers: { 'Content-Type': 'application/json', 'Cache-Control': 'private, no-store' },
  });
}
