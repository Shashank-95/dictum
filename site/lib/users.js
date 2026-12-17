// One small private record per person who has signed in: users/<google id>.json
import { get, put } from '@vercel/blob';

const path = (sub) => `users/${sub.replace(/[^A-Za-z0-9_-]/g, '')}.json`;

async function read(sub) {
  try {
    const found = await get(path(sub), { access: 'private', useCache: false });
    if (!found || found.statusCode !== 200) return null;
    return JSON.parse(await new Response(found.stream).text());
  } catch {
    return null;
  }
}

const write = (record) =>
  put(path(record.sub), JSON.stringify(record, null, 2), {
    access: 'private', contentType: 'application/json', addRandomSuffix: false, allowOverwrite: true,
  });

export async function recordSignIn(user) {
  const now = new Date().toISOString();
  const old = (await read(user.sub)) || { firstSignIn: now, downloads: 0 };
  await write({ ...old, sub: user.sub, name: user.name, email: user.email, picture: user.picture, lastSignIn: now });
}

export async function recordDownload(user, os) {
  const now = new Date().toISOString();
  const old = (await read(user.sub)) || { sub: user.sub, name: user.name, email: user.email, firstSignIn: now, downloads: 0 };
  const byOs = { ...(old.downloadsByOs || {}), [os]: ((old.downloadsByOs || {})[os] || 0) + 1 };
  await write({ ...old, downloads: (old.downloads || 0) + 1, downloadsByOs: byOs, lastDownload: now, lastOs: os });
}
