// Dictum notifications. Paste into a Google Apps Script project owned by the
// site owner and deploy as a Web app (Execute as: Me, Who has access: Anyone).
// The website posts a subject and a few lines; this emails them to the owner.
// The deployment URL is the only secret and is kept in Vercel as NOTIFY_URL.
function doPost(e) {
  var d;
  try { d = JSON.parse(e.postData.contents); } catch (err) { return out('bad'); }
  var me = Session.getEffectiveUser().getEmail();
  var kind = d.kind === 'download' ? 'download' : 'visit';
  // Gmail allows about 100 emails a day from a script. Keep the last 20 for downloads.
  var left = MailApp.getRemainingDailyQuota();
  if (left < 1 || (kind === 'visit' && left <= 20)) return out('quota');
  // Your own visits while signed in are not worth an email.
  if (kind === 'visit' && d.email && String(d.email).toLowerCase() === me.toLowerCase()) return out('owner');
  var lines = (d.lines || []).slice(0, 20).map(function (l) { return clip(l, 300); });
  MailApp.sendEmail({ to: me, subject: clip(d.subject, 150) || 'Dictum', body: lines.join('\n'), name: 'Dictum site' });
  return out('sent');
}
function clip(s, n) { return String(s == null ? '' : s).replace(/[\r\n]+/g, ' ').slice(0, n); }
function out(s) { return ContentService.createTextOutput(s); }
