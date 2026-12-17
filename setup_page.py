"""
The setup window's page, shared by the Mac and Windows apps.

One page, two wordings: the Mac has five steps (Microphone, Accessibility,
Groq, Deepgram, Try it); Windows needs no Accessibility permission and has
four. build(platform) returns the finished HTML; STEPS gives each step's index
so the host can open the window at the right place.

The page talks to its host through send() (WKWebView on the Mac, WebView2 on
Windows) and is updated by the host calling dictum.update({...}).
"""

import json

STEPS = {
    "mac": {"mic": 0, "ax": 1, "groq": 2, "deepgram": 3, "try": 4},
    "win": {"mic": 0, "groq": 1, "deepgram": 2, "try": 3},
}

_WORDS = {
    "mac": {
        "__MIC_LEAD__": "Dictum listens only while you hold the key. Your voice goes from this Mac "
                        "straight to the speech service, under your own account. Nothing passes through us.",
        "__SAFE__": "Kept in your Mac's Keychain. Only ever sent to",
        "__KEY_NAME__": "left Option",
        "__KEY_SHORT__": "Option",
        "__KBD_HOLD__": "&#8997; Left Option",
        "__KBD_TAP__": "&#8997;",
        "__MIC_BTN__": "Allow microphone",
        "__MIC_SETTINGS__": "Open System Settings",
        "__MIC_WAIT__": "'Waiting for macOS. Choose Allow when it asks'",
        "__MIC_BLOCKED__": "'macOS is not letting Dictum hear the microphone'",
        "__STORE_FAIL__": "'macOS blocked the Keychain. Try again and choose Allow if asked.'",
        "__TRY_NOTE__": "Dictum lives in the <b>menu bar</b> at the top of your screen. Click its icon for "
                        "your history, dictionary and settings.",
    },
    "win": {
        "__MIC_LEAD__": "Dictum listens only while you hold the key. Your voice goes from this PC "
                        "straight to the speech service, under your own account. Nothing passes through us.",
        "__SAFE__": "Kept in Windows Credential Manager on this PC. Only ever sent to",
        "__KEY_NAME__": "left Alt",
        "__KEY_SHORT__": "Alt",
        "__KBD_HOLD__": "Left Alt",
        "__KBD_TAP__": "Alt",
        "__MIC_BTN__": "Check microphone",
        "__MIC_SETTINGS__": "Open microphone settings",
        "__MIC_WAIT__": "'Listening for your microphone. Say something'",
        "__MIC_BLOCKED__": "'Windows is blocking the microphone. Turn on Let desktop apps access your microphone'",
        "__STORE_FAIL__": "'Windows could not save the key. Try again.'",
        "__TRY_NOTE__": "Dictum lives in the <b>system tray</b> next to the clock. If you cannot see it, "
                        "click the <b>^</b> arrow there. Right-click the icon for your history, dictionary and settings.",
    },
}


def build(platform):
    steps = STEPS[platform]
    page = _PAGE
    if "ax" not in steps:
        for start, end in (("<!--AX-->", "<!--/AX-->"), ("/*AX*/", "/*/AX*/")):
            a, b = page.index(start), page.index(end) + len(end)
            page = page[:a] + page[b:]
    for mark in ("<!--AX-->", "<!--/AX-->", "/*AX*/", "/*/AX*/"):
        page = page.replace(mark, "")
    total = len(steps)
    for mark, name in (("MIC", "mic"), ("AX", "ax"), ("GROQ", "groq"), ("DG", "deepgram"), ("TRY", "try")):
        if name in steps:
            page = page.replace(f"__S_{mark}__", str(steps[name]))
            page = page.replace(f"__N_{mark}__", f"{steps[name] + 1} of {total}")
    page = page.replace("__RAIL__", "<i></i>" * total)
    page = page.replace("__STEPS__", json.dumps(steps))
    for mark, text in _WORDS[platform].items():
        page = page.replace(mark, text)
    assert "__" not in page, "a marker was left unfilled"
    return page


_PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<style>
:root{--bg:#f6f4ef;--panel:#ffffff;--line:rgba(20,19,17,.11);--text:#141311;--dim:#5e5b54;
--faint:#9a968c;--accent:#e8452c;--ok:#2f9e5b;--warn:#d98a12;--ease:cubic-bezier(.2,.8,.2,1)}
*{box-sizing:border-box;margin:0}
html,body{height:100%;background:var(--bg);color:var(--text);
font:15px/1.5 -apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI Variable Text","Segoe UI",sans-serif;-webkit-font-smoothing:antialiased;
-webkit-user-select:none;cursor:default;overflow:hidden}
main{height:100%;display:flex;flex-direction:column;padding:54px 52px 30px}
.rail{display:flex;gap:6px;margin-bottom:34px;flex:none}
.rail i{height:2px;flex:1;background:var(--line);border-radius:2px;overflow:hidden;position:relative}
.rail i::after{content:"";position:absolute;inset:0;background:var(--text);transform:scaleX(0);
transform-origin:left;transition:transform .45s var(--ease)}
.rail i.on::after{transform:scaleX(1)}
.eyebrow{font-size:11.5px;letter-spacing:.14em;text-transform:uppercase;color:var(--faint);margin-bottom:12px;display:flex;gap:10px;align-items:center}
.eyebrow .tag{letter-spacing:.08em;border:1px solid var(--line);border-radius:999px;padding:2px 8px;font-size:10.5px}
h1{font:400 36px/1.08 ui-serif,"New York",Georgia,serif;letter-spacing:-.015em;margin-bottom:12px}
p.lead{color:var(--dim);font-size:15px;max-width:480px}
section{display:none;flex:1;flex-direction:column;min-height:0;animation:in .4s var(--ease)}
section>h1,section>.eyebrow,section>.lead{flex:none}
section.on{display:flex}
@keyframes in{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
.body{margin-top:24px;flex:1;min-height:0;overflow-y:auto;overflow-x:hidden;margin-right:-8px;padding-right:8px}
.foot{display:flex;align-items:center;gap:12px;flex:none;padding-top:16px}
.foot .spacer{flex:1}
button{font:inherit;border:0;border-radius:999px;padding:11px 22px;cursor:default;
transition:background .15s,opacity .15s,transform .1s}
button:active{transform:scale(.98)}
.primary{background:var(--text);color:#f6f4ef;font-weight:600}
.primary:disabled{opacity:.28}
.ghost{background:transparent;color:var(--dim);padding:11px 6px}
.ghost:hover{color:var(--text)}
.quiet{background:rgba(20,19,17,.07);color:var(--text)}
.quiet:hover{background:rgba(20,19,17,.11)}
.status{display:flex;align-items:center;gap:10px;font-size:14px;color:var(--dim);min-height:24px;margin-top:22px}
.dot{width:7px;height:7px;border-radius:50%;background:var(--faint);flex:none}
.status.ok{color:var(--text)} .status.ok .dot{background:var(--ok)}
.status.wait .dot{background:var(--warn);animation:pulse 1.2s ease-in-out infinite}
.status.bad{color:var(--accent)} .status.bad .dot{background:var(--accent)}
@keyframes pulse{50%{opacity:.3}}
ol.steps{list-style:none;counter-reset:n;display:grid;gap:12px;color:var(--dim);font-size:14.5px}
ol.steps li{counter-increment:n;display:flex;gap:14px}
ol.steps li::before{content:counter(n);color:var(--faint);font-variant-numeric:tabular-nums;width:10px}
ol.steps b{color:var(--text);font-weight:500}

/* key walkthrough */
.how{display:grid;gap:8px}
.how .row{display:grid;grid-template-columns:26px 1fr 176px;gap:14px;align-items:center;background:var(--panel);
  border:1px solid var(--line);border-radius:14px;padding:9px 9px 9px 14px;transition:opacity .4s var(--ease)}
.how .n{width:24px;height:24px;border-radius:50%;border:1px solid var(--line);display:grid;place-items:center;font-size:12px;color:var(--dim);font-variant-numeric:tabular-nums}
.how h3{font-size:14.5px;font-weight:600;margin-bottom:1px}
.how p{font-size:13px;color:var(--dim);line-height:1.45}
.how p b{color:var(--text);font-weight:500}
.pic{height:54px;border-radius:10px;background:#f3f0e9;display:grid;place-items:center;position:relative;overflow:hidden}
.pic .btn{font:500 11.5px -apple-system,"Segoe UI Variable Text","Segoe UI",sans-serif;border-radius:7px;padding:6px 10px;display:inline-flex;align-items:center;gap:6px;white-space:nowrap}
.pic .g{background:#fff;border:1px solid rgba(20,19,17,.16);color:#1f1f1f}
.pic .g svg{width:13px;height:13px}
.pic .dk{background:#1d1c1a;color:#f3f1ec}
.pic .stack{display:grid;gap:5px;justify-items:center}
.pic .field{font:11px -apple-system,"Segoe UI Variable Text","Segoe UI",sans-serif;background:#fff;border:1px solid rgba(20,19,17,.16);border-radius:6px;padding:4px 9px;width:120px;color:var(--text)}
.pic .keyline{display:flex;align-items:center;gap:8px;font:11.5px ui-monospace,Menlo,Consolas,monospace;background:#fff;border:1px solid rgba(20,19,17,.16);border-radius:7px;padding:6px 8px 6px 10px;color:var(--text)}
.pic .copy{width:22px;height:22px;border-radius:6px;background:var(--accent);display:grid;place-items:center;color:#fff;animation:tap 2.4s ease-in-out infinite}
.pic .copy svg{width:12px;height:12px}
@keyframes tap{0%,70%,100%{transform:scale(1);box-shadow:0 0 0 0 rgba(232,69,44,.4)}80%{transform:scale(.9);box-shadow:0 0 0 6px rgba(232,69,44,0)}}
.pic .cursor{position:absolute;width:12px;height:16px;right:30px;bottom:6px;animation:point 2.4s ease-in-out infinite}
@keyframes point{0%,60%{transform:translate(14px,10px);opacity:0}70%,90%{transform:none;opacity:1}100%{opacity:0}}
.pic .menu{display:grid;gap:3px;font:11px -apple-system,"Segoe UI Variable Text","Segoe UI",sans-serif;justify-items:start;padding-left:2px}
.pic .menu span{color:var(--faint)} .pic .menu span.sel{color:var(--text);font-weight:600;background:#fff;border-radius:5px;padding:1px 7px;border:1px solid rgba(20,19,17,.12)}
.catch{margin-top:14px;border-radius:14px;border:1.5px dashed rgba(20,19,17,.18);padding:12px 16px;display:flex;align-items:center;gap:14px;min-height:66px;
  transition:all .4s var(--ease)}
.catch .ring{width:30px;height:30px;border-radius:50%;flex:none;display:grid;place-items:center;background:rgba(20,19,17,.05);position:relative}
.catch .ring::after{content:"";position:absolute;inset:-4px;border-radius:50%;border:1.5px solid var(--warn);opacity:.0;animation:listen 2s ease-out infinite}
@keyframes listen{0%{transform:scale(.7);opacity:.7}100%{transform:scale(1.25);opacity:0}}
.catch .ring svg{width:15px;height:15px;color:var(--dim)}
.catch .msg{flex:1;font-size:14px;color:var(--dim)}
.catch .msg b{color:var(--text);font-weight:600;display:block;font-size:14.5px}
.catch.checking{border-style:solid;border-color:rgba(217,138,18,.5)}
.catch.ok{border-style:solid;border-color:rgba(47,158,91,.55);background:rgba(47,158,91,.06)}
.catch.ok .ring{background:var(--ok)} .catch.ok .ring::after{display:none} .catch.ok .ring svg{color:#fff}
.catch.bad{border-style:solid;border-color:rgba(232,69,44,.5);background:rgba(232,69,44,.05)}
.catch.bad .ring::after{display:none}
.under{display:flex;align-items:center;gap:12px;margin-top:10px}
.under .safe{margin-top:0;flex:1}
.swap{font-size:12.5px;color:var(--dim);border-bottom:1px solid var(--line2);cursor:pointer;white-space:nowrap}
.swap:hover{color:var(--text)}
.manual{display:none;gap:8px;margin-top:10px}
.manual.on+.under{display:none}
.manual.on{display:flex}
input{flex:1;min-width:0;font:13px ui-monospace,"SF Mono",Menlo,Consolas,monospace;color:var(--text);
background:#fff;border:1px solid var(--line);border-radius:10px;padding:10px 12px;outline:0;-webkit-user-select:text}
input:focus{border-color:rgba(20,19,17,.4)}
input::placeholder{color:var(--faint);font-family:-apple-system,"Segoe UI Variable Text","Segoe UI",sans-serif}
.safe{display:flex;gap:8px;align-items:center;font-size:12.5px;color:var(--faint);margin-top:12px}
.safe svg{width:11px;height:13px;flex:none}
textarea{width:100%;height:150px;resize:none;font:16px/1.55 -apple-system,"Segoe UI Variable Text","Segoe UI",sans-serif;color:var(--text);
background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px 18px;outline:0;-webkit-user-select:text}
textarea:focus{border-color:rgba(20,19,17,.4)}
textarea::placeholder{color:var(--faint)}
.keys{display:grid;grid-template-columns:auto 1fr;gap:10px 18px;margin-top:22px;font-size:14px;color:var(--dim)}
.keys kbd{justify-self:start}
/* short screens (common Windows laptops): the same layout, tighter */
@media (max-height:720px){
  main{padding:34px 44px 22px}
  .rail{margin-bottom:22px}
  .eyebrow{margin-bottom:8px}
  h1{font-size:29px;margin-bottom:8px}
  p.lead{font-size:14px;line-height:1.45}
  .body{margin-top:16px}
  .how{gap:6px}
  .how .row{padding:6px 8px 6px 12px}
  .how p{font-size:12.5px}
  .pic{height:46px}
  .catch{margin-top:10px;min-height:56px;padding:9px 14px}
  .under{margin-top:7px}
  .foot{padding-top:10px}
  textarea{height:110px}
  .keys{margin-top:14px;gap:8px 16px}
  .tnote{margin-top:14px}
}
.tnote{margin-top:22px;font-size:13.5px;color:var(--dim)}
.tnote b{color:var(--text);font-weight:500}
kbd{font:12.5px -apple-system,"Segoe UI Variable Text","Segoe UI",sans-serif;color:var(--text);border:1px solid var(--line);border-radius:7px;
padding:3px 9px;background:var(--panel);white-space:nowrap}
</style></head><body><main>
<div class="rail">__RAIL__</div>

<section data-step="__S_MIC__">
  <div class="eyebrow">Step __N_MIC__ - Microphone</div>
  <h1>Let Dictum hear you.</h1>
  <p class="lead">__MIC_LEAD__</p>
  <div class="body">
    <div class="status" id="mic-status"><span class="dot"></span><span>Not allowed yet</span></div>
  </div>
  <div class="foot">
    <button class="quiet" id="mic-btn" onclick="askMic()">__MIC_BTN__</button>
    <button class="ghost" id="mic-settings" style="display:none" onclick="send('open',{what:'mic_settings'})">__MIC_SETTINGS__</button>
    <span class="spacer"></span>
    <button class="primary" id="next0" disabled onclick="go(STEPS.mic + 1)">Continue</button>
  </div>
</section>

<!--AX--><section data-step="__S_AX__">
  <div class="eyebrow">Step __N_AX__ - Accessibility</div>
  <h1>Let Dictum type for you.</h1>
  <p class="lead">macOS calls this Accessibility. It is what lets Dictum notice the Option key in any app and put the text where your cursor is.</p>
  <div class="body">
    <ol class="steps">
      <li><span>Click <b>Open System Settings</b> below.</span></li>
      <li><span>Find <b>Dictum</b> in the list and switch it on.</span></li>
      <li><span>Come back here. This step ticks itself.</span></li>
    </ol>
    <div class="status" id="ax-status"><span class="dot"></span><span>Not switched on yet</span></div>
  </div>
  <div class="foot">
    <button class="ghost" onclick="go(STEPS.mic)">Back</button>
    <button class="quiet" id="ax-btn" onclick="askAx()">Open System Settings</button>
    <span class="spacer"></span>
    <button class="primary" id="next1" disabled onclick="go(STEPS.groq)">Continue</button>
  </div>
</section><!--/AX-->

<section data-step="__S_GROQ__" data-service="groq">
  <div class="eyebrow">Step __N_GROQ__ - Groq <span class="tag">Free, about a minute</span></div>
  <h1>Get your free Groq key.</h1>
  <p class="lead">Groq is the service that turns your voice into text. A key is a password that lets Dictum use your free account.</p>
  <div class="body">
    <div class="how">
      <div class="row"><span class="n">1</span><div><h3>Sign in to Groq</h3><p>Click <b>Open Groq</b>, then <b>Continue with Google</b>.</p></div>
        <div class="pic"><span class="btn g"><svg viewBox="0 0 48 48"><path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/><path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/><path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/><path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/></svg> Continue with Google</span></div></div>
      <div class="row"><span class="n">2</span><div><h3>Create a key</h3><p>Click <b>Create API Key</b>, name it <b>Dictum</b>, then <b>Submit</b>.</p></div>
        <div class="pic"><div class="stack"><span class="btn dk">Create API Key</span><span class="field">Dictum</span></div></div></div>
      <div class="row"><span class="n">3</span><div><h3>Copy it, then come back</h3><p>Click the copy button. Dictum picks it up by itself.</p></div>
        <div class="pic"><span class="keyline">gsk_8Fq2&hellip;Wn4 <span class="copy"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"><rect x="5" y="5" width="8.5" height="8.5" rx="2"/><path d="M10.5 3.5v-.5A1.5 1.5 0 0 0 9 1.5H3A1.5 1.5 0 0 0 1.5 3v6A1.5 1.5 0 0 0 3 10.5h.5"/></svg></span></span><svg class="cursor" viewBox="0 0 12 16"><path d="M1 1v12.5l3.2-3 2.3 5 1.9-.9-2.3-4.9H10z" fill="#141311" stroke="#fff" stroke-width="1"/></svg></div></div>
    </div>
    <div class="catch" id="catch-groq">
      <span class="ring" id="ring-groq"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><circle cx="5.5" cy="10.5" r="3"/><path d="M7.7 8.3 14 2m-2.2 2.2 1.6 1.6M10 6l1.4 1.4"/></svg></span>
      <div class="msg" id="msg-groq"><b>Waiting for your key</b>Copy it in Groq and it will appear here by itself.</div>
    </div>
    <div class="manual" id="manual-groq"><input id="in-groq" placeholder="Paste your Groq key (starts with gsk_)" spellcheck="false" autocomplete="off"
      onkeydown="if(event.key==='Enter')saveKey('groq')"><button class="quiet" onclick="saveKey('groq')">Check</button></div>
    <div class="under"><div class="safe"><svg viewBox="0 0 12 14" fill="currentColor"><rect x="1" y="6" width="10" height="7.5" rx="2"/><path d="M3.5 6V4.2a2.5 2.5 0 0 1 5 0V6" fill="none" stroke="currentColor" stroke-width="1.5"/></svg> __SAFE__ Groq.</div><span class="swap" onclick="manual('groq')">Paste it myself</span></div>
  </div>
  <div class="foot">
    <button class="ghost" onclick="go(STEPS.groq - 1)">Back</button>
    <button class="ghost" onclick="send('open',{what:'guide'})">Help</button>
    <span class="spacer"></span>
    <button class="primary" id="act-groq" onclick="keyAction('groq')">Open Groq</button>
  </div>
</section>

<section data-step="__S_DG__" data-service="deepgram">
  <div class="eyebrow">Step __N_DG__ - Deepgram <span class="tag">Recommended</span></div>
  <h1>Add a backup engine.</h1>
  <p class="lead">Deepgram listens alongside Groq and takes over when Groq is slow or out of free use for the day. Free $200 credit, no card.</p>
  <div class="body">
    <div class="how">
      <div class="row"><span class="n">1</span><div><h3>Sign up</h3><p>Click <b>Open Deepgram</b>, then <b>Google</b>. Skip any welcome questions.</p></div>
        <div class="pic"><span class="btn g"><svg viewBox="0 0 48 48"><path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/><path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/><path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/><path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/></svg> Google</span></div></div>
      <div class="row"><span class="n">2</span><div><h3>Create a key</h3><p>Open <b>API Keys</b> in the menu and create a key with any name.</p></div>
        <div class="pic"><div class="menu"><span>Overview</span><span class="sel">API Keys</span><span>Usage</span></div></div></div>
      <div class="row"><span class="n">3</span><div><h3>Copy it, then come back</h3><p>Copy it from the popup. Dictum picks it up by itself.</p></div>
        <div class="pic"><span class="keyline">3f9a0c&hellip;d21e <span class="copy"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"><rect x="5" y="5" width="8.5" height="8.5" rx="2"/><path d="M10.5 3.5v-.5A1.5 1.5 0 0 0 9 1.5H3A1.5 1.5 0 0 0 1.5 3v6A1.5 1.5 0 0 0 3 10.5h.5"/></svg></span></span><svg class="cursor" viewBox="0 0 12 16"><path d="M1 1v12.5l3.2-3 2.3 5 1.9-.9-2.3-4.9H10z" fill="#141311" stroke="#fff" stroke-width="1"/></svg></div></div>
    </div>
    <div class="catch" id="catch-deepgram">
      <span class="ring" id="ring-deepgram"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><circle cx="5.5" cy="10.5" r="3"/><path d="M7.7 8.3 14 2m-2.2 2.2 1.6 1.6M10 6l1.4 1.4"/></svg></span>
      <div class="msg" id="msg-deepgram"><b>Waiting for your key</b>Copy it in Deepgram and it will appear here by itself.</div>
    </div>
    <div class="manual" id="manual-deepgram"><input id="in-deepgram" placeholder="Paste your Deepgram key" spellcheck="false" autocomplete="off"
      onkeydown="if(event.key==='Enter')saveKey('deepgram')"><button class="quiet" onclick="saveKey('deepgram')">Check</button></div>
    <div class="under"><div class="safe"><svg viewBox="0 0 12 14" fill="currentColor"><rect x="1" y="6" width="10" height="7.5" rx="2"/><path d="M3.5 6V4.2a2.5 2.5 0 0 1 5 0V6" fill="none" stroke="currentColor" stroke-width="1.5"/></svg> __SAFE__ Deepgram.</div><span class="swap" onclick="manual('deepgram')">Paste it myself</span></div>
  </div>
  <div class="foot">
    <button class="ghost" onclick="go(STEPS.groq)">Back</button>
    <button class="ghost" id="skip-dg" onclick="go(STEPS.try)">Skip for now</button>
    <span class="spacer"></span>
    <button class="primary" id="act-deepgram" onclick="keyAction('deepgram')">Open Deepgram</button>
  </div>
</section>

<section data-step="__S_TRY__">
  <div class="eyebrow">Step __N_TRY__ - Try it</div>
  <h1>Hold __KEY_SHORT__ and speak.</h1>
  <p class="lead">Click in the box, hold the __KEY_NAME__ key, say a sentence, and let go.</p>
  <div class="body">
    <textarea id="try" placeholder="Your words appear here"></textarea>
    <div class="keys">
      <kbd>Hold __KBD_HOLD__</kbd><span>Speak, release to type</span>
      <kbd>Double-tap __KBD_TAP__</kbd><span>Lock for hands-free. Tap once to finish</span>
      <kbd>Esc</kbd><span>Cancel</span>
    </div>
    <p class="tnote">__TRY_NOTE__</p>
  </div>
  <div class="foot">
    <button class="ghost" onclick="go(STEPS.deepgram)">Back</button>
    <span class="spacer"></span>
    <button class="primary" onclick="send('done')">Finish</button>
  </div>
</section>
</main>
<script>
const $ = id => document.getElementById(id);
const NAMES = {groq:'Groq', deepgram:'Deepgram'};
const STEPS = __STEPS__;
let step = 0, state = {mic:false, ax:false, groq:false, deepgram:false}, advanceTimer = null;
function send(action, data){
  const msg = Object.assign({action}, data||{});
  try{
    if (window.webkit) window.webkit.messageHandlers.dictum.postMessage(msg);
    else if (window.pywebview) window.pywebview.api.message(JSON.stringify(msg));
  }catch(e){}
}
function go(n){
  step = n; clearTimeout(advanceTimer);
  document.querySelectorAll('section').forEach(s => s.classList.toggle('on', +s.dataset.step === n));
  document.querySelectorAll('.rail i').forEach((el,i) => el.classList.toggle('on', i <= n));
  send('step', {step:n});
  if (n === STEPS.try) { send('focus'); setTimeout(() => $('try').focus(), 120); }
}
function setStatus(id, cls, text){ const el = $(id); el.className = 'status ' + cls; el.lastElementChild.textContent = text; }
function askMic(){ setStatus('mic-status','wait',__MIC_WAIT__); send('mic'); }
/*AX*/function askAx(){ setStatus('ax-status','wait','Waiting for the switch in System Settings'); send('ax'); }/*/AX*/
function manual(service){ const m = $('manual-' + service); m.classList.add('on'); send('focus'); setTimeout(() => $('in-' + service).focus(), 60); }
function saveKey(service){ send('key', {service, key: $('in-' + service).value}); }
function keyAction(service){ if (state[service]) go(STEPS[service] + 1); else send('open', {what: service}); }
function catchState(service, cls, title, text){
  const c = $('catch-' + service); c.className = 'catch ' + cls;
  $('msg-' + service).innerHTML = '<b>' + title + '</b>' + text;
  $('ring-' + service).innerHTML = cls === 'ok' ? CHECK : KEY;
}
let painted = {groq:null, deepgram:null};
function paintKeys(){
  for (const service of ['groq','deepgram']) {
    const on = !!state[service];
    if (on !== painted[service]) {                 // repaint only when the connection changes,
      painted[service] = on;                       // so an explanation stays on screen
      if (on) catchState(service, 'ok', 'Connected', 'Your ' + NAMES[service] + ' key works. You are all set.');
      else catchState(service, '', 'Waiting for your key', 'Copy it in ' + NAMES[service] + ' and it will appear here by itself.');
    }
    $('act-' + service).textContent = on ? 'Continue' : 'Open ' + NAMES[service];
    if (on && $('catch-' + service).classList.contains('ok')) $('manual-' + service).classList.remove('on');
  }
  $('skip-dg').style.display = state.deepgram ? 'none' : '';
}
function update(s){
  Object.assign(state, s);
  if (state.mic) { setStatus('mic-status','ok','Microphone allowed'); $('mic-btn').style.display = 'none'; $('mic-settings').style.display = 'none'; }
  else if (s.mic_checked) { setStatus('mic-status','bad',__MIC_BLOCKED__); $('mic-settings').style.display = ''; }
  $('next0').disabled = !state.mic;
  if (state.ax) { setStatus('ax-status','ok','Accessibility is on'); $('ax-btn').style.display = 'none'; }
  $('next1').disabled = !state.ax;
  paintKeys();
  if (s.checking) catchState(s.checking, 'checking', 'Checking your key...', 'Asking ' + NAMES[s.checking] + ' whether it works.');
  if (s.note) {
    catchState(s.note.service, 'bad', 'Not quite', s.note.text);
    if (s.note.kind !== 'masked') manual(s.note.service);
  }
  if (s.tested) {
    const t = s.tested, name = NAMES[t.service];
    if (t.result === 'ok') {
      const how = t.auto ? 'Picked up from your clipboard and checked with ' + name + '.' :
                  t.moved ? 'That was a ' + name + ' key, so it was saved as one.' : 'Checked with ' + name + '.';
      catchState(t.service, 'ok', 'Connected', how);
      $('in-' + t.service).value = '';
      const here = STEPS[t.service];
      if (step === here) advanceTimer = setTimeout(() => go(here + 1), 1600);
    } else if (t.result === 'bad') {
      catchState(t.service, 'bad', name + ' did not accept that key', state[t.service] ?
        'Your current key still works. To replace it, create a new key and copy it again.' :
        'It may have been deleted, or only part was copied. Create a new key and copy it again.');
    } else if (t.result === 'store') {
      catchState(t.service, 'bad', 'Could not save the key', __STORE_FAIL__);
    } else {
      catchState(t.service, 'bad', 'Could not reach ' + name, 'Check your internet, then copy the key again.');
    }
  }
}
const KEY = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><circle cx="5.5" cy="10.5" r="3"/><path d="M7.7 8.3 14 2m-2.2 2.2 1.6 1.6M10 6l1.4 1.4"/></svg>';
const CHECK = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m3.5 8.5 3 3 6-7"/></svg>';
window.dictum = {update, go};
go(STEPS.mic);
</script></body></html>
"""
