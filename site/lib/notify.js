// Emails the site owner about visits and downloads.
// NOTIFY_URL is a private Google Apps Script web app (notify/apps-script.gs)
// that sends the email from the owner's own Gmail. Its long URL is the only
// secret: it lives in a Vercel environment variable and nowhere else.
import { waitUntil } from '@vercel/functions';

const BOTS = /bot|crawl|spider|slurp|preview|facebookexternalhit|embedly|quora link|whatsapp|telegram|discord|vercel|headless|lighthouse|pingdom|monitor|curl|wget|python|node-fetch|go-http/i;

export const isBot = (request) => BOTS.test(request.headers.get('user-agent') || '');

function device(ua) {
  const os = /Windows NT/.test(ua) ? 'Windows'
    : /iPhone/.test(ua) ? 'iPhone'
    : /iPad/.test(ua) ? 'iPad'
    : /Android/.test(ua) ? 'Android'
    : /Mac OS X|Macintosh/.test(ua) ? 'Mac'
    : /CrOS/.test(ua) ? 'ChromeOS'
    : /Linux/.test(ua) ? 'Linux' : 'Unknown device';
  const browser = /Edg\//.test(ua) ? 'Edge'
    : /OPR\//.test(ua) ? 'Opera'
    : /Firefox\//.test(ua) ? 'Firefox'
    : /Chrome\//.test(ua) ? 'Chrome'
    : /Safari\//.test(ua) ? 'Safari' : 'another browser';
  return { os, browser };
}

function place(request) {
  const h = (k) => {
    const v = request.headers.get(k);
    try { return v ? decodeURIComponent(v) : ''; } catch { return v || ''; }
  };
  return [h('x-vercel-ip-city'), h('x-vercel-ip-country-region'), h('x-vercel-ip-country')].filter(Boolean).join(', ') || 'Unknown';
}

// Who, where and on what: shared by both emails.
export function context(request) {
  const { os, browser } = device(request.headers.get('user-agent') || '');
  return { os, browser, place: place(request) };
}

export const when = () =>
  new Date().toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short' }) + ' IST';

// Sends in the background so the visitor never waits on it.
export function notify(message) {
  const url = process.env.NOTIFY_URL;
  if (!url) return;
  waitUntil(
    fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(message),
      signal: AbortSignal.timeout(10000),
    }).then((r) => { if (!r.ok) console.error('notify: status', r.status); })
      .catch((e) => console.error('notify failed:', e && e.message)),
  );
}
