// Landing page motion and the live demo.
(function () {
  'use strict';
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const $ = (id) => document.getElementById(id);
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const INK = (a) => 'rgba(20,19,17,' + a + ')';
  const NIB = (a) => 'rgba(232,69,44,' + a + ')';

  // ---- the pill: voice drawn as a stroke of ink trailing from a nib ----------
  const pills = [];
  function Pill(el) {
    this.el = el; this.cv = el.querySelector('canvas'); this.g = this.cv.getContext('2d');
    this.hist = []; this.mode = 'idle'; this.level = 0; this.live = 0; this.think = 0; this.acc = 0; this.source = null;
    pills.push(this);
  }
  Pill.prototype.show = function (mode) {
    this.mode = mode;
    this.el.classList.toggle('on', mode !== 'idle');
    this.el.classList.toggle('thinking', mode === 'think');
  };
  Pill.prototype.draw = function (dt, now) {
    const el = this.el, w = el.clientWidth, h = el.clientHeight;
    if (!w) return;
    const dpr = window.devicePixelRatio || 1, cv = this.cv, g = this.g;
    if (cv.width !== Math.round(w * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
    g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
    this.acc += dt;
    while (this.acc > 1 / 31) {                      // readings arrive as they do from a microphone
      this.acc -= 1 / 31;
      let v = 0;
      if (this.mode === 'talk') v = this.source ? this.source() : Math.max(0, this.level * (0.62 + 0.38 * Math.sin(now / 83) * Math.sin(now / 211)));
      this.hist.push(v); if (this.hist.length > 48) this.hist.shift();
    }
    const hist = this.hist, target = this.mode === 'talk' ? (hist[hist.length - 1] || 0) : 0;
    this.live += (target - this.live) * (target > this.live ? 0.4 : 0.14);
    this.think += ((this.mode === 'think' ? 1 : 0) - this.think) * 0.13;
    const think = this.think, on = 1 - think, pad = 20, left0 = parseFloat(el.dataset.inset || 0);
    const right = w - pad, len = Math.max(24, Math.min(112, w - 2 * pad - left0)), left = right - len, cy = h / 2;
    const rule = g.createLinearGradient(left, 0, right, 0);
    rule.addColorStop(0, INK(0)); rule.addColorStop(0.35, INK(0.16 + 0.1 * think)); rule.addColorStop(1, INK(0.22 + 0.1 * think));
    g.fillStyle = rule; g.fillRect(left, cy - 0.5, len, 1);
    if (on > 0.02) {
      const n = 34, top = [];
      for (let k = 0; k <= n; k++) {
        const u = k / n, px = left + u * len, pos = hist.length - 1 - (right - px) / (len / 40);
        const i = Math.floor(pos), f = pos - i, v0 = hist[i] || 0, v1 = hist[i + 1] === undefined ? v0 : hist[i + 1];
        const taper = Math.min(1, (1 - u) * 7) * (0.3 + 0.7 * Math.pow(u, 0.6)) * Math.min(1, u * 9);
        const breath = 0.035 * (1 + Math.sin(now / 480 + u * 9)) * Math.min(1, (1 - u) * 5);
        top.push([px, 0.6 + (Math.pow(Math.max(0, v0 + (v1 - v0) * f), 0.85) * taper + breath) * 11 * on]);
      }
      top[0][1] = top[n][1] = 0.5;
      g.beginPath(); g.moveTo(top[0][0], cy - top[0][1]);
      for (let k = 1; k <= n; k++) g.quadraticCurveTo(top[k - 1][0], cy - top[k - 1][1], (top[k - 1][0] + top[k][0]) / 2, cy - (top[k - 1][1] + top[k][1]) / 2);
      g.lineTo(top[n][0], cy + top[n][1]);
      for (let k = n - 1; k >= 0; k--) g.quadraticCurveTo(top[k + 1][0], cy + top[k + 1][1], (top[k + 1][0] + top[k][0]) / 2, cy + (top[k + 1][1] + top[k][1]) / 2);
      g.closePath();
      const fade = g.createLinearGradient(left, 0, right, 0);
      fade.addColorStop(0, INK(0)); fade.addColorStop(0.42, INK(0.7 * on)); fade.addColorStop(1, INK(0.94 * on));
      g.fillStyle = fade; g.fill();
      g.fillStyle = NIB((0.08 + 0.14 * this.live) * on); g.beginPath(); g.arc(right, cy, 3.6 + 3.4 * this.live, 0, 7); g.fill();
      g.fillStyle = NIB(on); g.beginPath(); g.arc(right, cy, 2.6, 0, 7); g.fill();
    }
    if (think > 0.02) {
      const pos = left - 18 + ((now / 1050) % 1) * (len + 36), glow = g.createLinearGradient(pos - 30, 0, pos + 6, 0);
      glow.addColorStop(0, INK(0)); glow.addColorStop(0.7, INK(0.95 * think)); glow.addColorStop(1, INK(0));
      g.save(); g.beginPath(); g.rect(left, cy - 2, len, 4); g.clip(); g.fillStyle = glow; g.fillRect(pos - 30, cy - 0.9, 36, 1.8); g.restore();
    }
  };

  // ---- hero: slow ribbons of ink that lean toward the pointer ------------------
  const ink = $('ink'), ig = ink.getContext('2d');
  let pointerY = 0.5, pointerX = 0.5;
  addEventListener('pointermove', (e) => { pointerX = e.clientX / innerWidth; pointerY = e.clientY / innerHeight; }, { passive: true });
  function drawInk(now) {
    const w = ink.clientWidth, h = ink.clientHeight, dpr = Math.min(2, window.devicePixelRatio || 1);
    if (!w || scrollY > h) return;
    if (ink.width !== Math.round(w * dpr)) { ink.width = Math.round(w * dpr); ink.height = Math.round(h * dpr); }
    ig.setTransform(dpr, 0, 0, dpr, 0, 0); ig.clearRect(0, 0, w, h);
    const t = now / 1000;
    for (let r = 0; r < 3; r++) {
      const base = h * (0.34 + r * 0.17) + (pointerY - 0.5) * 30 * (r + 1);
      const top = [], n = 60;
      for (let k = 0; k <= n; k++) {
        const u = k / n, x = u * w;
        const sway = Math.sin(u * 5.2 + t * (0.22 + r * 0.07) + r * 2.1) * 34 + Math.sin(u * 11 - t * 0.31 + r) * 12;
        const pull = Math.exp(-Math.pow((u - pointerX) * 3.2, 2)) * (pointerY - 0.5) * 60;
        const thick = (6 + 26 * Math.pow(Math.sin(u * Math.PI), 1.4) * (0.55 + 0.45 * Math.sin(u * 7 + t * 0.6 + r * 1.3))) * (1 - r * 0.18);
        top.push([x, base + sway + pull, Math.max(1.2, thick)]);
      }
      ig.beginPath(); ig.moveTo(top[0][0], top[0][1] - top[0][2]);
      for (let k = 1; k <= n; k++) ig.lineTo(top[k][0], top[k][1] - top[k][2]);
      for (let k = n; k >= 0; k--) ig.lineTo(top[k][0], top[k][1] + top[k][2]);
      ig.closePath();
      const grad = ig.createLinearGradient(0, 0, w, 0), a = 0.05 - r * 0.012;
      grad.addColorStop(0, INK(0)); grad.addColorStop(0.3, INK(a)); grad.addColorStop(0.75, INK(a * 1.25)); grad.addColorStop(1, INK(0));
      ig.fillStyle = grad; ig.fill();
    }
  }

  // ---- one animation loop for everything ---------------------------------------
  let last = performance.now();
  function frame(now) {
    const dt = Math.min(0.05, (now - last) / 1000); last = now;
    if (!document.hidden) { drawInk(now); for (const p of pills) p.draw(dt, now); }
    requestAnimationFrame(frame);
  }
  if (!reduce) requestAnimationFrame(frame);
  const seen = (el, fn, threshold) => new IntersectionObserver((e) => fn(e[0].isIntersecting), { threshold: threshold || 0.25 }).observe(el);

  // ---- live demo ----------------------------------------------------------------
  const heard = $('heard'), written = $('written'), key = $('key'), hint = $('key-hint'), appName = $('demo-app');
  const stagePill = new Pill($('pill'));
  const SCENES = [
    { app: 'Messages', said: "hey um let's meet tomorrow, no wait, let's meet on wednesday", lines: ["Hey, let's meet on Wednesday."] },
    { app: 'Notes', said: 'three things for tomorrow first finish the deck second call the vendor third book flights to mumbai',
      lines: ['Three things for tomorrow:', '1. Finish the deck', '2. Call the vendor', '3. Book flights to Mumbai'] },
    { app: 'Mail', said: 'so I I think we should, we should move the launch to uh next month', lines: ['I think we should move the launch to next month.'] },
  ];
  function land(lines, instant) {
    written.innerHTML = '';
    lines.forEach((line, i) => {
      const s = document.createElement('span'); s.textContent = line; written.appendChild(s);
      if (i < lines.length - 1) written.appendChild(document.createTextNode('\n'));
      if (instant) s.classList.add('in'); else setTimeout(() => s.classList.add('in'), 90 + i * (110 + Math.random() * 70));
    });
    const c = document.createElement('span'); c.className = 'caret in'; written.appendChild(c);
  }
  let mode = 'watch', run = 0, stageVisible = false;
  seen($('stage'), (v) => { stageVisible = v; }, 0.2);

  async function playScene(scene, id) {
    const alive = () => id === run && mode === 'watch';
    appName.textContent = scene.app; heard.style.opacity = 1; heard.innerHTML = ''; written.innerHTML = '<span class="caret in"></span>';
    await wait(700); if (!alive()) return;
    key.classList.add('down'); hint.textContent = 'listening'; stagePill.show('talk');
    await wait(380);
    for (const w of scene.said.split(' ')) {
      if (!alive()) return;
      stagePill.level = 0.55 + Math.random() * 0.45;
      const b = document.createElement('b'); b.textContent = w + ' '; heard.appendChild(b);
      await wait(120 + w.length * 26 + Math.random() * 90);
      if (/,$/.test(w)) { stagePill.level = 0.06; await wait(330); }
    }
    stagePill.level = 0; await wait(260); if (!alive()) return;
    key.classList.remove('down'); hint.textContent = 'hold to talk'; stagePill.show('think');
    await wait(820); if (!alive()) return;
    stagePill.show('idle'); heard.style.opacity = 0.35; land(scene.lines, false);
    await wait(3400);
  }
  async function watchLoop() {
    const id = ++run; let i = 0;
    while (id === run && mode === 'watch') {
      if (stageVisible && !document.hidden) { await playScene(SCENES[i % SCENES.length], id); i++; } else await wait(300);
    }
  }

  // Try it yourself: the browser's own speech recognition, tidied by simple rules.
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const touch = matchMedia('(hover: none)').matches;
  let rec = null, mic = null, analyser = null, buf = null, holding = false, finalText = '', interim = '';
  function micLevel() {
    if (!analyser) return 0;
    analyser.getFloatTimeDomainData(buf);
    let sum = 0; for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
    const db = 20 * Math.log10(Math.max(1e-5, Math.sqrt(sum / buf.length)));
    return Math.min(1, Math.max(0, (db + 52) / 38));
  }
  function tidy(raw) {
    let s = ' ' + raw.toLowerCase().replace(/[.,!?]/g, ' ').replace(/\s+/g, ' ').trim() + ' ';
    // a correction: keep what came after it, starting from the word it restarts on
    s = s.replace(/^(.*?) (?:no wait|no sorry|actually no|scratch that|no no|sorry i mean) (.+)$/, (m, before, after) => {
      const a = before.trim().split(' '), b = after.trim().split(' ');
      const at = a.lastIndexOf(b[0]);
      return ' ' + (at >= 0 ? a.slice(0, at) : a.slice(0, -1)).concat(b).join(' ') + ' ';
    });
    s = s.replace(/ (?:um+|uh+|erm+|er|hmm+|you know|i mean|kind of|sort of)(?= )/g, '');
    s = s.replace(/\b(\w+(?: \w+)?)(?: \1\b)+/g, '$1').trim();
    if (!s) return '';
    s = s.replace(/\bi\b/g, 'I').replace(/\bi'm\b/g, "I'm");
    const days = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'];
    s = s.split(' ').map((w) => (days.includes(w) ? w[0].toUpperCase() + w.slice(1) : w)).join(' ');
    return s[0].toUpperCase() + s.slice(1) + (/^(who|what|when|where|why|how|can|could|is|are|do|does|will|should)\b/i.test(s) ? '?' : '.');
  }
  function say(text) { $('talk-hint').innerHTML = text; }
  async function startHold() {
    if (holding || mode !== 'try') return;
    holding = true; finalText = ''; interim = '';
    $('hold').classList.add('down');
    try {
      if (!mic) {
        mic = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
        const ctx = new (window.AudioContext || window.webkitAudioContext)();
        analyser = ctx.createAnalyser(); analyser.fftSize = 1024; buf = new Float32Array(analyser.fftSize);
        ctx.createMediaStreamSource(mic).connect(analyser);
        stagePill.source = micLevel;
      }
    } catch (e) {
      holding = false; $('hold').classList.remove('down');
      say('Your browser did not allow the microphone. Allow it in the address bar and try again.'); return;
    }
    if (!holding) return;                              // released while the browser was asking
    heard.style.opacity = 1; heard.innerHTML = ''; written.innerHTML = '<span class="caret in"></span>';
    stagePill.show('talk'); say('Listening. Let go when you are done.');
    if (Recognition) {
      rec = new Recognition(); rec.continuous = true; rec.interimResults = true; rec.lang = 'en-IN';
      rec.onresult = (e) => {
        finalText = ''; interim = '';
        for (let i = 0; i < e.results.length; i++) (e.results[i].isFinal ? (finalText += e.results[i][0].transcript + ' ') : (interim += e.results[i][0].transcript));
        heard.innerHTML = ''; const b = document.createElement('b'); b.textContent = (finalText + interim).toLowerCase(); heard.appendChild(b);
      };
      rec.onerror = () => {};
      try { rec.start(); } catch (e) { rec = null; }
    }
  }
  async function endHold() {
    if (!holding) return;
    holding = false; $('hold').classList.remove('down');
    stagePill.show('think'); say('Writing it up...');
    if (rec) { const r = rec; rec = null; await new Promise((res) => { r.onend = res; try { r.stop(); } catch (e) { res(); } setTimeout(res, 1500); }); }
    await wait(450);
    stagePill.show('idle');
    const text = tidy(finalText + interim);
    if (!Recognition) { say('This browser cannot turn speech into text on a web page. Try Chrome or Safari.'); return; }
    if (!text) { say("Didn't catch that. Hold, speak, then let go."); return; }
    heard.style.opacity = 0.35; land([text], false);
    say('That was your browser. The app hears better and cleans up far more. <a href="/download">Get Dictum</a>');
  }
  function setMode(next) {
    mode = next; run++;
    $('mode-watch').classList.toggle('on', next === 'watch'); $('mode-try').classList.toggle('on', next === 'try');
    $('talk').hidden = next !== 'try'; $('keycap').style.display = next === 'try' ? 'none' : '';
    stagePill.show('idle'); stagePill.source = next === 'try' && analyser ? micLevel : null;
    key.classList.remove('down'); heard.innerHTML = ''; heard.style.opacity = 1; written.innerHTML = '<span class="caret in"></span>';
    if (next === 'watch') {
      $('demo-note').textContent = 'A scripted example. Switch to Try it yourself to use your own voice.';
      if (mic) { mic.getTracks().forEach((t) => t.stop()); mic = null; analyser = null; }
      watchLoop();
    } else {
      appName.textContent = 'Your turn';
      $('demo-note').textContent = 'This preview runs in your browser, which does the listening. Nothing is sent to us.';
      say(touch ? 'Hold the button and say a sentence' : 'Hold the button, or hold your <b>' + (document.documentElement.dataset.os === 'win' ? 'Alt' : '&#8997; Option') + '</b> key, and say a sentence');
    }
  }
  $('mode-watch').onclick = () => setMode('watch');
  $('mode-try').onclick = () => setMode('try');
  const holdBtn = $('hold');
  holdBtn.addEventListener('pointerdown', (e) => { e.preventDefault(); holdBtn.setPointerCapture(e.pointerId); startHold(); });
  holdBtn.addEventListener('pointerup', endHold); holdBtn.addEventListener('pointercancel', endHold);
  addEventListener('keydown', (e) => { if (e.key === 'Alt' && mode === 'try' && stageVisible && !e.repeat) { e.preventDefault(); startHold(); } });
  addEventListener('keyup', (e) => { if (e.key === 'Alt') { if (mode === 'try') e.preventDefault(); endHold(); } });   // no browser menu on Windows
  addEventListener('blur', endHold);

  // ---- before / after -------------------------------------------------------------
  const FIXES = [
    { words: ['hey', "-let's", '-meet', '-tomorrow', '-no', '-wait', "let's", 'meet', 'on', 'wednesday'], out: "Hey, let's meet on Wednesday." },
    { words: ['-um', '-so', '-I', 'I', 'think', '-we', '-should', 'we', 'should', 'move', 'the', 'launch', 'to', '-uh', 'next', 'month'], out: 'I think we should move the launch to next month.' },
    { words: ['three', 'things', 'for', 'tomorrow', '-first', 'finish', 'the', 'deck', '-second', 'call', 'the', 'vendor', '-third', 'book', 'flights', 'to', 'mumbai'],
      out: 'Three things for tomorrow:\n1. Finish the deck\n2. Call the vendor\n3. Book flights to Mumbai' },
    { words: ['send', 'the', 'q3', 'deck', 'to', '-arav', '+Aarav', 'and', '-meenaxi', '+Meenakshi'], out: 'Send the Q3 deck to Aarav and Meenakshi.' },
  ];
  const line = $('morph-line'), state = $('morph-state');
  let fixRun = 0, fixIndex = 0, morphSeen = false;
  async function playFix(i) {
    const id = ++fixRun, fix = FIXES[i]; fixIndex = i;
    document.querySelectorAll('#fix-tabs button').forEach((b) => b.classList.toggle('on', +b.dataset.i === i));
    state.textContent = 'You said'; state.classList.remove('done'); line.classList.remove('final'); line.innerHTML = '';
    for (const w of fix.words) {
      const s = document.createElement('span'); s.textContent = w.replace(/^[-+]/, '') + ' ';
      if (w[0] === '-') s.className = 'cut'; if (w[0] === '+') s.className = 'add';
      line.appendChild(s);
    }
    if (reduce) { line.classList.add('final'); line.textContent = fix.out; state.textContent = 'Dictum wrote'; return; }
    await wait(1100); if (id !== fixRun) return;
    const cuts = [...line.querySelectorAll('.cut')];
    for (const c of cuts) { c.classList.add('struck'); await wait(90 + Math.random() * 110); if (id !== fixRun) return; }
    await wait(650); if (id !== fixRun) return;
    cuts.forEach((c, k) => setTimeout(() => { c.style.width = c.offsetWidth + 'px'; c.offsetWidth; c.classList.add('gone'); }, k * 45));
    line.querySelectorAll('.add').forEach((a, k) => setTimeout(() => a.classList.add('in'), 200 + k * 160));
    await wait(1000 + cuts.length * 45); if (id !== fixRun) return;
    line.classList.add('fade'); await wait(260); if (id !== fixRun) return;
    line.innerHTML = ''; line.classList.add('final'); line.textContent = fix.out; line.classList.remove('fade');
    state.textContent = 'Dictum wrote'; state.classList.add('done');
  }
  document.querySelectorAll('#fix-tabs button').forEach((b) => (b.onclick = () => playFix(+b.dataset.i)));
  $('morph-replay').onclick = () => playFix(fixIndex);
  seen($('morph'), (v) => { if (v && !morphSeen) { morphSeen = true; playFix(0); } }, 0.4);

  // ---- anywhere you can type ---------------------------------------------------------
  const wins = [...document.querySelectorAll('#desk .win')], deskPill = new Pill($('desk-pill'));
  let deskRun = 0, deskVisible = false, deskIndex = 0;
  async function playApp(i, auto) {
    const id = ++deskRun; deskIndex = i;
    document.querySelectorAll('#app-tabs button').forEach((b) => b.classList.toggle('on', +b.dataset.i === i));
    wins.forEach((w, k) => w.classList.toggle('on', k === i));
    const body = wins[i].querySelector('.body'); body.textContent = ''; body.classList.remove('in');
    if (reduce) { body.textContent = body.dataset.text; body.classList.add('in'); return; }
    await wait(650); if (id !== deskRun) return;
    deskPill.show('talk');
    for (let k = 0; k < 14; k++) { deskPill.level = k % 5 === 4 ? 0.08 : 0.5 + Math.random() * 0.5; await wait(120 + Math.random() * 90); if (id !== deskRun) return; }
    deskPill.level = 0; deskPill.show('think'); await wait(700); if (id !== deskRun) return;
    deskPill.show('idle'); body.textContent = body.dataset.text; body.offsetWidth; body.classList.add('in');
    await wait(3000); if (id !== deskRun || !auto) return;
    while (!deskVisible || document.hidden) { await wait(300); if (id !== deskRun) return; }
    playApp((i + 1) % wins.length, true);
  }
  document.querySelectorAll('#app-tabs button').forEach((b) => (b.onclick = () => playApp(+b.dataset.i, true)));
  let deskStarted = false;
  seen($('desk'), (v) => { deskVisible = v; if (v && !deskStarted) { deskStarted = true; playApp(0, true); } }, 0.3);

  // ---- small loops in the feature tiles --------------------------------------------------
  if (!reduce) {
    const secs = $('secs'), bar = $('secs-bar');
    (async function speed() {
      for (;;) {
        bar.style.transition = 'none'; bar.style.width = '0'; secs.textContent = '0.0'; await wait(900);
        const total = 0.8 + Math.random() * 0.3, t0 = performance.now();
        bar.style.transition = 'width ' + total + 's cubic-bezier(.3,.7,.3,1)'; bar.style.width = '100%';
        for (;;) { const t = (performance.now() - t0) / 1000; secs.textContent = Math.min(total, t).toFixed(1); if (t >= total) break; await wait(50); }
        await wait(2200);
      }
    })();
    const lockPill = new Pill($('lock-pill')); lockPill.el.dataset.inset = 56;
    (async function lock() {
      const t1 = $('tap1'), t2 = $('tap2'), time = $('lock-time');
      for (;;) {
        lockPill.show('idle'); time.textContent = '0:00'; await wait(900);
        t1.classList.add('down'); await wait(130); t1.classList.remove('down'); await wait(150);
        t2.classList.add('down'); await wait(130); t2.classList.remove('down');
        lockPill.show('talk');
        for (let s = 0; s < 7; s++) {
          time.textContent = '0:0' + s;
          for (let k = 0; k < 6; k++) { lockPill.level = k === 5 && s % 2 ? 0.05 : 0.45 + Math.random() * 0.55; await wait(160 + Math.random() * 30); }
        }
        lockPill.level = 0; t2.classList.add('down'); await wait(140); t2.classList.remove('down'); lockPill.show('think'); await wait(900);
      }
    })();
    (async function chips() {
      const chip = $('chip-new'), names = ['Koramangala', 'Bengaluru', 'Figma', 'Dr. Iyer'];
      for (let i = 0; ; i++) {
        const name = names[i % names.length]; chip.textContent = ''; chip.classList.add('typing'); chip.classList.remove('set');
        await wait(700);
        for (const ch of name) { chip.textContent += ch; await wait(70 + Math.random() * 60); }
        await wait(350); chip.classList.remove('typing'); chip.classList.add('set'); await wait(2400);
      }
    })();
    (async function log() {
      const list = $('log'), lines = ['Can you send me the updated numbers?', "Hey, let's meet on Wednesday.", 'Book a table for six at eight.', 'Send the Q3 deck to Aarav.', 'Running ten minutes late.'];
      for (let i = 0; ; i++) {
        await wait(2600);
        const li = document.createElement('li'); li.textContent = lines[i % lines.length]; li.className = 'new';
        list.insertBefore(li, list.firstChild); li.offsetWidth; li.classList.remove('new');
        if (list.children.length > 4) list.removeChild(list.lastChild);
      }
    })();
  }

  if (reduce) { appName.textContent = SCENES[0].app; heard.innerHTML = '<b>' + SCENES[0].said + '</b>'; land(SCENES[0].lines, true); }
  else watchLoop();
})();
