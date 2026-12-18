// The installer, for signed-in people only: ?os=mac (default) or ?os=win.
// Installers are kept in private storage and streamed through this function,
// so there is no public link to pass around.
import { get } from '@vercel/blob';
import { currentUser, redirect } from '../lib/session.js';
import { recordDownload } from '../lib/users.js';
import { context, notify, when } from '../lib/notify.js';

const FILES = {
  mac: { path: 'releases/Dictum.dmg', name: 'Dictum.dmg', type: 'application/x-apple-diskimage' },
  win: { path: 'releases/Dictum-Setup.exe', name: 'Dictum-Setup.exe', type: 'application/vnd.microsoft.portable-executable' },
};

export async function GET(request) {
  const os = new URL(request.url).searchParams.get('os') === 'win' ? 'win' : 'mac';
  const user = await currentUser(request);
  if (!user) return redirect(`/download?os=${os}`);
  const item = FILES[os];

  try {
    await recordDownload(user, os);
  } catch (e) {
    console.error('could not store download record', e);
  }
  const { os: device, browser, place } = context(request);
  const label = os === 'win' ? 'Windows' : 'Mac';
  notify({
    kind: 'download',
    subject: `Dictum downloaded for ${label} by ${user.name || user.email}`,
    lines: [
      `${user.name || 'Someone'} (${user.email}) downloaded Dictum for ${label}.`,
      '',
      `Installer: ${item.name}`,
      `Downloaded on: ${device}, ${browser}`,
      `Location (approximate): ${place}`,
      `Time: ${when()}`,
    ],
  });

  // Fetch the installer last and hand its stream straight to the browser:
  // nothing else may touch the stream once it is open.
  const file = await get(item.path, { access: 'private' });
  if (!file || file.statusCode !== 200 || !file.stream) {
    return new Response('The installer is not available right now.', { status: 503 });
  }
  const headers = new Headers({
    'Content-Type': item.type,
    'Content-Disposition': `attachment; filename="${item.name}"`,
    'Cache-Control': 'private, no-store',
    'X-Content-Type-Options': 'nosniff',
  });
  if (file.blob.size) headers.set('Content-Length', String(file.blob.size));
  return new Response(file.stream, { headers });
}
