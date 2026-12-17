// The installer, for signed-in people only. It is kept in private storage and
// streamed through this function, so there is no public link to pass around.
import { get } from '@vercel/blob';
import { currentUser, redirect } from '../lib/session.js';
import { recordDownload } from '../lib/users.js';

export async function GET(request) {
  const user = await currentUser(request);
  if (!user) return redirect('/download');

  try {
    await recordDownload(user);
  } catch (e) {
    console.error('could not store download record', e);
  }

  // Fetch the installer last and hand its stream straight to the browser:
  // nothing else may touch the stream once it is open.
  const file = await get('releases/Dictum.dmg', { access: 'private' });
  if (!file || file.statusCode !== 200 || !file.stream) {
    return new Response('The installer is not available right now.', { status: 503 });
  }
  const headers = new Headers({
    'Content-Type': 'application/x-apple-diskimage',
    'Content-Disposition': 'attachment; filename="Dictum.dmg"',
    'Cache-Control': 'private, no-store',
    'X-Content-Type-Options': 'nosniff',
  });
  if (file.blob.size) headers.set('Content-Length', String(file.blob.size));
  return new Response(file.stream, { headers });
}
