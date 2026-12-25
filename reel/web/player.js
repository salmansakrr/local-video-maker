'use strict';
/* Plays the takes one after another with everything on top, so a change is seen without making the video. The sums here are the ones in edit.py. */
const ENTER = .36, easing = x => 1 - (1 - clamp(x, 0, 1)) ** 3, soft = x => { x = clamp(x, 0, 1); return x * x * (3 - 2 * x); };
/* where something is at a moment: keys are [seconds, value, value, ...] */
function between(keys, t) { const k = [...keys].sort((a, b) => a[0] - b[0]); if (t <= k[0][0]) return k[0].slice(1); for (let i = 1; i < k.length; i++) if (t < k[i][0]) { const a = k[i - 1], b = k[i], p = soft((t - a[0]) / Math.max(1e-6, b[0] - a[0])); return a.slice(1).map((v, n) => v + (b[n + 1] - v) * p); } return k.at(-1).slice(1); }
const crossOf = c => c.enter_long || ENTER, isOff = k => (R.plan.edit.off || []).includes(k);
const dark = c => { const n = parseInt((c || '#ffd84d').slice(1), 16); return .3 * (n >> 16) + .59 * (n >> 8 & 255) + .11 * (n & 255) > 140 ? '#121216' : '#fff'; };
function capParts(said, hot, style, accent = '#ffd84d') { return said.flatMap((w, n) => { const on = n === hot && style !== 'plain'; return [el('span', on ? { style: style === 'box' ? { background: accent, color: dark(accent), borderRadius: '.16em', padding: '0 .1em', margin: '0 -.1em', textShadow: 'none' } : { color: accent } } : {}, w), ' ']; }); }
class Player {
  constructor(view, clock, button) {
    Object.assign(this, { view, clock, button, i: 0, pos: 0, on: false, a: 0, tracks: [], pops: [], tops: new Map() });
    this.v = [0, 1].map(() => el('video', { playsInline: true, preload: 'auto' })); this.img = el('img', { class: 'still', alt: '', onload: () => this.view.isConnected && !this.on && this.over() }); this.v.forEach(v => v.addEventListener('loadedmetadata', () => this.view.isConnected && !this.on && this.clip() && this.over())); this.card = el('div', { class: 'card', dir: 'auto' }); this.pic = el('div', { class: 'pic' });
    this.ghost = el('div', { class: 'pic ghost_', hidden: true }); this.dim = el('div', { class: 'dim' }); this.vig = el('div', { class: 'dim' }); this.back = el('div', { class: 'behind' }); this.fx = el('div', { class: 'dim fx' }); this.top = el('div', { class: 'tops' }); this.lab = el('div', { class: 'lab', dir: 'auto' }); this.cap = el('div', { class: 'cap', dir: 'auto', title: 'Drag to move, press to change the words' }); this.none = el('div', { class: 'none', hidden: true }, 'Your film is empty. Put a video or a picture on the line below.');
    this.lines = [el('i', { class: 'guide up', hidden: true }), el('i', { class: 'guide across', hidden: true })];
    this.pic.append(this.back, ...this.v, this.img, this.vig, this.card); view.append(this.pic, this.fx, this.ghost, this.dim, this.top, this.lab, this.cap, this.none, ...this.lines); this.tick = this.tick.bind(this);
    button.onclick = () => this.on ? this.halt() : this.start(); view.onclick = e => { if (this.held) { this.held = false; return; } if (!this.cap.contains(e.target) && !this.top.contains(e.target)) button.click(); };
    this.cap.onpointerdown = e => { this.halt(true); const c = this.clip(), first = c.caption_y || R.plan.edit.caption?.y || .73, h = view.clientHeight; drag(e, (x, y) => { this.held = true; c.caption_y = round(clamp(first + y / h, .06, .95), 3); this.over(); }, went => { if (went) return save(); at = this.i; choose('clip'); const t = inTake(c, this.pos), i = c.captions.findIndex(k => t >= k[1] - .02 && t < k[2]); document.querySelector(`[data-cap="${i}"]`)?.focus(); }); };
  }
  clip(i = this.i) { return R.plan.edit.clips[i]; }
  ready(v, i, t) { const c = this.clip(i), u = isShot(c) && fileOf(c); if (!u) return; if (v.dataset.u !== u) { v.src = u; v.dataset.u = u; } if (Math.abs(v.currentTime - t) > .012) v.currentTime = t; v.playbackRate = v.defaultPlaybackRate = speedOf(c); v.muted = !!c.mute || !!this.silent || isOff('film'); v.volume = Math.min(1, c.volume ?? 1); }
  go(i, pos, quiet) {
    this.halt(true); const all = R.plan.edit.clips; this.none.hidden = !!all.length; this.i = clamp(i, 0, Math.max(0, all.length - 1)); const c = this.clip(); if (!c) { this.pos = 0; this.pic.style.visibility = 'hidden'; this.cap.replaceChildren(); this.key = ''; this.lab.hidden = true; this.clock.textContent = '0:00:00'; return; } this.pic.style.visibility = '';
    this.pos = clamp(pos, 0, Math.max(0, lengthOf(c) - .02)); if (isShot(c)) this.ready(this.v[this.a], this.i, c.in + this.pos * speedOf(c)); this.face(); this.over(); if (at !== this.i) { at = this.i; if (picked.kind === 'clip' && !quiet) { timeline(); inspect(); } } }
  goto(t, quiet) { this.set = true; const [n, s] = placeAt(Math.max(0, t)) || [1, 0]; this.go(n - 1, s, quiet); }
  nudge(n) { const was = this.i; this.goto(now_() + n / rate() + (n > 0 ? .001 : -.001), true); if (was !== this.i && picked.kind === 'clip') { timeline(); inspect(); } }
  moment() { this.halt(true); const c = this.clip(), f = isShot(c) && fileOf(c); return { at: now_(), clip: this.i + 1, ...(f ? { file: f.split('/').slice(3).join('/'), inside: inTake(c, this.pos) } : {}) }; }
  face() {
    const c = this.clip(); this.v.forEach((v, n) => { v.classList.toggle('on', isShot(c) && n === this.a); }); this.img.classList.toggle('on', !!c.picture); this.card.classList.toggle('on', !!c.card); [...this.v, this.img, this.back].forEach(n => { n.style.filter = filterOf(c); n.classList.toggle('whole', c.fit === 'whole'); }); this.vig.style.background = cornersOf(c); this.vig.style.opacity = 1; this.behind(c);
    if (c.picture) { const u = fileOf(c); if (this.img.getAttribute('src') !== u) this.img.src = u; }
    if (c.card) { const k = c.card; Object.assign(this.card.style, { background: k.back || '#0b0d12', color: k.text || '#fff' }); this.card.replaceChildren(...(k.lines || []).map(t => el('div', {}, t)), k.accent ? el('div', { style: { color: k.color || '#ffb000' } }, k.accent) : '', ...(k.small || []).map(t => el('small', {}, t)), k.button ? el('small', { class: 'go', style: { background: k.color || '#ffb000', color: dark(k.color || '#ffb000') } }, k.button) : '', k.note ? el('small', {}, k.note) : ''); }
  }
  /* when the whole picture is shown, the space around it is the same picture out of focus */
  behind(c) { this.back.hidden = c.fit !== 'whole'; if (this.back.hidden) return; const u = fileOf(c); if (c.picture) this.back.style.backgroundImage = `url(${u})`; else thumb(u, Math.round((c.in + (c.out - c.in) / 2) * 5) / 5).then(t => { if (t) this.back.style.backgroundImage = `url(${t})`; }); }
  /* zoom, the point it looks at and its turn, at a moment of a clip */
  sits(c, pos) { if (c.keys?.length) return between(c.keys, inTake(c, pos)); const z = Array.isArray(c.zoom) ? c.zoom : [c.zoom || 1, c.zoom || 1], o = c.center || [.5, .45]; return [z[0] + (z[1] - z[0]) * clamp(pos / Math.max(.1, lengthOf(c)), 0, 1), o[0], o[1], c.turn || 0]; }
  /* puts a picture in the frame the way the film will cut it */
  put_(n, c, pos) {
    const W = this.view.clientWidth || 1, H = this.view.clientHeight || 1, w = n.videoWidth || n.naturalWidth || n.width || W, h = n.videoHeight || n.naturalHeight || n.height || H; let [z, cx, cy, turn] = this.sits(c, pos); z = Math.max(1, z);
    const all = c.fit === 'whole' && Math.abs(w / h - W / H) > .01, s = (all ? Math.min(W / w, H / h) : Math.max(W / w, H / h)) * z, x = all ? (w * s - W) / 2 : clamp(cx * w * s - W / 2, 0, Math.max(0, w * s - W)), y = all ? (h * s - H) / 2 : clamp(cy * h * s - H / 2, 0, Math.max(0, h * s - H)), ew = w * s, eh = h * s;
    Object.assign(n.style, { width: ew / W * 100 + '%', height: eh / H * 100 + '%', left: -x / W * 100 + '%', top: -y / H * 100 + '%', transformOrigin: `${(W / 2 + x) / ew * 100}% ${(H / 2 + y) / eh * 100}%`, transform: `${turn ? `rotate(${turn}deg)` : ''}${c.flip ? ` translateX(${2 * (ew / 2 - W / 2 - x) / ew * 100}%) scaleX(-1)` : ''}` || 'none' });
  }
  /* effects: the same sums as motion.py */
  effect(c, q) {
    const name = c.card ? '' : c.effect, p = c.effect_power ?? .6, W = this.view.clientWidth, H = this.view.clientHeight, u = Math.min(W, H) / 1080, pic = this.pic.style, fx = this.fx; let f = '', move = '', over = 'none';
    if (name === 'shake') move = `translate(${(Math.sin(q * 37) + Math.sin(q * 53.7)) * 11 * u * p}px, ${(Math.sin(q * 41.3) + Math.sin(q * 29.1)) * 11 * u * p}px) scale(${1 + .05 * p})`;
    else if (name === 'split' || name === 'vhs') { f = splitUrl(12 * u * p * (.65 + .35 * Math.sin(q * 9))); if (name === 'vhs') { const line = Math.max(2, 4 * u), y = (q * .23 % 1.2 - .1) * H; over = `linear-gradient(transparent ${y}px, rgba(255,255,255,${.14 * p}) ${y}px ${y + 70 * u}px, transparent ${y + 70 * u}px), repeating-linear-gradient(rgba(0,0,0,${.3 * p}) 0 ${line / 2}px, transparent ${line / 2}px ${line}px)`; } }
    else if (name === 'dream') f = dreamUrl(20 * u, .65 * p); else if (name === 'blur') f = `blur(${16 * u * p}px)`;
    else if (name === 'old') { const n = Math.floor(q * 12), mod = v => v - Math.floor(v), chance = [12.9898, 78.233, 39.425].map(a => mod(Math.sin(n * a) * 43758.5453)); f = `brightness(${1 + (chance[0] - .5) * .22 * p})`; if (chance[1] < .55) { const x = chance[2] * W, wide = Math.max(1, 2 * u); over = `linear-gradient(90deg, transparent ${x}px, rgba(235,235,235,${.45 * p}) ${x}px ${x + wide}px, transparent ${x + wide}px)`; } }
    if (pic.filter !== f) pic.filter = f; pic.transform = move; if (fx.over !== over) { fx.over = over; fx.style.background = over; } fx.style.opacity = 1;
  }
  over() {
    const c = this.clip(); if (!c) return; const pos = this.pos, t = inTake(c, pos), s = R.plan.edit.caption || {}, style = s.style || 'plain', now = !c.card && (c.captions || []).find(k => t >= k[1] - .02 && t < k[2]), wide = R.plan.shape === 'wide' ? 9 / 16 : 1; let key = '', kids = [];
    if (now) { const said = now[0].split(/\s+/).filter(Boolean), when = starts(now); let hot = style === 'plain' ? -1 : 0; if (hot === 0) when.forEach((w, n) => { if (t >= w - .02) hot = n; }); key = [now[0], hot, style, s.accent, s.font, s.edge, s.upper].join('|'); if (key !== this.key) kids = style === 'one' ? capParts([said[hot] || ''], hot % 2 ? -1 : 0, style, s.accent) : capParts(said, hot, style, s.accent); }
    if (key !== this.key) { this.key = key; this.cap.replaceChildren(...kids); }
    this.cap.hidden = !now; this.cap.style.fontSize = (c.caption_size || s.size || 80) * letters(this.cap, s, style === 'one' ? 1.4 : 1) / 10.8 * wide + 'cqw'; if (now) { const born = style === 'one' ? Math.max(...starts(now).filter(w => t >= w - .02), now[1]) : now[1], k = this.on ? (t - born) / speedOf(c) / .2 : 1; this.cap.style.scale = s.move === 'pop' && k < 1 ? spring(k) : ''; } this.cap.style.color = s.color || '#fff'; this.cap.style.top = (c.caption_y || s.y || .73) * 100 + '%'; this.lab.textContent = c.label || ''; this.lab.hidden = !c.label; this.lab.style.top = (c.label_y || .125) * 100 + '%'; this.lab.style.fontSize = 5.2 * wide + 'cqw';
    if (!c.card) this.put_(c.picture ? this.img : this.v[this.a], c, pos); this.effect(c, pos);
    this.cross(c, pos); this.titles(now_()); this.mark();
  }
  /* the way in from the clip before, and fades */
  cross(c, pos) {
    const long_ = crossOf(c), how = this.i && pos < long_ ? c.enter : '', k = pos / long_, g = this.ghost, d = this.dim; let shade = 0, colour = '#000'; this.pic.style.translate = this.pic.style.scale = ''; g.style.translate = g.style.clipPath = ''; g.style.opacity = 1;
    if (how) this.before(); g.hidden = !how || how === 'white' || (how === 'black' && k >= .5) || (how === 'zoom' && k >= .5);
    if (how === 'dissolve') g.style.opacity = 1 - k; else if (how === 'black') shade = k < .5 ? 2 * k : 2 - 2 * k; else if (how === 'white') { shade = 1 - k; colour = '#fff'; } else if (how === 'push') { const x = easing(k) * 100; g.style.translate = `${-x}% 0`; this.pic.style.translate = `${100 - x}% 0`; } else if (how === 'up') { const y = easing(k) * 100; g.style.translate = `0 ${-y}%`; this.pic.style.translate = `0 ${100 - y}%`; } else if (how === 'wipe') g.style.clipPath = `inset(0 0 0 ${easing(k) * 100}%)`; else if (how === 'iris') g.style.clipPath = `circle(${(1 - easing(k)) * 70.71}% at 50% 50%)`; else if (how === 'zoom') { this.pic.style.scale = 1 + .3 * (1 - easing(k)); g.style.opacity = Math.max(0, 1 - 2 * k); }
    const long = lengthOf(c), f = Math.min(1, c.fade_in ? pos / c.fade_in : 1, c.fade_out ? (long - pos) / c.fade_out : 1); if (f < 1 && !shade) shade = 1 - f; d.style.background = colour; d.style.opacity = clamp(shade, 0, 1);
  }
  /* the last picture of the clip before, for a crossing */
  before() {
    const p = this.clip(this.i - 1), key = JSON.stringify([this.i, p, fileOf(p), this.view.clientWidth]); if (this.ghostKey === key) return; this.ghostKey = key;
    if (p.card) { const n = el('div', { class: 'card on' }, (p.card.lines || []).map(t => el('div', {}, t))); n.style.background = p.card.back || '#0b0d12'; return this.ghost.replaceChildren(n); }
    const show = n => { n.style.filter = filterOf(p); this.put_(n, p, lengthOf(p)); return n; }; if (p.picture) { const n = el('img', { class: 'still on', src: fileOf(p), alt: '', onload: () => show(n) }); return this.ghost.replaceChildren(show(n)); }
    const c = el('canvas', { class: 'still on', width: 360, height: 640 }); this.ghost.replaceChildren(c);
    const paint = v => { if (!v.videoWidth) return; c.width = 480; c.height = Math.round(480 * v.videoHeight / v.videoWidth); c.getContext('2d').drawImage(v, 0, 0, c.width, c.height); show(c); }, spare = this.v[1 - this.a], u = fileOf(p), end = Math.max(p.in, p.out - .05);
    if (spare.dataset.u === u && Math.abs(spare.currentTime - end) < .12) return paint(spare); if (this.on) { const n = el('video', { muted: true, preload: 'auto' }); once(n, 'seeked').then(() => paint(n)).catch(() => { }); n.src = u; n.currentTime = end; return; }
    once(spare, 'seeked').then(() => paint(spare)).catch(() => { }); spare.muted = true; if (spare.dataset.u !== u) { spare.src = u; spare.dataset.u = u; } spare.currentTime = end;
  }
  /* titles, pictures and videos on top; they can be dragged and pulled bigger */
  titles(t) {
    const list = layers(), wide = R.plan.shape === 'wide' ? 9 / 16 : 1; for (const [o, n] of this.tops) if (!list.includes(o)) { n.remove(); this.tops.delete(o); }
    const W = this.view.clientWidth, H = this.view.clientHeight, unit = Math.min(W, H) / 1080;
    list.forEach((o, z) => {
      const a = secondsAt(o.from, 0), b = secondsAt(o.to, total()), seen = t >= a - .001 && t < b && !isOff('top'); let n = this.tops.get(o); if (!seen) { if (n) { n.hidden = true; n.querySelector('video')?.pause(); } return; }
      if (!n) { n = this.make(o); this.tops.set(o, n); this.top.append(n); } n.hidden = false; n.style.zIndex = z; n.classList.toggle('picked', picked.o === o && !this.on); n.style.mixBlendMode = o.blend || '';
      const gone = t - a, [x, y, size, turn, solid] = placeOf(o, gone), fills = !o.text && !o.hide && !o.h && (o.w ?? .4) >= 1, how = !this.on || fills ? 'none' : o.move || 'fade', k = easing(gone / .3); let shown = solid, grow = o.text ? size : 1;
      if (how !== 'none' && how !== 'type') shown *= Math.min(1, .1 + gone / .14); if (o.leave && this.on) shown *= clamp((b - t) / .25, 0, 1); n.style.opacity = shown; if (how === 'pop' && gone < .26) grow *= spring(gone / .26); n.style.scale = grow === 1 ? '' : grow; n.style.rotate = turn ? turn + 'deg' : '';
      const [mx, my] = { fade: [0, 18 * (1 - easing(gone / .16))], rise: [0, 170 * (1 - k)], drop: [0, -170 * (1 - k)], side: [-420 * (1 - k), 0] }[how] || [0, 0], m = n.firstChild; n.classList.toggle('fills', fills);
      if (o.text) {
        const typed = this.on && o.move === 'type' ? Math.floor(gone * 20) + 1 : 1e6, text = o.upper ? o.text.toUpperCase() : o.text; if (m.dataset.t !== text + Math.min(typed, text.length)) { m.dataset.t = text + Math.min(typed, text.length); m.replaceChildren(text.slice(0, typed), ...(typed < text.length ? [el('i', { style: { visibility: 'hidden' } }, text.slice(typed))] : [])); }
        const px_ = (o.size || 90) * letters(n, o) / 10.8 * wide; n.classList.toggle('boxed', !!o.back); Object.assign(n.style, { fontSize: px_ + 'cqw', color: o.color || '#fff', background: o.back || 'none' }); const w = m.scrollWidth, most = W * .94; if (w > most) n.style.fontSize = px_ * most / w + 'cqw';
      } else {
        const high = o.h || (o.hide ? .1 : 0); n.style.width = fills ? '' : size * 100 + '%'; n.style.height = high ? high * size / (o.w ?? .4) * 100 + '%' : ''; n.classList.toggle('window_', !!high);
        if (o.hide) m.style.backdropFilter = m.style.webkitBackdropFilter = `blur(${24 * unit}px)`; else { const u = o.picture ? fileOf({ picture: o.picture }) : fileOf({ shot: o.shot, take: o.take }); if (m.getAttribute('src') !== u) m.src = u; }
        const w_ = size * W, h_ = high ? high * size / (o.w ?? .4) * H : m.clientHeight; m.style.borderRadius = o.round && !fills ? Math.min(w_, h_ || w_) / 2 * o.round + 'px' : '';
        if (o.shot) { const want = (o.in || 0) + t - a; if (this.on) { if (m.paused) { m.currentTime = want; m.play().catch(() => { }); } else if (Math.abs(m.currentTime - want) > .3) m.currentTime = want; } else { m.pause(); if (Math.abs(m.currentTime - want) > .03) m.currentTime = want; } }
      }
      if (!fills) { n.style.left = x * 100 + '%'; n.style.top = y * 100 + '%'; n.style.marginLeft = mx * unit + 'px'; n.style.marginTop = my * unit + 'px'; } else n.style.left = n.style.top = n.style.margin = '';
    });
  }
  make(o) {
    const n = el('div', { class: 'top_ ' + (o.text ? 'title_' : 'media_') }, o.text ? el('span', { dir: 'auto' }) : o.hide ? el('div', { class: 'hide_' }) : o.picture ? el('img', { alt: '' }) : el('video', { muted: true, playsInline: true, preload: 'auto' }), el('b', { class: 'corner', title: 'Pull to make it bigger or smaller' }), el('b', { class: 'turner', title: 'Turn it' }));
    const box = () => this.view.getBoundingClientRect(), snap = (v, guide) => { const near = Math.abs(v - .5) < .018; guide.hidden = !near; return near ? .5 : round(v, 3); }, now = () => placeOf(o, now_() - secondsAt(o.from, 0));
    n.onpointerdown = e => { this.halt(true); if (e.shiftKey || e.ctrlKey || e.metaKey) { e.stopPropagation(); this.held = true; return alsoChoose('layer', o); } const [x, y] = now(), r = box(); drag(e, (dx, dy) => { this.held = true; if (n.classList.contains('fills')) return; setPlace(o, { x: snap(clamp(x + dx / r.width, -.2, 1.2), this.lines[0]), y: snap(clamp(y + dy / r.height, -.2, 1.2), this.lines[1]) }); this.titles(now_()); }, went => { this.lines.forEach(l => { l.hidden = true; }); if (went) save(); this.held = false; choose('layer', o); }); };
    const about = e => { const r = n.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
    n.children[1].onpointerdown = e => { const [cx, cy] = about(e), far = Math.max(8, Math.hypot(e.clientX - cx, e.clientY - cy)), first = o.text && !o.keys ? o.size || 90 : now()[2]; drag(e, (dx, dy, v) => { this.held = true; const k = Math.hypot(v.clientX - cx, v.clientY - cy) / far; if (o.text && !o.keys) o.size = Math.round(clamp(first * k, 24, 400)); else setPlace(o, { size: round(clamp(first * k, .04, o.text ? 5 : 1), 3) }); this.titles(now_()); }, () => { save(); this.held = false; inspect(); }); };
    n.children[2].onpointerdown = e => { const [cx, cy] = about(e), first = now()[3], from = Math.atan2(e.clientY - cy, e.clientX - cx); drag(e, (dx, dy, v) => { this.held = true; let d = first + (Math.atan2(v.clientY - cy, v.clientX - cx) - from) * 180 / Math.PI; d = (d + 540) % 360 - 180; for (const s of [0, 90, -90, 180, -180]) if (Math.abs(d - s) < 3) d = s; setPlace(o, { turn: round(d, 1) }); this.titles(now_()); }, () => { save(); this.held = false; inspect(); }); };
    return n;
  }
  mark() {
    const t = now_(), n = $('head_'); this.clock.textContent = `${clockOf(t)} / ${clockOf(total())}`; if (n) { n.style.transform = `translateX(${t * px}px)`; const b = n.closest('.scroll'); if (this.on && b && (t * px < b.scrollLeft || t * px > b.scrollLeft + b.clientWidth - 40)) b.scrollLeft = t * px - 60; }
    if (shelf_ === 'words' && this.said) { const c = this.clip(), x = inTake(c, this.pos), w = this.said.find(w => w.i === this.i && x >= w.a - .02 && x < w.b); if (w !== this.word) { this.word?.n.classList.remove('now_'); w?.n.classList.add('now_'); this.word = w; } }
  }
  start() { const clips = R.plan.edit.clips; if (!clips.length) return; if (this.i >= clips.length - 1 && this.pos > lengthOf(this.clip()) - .15) { this.i = 0; this.pos = 0; } this.on = true; this.button.textContent = 'Stop'; this.last = now_() - .001; this.tracks = this.silent ? (this.pops = [], []) : this.sound(); this.enter(this.pos); requestAnimationFrame(this.tick); }
  /* music, voices over the picture and sounds, each with the second it begins and ends */
  sound() {
    const E = R.plan.edit, end = total(), loud = (db, full) => Math.min(1, 10 ** ((db - full) / 20));
    const tune = o => { const f = pick('music', o.use, R.plan.music[o.use]?.pick); return f && { a: secondsAt(o.from, 0), b: secondsAt(o.to, end), skip: o.skip || 0, volume: o.voice ? loud(o.volume ?? -19, -19) : loud(o.volume ?? -28, -14), fade: o.voice ? [0, 0] : o.fade || [.05, .3], music: !o.voice, n: new Audio(src('music', f)) }; };
    const voice = o => { const f = pick('takes', o.shot, o.take || R.plan.shots[o.shot]?.take), a = secondsAt(o.at, 0); return f && { a, b: a + (o.out ?? 99) - (o.in || 0), skip: o.in || 0, volume: Math.min(1, o.volume ?? 1), fade: [0, 0], n: new Audio(src('takes', f)) }; };
    const all = [...E.music.filter(o => !isOff(o.voice ? 'voice' : 'music')).map(o => { const k = tune(o); if (k) k.keys = o.keys; return k; }), ...(isOff('voice') ? [] : E.voices || []).map(voice)].filter(Boolean); all.forEach(k => { k.n.preload = 'auto'; }); this.pops = (isOff('sounds') ? [] : E.sounds).map(o => { const n = new Audio(`/sounds/${o.play}`); n.preload = 'auto'; n.volume = Math.min(1, o.volume ?? 1); return { t: secondsAt(o.at, 0), n }; }); return all;
  }
  mixing(t) { const talk = !!this.key || this.tracks.some(k => !k.music && t >= k.a && t < k.b); for (const k of this.tracks) { if (t < k.a || t >= k.b) { if (!k.n.paused) k.n.pause(); continue; } const want = t - k.a + k.skip; if (k.n.paused && !k.n.ended) { k.n.currentTime = want; k.n.play().catch(() => { }); } else if (Math.abs(k.n.currentTime - want) > .35) k.n.currentTime = want; const f = Math.min(1, k.fade[0] ? (t - k.a) / k.fade[0] : 1, k.fade[1] ? (k.b - t) / k.fade[1] : 1); k.n.volume = clamp(k.volume * f * (k.keys?.length ? straight(k.keys, t - k.a) : 1) * (k.music && talk ? .5 : 1), 0, 1); } for (const p of this.pops) if (p.t > this.last && p.t <= t) p.n.play().catch(() => { }); this.last = t; }
  enter(pos) { const c = this.clip(), v = this.v[this.a]; this.pos = pos; this.began = performance.now() - pos * 1000; if (isShot(c)) { this.ready(v, this.i, c.in + pos * speedOf(c)); v.play().catch(e => { if (e.name !== 'AbortError') this.halt(); }); } this.face(); this.over(); const next = this.clip(this.i + 1); if (isShot(next) && !(c.enter && pos < crossOf(c))) this.ready(this.v[1 - this.a], this.i + 1, next.in); else if (isShot(next)) setTimeout(() => this.on && this.clip(this.i + 1) === next && this.ready(this.v[1 - this.a], this.i + 1, next.in), crossOf(c) * 1000 + 60); }
  tick() { if (!this.on) return; this.step(); if (this.on) requestAnimationFrame(this.tick); }
  step() {
    this.seen = performance.now(); if (!this.view.isConnected) return this.halt(true); const c = this.clip(), v = this.v[this.a]; this.pos = isShot(c) ? Math.max(0, v.currentTime - c.in) / speedOf(c) : (performance.now() - this.began) / 1000;
    if (isShot(c) && (c.fade_in || c.fade_out)) v.volume = Math.min(1, c.volume ?? 1) * clamp(Math.min(c.fade_in ? this.pos / c.fade_in : 1, c.fade_out ? (lengthOf(c) - this.pos) / c.fade_out : 1), 0, 1);
    if (this.pos >= lengthOf(c) - .01 || (isShot(c) && v.ended)) { v.pause(); if (this.i >= R.plan.edit.clips.length - 1) { if (looping) { this.i = 0; this.a = 0; this.last = -.001; this.tracks.forEach(k => k.n.pause()); return this.enter(0); } this.pos = lengthOf(c) - .02; return this.halt(); } this.i++; if (isShot(this.clip())) this.a = 1 - this.a; this.enter(0); } else this.over(); this.mixing(now_());
  }
  halt(quiet) { const was = this.on; this.on = false; this.v.forEach(v => v.pause()); this.tracks.forEach(k => k.n.pause()); this.button.textContent = 'Play'; if (was) { this.over(); at = this.i; if (!quiet) { timeline(); inspect(); } } }
  stop() { this.halt(true); [...this.v, ...this.top.querySelectorAll('video')].forEach(v => { v.removeAttribute('src'); v.load(); }); }
}
/* the place of something on top, with or without keys: x, y, size, turn, how solid */
const placeOf = (o, gone) => o.keys?.length ? between(o.keys, gone) : [o.x ?? .5, o.y ?? .3, o.text ? 1 : o.w ?? .4, o.turn || 0, o.opacity ?? 1];
/* changes it; with keys, the key at the white line is changed or made */
function setPlace(o, change) {
  if (!o.keys?.length) { for (const [k, v] of Object.entries(change)) if (k === 'size') { if (o.h) o.h = round(o.h * v / (o.w ?? .4), 3); o.w = v; } else if (k === 'solid') v === 1 ? delete o.opacity : o.opacity = v; else if (k === 'turn') v ? o.turn = v : delete o.turn; else o[k] = v; return; }
  const t = round(clamp(now_() - secondsAt(o.from, 0), 0, 1e6)), now = placeOf(o, t), at_ = ['x', 'y', 'size', 'turn', 'solid']; for (const [k, v] of Object.entries(change)) now[at_.indexOf(k)] = v; keyAt(o, t, now);
}
function keyAt(o, t, values) { const old = (o.keys ||= []).find(k => Math.abs(k[0] - t) < .05), row = [round(old ? old[0] : t), ...values.map(v => round(v, 3))]; if (old) o.keys[o.keys.indexOf(old)] = row; else o.keys.push(row); o.keys.sort((a, b) => a[0] - b[0]); }
const straight = (keys, t) => { const k = [...keys].sort((a, b) => a[0] - b[0]); if (t <= k[0][0]) return k[0][1]; for (let i = 1; i < k.length; i++) if (t < k[i][0]) return k[i - 1][1] + (k[i][1] - k[i - 1][1]) * (t - k[i - 1][0]) / Math.max(1e-6, k[i][0] - k[i - 1][0]); return k.at(-1)[1]; };
const clockOf = t => { const f = rate(), n = Math.round(t * f), s = Math.floor(n / f); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}:${String(n % f).padStart(2, '0')}`; };
