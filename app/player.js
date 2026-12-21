// LUCEO-Mut web prototype player.
// Plays screens exported from the Figma prototype (see build/README.md) and adds
// placeholder speech with the browser's built-in text-to-speech.
(() => {
  const M = window.MANIFEST;
  const stage = document.getElementById('stage');
  const sub = document.getElementById('subtitle');
  const settings = loadSettings();

  // ---------- state ----------
  let vars = {};
  let history = [];
  let visits = {}; // screen id -> times shown, for first-visit greetings
  let current = null;       // { id, el, timers }
  const resetVars = () => {
    vars = {};
    for (const [id, v] of Object.entries(M.vars)) if (v.t !== 'COLOR') vars[id] = v.v;
  };
  // problems seen while playing (read by the automated tests)
  const problems = [];
  const report = (msg) => { problems.push(msg); console.warn('[luceo]', msg); };
  addEventListener('error', (e) => report('script error: ' + e.message));

  // ---------- helpers ----------
  const img = (key) => {
    const [, , , w, h, pad] = M.cells[key];
    const el = document.createElement('img');
    el.src = 'img/' + key + '.webp';
    el.className = 'art';
    el.draggable = false;
    Object.assign(el.style, { left: -pad + 'px', top: -pad + 'px', width: w + 'px', height: h + 'px' });
    return el;
  };
  const box = (cls, b) => {
    const el = document.createElement('div');
    el.className = cls;
    Object.assign(el.style, { left: b[0] + 'px', top: b[1] + 'px', width: b[2] + 'px', height: b[3] + 'px' });
    return el;
  };
  const dur = (tr) => (tr && tr[1] ? tr[1] : 0.3);

  // ---------- variables / expressions ----------
  function ev(x) {
    if (x == null) return undefined;
    if (x.type === 'VARIABLE_ALIAS') return vars[(x.value && x.value.id) || x.id];
    if (x.type === 'EXPRESSION') {
      const f = x.value.expressionFunction;
      const a = x.value.expressionArguments.map(ev);
      switch (f) {
        case 'ADDITION': return a[0] + a[1];
        case 'SUBTRACTION': return a[0] - a[1];
        case 'MULTIPLICATION': return a[0] * a[1];
        case 'DIVISION': return a[0] / a[1];
        case 'EQUALS': return a[0] === a[1];
        case 'NOT_EQUAL': return a[0] !== a[1];
        case 'LESS_THAN': return a[0] < a[1];
        case 'LESS_THAN_OR_EQUAL': return a[0] <= a[1];
        case 'GREATER_THAN': return a[0] > a[1];
        case 'GREATER_THAN_OR_EQUAL': return a[0] >= a[1];
        case 'AND': return a.every(Boolean);
        case 'OR': return a.some(Boolean);
        case 'NOT': return !a[0];
        case 'NEGATE': return -a[0];
        default: console.warn('unsupported expression', f); return undefined;
      }
    }
    return x.value;
  }

  // ---------- actions ----------
  // ctx: chain of mounted layers, innermost first, so CHANGE_TO finds its own instance.
  function run(actions, ctx) {
    for (const a of actions) {
      if (a.type === 'NODE' && a.nav === 'CHANGE_TO') {
        const L = ctx.find((l) => l.def.v[a.d]);
        if (L) L.show(a.d, a.tr); else report('state change target not found: ' + a.d);
      } else if (a.type === 'NODE' && (a.nav === 'NAVIGATE' || a.nav === 'SWAP')) {
        go(a.d, a.tr, true);
      } else if (a.type === 'BACK') {
        back();
      } else if (a.type === 'SET_VARIABLE') {
        vars[a.vid] = ev(a.vv);
        refreshVarTexts();
      } else if (a.type === 'CONDITIONAL') {
        for (const blk of a.cb) {
          if (!blk.c || ev(blk.c)) { run(blk.a, ctx); break; }
        }
      } else {
        report('unsupported action: ' + a.type);
      }
    }
  }

  function bindReactions(el, reactions, ctx, timers, h) {
    const rs = reactions || [];
    const tap = rs.filter((r) => r.t === 'ON_CLICK' || r.t === 'ON_PRESS');
    const drag = rs.filter((r) => r.t === 'ON_DRAG');
    // a tap runs the click reactions; a node that only reacts to dragging also reacts to a tap
    const onTap = tap.length ? tap : drag;
    if (onTap.length) {
      el.classList.add('hot');
      el.__reactions = rs; // read by the automated tests
      let dragged = false;
      el.addEventListener('click', (e) => {
        e.stopPropagation();
        if (dragged) { dragged = false; return; }
        // a tap that leaves the screen first lets Bobby say the screen's reply to the child's answer
        if (holdForReply(onTap, () => byChild(() => onTap.forEach((r) => run(r.a, ctx))))) return;
        tapped(h, () => onTap.forEach((r) => run(r.a, ctx)));
      });
      if (drag.length) {
        el.addEventListener('pointerdown', (e) => {
          const x0 = e.clientX, y0 = e.clientY;
          const up = (u) => {
            removeEventListener('pointerup', up);
            if (Math.hypot(u.clientX - x0, u.clientY - y0) > 10) {
              dragged = true;
              tapped(h, () => drag.forEach((r) => run(r.a, ctx)));
              setTimeout(() => (dragged = false), 0);
            }
          };
          addEventListener('pointerup', up);
        });
      }
    }
    for (const r of rs) {
      if (r.t === 'AFTER_TIMEOUT') timers.push(setTimeout(() => run(r.a, ctx), (r.to || 0) * 1000));
      else if (!['ON_CLICK', 'ON_PRESS', 'ON_DRAG'].includes(r.t)) report('unsupported trigger: ' + r.t);
    }
  }

  // Run what a tap does and let Bobby say everything that belongs to it as one line, in this order:
  // the name or line of the tapped picture (h.say), the reply to it, and a line for something that is now complete (s.when).
  function tapped(h, act) {
    const c = current;
    const open = ((c && c.s.when) || []).filter(([vid, v]) => vars[vid] !== v);
    const token = speakToken, wait = c && c.afterTimer;
    byChild(act);
    if (!c || current !== c) return;
    const reply = speakToken !== token ? lastLine : '';
    const done = open.filter(([vid, v]) => vars[vid] === v).map(([, , line]) => line);
    const say = h && h.say && (h.name || !reply) ? h.say : '';
    if (!say && !done.length) return;
    let after = '';
    if (c.afterTimer !== wait) { clearTimeout(c.afterTimer); after = c.s.after; }
    speak([say, reply, after, ...done].filter(Boolean).join(' '));
  }

  // texts bound to prototype variables (e.g. the harvest points counter) are drawn live
  function varText(t) {
    const el = box('vartext', t.b);
    el.dataset.vid = t.vid;
    const w = /bold/i.test(t.sty) ? 700 : /semi/i.test(t.sty) ? 600 : /medium/i.test(t.sty) ? 500 : 400;
    Object.assign(el.style, {
      fontFamily: "'" + t.fam + "', Poppins, system-ui, sans-serif", fontWeight: w, fontSize: t.fs + 'px', color: t.col,
      textAlign: (t.al || 'LEFT').toLowerCase(), lineHeight: t.b[3] + 'px', whiteSpace: 'nowrap',
    });
    el.textContent = vars[t.vid] ?? '';
    return el;
  }
  function refreshVarTexts() {
    for (const el of document.querySelectorAll('#stage .vartext')) el.textContent = vars[el.dataset.vid] ?? '';
    // pictures and tap spots that only show while a variable is true (e.g. the fog on the map)
    for (const el of document.querySelectorAll('#stage [data-while]')) el.style.display = vars[el.dataset.while] ? '' : 'none';
    // component pictures whose variant follows a variable (e.g. the worry chosen on M5-04, shown on M5-05)
    boundLayers = boundLayers.filter((L) => L.wrap.isConnected);
    for (const L of boundLayers) L.show(boundVariant(L.def), null);
  }
  let boundLayers = [];
  const boundVariant = (def) => {
    const want = String(vars[def.bind.vid]);
    return Object.keys(def.v).find((id) => def.v[id].pv === want) || def.cur;
  };
  const showWhile = (el, vid) => { el.dataset.while = vid; el.style.display = vars[vid] ? '' : 'none'; };

  // ---------- entrance animations ----------
  // Screens play a video of their Figma entrance animation, then show the sharp still picture.
  // Interactive parts on top get their own Figma keyframes, replayed with the Web Animations API.
  const EASE = {
    LINEAR: (t) => t,
    EASE_IN: (t) => t * t * t,
    EASE_OUT: (t) => 1 - Math.pow(1 - t, 3),
    EASE_IN_AND_OUT: (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2),
    GENTLE: (t) => 1 - Math.pow(1 - t, 4),
    BOUNCY: (t) => { const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2); },
  };
  // value of one Figma keyframe track at time t (keys: [time, value, easing])
  function trackAt(keys, t) {
    if (t <= keys[0][0]) return keys[0][1];
    for (let i = 1; i < keys.length; i++) {
      const [t1, v1, e] = keys[i], [t0, v0] = keys[i - 1];
      if (t <= t1) {
        const k = (EASE[e] || EASE.EASE_OUT)((t - t0) / (t1 - t0 || 1));
        return Array.isArray(v1) ? v1.map((v, j) => v0[j] + (v - v0[j]) * k) : v0 + (v1 - v0) * k;
      }
    }
    return keys[keys.length - 1][1];
  }
  function animateLayer(el, tracks) {
    if (!settings.motion || !el.animate) return;
    const all = Object.values(tracks).flat();
    const end = Math.max(...all.map((k) => k[0]));
    if (!(end > 0)) return;
    const op = tracks.OPACITY, tx = tracks.TRANSLATION_X, ty = tracks.TRANSLATION_Y, sc = tracks.SCALE_XY;
    const opEnd = op ? op[op.length - 1][1] || 1 : 1;
    const frames = [];
    for (let t = 0; t <= end + 1e-6; t += 1 / 30) {
      const f = { offset: Math.min(1, t / end) };
      if (op) f.opacity = Math.max(0, Math.min(1, trackAt(op, t) / opEnd));
      const x = tx ? trackAt(tx, t) : 0, y = ty ? trackAt(ty, t) : 0, k = sc ? trackAt(sc, t) : [1, 1];
      f.transform = `translate(${x}px, ${y}px) scale(${k[0]}, ${k[1]})`;
      frames.push(f);
    }
    frames[frames.length - 1].offset = 1;
    el.style.transformOrigin = 'center';
    el.animate(frames, { duration: end * 1000, fill: 'backwards', easing: 'linear' });
  }
  function playScreenVideo(next, onEnd) {
    const s = next.s;
    if (!s.video || !settings.motion) return false;
    const still = next.el.querySelector('img.art');
    const v = document.createElement('video');
    v.className = 'art screenvideo';
    v.muted = true; v.playsInline = true; v.preload = 'auto';
    Object.assign(v.style, { left: '0px', top: '0px', width: s.w + 'px', height: s.h + 'px' });
    v.src = s.video;
    still.style.visibility = 'hidden';
    still.after(v);
    // live texts (e.g. the points counter) fade in together with the pill they sit on
    for (const t of next.el.querySelectorAll('.vartext')) {
      if (t.animate) t.animate([{ opacity: 0, offset: 0 }, { opacity: 0, offset: 0.5 }, { opacity: 1, offset: 1 }], { duration: 900, fill: 'backwards' });
    }
    const done = () => { if (!v.isConnected) return; still.style.visibility = ''; v.remove(); if (onEnd) onEnd(); };
    v.addEventListener('ended', done);
    v.addEventListener('error', done);
    next.timers.push(setTimeout(done, 8000)); // safety net
    const p = v.play();
    if (p && p.catch) p.catch(done);
    return true;
  }

  // ---------- interactive layers (Figma component instances) ----------
  function mountLayer(def, parent, ctx, owner) {
    const wrap = box('layer', [def.b[0], def.b[1], def.b[2], def.b[3]]);
    parent.appendChild(wrap);
    const L = { def, wrap, cur: null, el: null, timers: [], children: [] };
    const chain = [L, ...ctx];

    L.clear = () => {
      L.timers.forEach(clearTimeout); L.timers = [];
      L.children.forEach((c) => c.clear()); L.children = [];
    };
    L.show = (vid, tr) => {
      if (L.cur === vid) return;
      const v = def.v[vid];
      L.clear();
      const el = document.createElement('div');
      el.className = 'variant';
      el.appendChild(img(v.img));
      for (const h of v.hot || []) { const hb = box('hs', h.b); el.appendChild(hb); bindReactions(hb, h.r, chain, L.timers, h); }
      for (const c of v.layers || []) L.children.push(mountLayer(c, el, chain, L));
      for (const r of v.rep || []) el.appendChild(replayBtn(r));
      for (const t of v.vt || []) el.appendChild(varText(t));
      bindReactions(document.createElement('div'), (v.r || []).filter((r) => r.t === 'AFTER_TIMEOUT'), chain, L.timers);
      // a click on the variant itself (variant-level ON_CLICK)
      const own = (v.r || []).filter((r) => r.t !== 'AFTER_TIMEOUT');
      if (own.length) { const hb = box('hs', [0, 0, v.w, v.h]); el.prepend(hb); bindReactions(hb, own, chain, L.timers); }
      const old = L.el;
      wrap.appendChild(el);
      if (old && tr) {
        const d = dur(tr);
        el.style.opacity = 0;
        el.style.transition = old.style.transition = `opacity ${d}s ease-out`;
        void el.offsetWidth; el.style.opacity = 1; old.style.opacity = 0;
        setTimeout(() => old.remove(), d * 1000 + 50);
      } else if (old) old.remove();
      const first = L.cur === null;
      L.el = el; L.cur = vid;
      onVariantShown(def, v, first);
    };
    if (def.bind) { boundLayers.push(L); L.show(boundVariant(def)); } else L.show(def.cur);
    return L;
  }

  // praise toasts say their text out loud when they appear;
  // quiz parts named "… (speaks feedback)" read Bobby's feedback once the child has answered
  function onVariantShown(def, v, first) {
    if (/praise toast/i.test(def.n) && /shown/i.test(v.n) && def.say) speak(def.say);
    if (!first && /speaks feedback/i.test(def.n) && v.rep && v.rep.length) speak(v.rep[0].text);
    // Bobby's reply to a choice (speech_de.json key "CODE | Variant name")
    if (!first && v.say) speak(v.say);
    if (!first && childActing > 0) childUsed(def, v);
  }

  // ---------- replies after the child acts (speech_de.json "CODE | after" / "CODE | after all") ----------
  // Bobby's scripted reaction comes after the child has chosen, pressed or collected something,
  // never together with the question when the screen opens. Timers and looping animations don't count.
  let childActing = 0;
  function byChild(fn) { childActing++; try { fn(); } finally { childActing--; } }
  const tapLayers = (s) => s.layers.filter((d) => Object.values(d.v).some((v) => (v.hot && v.hot.length) || (v.r || []).some((r) => r.t !== 'AFTER_TIMEOUT')));
  function childUsed(def, v) {
    const c = current; if (!c) return;
    c.used = c.used || new Set();
    c.used.add(def.k);
    const s = c.s;
    if (s.afterAll && !c.afterAllDone && tapLayers(s).every((d) => c.used.has(d.k))) {
      c.afterAllDone = true; c.afterDone = true; clearTimeout(c.afterTimer);
      return speak(v.say ? v.say + ' ' + s.afterAll : s.afterAll);
    }
    if (s.after && !c.afterDone) {
      c.afterDone = true;
      if (v.say) { speak(v.say + ' ' + s.after); return; }
      // a short pause, so a child pressing the cushion several times hears it once they stop
      clearTimeout(c.afterTimer);
      c.afterTimer = setTimeout(() => { if (current === c) speak(s.after); }, 900);
      c.timers.push(c.afterTimer);
    }
  }
  const leaves = (acts) => acts.some((a) => (a.type === 'NODE' && a.nav === 'NAVIGATE') || a.type === 'BACK' || (a.cb || []).some((b) => leaves(b.a)));
  // on screens where the answer itself moves on (no tappable parts), say the reply first, then go
  function holdForReply(reactions, go) {
    const c = current;
    if (!c || !c.s.after || c.afterDone || tapLayers(c.s).length || !reactions.some((r) => leaves(r.a))) return false;
    c.afterDone = true;
    speak(c.s.after, () => { if (current === c) go(); });
    return true;
  }

  function replayBtn(r) {
    const b = box('hs replay', r.b);
    b.title = 'Nochmal hören';
    if (r.vid) showWhile(b, r.vid);
    b.addEventListener('click', (e) => {
      e.stopPropagation();
      // a spoken tap spot (speech_de.json "CODE | tap …") also passes the tap on to a hotspot underneath, e.g. a gate that may open;
      // if that hotspot leaves the screen (an answer button), Bobby finishes the reply first
      const under = r.tap && document.elementsFromPoint(e.clientX, e.clientY).find((x) => x !== b && x.classList.contains('hs') && !x.classList.contains('replay') && !x.classList.contains('frame'));
      const c = current;
      if (under && (under.__reactions || []).some((rr) => leaves(rr.a))) speak(r.text, () => { if (current === c) under.click(); });
      else { speak(r.text); if (under) under.click(); }
    });
    return b;
  }

  // ---------- screens ----------
  function build(id) {
    const s = M.screens[id];
    const el = document.createElement('div');
    el.className = 'screen';
    el.style.width = s.w + 'px'; el.style.height = s.h + 'px';
    el.appendChild(img(s.img));
    // the same screen with a variable-bound layer shown (Figma: layer visibility bound to a variable)
    for (const v of s.vis || []) { const vi = box('layer vis', v.b); vi.appendChild(img(v.img)); showWhile(vi, v.vid); el.appendChild(vi); }
    const timers = [];
    const layers = [];
    // frame-level click = anywhere on the screen that isn't another hotspot
    const frameClick = (s.r || []).filter((r) => r.t !== 'AFTER_TIMEOUT');
    if (frameClick.length) { const hb = box('hs frame', [0, 0, s.w, s.h]); el.appendChild(hb); bindReactions(hb, frameClick, [], timers); }
    // tap Bobby to hear the screen again; he lies under the other tap areas, so they keep working
    const again = (hb) => { hb.title = 'Nochmal hören'; hb.addEventListener('click', (e) => { e.stopPropagation(); speak(screenSpeech(s, visits[id] === 1)); }); el.appendChild(hb); };
    // (on a screen that is one big tappable layer, like the feeling wave, he has to lie on top of it)
    const covered = s.layers.some((d) => d.b[2] >= s.w - 1 && d.b[3] >= s.h - 1);
    const bobbies = () => (s.bobby || []).forEach((b) => again(box('hs replay bobby', b)));
    if (!covered) bobbies();
    for (const h of s.hot) { const hb = box('hs', h.b); if (h.vid) showWhile(hb, h.vid); el.appendChild(hb); bindReactions(hb, h.r, [], timers, h); }
    for (const d of s.layers) {
      const L = mountLayer(d, el, [], null);
      layers.push(L);
      const lt = (s.lt || []).find(([b]) => b.every((v, i) => Math.abs(v - d.b[i]) < 0.6));
      if (lt) animateLayer(L.wrap, lt[1]);
    }
    if (covered) bobbies();
    for (const r of s.rep) el.appendChild(replayBtn(r));
    for (const t of s.vt || []) el.appendChild(varText(t));
    if (s.again) { // no Bobby on this screen: a small one in the corner does the same
      const b = box('hs replay again', [...s.again, 36, 36]);
      b.innerHTML = '<img src="bobby.png" alt="" draggable="false"><svg viewBox="0 0 16 16"><circle cx="8" cy="8" r="8" fill="#1476B8"/><path d="M11.6 8A3.6 3.6 0 1 1 10.4 5.3" fill="none" stroke="#fff" stroke-width="1.6" stroke-linecap="round"/><path d="M11.9 3.2v2.9H9" fill="none" stroke="#fff" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
      again(b);
    }
    el.addEventListener('click', () => flashHotspots(el));
    return { id, el, timers, layers, s };
  }

  function go(id, tr, push) {
    if (!M.screens[id]) { report('link leads outside the build: ' + id); return endCard(); }
    if (push && current) history.push(current.id);
    const next = build(id);
    const old = current;
    stopSpeech();
    if (old) { old.timers.forEach(clearTimeout); old.layers.forEach((l) => l.clear()); old.el.style.pointerEvents = 'none'; }
    stage.appendChild(next.el);
    // a screen reached by smart animate whose video is that animation: the video is the transition,
    // so cut straight to it and start the screen's timers once it has played (as in Figma)
    const startTimers = () => { if (current === next) bindReactions(document.createElement('div'), (next.s.r || []).filter((r) => r.t === 'AFTER_TIMEOUT'), [], next.timers); };
    const smart = !!(old && tr && tr[0] === 'SMART_ANIMATE');
    const playing = playScreenVideo(next, smart ? startTimers : null);
    const viaVideo = smart && playing;
    const d = viaVideo ? 0.05 : old ? dur(tr) : 0.4;
    next.el.style.opacity = 0;
    next.el.style.transition = `opacity ${d}s ease-out`;
    void next.el.offsetWidth; next.el.style.opacity = 1;
    if (old) setTimeout(() => old.el.remove(), d * 1000 + 60);
    current = next;
    // screen-level timers start once the screen is in
    if (!viaVideo) startTimers();
    visits[id] = (visits[id] || 0) + 1;
    setTimeout(() => { if (current === next) speak(screenSpeech(next.s, visits[id] === 1)); }, d * 1000 + 250);
    fit();
    updateMenu();
  }

  function back() {
    // skip the facilitator-only Unity hand-off screens, so "back" returns to the exercise
    let id = history.pop();
    while (id && M.screens[id] && M.screens[id].part === 'unity' && history.length) id = history.pop();
    if (id) go(id, ['DISSOLVE', 0.3], false);
  }

  // speech is a line, or { first, again } for screens that greet differently on the first visit
  // or { vid, yes, no } for a line that depends on a prototype variable (e.g. fog on the map or not)
  function screenSpeech(s, first) {
    const pick = (sp) => {
      if (sp && typeof sp === 'object' && 'vid' in sp) return pick(vars[sp.vid] ? sp.yes : sp.no);
      if (sp && typeof sp === 'object') return first ? sp.first : sp.again;
      return sp;
    };
    if (s.speech) return pick(s.speech);
    return s.rep.filter((r) => !r.vid).map((r) => r.text).join(' ');
  }

  function endCard() {
    stopSpeech();
    document.getElementById('endcard').hidden = false;
  }

  function restart() {
    document.getElementById('endcard').hidden = true;
    resetVars();
    history = [];
    visits = {};
    if (current) { current.timers.forEach(clearTimeout); current.layers.forEach((l) => l.clear()); current.el.remove(); current = null; }
    go(M.start, null, false);
  }

  function flashHotspots(el) {
    if (!settings.hints) return;
    el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash');
  }

  // ---------- speech (placeholder voice) ----------
  let voice = null;
  const CLIP_OPTION = '__recorded';
  // ---------- recorded voice (voice.js + voice/*.mp3, made by build/make_voice.py) ----------
  const CLIPS = window.LUCEO_VOICE || {};
  const hasClips = Object.keys(CLIPS).length > 0;
  const cleanLine = (t) => t.replace(/[„“”"‚‘]/g, '').replace(/\s+/g, ' ').trim(); // must match norm() in make_voice.py
  // the clips for a line: one recording, or several in a row when the player joined lines (reply + "after" line);
  // null if any part has no recording, then the browser voice says the whole line
  function clipsFor(t) {
    if (!hasClips || settings.clips === false) return null;
    if (CLIPS[t]) return [CLIPS[t]];
    for (let i = t.lastIndexOf(' '); i > 0; i = t.lastIndexOf(' ', i - 1)) {
      const head = CLIPS[t.slice(0, i)];
      const rest = head && clipsFor(t.slice(i + 1));
      if (rest) return [head, ...rest];
    }
    return null;
  }
  const player = new Audio();
  function stopClip() { player.onended = player.onerror = null; player.pause(); }
  function playClips(list, token, onDone, onFail) {
    const [c, ...rest] = list;
    player.onended = () => { if (token !== speakToken) return; if (rest.length) playClips(rest, token, onDone, onFail); else onDone(); };
    let failed = false; // a broken clip reports twice (error event + rejected play)
    const fail = () => { if (!failed && token === speakToken) { failed = true; stopClip(); onFail(); } };
    player.onerror = fail;
    player.src = 'voice/' + c[0];
    player.defaultPlaybackRate = player.playbackRate = clipRate(); // loading a clip resets to the default rate
    const p = player.play();
    // a newer line interrupting this one also rejects play(); only a real failure falls back
    if (p && p.catch) p.catch((e) => { if (e.name !== 'AbortError') fail(); });
  }
  const clipRate = () => settings.rate / 0.95; // the default tempo plays recordings unchanged

  function pickVoice() {
    const vs = germanVoices();
    voice = vs.find((v) => v.name === settings.voice)
      || vs.find((v) => /natural/i.test(v.name) && /amala|katja|seraphina|louisa/i.test(v.name))
      || vs.find((v) => /natural/i.test(v.name))
      || vs.find((v) => /google deutsch/i.test(v.name))
      || vs.find((v) => /katja|hedda/i.test(v.name))
      || vs[0] || null;
    const warn = document.getElementById('voiceWarn');
    if (warn) warn.hidden = hasClips || vs.length > 0 || !speechSynthesis.getVoices().length;
    fillVoiceList();
  }
  function germanVoices() { return speechSynthesis.getVoices().filter((v) => /^de/i.test(v.lang)); }
  if ('speechSynthesis' in window) { pickVoice(); speechSynthesis.onvoiceschanged = pickVoice; }

  let speakToken = 0, lastLine = '';
  // done (optional) runs once Bobby has finished this line, or after a reading-time fallback
  function speak(text, done) {
    let finished = false;
    const finish = () => { if (!finished && done) { finished = true; done(); } };
    const tts = 'speechSynthesis' in window;
    const clean = cleanLine(text || '');
    const clips = settings.voiceOn && clean ? clipsFor(clean) : null;
    if (!clean || (!tts && !clips)) { if (done) setTimeout(finish, 300); return; }
    stopClip();
    if (tts) speechSynthesis.cancel();
    const token = ++speakToken;
    lastLine = text;
    showSub(clean);
    const ended = () => { if (token === speakToken) { hideSubSoon(); setTimeout(finish, 250); } };
    if (clips) {
      if (done) setTimeout(finish, clips.reduce((n, c) => n + c[1], 0) / clipRate() * 1000 + 3000);
      playClips(clips, token, ended, () => { if (tts) sayWithBrowser(clean, token, ended); else ended(); });
      return;
    }
    if (done) setTimeout(finish, Math.min(15000, (settings.voiceOn ? 1500 : 600) + clean.length * (settings.voiceOn ? 85 : 45)));
    if (settings.voiceOn) sayWithBrowser(clean, token, ended);
  }
  function sayWithBrowser(clean, token, ended) {
    // speak sentence by sentence: long utterances get cut off in some browsers
    // the scripts mark speaking pauses with dashes (–), so break the utterances there as well
    const parts = (clean.match(/[^.!?…–]+[.!?…–]*\s*/g) || [clean]).map((p) => p.replace(/–/g, '').trim()).filter(Boolean);
    parts.forEach((p, i) => {
      const u = new SpeechSynthesisUtterance(p);
      if (voice) u.voice = voice;
      u.lang = 'de-DE';
      u.rate = settings.rate; u.pitch = 1.15;
      if (i === parts.length - 1) u.onend = ended;
      speechSynthesis.speak(u);
    });
  }
  function stopSpeech() { speakToken++; stopClip(); if ('speechSynthesis' in window) speechSynthesis.cancel(); sub.hidden = true; }
  let subTimer;
  function showSub(t) {
    clearTimeout(subTimer);
    sub.textContent = t;
    sub.hidden = !settings.subtitles;
    if (!settings.voiceOn) hideSubSoon(Math.max(3000, t.length * 70));
  }
  function hideSubSoon(ms = 1200) { clearTimeout(subTimer); subTimer = setTimeout(() => (sub.hidden = true), ms); }

  // ---------- layout ----------
  function fit() {
    const s = current ? current.s : { w: 798, h: 368 };
    const k = Math.min(innerWidth / s.w, innerHeight / s.h) * 0.98;
    stage.style.width = s.w + 'px'; stage.style.height = s.h + 'px';
    stage.style.transform = `translate(-50%, -50%) scale(${k})`;
  }
  addEventListener('resize', fit);

  // ---------- facilitator menu ----------
  const menu = document.getElementById('menu');
  function updateMenu() {
    const list = document.getElementById('screens');
    if (!list.childElementCount) {
      const PARTS = [['onboarding', 'Onboarding'], ['map', 'Karte mit Tor + Bergwelt (Mut-Abenteuer)'], ['hub', 'Hauptmenü (HUB-02/03: alte Karten zum Vergleich)'], ['l1', 'Modul 1 · Lektion 1'], ['l3', 'Modul 1 · Lektion 3'],
        ['m2', 'Modul 2 · Vor der Klasse präsentieren'], ['mw5', 'Modul 2 · Sorgen vor dem Einschlafen'],
        ['mw4', 'Modul 2 · Fehler annehmen'], ['v2', 'Simones Feedback 26.11 · v2 (im Ablauf)'], ['dl', 'Drehbuch-Zeilen · L3-19, M5-03, L3-20/21 (im Ablauf)'], ['rev', 'Simones Feedback · erste Runde + zum Vergleich'], ['unity', 'Unity-Übergaben (Testleitung)']];
      for (const [part, title] of PARTS) {
        const items = Object.entries(M.screens).filter(([, s]) => s.part === part);
        if (!items.length) continue;
        const h = document.createElement('h3'); h.textContent = title; list.appendChild(h);
        const grid = document.createElement('div'); grid.className = 'grid'; list.appendChild(grid);
        for (const [id, s] of items.sort((a, b) => a[1].n.localeCompare(b[1].n, 'de', { numeric: true }))) {
          const b = document.createElement('button');
          b.textContent = s.n; b.dataset.id = id;
          b.onclick = () => { toggleMenu(false); go(id, ['DISSOLVE', 0.3], true); };
          grid.appendChild(b);
        }
      }
    }
    for (const b of list.querySelectorAll('button')) b.classList.toggle('on', !!current && b.dataset.id === current.id);
  }
  function fillVoiceList() {
    const sel = document.getElementById('voice');
    if (!sel) return;
    sel.innerHTML = '';
    const rec = hasClips && settings.clips !== false;
    if (hasClips) { const o = document.createElement('option'); o.value = CLIP_OPTION; o.textContent = 'Bobby (aufgenommen)'; o.selected = rec; sel.appendChild(o); }
    for (const v of germanVoices()) {
      const o = document.createElement('option'); o.value = v.name; o.textContent = `${v.name} (${v.lang})`;
      if (!rec && voice && v.name === voice.name) o.selected = true;
      sel.appendChild(o);
    }
  }
  function toggleMenu(open = menu.hidden) { menu.hidden = !open; }
  document.getElementById('menuBtn').onclick = () => toggleMenu();
  document.getElementById('closeMenu').onclick = () => toggleMenu(false);
  document.getElementById('restart').onclick = () => { toggleMenu(false); restart(); };
  // test lead shortcut: as if Lesson 3 (end of Module 1) was finished, then open the map
  document.getElementById('unlockM2').onclick = () => {
    for (const [id, v] of Object.entries(M.vars)) { if (v.n === 'm1/lesson 3 done') vars[id] = true; if (v.n === 'm1/map fog') vars[id] = false; }
    toggleMenu(false);
    // the map with the glowing gate (lesson 3 done), else any map screen
    const maps = Object.keys(M.screens).filter((id) => M.screens[id].part === 'map');
    const map = maps.find((id) => /gate ready/.test(M.screens[id].n)) || maps[0];
    if (map) go(map, ['DISSOLVE', 0.3], true); else refreshVarTexts();
  };
  document.getElementById('endRestart').onclick = restart;
  document.getElementById('endBack').onclick = () => { document.getElementById('endcard').hidden = true; back(); };
  const bindToggle = (id, key) => {
    const el = document.getElementById(id); el.checked = settings[key];
    el.onchange = () => { settings[key] = el.checked; saveSettings(); if (key === 'subtitles' && !el.checked) sub.hidden = true; };
  };
  bindToggle('optVoice', 'voiceOn'); bindToggle('optSubs', 'subtitles'); bindToggle('optHints', 'hints'); bindToggle('optMotion', 'motion');
  document.getElementById('voice').onchange = (e) => { settings.clips = e.target.value === CLIP_OPTION; if (!settings.clips) settings.voice = e.target.value; saveSettings(); pickVoice(); speak('Hallo! Ich bin Bobby.'); };
  const rate = document.getElementById('rate'); rate.value = settings.rate;
  rate.oninput = () => { settings.rate = +rate.value; saveSettings(); };

  addEventListener('keydown', (e) => {
    if (e.target.tagName === 'SELECT' || e.target.tagName === 'INPUT') return;
    if (e.key === 'Escape') toggleMenu();
    else if (e.key === 'r' || e.key === 'R') current && speak(screenSpeech(current.s, visits[current.id] === 1));
    else if (e.key === 'Backspace') { e.preventDefault(); back(); }
    else if (e.key === 'f' || e.key === 'F') toggleFullscreen();
    else if (e.key === 's' || e.key === 'S') { settings.subtitles = !settings.subtitles; document.getElementById('optSubs').checked = settings.subtitles; saveSettings(); }
  });
  function toggleFullscreen() {
    if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen().catch(() => {});
  }

  function loadSettings() {
    const d = { voiceOn: true, subtitles: false, hints: true, rate: 0.95, voice: '', clips: true, motion: true };
    try { return Object.assign(d, JSON.parse(localStorage.getItem('luceo-player') || '{}')); } catch (e) { return d; }
  }
  function saveSettings() { try { localStorage.setItem('luceo-player', JSON.stringify(settings)); } catch (e) {} }

  // ---------- start ----------
  // preload every image so state changes never flash
  const keys = Object.keys(M.cells);
  let loaded = 0;
  const bar = document.getElementById('progress');
  keys.forEach((k) => {
    const i = new Image();
    i.onload = i.onerror = () => { loaded++; bar.style.width = (100 * loaded / keys.length) + '%'; if (loaded === keys.length) document.getElementById('startBtn').disabled = false; };
    i.src = 'img/' + k + '.webp';
  });
  document.getElementById('startBtn').onclick = () => {
    document.getElementById('start').hidden = true;
    if (settings.fullscreen !== false) toggleFullscreen();
    // speech needs one user gesture before the browser allows it
    if ('speechSynthesis' in window) speechSynthesis.speak(new SpeechSynthesisUtterance(''));
    resetVars();
    go(M.start, null, false);
  };
  fit();
  // hooks for the automated tests
  window.__luceo = { go: (id) => go(id, ['DISSOLVE', 0.3], true), restart, problems, vars: () => vars, current: () => current && current.id, settings };

  // index.html?motiontest — checks the entrance animations and writes the result into <body data-motiontest>
  if (/[?&]motiontest\b/.test(location.search)) {
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
    (async () => {
      while (document.getElementById('startBtn').disabled) await sleep(100);
      settings.voiceOn = false; settings.motion = true;
      document.getElementById('startBtn').click();
      const out = {};
      go('381:3126', null, false); await sleep(300);
      const wraps = () => [...current.el.querySelectorAll(':scope > .layer')];
      out.fruitsEarly = wraps().map((w) => (+getComputedStyle(w).opacity).toFixed(2)).join(',');
      out.videoPlaying = !!current.el.querySelector('video');
      await sleep(4500);
      out.fruitsLate = wraps().map((w) => (+getComputedStyle(w).opacity).toFixed(2)).join(',');
      out.videoDone = !current.el.querySelector('video') && current.el.querySelector('img.art').style.visibility === '';
      let withVideo = 0, ended = 0;
      for (const id of Object.keys(M.screens).filter((k) => M.screens[k].video).slice(0, 12)) {
        go(id, null, true); withVideo++; await sleep(5200);
        if (!current.el.querySelector('video')) ended++;
      }
      out.videosEnded = ended + '/' + withVideo;
      out.problems = problems;
      document.body.dataset.motiontest = JSON.stringify(out);
    })();
  }

  // index.html?selftest — plays through the app by itself and writes the result into <body data-selftest>
  if (/[?&]selftest\b/.test(location.search)) {
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
    (async () => {
      while (document.getElementById('startBtn').disabled) await sleep(100);
      settings.voiceOn = false;
      document.getElementById('startBtn').click();
      const seen = new Set(); let taps = 0;
      for (let walk = 0; walk < 3; walk++) {
        restart();
        for (let step = 0; step < 150; step++) {
          await sleep(200);
          if (!document.getElementById('endcard').hidden) { document.getElementById('endcard').hidden = true; break; }
          seen.add(current.id);
          const hs = [...current.el.querySelectorAll('.hs.hot')];
          if (!hs.length) continue;
          hs[Math.floor(Math.random() * hs.length)].click(); taps++;
        }
      }
      document.body.dataset.selftest = JSON.stringify({ screensSeen: seen.size, taps, problems });
    })();
  }
})();
