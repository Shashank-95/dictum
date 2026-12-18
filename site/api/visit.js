// One email per visit: the page sends this once per browser tab session.
import { currentUser } from '../lib/session.js';
import { context, isBot, notify, when } from '../lib/notify.js';

const SOURCES = [
  [/(^|\.)linkedin\.com$|(^|\.)lnkd\.in$/, 'LinkedIn'],
  [/(^|\.)google\.[a-z.]+$/, 'Google search'],
  [/(^|\.)bing\.com$/, 'Bing search'],
  [/(^|\.)duckduckgo\.com$/, 'DuckDuckGo search'],
  [/(^|\.)(t\.co|twitter\.com|x\.com)$/, 'X (Twitter)'],
  [/(^|\.)(facebook\.com|fb\.com|fb\.me)$/, 'Facebook'],
  [/(^|\.)instagram\.com$/, 'Instagram'],
  [/(^|\.)(whatsapp\.com|wa\.me)$/, 'WhatsApp'],
  [/(^|\.)reddit\.com$/, 'Reddit'],
  [/(^|\.)(youtube\.com|youtu\.be)$/, 'YouTube'],
  [/(^|\.)github\.com$/, 'GitHub'],
  [/(^|\.)(slack\.com|slack-redir\.net)$/, 'Slack'],
  [/(^|\.)(chatgpt\.com|openai\.com)$/, 'ChatGPT'],
  [/(^|\.)(claude\.ai|perplexity\.ai)$/, 'an AI assistant'],
];

const clip = (v, n) => String(v == null ? '' : v).replace(/[\r\n\t]+/g, ' ').trim().slice(0, n);

function source(ref, utm, ownHost) {
  if (utm.source) return `${clip(utm.source, 40)} (tagged link${utm.campaign ? `, campaign ${clip(utm.campaign, 40)}` : ''})`;
  let host = '';
  try { host = new URL(ref).hostname.toLowerCase(); } catch { /* no referrer */ }
  if (!host) return 'Direct (typed or bookmarked, or opened from an app such as WhatsApp or email that hides the source)';
  if (host === ownHost) return 'Inside the site (opened in a new tab)';
  for (const [re, name] of SOURCES) if (re.test(host)) return name;
  return host;
}

export async function POST(request) {
  if (isBot(request)) return new Response(null, { status: 204 });
  let body = {};
  try {
    const text = await request.text();
    if (text.length < 4000) body = JSON.parse(text);
  } catch { /* empty or bad body: still a visit */ }
  const utm = body.utm && typeof body.utm === 'object' ? body.utm : {};
  const ownHost = (request.headers.get('x-forwarded-host') || request.headers.get('host') || '').toLowerCase();
  const from = source(clip(body.ref, 500), utm, ownHost);
  const user = await currentUser(request);
  const { os, browser, place } = context(request);
  const page = clip(body.page, 80) || '/';

  notify({
    kind: 'visit',
    email: user ? user.email : '',
    subject: `Dictum: new visitor from ${from.split(' (')[0]} (${os}, ${place})`,
    lines: [
      `Someone opened ${page} on the Dictum site.`,
      '',
      `Came from: ${from}`,
      body.ref ? `Referring page: ${clip(body.ref, 200)}` : null,
      `Device: ${os}, ${browser}${body.screen ? `, screen ${clip(body.screen, 20)}` : ''}`,
      `Location (approximate): ${place}`,
      user ? `Signed in as: ${user.name} (${user.email})` : 'Not signed in',
      `Time: ${when()}`,
    ].filter((l) => l !== null),
  });
  return new Response(null, { status: 204, headers: { 'Cache-Control': 'no-store' } });
}
