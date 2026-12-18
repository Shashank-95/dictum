"""
The Dictum Home window's page, shared by the Mac and Windows apps: History,
Dictionary and Settings.

The page asks its host for everything through call(action, data), which
returns a promise; the host answers with dictum.reply(id, result) and tells
the page about changes with dictum.event(name, data). See home_logic.py.
"""

import json


def build(platform, tab="history"):
    boot = {"platform": platform, "tab": tab if tab in ("history", "dictionary", "settings") else "history"}
    return _PAGE.replace("/*BOOT*/null", json.dumps(boot))


_PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<style>
:root{--bg:#f6f4ef;--panel:#fff;--line:rgba(20,19,17,.09);--line2:rgba(20,19,17,.16);--text:#141311;--dim:#5e5b54;
--faint:#9a968c;--accent:#e8452c;--accent-soft:rgba(232,69,44,.09);--ok:#2f9e5b;--hover:rgba(20,19,17,.045);
--sel:rgba(232,69,44,.07);--ease:cubic-bezier(.2,.8,.2,1);
--serif:ui-serif,"New York","Iowan Old Style",Georgia,serif;
--sans:-apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI Variable Text","Segoe UI",system-ui,sans-serif}
*{box-sizing:border-box;margin:0;padding:0}
html,body{height:100%;background:var(--bg);color:var(--text);font:14px/1.5 var(--sans);-webkit-font-smoothing:antialiased;
overflow:hidden;cursor:default;-webkit-user-select:none;user-select:none}
button{font:inherit;color:inherit;background:none;border:0;cursor:default}
input,select{font:inherit;color:inherit}
:focus{outline:none}
:focus-visible{outline:2px solid rgba(232,69,44,.45);outline-offset:2px;border-radius:8px}
.app{display:flex;height:100%}

/* sidebar */
.side{width:212px;flex:none;display:flex;flex-direction:column;padding:18px 12px 16px}
.brand{display:flex;align-items:center;gap:10px;padding:4px 10px 22px;font:500 21px/1 var(--serif);letter-spacing:-.01em}
.brand svg{width:22px;height:22px}
.nav{display:grid;gap:2px}
.nav button{display:flex;align-items:center;gap:11px;padding:8px 10px;border-radius:9px;color:var(--dim);font-size:14px;text-align:left;
transition:background .15s,color .15s}
.nav button:hover{background:var(--hover);color:var(--text)}
.nav button.on{background:var(--panel);color:var(--text);font-weight:500;box-shadow:0 1px 2px rgba(20,19,17,.06),0 0 0 1px var(--line)}
.nav svg{width:17px;height:17px;flex:none;opacity:.8}
.nav kbd{margin-left:auto;font:11px var(--sans);color:var(--faint);opacity:0;transition:opacity .15s}
.nav button:hover kbd{opacity:1}
.side-foot{margin-top:auto;padding:0 10px;font-size:12px;color:var(--faint);line-height:1.55}
.side-foot b{color:var(--dim);font-weight:500}
.hint-key{display:inline-block;border:1px solid var(--line2);border-bottom-width:2px;border-radius:5px;padding:0 5px;font-size:11px;color:var(--dim);background:#fff;margin:0 2px}

/* main panel */
.main{flex:1;min-width:0;margin:10px 10px 10px 0;background:var(--panel);border-radius:14px;box-shadow:0 0 0 1px var(--line),0 1px 3px rgba(20,19,17,.04);
display:flex;flex-direction:column;overflow:hidden;position:relative}
.view{display:none;flex-direction:column;height:100%;min-height:0}
.view.on{display:flex;animation:fade .28s var(--ease)}
@keyframes fade{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:none}}
.head{flex:none;padding:30px 36px 18px;display:flex;align-items:flex-end;gap:18px;flex-wrap:wrap}
.head .titles{flex:1;min-width:220px}
h1{font:400 30px/1.1 var(--serif);letter-spacing:-.015em}
.sub{color:var(--dim);margin-top:6px;font-size:13.5px}
.tools{display:flex;align-items:center;gap:8px}
.scroll{flex:1;min-height:0;overflow-y:auto;overflow-x:hidden;padding:0 36px 40px;scroll-padding-top:60px}
.scroll::-webkit-scrollbar{width:10px}.scroll::-webkit-scrollbar-thumb{background:rgba(20,19,17,.14);border-radius:10px;border:3px solid #fff}

/* controls */
.btn{display:inline-flex;align-items:center;gap:7px;height:34px;padding:0 15px;border-radius:999px;font-size:13.5px;font-weight:500;white-space:nowrap;
transition:background .15s,opacity .15s,transform .1s,box-shadow .15s}
.btn:active{transform:scale(.98)}
.btn svg{width:15px;height:15px}
.btn.primary{background:var(--text);color:#f6f4ef}
.btn.primary:hover{background:#2b2925}
.btn.primary:disabled{opacity:.3}
.btn.quiet{background:rgba(20,19,17,.06)}
.btn.quiet:hover{background:rgba(20,19,17,.1)}
.btn.danger{background:var(--accent);color:#fff}
.btn.danger:hover{background:#d63c24}
.btn.text{padding:0 8px;color:var(--dim)}.btn.text:hover{color:var(--text)}
.field{position:relative;display:flex;align-items:center}
.field svg{position:absolute;left:11px;width:15px;height:15px;color:var(--faint);pointer-events:none}
.search{height:34px;width:230px;border-radius:999px;border:1px solid var(--line2);background:#fff;padding:0 30px 0 33px;font-size:13.5px;
transition:border-color .15s,box-shadow .15s,width .25s var(--ease);-webkit-user-select:text;user-select:text}
.search::placeholder{color:var(--faint)}
.search:focus-visible,.input:focus-visible,.select select:focus-visible{outline:none}
.search:focus{border-color:rgba(20,19,17,.32);box-shadow:0 0 0 4px rgba(20,19,17,.05)}
.search::-webkit-search-cancel-button{display:none}
.clear{position:absolute;right:7px;width:20px;height:20px;border-radius:50%;display:none;place-items:center;color:var(--faint)}
.clear:hover{background:var(--hover);color:var(--text)}
.clear svg{position:static;width:12px;height:12px}
.field.has .clear{display:grid}
.icon-btn{width:34px;height:34px;border-radius:999px;display:grid;place-items:center;color:var(--dim);border:1px solid var(--line2);background:#fff;transition:background .15s,color .15s,border-color .15s}
.icon-btn:hover{color:var(--text);border-color:rgba(20,19,17,.3)}
.icon-btn.on{background:var(--text);color:#fff;border-color:var(--text)}
.icon-btn svg{width:16px;height:16px}

/* stats */
.stats{display:flex;gap:28px;padding:0 36px 16px;flex:none}
.stat{font-size:12px;color:var(--faint);letter-spacing:.02em}
.stat b{display:block;font:400 22px/1.15 var(--serif);color:var(--text);letter-spacing:-.01em;margin-bottom:1px}
.filters{display:flex;gap:8px;align-items:center;padding:0 36px 6px;flex:none;min-height:0}
.chip{display:inline-flex;align-items:center;gap:6px;height:28px;padding:0 6px 0 12px;border-radius:999px;background:var(--accent-soft);color:#b8341f;font-size:12.5px;font-weight:500}
.chip button{width:18px;height:18px;border-radius:50%;display:grid;place-items:center}
.chip button:hover{background:rgba(232,69,44,.15)}
.chip svg{width:10px;height:10px}
.count{font-size:12.5px;color:var(--faint)}

/* history */
.day{margin-top:18px}
.day-head{position:sticky;top:0;z-index:2;display:flex;align-items:baseline;gap:10px;padding:12px 0 8px;background:linear-gradient(#fff 78%,rgba(255,255,255,0))}
.day-head h2{font:500 13px/1 var(--sans);letter-spacing:.01em}
.day-head span{font-size:12px;color:var(--faint)}
.entry{display:grid;grid-template-columns:64px 1fr;gap:4px 14px;padding:13px 12px 13px 10px;margin:0 -12px 0 -10px;border-radius:11px;position:relative;
transition:background .15s}
.entry+.entry::before{content:"";position:absolute;left:84px;right:12px;top:0;border-top:1px solid var(--line)}
.entry:hover,.entry.menu-open,.entry:focus-within{background:#faf9f6}
.entry:hover::before,.entry:hover+.entry::before{opacity:0}
.entry time{font-size:12.5px;color:var(--faint);padding-top:2px;font-variant-numeric:tabular-nums;white-space:nowrap}
.entry .text{font-size:14.5px;line-height:1.55;white-space:pre-wrap;word-wrap:break-word;overflow-wrap:anywhere;-webkit-user-select:text;user-select:text;cursor:text}
.entry .text mark,.said mark{background:rgba(232,180,44,.32);color:inherit;border-radius:3px;padding:0 1px}
.meta{grid-column:2;display:flex;align-items:center;gap:7px;font-size:12px;color:var(--faint);flex-wrap:wrap;min-height:18px}
.meta .sep{width:2px;height:2px;border-radius:50%;background:var(--faint)}
.meta button{color:var(--dim);font-size:12px;display:inline-flex;align-items:center;gap:3px}
.meta button:hover{color:var(--text)}
.meta button svg{width:11px;height:11px;transition:transform .2s var(--ease)}
.meta button.open svg{transform:rotate(180deg)}
.said{grid-column:2;margin-top:6px;padding:10px 13px;border-radius:9px;background:rgba(20,19,17,.035);color:var(--dim);font-size:13px;line-height:1.55;
white-space:pre-wrap;overflow-wrap:anywhere;-webkit-user-select:text;user-select:text}
.said small{display:block;font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--faint);margin-bottom:3px}
.entry .acts{position:absolute;right:10px;top:8px;display:flex;align-items:center;gap:2px;opacity:0;transition:opacity .15s;
background:#faf9f6;border-radius:10px;padding:2px;box-shadow:-14px 0 14px -4px #faf9f6}
.entry.failed .acts{box-shadow:none}
.entry:hover .acts,.entry:focus-within .acts,.entry.menu-open .acts,.entry.playing .acts,.entry.busy .acts,.entry.failed .acts{opacity:1}
.act{width:30px;height:30px;border-radius:8px;display:grid;place-items:center;color:var(--dim);position:relative}
.act:hover{background:rgba(20,19,17,.07);color:var(--text)}
.act svg{width:16px;height:16px}
.act:disabled{opacity:.3}
.act[data-tip]:hover::after{content:attr(data-tip);position:absolute;bottom:calc(100% + 6px);left:50%;transform:translateX(-50%);background:var(--text);color:#fff;
font-size:11.5px;padding:3px 8px;border-radius:6px;white-space:nowrap;pointer-events:none;z-index:5}
.entry.playing .act.play{color:var(--accent)}
.bar{grid-column:2;height:2px;border-radius:2px;background:var(--line);overflow:hidden;margin-top:8px;display:none}
.entry.playing .bar{display:block}
.bar i{display:block;height:100%;width:0;background:var(--accent)}
.failed-note{color:#b8341f;display:inline-flex;align-items:center;gap:6px}
.failed-note::before{content:"";width:6px;height:6px;border-radius:50%;background:var(--accent)}
.retry-btn{height:28px;padding:0 12px;border-radius:999px;background:var(--text);color:#fff;font-size:12.5px;font-weight:500;align-self:center}
.retry-btn:hover{background:#2b2925}
.retry-btn:disabled{opacity:.4}
.spin{width:14px;height:14px;border-radius:50%;border:2px solid rgba(20,19,17,.15);border-top-color:var(--text);animation:spin .8s linear infinite;display:inline-block}
@keyframes spin{to{transform:rotate(360deg)}}
.sentinel{height:40px}
.end{text-align:center;color:var(--faint);font-size:12.5px;padding:26px 0 6px}

/* empty states */
.empty{max-width:420px;margin:70px auto 0;text-align:center}
.empty h3{font:400 24px/1.2 var(--serif);letter-spacing:-.01em;margin-bottom:8px}
.empty p{color:var(--dim);font-size:13.5px;margin-bottom:18px}
.examples{display:flex;flex-wrap:wrap;gap:8px;justify-content:center;margin:4px 0 22px}
.examples span{border:1px solid var(--line2);border-radius:999px;padding:5px 12px;font-size:13px;color:var(--dim)}

/* calendar */
.pop{position:absolute;z-index:30;background:#fff;border-radius:14px;box-shadow:0 0 0 1px var(--line2),0 18px 50px -12px rgba(20,19,17,.25);padding:14px;
animation:pop .18s var(--ease);transform-origin:top right}
@keyframes pop{from{opacity:0;transform:scale(.96) translateY(-4px)}to{opacity:1;transform:none}}
.cal{width:280px}
.cal-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:10px}
.cal-head b{font:500 14px var(--sans)}
.cal-head button{width:28px;height:28px;border-radius:8px;display:grid;place-items:center;color:var(--dim)}
.cal-head button:hover:not(:disabled){background:var(--hover);color:var(--text)}
.cal-head button:disabled{opacity:.25}
.cal-head svg{width:14px;height:14px}
.cal-grid{display:grid;grid-template-columns:repeat(7,1fr);gap:2px;text-align:center}
.cal-grid .dow{font-size:11px;color:var(--faint);padding:4px 0}
.cal-grid button{height:34px;border-radius:9px;font-size:13px;position:relative;font-variant-numeric:tabular-nums;color:var(--faint)}
.cal-grid button.has{color:var(--text);font-weight:500}
.cal-grid button.has::after{content:"";position:absolute;bottom:5px;left:50%;width:4px;height:4px;margin-left:-2px;border-radius:50%;background:var(--accent)}
.cal-grid button.has:hover{background:var(--hover)}
.cal-grid button.today{box-shadow:inset 0 0 0 1px var(--line2)}
.cal-grid button.sel{background:var(--text);color:#fff}
.cal-grid button.sel::after{background:#fff}
.cal-grid button:disabled{cursor:default}
.cal-foot{display:flex;justify-content:space-between;margin-top:10px;padding-top:10px;border-top:1px solid var(--line);font-size:12px;color:var(--faint)}
.cal-foot button{color:var(--dim);font-size:12.5px}.cal-foot button:hover{color:var(--text)}

/* menu */
.menu{min-width:170px;padding:5px}
.menu button{display:flex;width:100%;align-items:center;gap:9px;padding:7px 10px;border-radius:8px;font-size:13.5px;text-align:left}
.menu button:hover{background:var(--hover)}
.menu button.red{color:#c63a22}
.menu svg{width:15px;height:15px}

/* dictionary */
.dict-list{border-top:1px solid var(--line)}
.word{display:flex;align-items:center;gap:14px;padding:0 10px;height:50px;border-bottom:1px solid var(--line);margin:0 -10px;border-radius:0;transition:background .12s}
.word:hover{background:#faf9f6}
.word.sel{background:var(--sel)}
.word .w{flex:1;min-width:0;display:flex;align-items:center;gap:10px;font-size:14.5px;overflow:hidden;white-space:nowrap}
.word .w b{font-weight:500;overflow:hidden;text-overflow:ellipsis}
.word .wrong{color:var(--faint);text-decoration:line-through;text-decoration-color:rgba(232,69,44,.55);overflow:hidden;text-overflow:ellipsis;max-width:45%}
.word .arrow{color:var(--faint);flex:none}
.word .arrow svg{width:14px;height:14px;display:block}
.word .tag{font-size:11px;color:var(--faint);border:1px solid var(--line2);border-radius:999px;padding:1px 8px;flex:none}
.word .acts{opacity:0;display:flex;gap:2px}
.word:hover .acts,.word:focus-within .acts{opacity:1}
.word.sel .acts{opacity:0;pointer-events:none}
.note{font-size:12.5px;color:var(--faint);padding:14px 0 0}
.bulk{position:absolute;left:50%;bottom:22px;transform:translateX(-50%);display:flex;align-items:center;gap:6px;background:var(--text);color:#fff;
border-radius:999px;padding:5px 5px 5px 18px;box-shadow:0 14px 40px -10px rgba(20,19,17,.5);font-size:13.5px;z-index:20;animation:rise .25s var(--ease)}
@keyframes rise{from{opacity:0;transform:translate(-50%,8px)}to{opacity:1;transform:translate(-50%,0)}}
.bulk .btn.text{color:rgba(255,255,255,.7);height:30px}.bulk .btn.text:hover{color:#fff}
.bulk .btn.danger{height:30px}

/* modal */
.scrim{position:fixed;inset:0;z-index:50;background:rgba(246,244,239,.62);-webkit-backdrop-filter:blur(6px);backdrop-filter:blur(6px);display:grid;place-items:center;
animation:fadein .18s ease}
@keyframes fadein{from{opacity:0}}
.modal{width:min(440px,calc(100vw - 48px));background:#fff;border-radius:18px;box-shadow:0 0 0 1px var(--line2),0 30px 80px -20px rgba(20,19,17,.35);padding:26px 26px 20px;
animation:pop .22s var(--ease);max-height:calc(100vh - 48px);display:flex;flex-direction:column}
.modal h3{font:400 23px/1.2 var(--serif);letter-spacing:-.01em;margin-bottom:6px}
.modal .lead{color:var(--dim);font-size:13.5px;margin-bottom:18px}
.modal label.lbl{display:flex;justify-content:space-between;font-size:12.5px;font-weight:500;color:var(--dim);margin:0 0 6px}
.modal label.lbl span{font-weight:400;color:var(--faint);font-variant-numeric:tabular-nums}
.input{width:100%;height:42px;border:1px solid var(--line2);border-radius:11px;padding:0 13px;font-size:15px;background:#fff;-webkit-user-select:text;user-select:text;
transition:border-color .15s,box-shadow .15s}
.input:focus{border-color:rgba(20,19,17,.4);box-shadow:0 0 0 4px rgba(20,19,17,.05)}
.input.bad{border-color:var(--accent);box-shadow:0 0 0 4px rgba(232,69,44,.08)}
.help{font-size:12px;color:var(--faint);margin-top:6px}
.toggle-row{display:flex;align-items:center;gap:12px;margin:18px 0 4px;padding:12px 14px;border-radius:12px;background:rgba(20,19,17,.035)}
.toggle-row div{flex:1}
.toggle-row b{display:block;font-weight:500;font-size:13.5px}
.toggle-row small{display:block;color:var(--faint);font-size:12px;line-height:1.45}
.reveal{overflow:hidden;max-height:0;opacity:0;padding:4px 4px 0;margin-left:-4px;margin-right:-4px;transition:max-height .3s var(--ease),opacity .2s,margin .3s var(--ease)}
.reveal.on{max-height:160px;opacity:1;margin-top:14px}
.err{color:#c63a22;font-size:12.5px;min-height:18px;margin-top:10px}
.modal .foot{display:flex;justify-content:flex-end;gap:8px;margin-top:14px}
.switch{position:relative;width:38px;height:23px;flex:none}
.switch input{position:absolute;opacity:0;inset:0;margin:0}
.switch i{position:absolute;inset:0;border-radius:999px;background:rgba(20,19,17,.18);transition:background .2s}
.switch i::after{content:"";position:absolute;top:2px;left:2px;width:19px;height:19px;border-radius:50%;background:#fff;box-shadow:0 1px 3px rgba(20,19,17,.25);
transition:transform .22s var(--ease)}
.switch input:checked+i{background:var(--ok)}
.switch input:checked+i::after{transform:translateX(15px)}
.switch input:focus-visible+i{box-shadow:0 0 0 3px rgba(232,69,44,.35)}
.drop{border:1.5px dashed var(--line2);border-radius:14px;padding:22px;text-align:center;color:var(--dim);font-size:13px}
.drop code{font:12px ui-monospace,"SF Mono",Consolas,monospace;background:rgba(20,19,17,.05);padding:2px 6px;border-radius:5px;color:var(--text)}
.drop .btn{margin-top:14px}
.preview{border:1px solid var(--line);border-radius:12px;overflow-y:auto;max-height:220px;min-height:0;flex:1 1 auto}
.preview div{padding:8px 13px;border-bottom:1px solid var(--line);font-size:13.5px;display:flex;gap:8px;align-items:center}
.preview div:last-child{border-bottom:0}
.preview .wrong{color:var(--faint);text-decoration:line-through;text-decoration-color:rgba(232,69,44,.55)}
.summary{font-size:12.5px;color:var(--faint);margin-top:10px}
.big-ok{width:44px;height:44px;border-radius:50%;background:rgba(47,158,91,.12);color:var(--ok);display:grid;place-items:center;margin-bottom:14px}
.big-ok svg{width:22px;height:22px}

/* settings */
.set-group{margin-top:22px}
.set-group h2{font-size:11.5px;letter-spacing:.12em;text-transform:uppercase;color:var(--faint);font-weight:500;margin-bottom:6px}
.set{display:flex;align-items:center;gap:18px;padding:15px 0;border-bottom:1px solid var(--line)}
.set:last-child{border-bottom:0}
.set .l{flex:1;min-width:0}
.set .l b{display:block;font-weight:500;font-size:14px}
.set .l small{display:block;color:var(--dim);font-size:12.5px;margin-top:1px;line-height:1.45}
.select{position:relative}
.select select{appearance:none;-webkit-appearance:none;height:34px;border:1px solid var(--line2);border-radius:10px;background:#fff;padding:0 34px 0 12px;font-size:13.5px;min-width:170px}
.select select:focus{border-color:rgba(20,19,17,.4)}
.select svg{position:absolute;right:11px;top:50%;width:12px;height:12px;margin-top:-6px;pointer-events:none;color:var(--dim)}
.seg{display:flex;background:rgba(20,19,17,.06);border-radius:999px;padding:3px}
.seg button{height:28px;padding:0 13px;border-radius:999px;font-size:13px;color:var(--dim)}
.seg button.on{background:#fff;color:var(--text);box-shadow:0 1px 2px rgba(20,19,17,.12);font-weight:500}
.status{display:inline-flex;align-items:center;gap:7px;font-size:13px;color:var(--dim);margin-right:6px}
.status i{width:7px;height:7px;border-radius:50%;background:var(--faint)}
.status.ok i{background:var(--ok)}
.status.no i{background:var(--accent)}
.max{max-width:680px}

/* toast */
.toast{position:fixed;left:50%;bottom:26px;transform:translate(-50%,12px);opacity:0;background:var(--text);color:#fff;border-radius:999px;padding:9px 18px;
font-size:13.5px;z-index:80;pointer-events:none;transition:opacity .2s,transform .25s var(--ease);display:flex;gap:8px;align-items:center;max-width:80vw}
.toast.on{opacity:1;transform:translate(-50%,0)}
.toast svg{width:15px;height:15px;color:#7ee2a5}
@media (max-width:820px){.side{width:64px;padding:18px 8px}.brand span,.nav span,.nav kbd,.side-foot{display:none}.brand{padding:4px 11px 22px}
.nav button{justify-content:center;padding:9px}.search{width:180px}.head,.scroll,.stats,.filters{padding-left:24px;padding-right:24px}}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style></head>
<body>
<div class="app">
  <aside class="side">
    <div class="brand"><svg viewBox="12 10 34 44" aria-hidden="true"><rect x="15" y="13" width="8" height="38" rx="4" fill="#e8452c"/><path d="M30 15a17 17 0 0 1 0 34" fill="none" stroke="#141311" stroke-width="8" stroke-linecap="round"/></svg><span>Dictum</span></div>
    <nav class="nav" role="tablist">
      <button data-tab="history" role="tab"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M3.5 12a8.5 8.5 0 1 0 2.6-6.1"/><path d="M3.5 4.5v4h4M12 7.5V12l3 2"/></svg><span>History</span><kbd class="mod1"></kbd></button>
      <button data-tab="dictionary" role="tab"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M5 4.5A1.5 1.5 0 0 1 6.5 3H19v15H6.5A1.5 1.5 0 0 0 5 19.5z"/><path d="M5 19.5A1.5 1.5 0 0 0 6.5 21H19v-3M9 7.5h6"/></svg><span>Dictionary</span><kbd class="mod2"></kbd></button>
      <button data-tab="settings" role="tab"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/></svg><span>Settings</span><kbd class="mod3"></kbd></button>
    </nav>
    <div class="side-foot" id="side-foot"></div>
  </aside>

  <div class="main">
    <!-- HISTORY -->
    <section class="view" id="v-history">
      <div class="head">
        <div class="titles"><h1>History</h1><p class="sub" id="h-sub">Everything you dictate, kept only on this computer.</p></div>
        <div class="tools">
          <div class="field" id="h-field">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/></svg>
            <input class="search" id="h-q" type="search" placeholder="Search history" spellcheck="false" autocomplete="off">
            <button class="clear" id="h-clear" aria-label="Clear search"><svg viewBox="0 0 12 12" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="m3 3 6 6M9 3 3 9"/></svg></button>
          </div>
          <button class="icon-btn" id="cal-btn" aria-label="Pick a day"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/></svg></button>
        </div>
      </div>
      <div class="stats" id="stats"></div>
      <div class="filters" id="filters"></div>
      <div class="scroll" id="h-scroll"><div id="h-list"></div><div class="sentinel" id="h-more"></div></div>
    </section>

    <!-- DICTIONARY -->
    <section class="view" id="v-dictionary">
      <div class="head">
        <div class="titles"><h1>Dictionary</h1><p class="sub">Words Dictum should always spell your way.</p></div>
        <div class="tools">
          <div class="field" id="d-field">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/></svg>
            <input class="search" id="d-q" type="search" placeholder="Search" spellcheck="false" autocomplete="off" style="width:180px">
            <button class="clear" id="d-clear" aria-label="Clear search"><svg viewBox="0 0 12 12" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="m3 3 6 6M9 3 3 9"/></svg></button>
          </div>
          <button class="btn quiet" id="d-import"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 15V4M7.5 8.5 12 4l4.5 4.5M5 14v4.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V14"/></svg>Import</button>
          <button class="btn primary" id="d-add"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>Add new</button>
        </div>
      </div>
      <div class="filters"><span class="count" id="d-count"></span></div>
      <div class="scroll" id="d-scroll"><div id="d-list"></div></div>
    </section>

    <!-- SETTINGS -->
    <section class="view" id="v-settings">
      <div class="head"><div class="titles"><h1>Settings</h1><p class="sub">Changes apply to your next dictation.</p></div></div>
      <div class="scroll"><div class="max" id="s-body"></div></div>
    </section>
  </div>
</div>
<div class="toast" id="toast"></div>

<script>
const BOOT = /*BOOT*/null;
const MAC = BOOT.platform === 'mac';
const MOD = MAC ? '\u2318' : 'Ctrl+';
const $ = id => document.getElementById(id);
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const ICON = {
  copy:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><rect x="8.5" y="8.5" width="11.5" height="11.5" rx="2.5"/><path d="M15.5 8.5V6A2 2 0 0 0 13.5 4H6a2 2 0 0 0-2 2v7.5a2 2 0 0 0 2 2h2.5"/></svg>',
  play:'<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5.6v12.8a1 1 0 0 0 1.5.86l10.2-6.4a1 1 0 0 0 0-1.72L9.5 4.74A1 1 0 0 0 8 5.6z"/></svg>',
  stop:'<svg viewBox="0 0 24 24" fill="currentColor"><rect x="6.5" y="6.5" width="11" height="11" rx="2"/></svg>',
  retry:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M20 12a8 8 0 1 1-2.4-5.7"/><path d="M20 4.5v4.2h-4.2"/></svg>',
  more:'<svg viewBox="0 0 24 24" fill="currentColor"><circle cx="5.5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="18.5" cy="12" r="1.6"/></svg>',
  trash:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M4.5 7h15M9.5 7V5h5v2M6.5 7l.9 12a1.5 1.5 0 0 0 1.5 1.4h6.2a1.5 1.5 0 0 0 1.5-1.4l.9-12"/></svg>',
  pencil:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16z"/><path d="m13.5 6.5 4 4"/></svg>',
  arrow:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12h15M14 7l5 5-5 5"/></svg>',
  chev:'<svg viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="m3 4.5 3 3 3-3"/></svg>',
  left:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m15 5-7 7 7 7"/></svg>',
  right:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m9 5 7 7-7 7"/></svg>',
  x:'<svg viewBox="0 0 12 12" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="m3 3 6 6M9 3 3 9"/></svg>',
  check:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>',
  down:'<svg viewBox="0 0 12 12" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="m3 4.5 3 3 3-3"/></svg>',
};

// ---- talking to the app --------------------------------------------------------------
let rid = 0; const waiting = {};
function call(action, data){
  return new Promise(resolve => {
    const id = ++rid; waiting[id] = resolve;
    const msg = Object.assign({action, rid: id}, data || {});
    try {
      if (window.webkit && window.webkit.messageHandlers.dictum) window.webkit.messageHandlers.dictum.postMessage(msg);
      else if (window.pywebview && window.pywebview.api) window.pywebview.api.message(JSON.stringify(msg));
      else { delete waiting[id]; resolve(null); }
    } catch(e){ delete waiting[id]; resolve(null); }
  });
}
const handlers = {};
window.dictum = {
  reply(id, result){ const f = waiting[id]; delete waiting[id]; if (f) f(result); },
  event(name, data){ (handlers[name] || (() => {}))(data); },
};

// ---- shell -----------------------------------------------------------------------------
let INFO = null, tab = null;
function show(name){
  if (tab === name) return;
  tab = name;
  document.querySelectorAll('.nav button').forEach(b => { b.classList.toggle('on', b.dataset.tab === name); b.setAttribute('aria-selected', b.dataset.tab === name); });
  document.querySelectorAll('.view').forEach(v => v.classList.toggle('on', v.id === 'v-' + name));
  closePop();
  if (name === 'history') History.open();
  if (name === 'dictionary') Dict.open();
  if (name === 'settings') Settings.open();
}
document.querySelectorAll('.nav button').forEach(b => b.onclick = () => show(b.dataset.tab));
['mod1','mod2','mod3'].forEach((c, i) => document.querySelector('.' + c).textContent = MOD + (i + 1));
handlers.tab = d => { if (d && d.tab) show(d.tab); };

let toastTimer = null;
function toast(text, ok){
  const t = $('toast');
  t.innerHTML = (ok === false ? '' : ICON.check) + '<span>' + esc(text) + '</span>';
  t.classList.add('on'); clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove('on'), 2200);
}

// popovers (calendar, row menu)
let pop = null, popOwner = null;
function openPop(html, anchor, owner){
  closePop();
  const main = document.querySelector('.main'), r = anchor.getBoundingClientRect(), m = main.getBoundingClientRect();
  pop = document.createElement('div'); pop.className = 'pop'; pop.innerHTML = html;
  main.appendChild(pop);
  const w = pop.offsetWidth, h = pop.offsetHeight;
  let left = Math.min(r.right - m.left - w, m.width - w - 10); left = Math.max(10, left);
  let top = r.bottom - m.top + 6; if (top + h > m.height - 10) top = Math.max(10, r.top - m.top - h - 6);
  pop.style.left = left + 'px'; pop.style.top = top + 'px';
  popOwner = owner || null; if (popOwner) popOwner.classList.add('menu-open');
  return pop;
}
function closePop(){ if (pop) { pop.remove(); pop = null; } if (popOwner) { popOwner.classList.remove('menu-open'); popOwner = null; } $('cal-btn').classList.remove('on'); }
document.addEventListener('mousedown', e => { if (pop && !pop.contains(e.target) && !e.target.closest('#cal-btn') && !e.target.closest('.act.more')) closePop(); });

// modal
let modalEl = null;
function modal(html, onReady){
  closeModal();
  modalEl = document.createElement('div'); modalEl.className = 'scrim';
  modalEl.innerHTML = '<div class="modal" role="dialog" aria-modal="true">' + html + '</div>';
  modalEl.addEventListener('mousedown', e => { if (e.target === modalEl) closeModal(); });
  document.body.appendChild(modalEl);
  if (onReady) onReady(modalEl.querySelector('.modal'));
  return modalEl.querySelector('.modal');
}
function closeModal(){ if (modalEl) { modalEl.remove(); modalEl = null; } }
function confirmBox(title, body, yes, danger){
  return new Promise(resolve => {
    const m = modal('<h3>' + esc(title) + '</h3>' + (body ? '<p class="lead">' + esc(body) + '</p>' : '') +
      '<div class="foot"><button class="btn quiet" data-no>Cancel</button><button class="btn ' + (danger ? 'danger' : 'primary') + '" data-yes>' + esc(yes) + '</button></div>');
    const done = v => { closeModal(); resolve(v); };
    m.querySelector('[data-no]').onclick = () => done(false);
    m.querySelector('[data-yes]').onclick = () => done(true);
    setTimeout(() => m.querySelector('[data-yes]').focus(), 30);
    modalEl.onkeydown = e => { if (e.key === 'Escape') { e.preventDefault(); done(false); } };
  });
}

// keyboard
document.addEventListener('keydown', e => {
  const mod = MAC ? e.metaKey : e.ctrlKey;
  if (modalEl) { if (e.key === 'Escape') { e.preventDefault(); closeModal(); } return; }
  if (e.key === 'Escape') {
    if (pop) { closePop(); return; }
    if (tab === 'history' && (History.q || History.day)) { History.reset(); return; }
    if (tab === 'dictionary') { if (Dict.sel.size) { Dict.sel.clear(); Dict.render(); return; } if (Dict.q) { $('d-q').value = ''; Dict.search(''); return; } }
    return;
  }
  if (mod && ['1','2','3'].includes(e.key)) { e.preventDefault(); show(['history','dictionary','settings'][+e.key - 1]); return; }
  if (mod && (e.key === 'f' || e.key === 'F')) { e.preventDefault(); if (tab === 'history') $('h-q').focus(); else if (tab === 'dictionary') $('d-q').focus(); return; }
  if (mod && e.key === 'Backspace' && tab === 'dictionary' && Dict.sel.size && !/INPUT|SELECT/.test(document.activeElement.tagName)) { e.preventDefault(); Dict.bulkDelete(); }
});

// ---- dates -------------------------------------------------------------------------------
const pad = n => String(n).padStart(2, '0');
const iso = d => d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
const parseDay = s => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d); };
function dayLabel(s){
  const d = parseDay(s), now = new Date(), today = parseDay(iso(now));
  const diff = Math.round((today - d) / 864e5);
  if (diff === 0) return 'Today';
  if (diff === 1) return 'Yesterday';
  const opts = {weekday:'long', day:'numeric', month:'long'};
  if (d.getFullYear() !== now.getFullYear()) opts.year = 'numeric';
  return d.toLocaleDateString(undefined, opts);
}
const longDay = s => parseDay(s).toLocaleDateString(undefined, {weekday:'long', day:'numeric', month:'long', year:'numeric'});
const clock = t => new Date(t * 1000).toLocaleTimeString(undefined, {hour:'numeric', minute:'2-digit'});
const num = n => Number(n || 0).toLocaleString();
function dur(s){ s = Math.max(0, Math.round(s || 0)); return s < 60 ? s + ' s' : Math.floor(s / 60) + ' min' + (s % 60 ? ' ' + (s % 60) + ' s' : ''); }

// ---- History -------------------------------------------------------------------------------
const History = {
  days: [], loaded: 0, rows: {}, q: '', day: null, results: null, more: false, opened: false, playing: null, playTimer: null, busy: new Set(), openSaid: new Set(), seq: 0,
  async open(){
    if (!this.opened) { this.opened = true; await this.reload(); } else this.refresh();
  },
  async reload(){
    const seq = ++this.seq;
    const [days, stats] = await Promise.all([call('days'), call('stats')]);
    if (seq !== this.seq) return;
    this.days = days || []; this.stats = stats || {}; this.rows = {}; this.loaded = 0;
    this.renderStats();
    if (this.q || this.day) await this.runSearch(); else { await this.loadMore(true); }
  },
  async refresh(){
    // something changed on disk: fetch again what is on screen, keep the scroll position
    const seq = ++this.seq, keep = Math.max(this.loaded, 3);
    const [days, stats] = await Promise.all([call('days'), call('stats')]);
    if (seq !== this.seq) return;
    this.days = days || []; this.stats = stats || {}; this.renderStats();
    if (this.q || this.day) { await this.runSearch(true); return; }
    const want = this.days.slice(0, keep).map(d => d[0]);
    const got = want.length ? await call('entries', {days: want}) : {};
    if (seq !== this.seq) return;
    this.rows = got || {}; this.loaded = want.length;
    this.render(true);
  },
  async loadMore(first){
    if (this.q || this.day || this.loading) return;
    if (this.loaded >= this.days.length) { if (first) this.render(); return; }
    this.loading = true;
    const seq = this.seq, batch = this.days.slice(this.loaded, this.loaded + (first ? 4 : 6)).map(d => d[0]);
    const got = await call('entries', {days: batch});
    this.loading = false;
    if (seq !== this.seq) return;
    Object.assign(this.rows, got || {}); this.loaded += batch.length;
    this.render(!first);
    if (nearEnd() && this.loaded < this.days.length) this.loadMore();
  },
  renderStats(){
    const s = this.stats || {};
    $('stats').innerHTML = this.days.length ? [['today', s.today_words], ['this week', s.week_words], ['in total', s.total_words]]
      .map(([k, v]) => '<div class="stat"><b>' + num(v) + '</b>' + (v === 1 ? 'word ' : 'words ') + k + '</div>').join('') : '';
  },
  entryHtml(r, terms){
    const failed = r.status === 'failed', busy = this.busy.has(r.id);
    const hl = s => highlight(s, terms);
    const meta = [];
    if (failed) meta.push('<span class="failed-note">' + esc(r.error || "Couldn't transcribe") + '</span>');
    if (r.app) meta.push(esc(r.app));
    const secs = r.seconds || r.audio_seconds; if (secs) meta.push(dur(secs));
    if (!failed && r.text) { const w = r.text.split(/\s+/).filter(Boolean).length; meta.push(num(w) + (w === 1 ? ' word' : ' words')); }
    const showSaid = !failed && r.raw && norm(r.raw) !== norm(r.text);
    if (showSaid) meta.push('<button data-act="said" class="' + (this.openSaid.has(r.id) ? 'open' : '') + '">What you said ' + ICON.chev + '</button>');
    const acts = [];
    if (failed) acts.push(busy ? '<span class="act"><span class="spin"></span></span>' : '<button class="retry-btn" data-act="retry"' + (r.audio ? '' : ' disabled title="The recording is no longer kept"') + '>Retry</button>');
    else acts.push('<button class="act" data-act="copy" data-tip="Copy" aria-label="Copy">' + ICON.copy + '</button>');
    acts.push('<button class="act play" data-act="play" data-tip="' + (r.audio ? (this.playing === r.id ? 'Stop' : 'Play recording') : 'Recording not kept') + '" aria-label="Play"' + (r.audio ? '' : ' disabled') + '>' + (this.playing === r.id ? ICON.stop : ICON.play) + '</button>');
    if (!failed) acts.push(busy ? '<span class="act"><span class="spin"></span></span>' : '<button class="act" data-act="retry" data-tip="Transcribe again" aria-label="Transcribe again"' + (r.audio ? '' : ' disabled') + '>' + ICON.retry + '</button>');
    acts.push('<button class="act more" data-act="more" data-tip="More" aria-label="More">' + ICON.more + '</button>');
    return '<article class="entry' + (failed ? ' failed' : '') + (busy ? ' busy' : '') + (this.playing === r.id ? ' playing' : '') + '" data-id="' + esc(r.id) + '">' +
      '<time>' + clock(r.t) + '</time>' +
      '<div class="text">' + (failed ? '<span style="color:var(--faint)">' + (r.audio ? 'Not transcribed yet. The recording is saved.' : 'Not transcribed. The recording is no longer kept.') + '</span>' : hl(r.text)) + '</div>' +
      '<div class="acts">' + acts.join('') + '</div>' +
      '<div class="meta">' + meta.join('<span class="sep"></span>') + '</div>' +
      (showSaid && this.openSaid.has(r.id) ? '<div class="said"><small>What you said</small>' + hl(r.raw) + '</div>' : '') +
      '<div class="bar"><i></i></div></article>';
  },
  render(keepScroll){
    const sc = $('h-scroll'), top = sc.scrollTop, list = $('h-list');
    let html = '';
    if (this.q || this.day) {
      const rows = this.results || [], terms = words(this.q);
      const groups = {};
      rows.forEach(r => (groups[r.id.slice(0, 4) + '-' + r.id.slice(4, 6) + '-' + r.id.slice(6, 8)] ||= []).push(r));
      if (!rows.length) html = '<div class="empty"><h3>' + (this.q ? 'No matches' : 'Nothing that day') + '</h3><p>' +
        (this.q ? 'Nothing you dictated' + (this.day ? ' on ' + esc(longDay(this.day)) : '') + ' contains \u201c' + esc(this.q) + '\u201d.' : 'You did not dictate anything on ' + esc(longDay(this.day)) + '.') + '</p></div>';
      Object.keys(groups).sort().reverse().forEach(d => {
        const g = groups[d].slice().sort((a, b) => a.id < b.id ? 1 : -1);
        html += '<div class="day"><div class="day-head"><h2>' + esc(dayLabel(d)) + '</h2><span>' + g.length + (g.length === 1 ? ' match' : ' matches') + '</span></div>' +
          g.map(r => this.entryHtml(r, terms)).join('') + '</div>';
      });
      if (this.more) html += '<div class="end">Showing the newest 300 matches. Add a word to narrow it down.</div>';
      $('h-more').style.display = 'none';
    } else if (!this.days.length) {
      html = '<div class="empty"><h3>Nothing here yet</h3><p>Hold <span class="hint-key">' + esc(INFO ? INFO.hotkey_short : '') + '</span> anywhere, say something, and let go. Every dictation lands here, with its recording, so nothing is ever lost.</p></div>';
      $('h-more').style.display = 'none';
    } else {
      this.days.slice(0, this.loaded).forEach(([d, n]) => {
        const rows = (this.rows[d] || []).slice().reverse();
        if (!rows.length) return;
        html += '<div class="day"><div class="day-head"><h2>' + esc(dayLabel(d)) + '</h2><span>' + rows.length + (rows.length === 1 ? ' dictation' : ' dictations') + '</span></div>' +
          rows.map(r => this.entryHtml(r, [])).join('') + '</div>';
      });
      if (this.loaded >= this.days.length) html += '<div class="end">That\u2019s everything.</div>';
      $('h-more').style.display = this.loaded < this.days.length ? 'block' : 'none';
    }
    list.innerHTML = html;
    this.renderFilters();
    if (keepScroll) sc.scrollTop = top; else sc.scrollTop = 0;
    if (this.playing) this.paintPlay();
  },
  renderFilters(){
    const f = [];
    if (this.day) f.push('<span class="chip">' + esc(longDay(this.day)) + '<button data-clear-day aria-label="Show all days">' + ICON.x + '</button></span>');
    if (this.q && this.results) f.push('<span class="count">' + (this.more ? '300+' : num(this.results.length)) + (this.results.length === 1 ? ' result' : ' results') + '</span>');
    else if (this.day && this.results) f.push('<span class="count">' + num(this.results.length) + (this.results.length === 1 ? ' dictation' : ' dictations') + '</span>');
    $('filters').innerHTML = f.join('');
    const b = $('filters').querySelector('[data-clear-day]'); if (b) b.onclick = () => this.setDay(null);
  },
  async runSearch(keepScroll){
    const seq = ++this.seq, q = this.q, day = this.day;
    const res = q ? await call('search', {q, day}) : {rows: (await call('entries', {days: [day]}) || {})[day] || [], more: false};
    if (seq !== this.seq) return;
    this.results = (res && res.rows) || []; this.more = !!(res && res.more);
    this.render(keepScroll);
  },
  setQuery(q){
    this.q = q.trim(); $('h-field').classList.toggle('has', !!q);
    clearTimeout(this.qt);
    this.qt = setTimeout(() => { if (this.q || this.day) this.runSearch(); else { this.results = null; this.seq++; this.render(); this.loaded = Math.max(this.loaded, 0); if (!this.loaded) this.loadMore(true); } }, 160);
  },
  setDay(day){ this.day = day; closePop(); if (this.q || this.day) this.runSearch(); else { this.results = null; this.render(); if (!this.loaded) this.loadMore(true); } },
  reset(){ $('h-q').value = ''; this.q = ''; this.day = null; $('h-field').classList.remove('has'); this.results = null; this.seq++; this.render(); if (!this.loaded) this.loadMore(true); },
  find(id){
    for (const d in this.rows) { const r = this.rows[d].find(x => x.id === id); if (r) return r; }
    return (this.results || []).find(x => x.id === id);
  },
  replace(row){
    for (const d in this.rows) { const i = this.rows[d].findIndex(x => x.id === row.id); if (i >= 0) this.rows[d][i] = row; }
    if (this.results) { const i = this.results.findIndex(x => x.id === row.id); if (i >= 0) this.results[i] = row; }
  },
  async act(kind, id, el){
    const r = this.find(id); if (!r) return;
    if (kind === 'copy') { const ok = await call('copy', {text: r.text}); toast(ok ? 'Copied' : 'Could not copy', ok ? undefined : false); }
    else if (kind === 'said') { this.openSaid.has(id) ? this.openSaid.delete(id) : this.openSaid.add(id); this.render(true); }
    else if (kind === 'play') this.play(r);
    else if (kind === 'retry') this.retry(r);
    else if (kind === 'more') {
      const art = el.closest('.entry');
      const p = openPop('<div class="menu">' + (r.text ? '<button data-m="copy">' + ICON.copy + 'Copy text</button>' : '') +
        (r.raw ? '<button data-m="copyraw">' + ICON.copy + 'Copy what you said</button>' : '') +
        '<button data-m="delete" class="red">' + ICON.trash + 'Delete dictation</button></div>', el, art);
      p.querySelectorAll('[data-m]').forEach(b => b.onclick = async () => {
        closePop();
        if (b.dataset.m === 'copy') this.act('copy', id);
        if (b.dataset.m === 'copyraw') { const ok = await call('copy', {text: r.raw}); toast(ok ? 'Copied' : 'Could not copy', ok ? undefined : false); }
        if (b.dataset.m === 'delete') {
          if (!await confirmBox('Delete this dictation?', 'Its text and recording are removed from this computer. This cannot be undone.', 'Yes, delete it', true)) return;
          if (this.playing === id) await this.stop();
          const n = await call('delete', {ids: [id]});
          if (n) { toast('Dictation deleted'); this.refresh(); } else toast('Could not delete it', false);
        }
      });
    }
  },
  async play(r){
    if (this.playing === r.id) { await this.stop(); return; }
    await this.stop(true);
    const res = await call('play', {id: r.id});
    if (!res || !res.ok) { toast('Could not play the recording', false); return; }
    this.playing = r.id; this.playStart = performance.now(); this.playLen = res.seconds * 1000;
    this.render(true);
    const tick = () => {
      if (this.playing !== r.id) return;
      const k = (performance.now() - this.playStart) / this.playLen;
      if (k >= 1) { this.playing = null; this.render(true); return; }
      this.paintPlay(k); this.playTimer = requestAnimationFrame(tick);
    };
    this.playTimer = requestAnimationFrame(tick);
  },
  paintPlay(k){
    const el = document.querySelector('.entry[data-id="' + this.playing + '"] .bar i');
    if (el) el.style.width = (Math.min(1, k == null ? (performance.now() - this.playStart) / this.playLen : k) * 100) + '%';
  },
  async stop(quiet){
    if (!this.playing) return;
    cancelAnimationFrame(this.playTimer); this.playing = null;
    await call('stop'); if (!quiet) this.render(true);
  },
  async retry(r){
    if (this.busy.has(r.id)) return;
    this.busy.add(r.id); this.render(true);
    call('retry', {id: r.id});
  },
};
handlers.retried = d => {
  History.busy.delete(d.id);
  if (d.entry) History.replace(d.entry);
  if (d.kind === 'ok') toast('Transcribed again'); else toast(d.value || "Couldn't transcribe", false);
  History.render(true);
};
handlers.changed = () => { if (History.opened && !History.busy.size) History.refresh(); };
handlers.played = () => { if (History.playing) { History.playing = null; History.render(true); } };
function words(q){ return (q || '').toLowerCase().replace(/\u2019/g, "'").split(/\s+/).filter(Boolean); }
function norm(s){ return (s || '').toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim(); }
function highlight(text, terms){
  text = String(text == null ? '' : text);
  if (!terms.length) return esc(text);
  const pat = terms.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/['\u2019]/g, "['\u2019]")).sort((a, b) => b.length - a.length).join('|');
  let re; try { re = new RegExp(pat, 'gi'); } catch(e){ return esc(text); }
  let out = '', last = 0, m;
  while ((m = re.exec(text))) {
    if (!m[0].length) { re.lastIndex++; continue; }
    out += esc(text.slice(last, m.index)) + '<mark>' + esc(m[0]) + '</mark>';
    last = m.index + m[0].length;
  }
  return out + esc(text.slice(last));
}
$('h-list').addEventListener('click', e => {
  const b = e.target.closest('[data-act]'); if (!b || b.disabled) return;
  const art = b.closest('.entry'); if (!art) return;
  History.act(b.dataset.act, art.dataset.id, b);
});
$('h-q').addEventListener('input', e => History.setQuery(e.target.value));
$('h-clear').onclick = () => { $('h-q').value = ''; History.setQuery(''); $('h-q').focus(); };
function nearEnd(){ const sc = $('h-scroll'); return sc.scrollTop + sc.clientHeight > sc.scrollHeight - 700; }
$('h-scroll').addEventListener('scroll', () => { if (tab === 'history' && nearEnd()) History.loadMore(); }, {passive: true});

// calendar
const Cal = {
  month: null,
  open(){
    if (pop && $('cal-btn').classList.contains('on')) { closePop(); return; }
    const has = new Set(History.days.map(d => d[0]));
    const start = History.day || (History.days[0] ? History.days[0][0] : iso(new Date()));
    this.month = parseDay(start.slice(0, 7) + '-01'); this.has = has;
    openPop('<div class="cal" id="cal"></div>', $('cal-btn'));
    $('cal-btn').classList.add('on');
    this.draw();
  },
  draw(){
    const el = document.getElementById('cal'); if (!el) return;
    const m = this.month, y = m.getFullYear(), mo = m.getMonth();
    const first = (new Date(y, mo, 1).getDay() + 6) % 7, n = new Date(y, mo + 1, 0).getDate();
    const today = iso(new Date());
    const all = History.days.map(d => d[0]).sort();
    const minM = all.length ? all[0].slice(0, 7) : today.slice(0, 7), maxM = today.slice(0, 7);
    const cur = y + '-' + pad(mo + 1);
    let count = 0;
    let h = '<div class="cal-head"><button data-nav="-1"' + (cur <= minM ? ' disabled' : '') + ' aria-label="Previous month">' + ICON.left + '</button><b>' +
      m.toLocaleDateString(undefined, {month:'long', year:'numeric'}) + '</b><button data-nav="1"' + (cur >= maxM ? ' disabled' : '') + ' aria-label="Next month">' + ICON.right + '</button></div><div class="cal-grid">';
    const base = new Date(2024, 0, 1);
    for (let i = 0; i < 7; i++) h += '<div class="dow">' + new Date(2024, 0, 1 + i).toLocaleDateString(undefined, {weekday:'narrow'}) + '</div>';
    for (let i = 0; i < first; i++) h += '<span></span>';
    for (let d = 1; d <= n; d++) {
      const s = cur + '-' + pad(d), has = this.has.has(s);
      if (has) count++;
      h += '<button data-day="' + s + '" class="' + (has ? 'has' : '') + (s === today ? ' today' : '') + (s === History.day ? ' sel' : '') + '"' + (has ? '' : ' disabled') + '>' + d + '</button>';
    }
    h += '</div><div class="cal-foot"><span>' + (count ? count + (count === 1 ? ' day' : ' days') + ' with dictations' : 'No dictations this month') + '</span>' +
      (History.day ? '<button data-all>Show all days</button>' : '') + '</div>';
    el.innerHTML = h;
    el.querySelectorAll('[data-nav]').forEach(b => b.onclick = () => { this.month = new Date(y, mo + Number(b.dataset.nav), 1); this.draw(); });
    el.querySelectorAll('[data-day]').forEach(b => b.onclick = () => History.setDay(b.dataset.day));
    const all2 = el.querySelector('[data-all]'); if (all2) all2.onclick = () => History.setDay(null);
  },
};
$('cal-btn').onclick = () => Cal.open();

// ---- Dictionary --------------------------------------------------------------------------
const Dict = {
  rows: [], q: '', sel: new Set(), opened: false, anchor: null,
  async open(){ this.opened = true; await this.load(); },
  async load(){ this.rows = (await call('dict_list')) || []; this.render(); },
  search(q){ this.q = q.trim(); $('d-field').classList.toggle('has', !!q); this.render(); },
  visible(){
    const q = this.q.toLowerCase().replace(/\u2019/g, "'");
    return q ? this.rows.filter(r => (r.word + ' ' + (r.wrong || '')).toLowerCase().replace(/\u2019/g, "'").includes(q)) : this.rows;
  },
  render(){
    const list = $('d-list'), rows = this.visible();
    for (const id of [...this.sel]) if (!this.rows.find(r => r.id === id)) this.sel.delete(id);
    const n = this.rows.length;
    $('d-count').textContent = n ? (this.q ? rows.length + ' of ' + num(n) : num(n)) + (n === 1 ? ' entry' : ' entries') : '';
    if (!n) {
      list.innerHTML = '<div class="empty"><h3>Teach Dictum your words</h3><p>Add the names, brands and terms you use. Dictum will spell them exactly as you type them here, every time.</p>' +
        '<div class="examples"><span>Meenakshi</span><span>GroMo</span><span>Q3 roadmap</span></div><button class="btn primary" data-empty-add>' +
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>Add your first word</button></div>';
      list.querySelector('[data-empty-add]').onclick = () => this.add();
      this.bulkBar(); return;
    }
    if (!rows.length) { list.innerHTML = '<div class="empty"><h3>No matches</h3><p>Nothing in your dictionary contains \u201c' + esc(this.q) + '\u201d.</p></div>'; this.bulkBar(); return; }
    list.innerHTML = '<div class="dict-list">' + rows.map(r => '<div class="word' + (this.sel.has(r.id) ? ' sel' : '') + '" data-id="' + esc(r.id) + '">' +
      '<div class="w">' + (r.wrong ? '<span class="wrong">' + esc(r.wrong) + '</span><span class="arrow">' + ICON.arrow + '</span>' : '') + '<b>' + esc(r.word) + '</b>' +
      (r.source === 'import' ? '<span class="tag" title="Imported from file">Imported</span>' : '') + '</div>' +
      '<div class="acts"><button class="act" data-w="edit" data-tip="Edit" aria-label="Edit">' + ICON.pencil + '</button><button class="act" data-w="delete" data-tip="Delete" aria-label="Delete">' + ICON.trash + '</button></div></div>').join('') + '</div>' +
      (n > 200 ? '<p class="note">Dictum uses your 200 most recently edited entries on each dictation.</p>' : '');
    this.bulkBar();
  },
  bulkBar(){
    let bar = document.getElementById('bulk');
    if (!this.sel.size || tab !== 'dictionary') { if (bar) bar.remove(); return; }
    if (!bar) { bar = document.createElement('div'); bar.id = 'bulk'; bar.className = 'bulk'; document.querySelector('.main').appendChild(bar); }
    bar.innerHTML = '<span>' + this.sel.size + ' selected</span><button class="btn text" data-b="clear">Clear</button><button class="btn danger" data-b="delete">' + ICON.trash + 'Delete</button>';
    bar.querySelector('[data-b=clear]').onclick = () => { this.sel.clear(); this.render(); };
    bar.querySelector('[data-b=delete]').onclick = () => this.bulkDelete();
  },
  async bulkDelete(){
    const n = this.sel.size; if (!n) return;
    if (!await confirmBox('Delete ' + n + (n === 1 ? ' entry?' : ' entries?'), 'They are removed from your dictionary for good.', 'Delete', true)) return;
    const removed = await call('dict_delete', {ids: [...this.sel]});
    this.sel.clear(); await this.load();
    toast(removed === 1 ? '1 entry deleted' : removed + ' entries deleted');
  },
  form(entry){
    const edit = !!entry, fixed = edit && !!entry.wrong;
    const title = edit ? (fixed ? 'Edit replacement' : 'Edit word') : 'Add to dictionary';
    const wrongField = '<label class="lbl" for="f-wrong">Misspelling <span id="f-wrong-n"></span></label>' +
      '<input class="input" id="f-wrong" maxlength="60" spellcheck="false" autocomplete="off" placeholder="What Dictum writes instead">' +
      '<p class="help">Whenever Dictum writes this, it will write the word above instead.</p>';
    const m = modal('<h3>' + title + '</h3><p class="lead">' + (edit ? (fixed ? 'Change the word or the misspelling it replaces.' : 'Change how Dictum writes it.') : 'Type it exactly as it should be written, with the capitals and punctuation you want.') + '</p>' +
      '<label class="lbl" for="f-word"><span id="f-word-lbl" style="color:inherit;font-weight:500">' + (fixed ? 'Correct spelling' : 'Word') + '</span> <span id="f-word-n"></span></label>' +
      '<input class="input" id="f-word" maxlength="60" spellcheck="false" autocomplete="off" placeholder="e.g. Meenakshi">' +
      (!edit ? '<label class="toggle-row"><div><b>Correct a misspelling</b><small>For a word Dictum keeps getting wrong the same way.</small></div><span class="switch"><input type="checkbox" id="f-fix"><i></i></span></label>' +
        '<div class="reveal" id="f-wrong-wrap">' + wrongField + '</div>' : '') +
      (fixed ? '<div style="margin-top:16px">' + wrongField + '</div>' : '') +
      '<div class="err" id="f-err"></div><div class="foot"><button class="btn quiet" data-no>Cancel</button><button class="btn primary" data-yes>' + (edit ? 'Save changes' : 'Add word') + '</button></div>');
    const word = m.querySelector('#f-word'), wrong = m.querySelector('#f-wrong'), fix = m.querySelector('#f-fix'), err = m.querySelector('#f-err'), yes = m.querySelector('[data-yes]');
    if (edit) { word.value = entry.word; if (wrong) wrong.value = entry.wrong || ''; }
    const counter = (inp, out) => { const n = inp.value.length; m.querySelector(out).textContent = n >= 45 ? n + ' / 60' : ''; };
    const sync = () => {
      counter(word, '#f-word-n'); if (wrong) counter(wrong, '#f-wrong-n');
      const on = fixed || (fix && fix.checked);
      if (!edit && fix) { m.querySelector('#f-wrong-wrap').classList.toggle('on', on); m.querySelector('#f-word-lbl').textContent = on ? 'Correct spelling' : 'Word'; }
      yes.disabled = !word.value.trim() || (on && wrong && !wrong.value.trim());
      err.textContent = ''; word.classList.remove('bad'); if (wrong) wrong.classList.remove('bad');
    };
    [word, wrong].forEach(i => i && i.addEventListener('input', sync));
    if (fix) fix.onchange = () => { sync(); if (fix.checked) setTimeout(() => wrong.focus(), 60); };
    sync();
    const submit = async () => {
      if (yes.disabled) return;
      const on = fixed || (fix && fix.checked);
      const data = {word: word.value, wrong: on && wrong ? wrong.value : ''};
      yes.disabled = true;
      const res = edit ? await call('dict_edit', Object.assign({id: entry.id}, data)) : await call('dict_add', data);
      if (!res) { err.textContent = 'Something went wrong. Try again.'; yes.disabled = false; return; }
      if (res.error) {
        err.textContent = res.error; yes.disabled = false;
        (res.field === 'wrong' && wrong ? wrong : word).classList.add('bad'); return;
      }
      closeModal();
      if (edit && !res.changed) { toast('No changes made', false); return; }
      this.q = ''; $('d-q').value = ''; $('d-field').classList.remove('has');
      await this.load();
      toast(edit ? 'Saved' : '\u201c' + res.entry.word + '\u201d added');
      const row = document.querySelector('.word[data-id="' + res.entry.id + '"]');
      if (row) { row.scrollIntoView({block: 'nearest'}); row.animate([{background: 'rgba(47,158,91,.12)'}, {background: 'transparent'}], {duration: 1400, easing: 'ease-out'}); }
    };
    yes.onclick = submit;
    m.querySelector('[data-no]').onclick = closeModal;
    m.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.tagName === 'INPUT' && e.target.type !== 'checkbox') { e.preventDefault(); submit(); } });
    setTimeout(() => (fixed && wrong ? wrong : word).focus(), 40);
  },
  add(){ this.form(null); },
  async del(r){
    if (!await confirmBox('Delete \u201c' + r.word + '\u201d?', r.wrong ? 'Dictum will stop correcting \u201c' + r.wrong + '\u201d.' : 'Dictum will no longer look out for it.', 'Yes, delete it', true)) return;
    await call('dict_delete', {ids: [r.id]}); this.sel.delete(r.id); await this.load(); toast('Deleted');
  },
  async importFlow(){
    const m = modal('<h3>Import words</h3><p class="lead">Add many entries at once from a .csv file.</p>' +
      '<div class="drop">One word per line, or a misspelling and its correct spelling separated by a comma:<br><br><code>Meenakshi</code>&nbsp; <code>gro mo,GroMo</code><br><br>' +
      '<span style="color:var(--faint)">.csv only, up to 3 MB and 1,000 entries.</span><br><button class="btn primary" data-pick>Choose a .csv file</button></div>' +
      '<div class="err" id="i-err"></div><div class="foot"><button class="btn quiet" data-no>Cancel</button></div>');
    m.querySelector('[data-no]').onclick = closeModal;
    m.querySelector('[data-pick]').onclick = async () => {
      const res = await call('dict_pick_csv');
      if (!res || res.cancelled) return;
      if (res.error) { m.querySelector('#i-err').textContent = res.error; return; }
      this.preview(res);
    };
  },
  preview(res){
    const n = res.items.length, dup = res.duplicates, skip = res.skipped;
    if (!n) {
      const m = modal('<h3>Nothing new to import</h3><p class="lead">' + (dup ? 'All ' + num(dup) + (dup === 1 ? ' item already exists' : ' items already exist') + ' in your dictionary.' : 'The file had no entries Dictum could use.') + '</p>' +
        '<div class="foot"><button class="btn primary" data-yes>Done</button></div>');
      m.querySelector('[data-yes]').onclick = closeModal; return;
    }
    const m = modal('<h3>Import ' + num(n) + (n === 1 ? ' item' : ' items') + '</h3><p class="lead">Check them over. Nothing is saved until you import.</p>' +
      '<div class="preview">' + res.items.slice(0, 200).map(r => '<div>' + (r.wrong ? '<span class="wrong">' + esc(r.wrong) + '</span>' + ICON.arrow.replace('<svg', '<svg style="width:13px;height:13px;color:var(--faint)"') : '') + '<b style="font-weight:500">' + esc(r.word) + '</b></div>').join('') +
      (n > 200 ? '<div style="color:var(--faint)">and ' + num(n - 200) + ' more</div>' : '') + '</div>' +
      '<p class="summary">' + [dup ? num(dup) + (dup === 1 ? ' duplicate skipped' : ' duplicates skipped') : '', skip ? num(skip) + (skip === 1 ? ' row could not be read' : ' rows could not be read') : ''].filter(Boolean).join(' \u00b7 ') + '</p>' +
      '<div class="foot"><button class="btn quiet" data-no>Cancel</button><button class="btn primary" data-yes>Import ' + num(n) + (n === 1 ? ' item' : ' items') + '</button></div>');
    m.querySelector('[data-no]').onclick = closeModal;
    m.querySelector('[data-yes]').onclick = async e => {
      e.target.disabled = true;
      const out = await call('dict_import');
      const added = out ? out.added : 0;
      const d = modal('<div class="big-ok">' + ICON.check + '</div><h3>' + num(added) + (added === 1 ? ' item added' : ' items added') + '</h3><p class="lead">Dictum will use them from your next dictation.</p><div class="foot"><button class="btn primary" data-yes>Done!</button></div>');
      d.querySelector('[data-yes]').onclick = closeModal;
      this.q = ''; $('d-q').value = ''; $('d-field').classList.remove('has'); this.load();
    };
  },
};
$('d-add').onclick = () => Dict.add();
$('d-import').onclick = () => Dict.importFlow();
$('d-q').addEventListener('input', e => Dict.search(e.target.value));
$('d-clear').onclick = () => { $('d-q').value = ''; Dict.search(''); $('d-q').focus(); };
$('d-list').addEventListener('click', e => {
  const row = e.target.closest('.word'); if (!row) return;
  const r = Dict.rows.find(x => x.id === row.dataset.id); if (!r) return;
  const mod = MAC ? e.metaKey : e.ctrlKey;
  if (mod) { Dict.sel.has(r.id) ? Dict.sel.delete(r.id) : Dict.sel.add(r.id); Dict.render(); return; }
  if (Dict.sel.size) { Dict.sel.clear(); Dict.render(); return; }
  const b = e.target.closest('[data-w]');
  if (b && b.dataset.w === 'edit') Dict.form(r);
  else if (b && b.dataset.w === 'delete') Dict.del(r);
});
$('d-list').addEventListener('dblclick', e => { const row = e.target.closest('.word'); if (!row || e.target.closest('[data-w]')) return; const r = Dict.rows.find(x => x.id === row.dataset.id); if (r && !Dict.sel.size) Dict.form(r); });
handlers.dict_changed = () => { if (Dict.opened) Dict.load(); };

// ---- Settings ------------------------------------------------------------------------------
const Settings = {
  async open(){ INFO = (await call('info')) || INFO; this.render(); },
  render(){
    const s = INFO.settings, keys = INFO.keys;
    const sw = (name, on) => '<span class="switch"><input type="checkbox" data-set="' + name + '"' + (on ? ' checked' : '') + '><i></i></span>';
    const sel = (name, opts, val) => '<span class="select"><select data-set="' + name + '">' + opts.map(([v, l]) => '<option value="' + esc(v) + '"' + (String(v) === String(val) ? ' selected' : '') + '>' + esc(l) + '</option>').join('') + '</select>' + ICON.down + '</span>';
    const keyRow = (k, name, what) => '<div class="set"><div class="l"><b>' + name + '</b><small>' + what + '</small></div><span class="status ' + (keys[k] ? 'ok' : 'no') + '"><i></i>' + (keys[k] ? 'Connected' : 'Not set') + '</span><button class="btn quiet" data-open="setup_' + k + '">' + (keys[k] ? 'Change' : 'Add key') + '</button></div>';
    const where = MAC ? 'this Mac' : 'this PC';
    $('s-body').innerHTML =
      '<div class="set-group"><h2>Dictation</h2>' +
        '<div class="set"><div class="l"><b>Hotkey</b><small>Hold it to talk, double-tap it for hands-free.</small></div>' + sel('hotkey', INFO.hotkeys, s.hotkey) + '</div>' +
        '<div class="set"><div class="l"><b>Language</b><small>Hinglish keeps your Hindi words as you say them, written in English letters. English always writes English.</small></div><div class="seg" data-seg="language">' +
          INFO.languages.map(([v, l]) => '<button data-v="' + v + '" class="' + (s.language === v ? 'on' : '') + '">' + esc(l) + '</button>').join('') + '</div></div>' +
        '<div class="set"><div class="l"><b>Smart clean-up</b><small>Removes ums and repeats, applies your corrections and formats lists.</small></div>' + sw('cleanup', s.cleanup) + '</div>' +
        '<div class="set"><div class="l"><b>Keep my clipboard</b><small>Puts back whatever you had copied after Dictum types.</small></div>' + sw('restore_clipboard', s.restore_clipboard) + '</div>' +
        '<div class="set"><div class="l"><b>Open at login</b><small>Start Dictum when you sign in to ' + where + '.</small></div>' + sw('autostart', s.autostart) + '</div>' +
      '</div>' +
      '<div class="set-group"><h2>History</h2>' +
        '<div class="set"><div class="l"><b>Save history</b><small>Keep every dictation and its recording on ' + where + '. Nothing is ever uploaded.</small></div>' + sw('history', s.history) + '</div>' +
        '<div class="set"><div class="l"><b>Keep recordings for</b><small>Text stays until you delete it. Recordings use <span id="s-size">' + esc(INFO.audio_size) + '</span>.</small></div>' +
          sel('keep_audio_days', [[7,'1 week'],[30,'30 days'],[90,'90 days'],[365,'1 year'],[0,'Forever']], s.keep_audio_days) + '</div>' +
        '<div class="set"><div class="l"><b>Delete all history</b><small>Removes every dictation and recording from ' + where + '.</small></div><button class="btn quiet" data-delete-all style="color:#c63a22">Delete all</button></div>' +
      '</div>' +
      '<div class="set-group"><h2>Speech keys</h2>' +
        keyRow('groq', 'Groq', 'Speech recognition and clean-up.') + keyRow('deepgram', 'Deepgram', 'A second listener that runs at the same time, for accuracy.') +
      '</div>' +
      '<div class="set-group"><h2>About</h2>' +
        '<div class="set"><div class="l"><b>Dictum ' + esc(INFO.version) + '</b><small>Updates install by themselves.</small></div><button class="btn text" data-open="guide">Help guide</button><button class="btn text" data-open="log">Open log</button></div>' +
        '<div class="set"><div class="l"><b>Set up again</b><small>Walk through the microphone' + (MAC ? ', Accessibility' : '') + ' and keys again.</small></div><button class="btn quiet" data-open="setup">Open setup</button></div>' +
      '</div>';
    const body = $('s-body');
    body.querySelectorAll('[data-set]').forEach(el => el.onchange = async () => {
      const v = el.type === 'checkbox' ? el.checked : (el.dataset.set === 'keep_audio_days' ? Number(el.value) : el.value);
      if (el.dataset.set === 'history' && !v && !await confirmBox('Stop saving history?', 'New dictations will not be kept. What is already saved stays until you delete it.', 'Stop saving', false)) { el.checked = true; return; }
      if (el.dataset.set === 'keep_audio_days' && v && v < Number(INFO.settings.keep_audio_days || 1e9) &&
          !await confirmBox('Keep recordings for ' + el.options[el.selectedIndex].text + '?', 'Recordings older than that are deleted now. Their text stays.', 'Delete older recordings', true)) { el.value = INFO.settings.keep_audio_days; return; }
      const res = await call('set', {name: el.dataset.set, value: v});
      if (res) { INFO = res; this.render(); toast('Saved'); }
    });
    body.querySelectorAll('[data-seg] button').forEach(b => b.onclick = async () => {
      const res = await call('set', {name: b.parentNode.dataset.seg, value: b.dataset.v});
      if (res) { INFO = res; this.render(); toast('Saved'); }
    });
    body.querySelectorAll('[data-open]').forEach(b => b.onclick = () => call('open', {what: b.dataset.open}));
    body.querySelector('[data-delete-all]').onclick = async () => {
      if (!await confirmBox('Delete all history?', 'Every dictation and recording on ' + where + ' is removed. Your dictionary and settings stay. This cannot be undone.', 'Delete everything', true)) return;
      await History.stop(true);
      await call('delete_all'); INFO = (await call('info')) || INFO; this.render(); History.opened = false; toast('History deleted');
    };
  },
};
handlers.info = d => { INFO = d; foot(); if (tab === 'settings') Settings.render(); };

function foot(){
  $('side-foot').innerHTML = 'Hold <span class="hint-key">' + esc(INFO.hotkey_short) + '</span> to dictate.<br>Double-tap to keep talking hands-free.';
}

function bridgeReady(){
  const ok = () => (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.dictum) ||
                   (window.pywebview && window.pywebview.api && window.pywebview.api.message);
  return new Promise(resolve => {
    if (ok()) return resolve();
    window.addEventListener('pywebviewready', () => resolve(), {once: true});   // Windows: the bridge arrives after load
    let n = 0; const t = setInterval(() => { if (ok() || ++n > 200) { clearInterval(t); resolve(); } }, 50);
  });
}

(async function start(){
  await bridgeReady();
  INFO = await call('info');
  if (!INFO) return;
  foot();
  show(BOOT.tab);
})();
</script>
</body></html>
"""
