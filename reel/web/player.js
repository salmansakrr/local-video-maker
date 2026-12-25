'use strict';
/* Plays the takes one after another with everything on top, so a change is seen without making the video. The sums here are the ones in edit.py. */
const LOOK = { warm: 'brightness(1.04) sepia(.07)', bright: 'brightness(1.15)', cold: 'brightness(1.04) hue-rotate(5deg)' }, ENTER = .36, easing = x => 1 - (1 - clamp(x, 0, 1)) ** 3;
const dark = c => { const n = parseInt((c || '#ffd84d').slice(1), 16); return .3 * (n >> 16) + .59 * (n >> 8 & 255) + .11 * (n & 255) > 140 ? '#121216' : '#fff'; };
function capParts(said, hot, style, accent = '#ffd84d') { return said.flatMap((w, n) => { const on = n === hot && style !== 'plain'; return [el('span', on ? { style: style === 'box' ? { background: accent, color: dark(accent), borderRadius: '.16em', padding: '0 .1em', margin: '0 -.1em', textShadow: 'none' } : { color: accent } } : {}, w), ' ']; }); }
const filterOf = c => c.card ? '' : [LOOK[c.look ?? (c.picture ? 'none' : 'warm')], c.bright && `brightness(${c.bright})`, c.contrast && `contrast(${c.contrast})`, c.colour !== undefined && `saturate(${c.colour})`].filter(Boolean).join(' ');
class Player {
  constructor(view, clock, button) {
    Object.assign(this, { view, clock, button, i: 0, pos: 0, on: false, a: 0, tracks: [], pops: [], tops: new Map() });
    this.v = [0, 1].map(() => el('video', { playsInline: true, preload: 'auto' })); this.img = el('img', { class: 'still', alt: '' }); this.card = el('div', { class: 'card', dir: 'auto' }); this.pic = el('div', { class: 'pic' }, ...this.v, this.img, this.card);
    this.ghost = el('div', { class: 'pic ghost_', hidden: true }); this.dim = el('div', { class: 'dim' }); this.top = el('div', { class: 'tops' }); this.lab = el('div', { class: 'lab', dir: 'auto' }); this.cap = el('div', { class: 'cap', dir: 'auto', title: 'Drag to move, press to change the words' }); this.none = el('div', { class: 'none', hidden: true }, 'Your film is empty. Put a video or a picture on the line below.');
    this.lines = [el('i', { class: 'guide up', hidden: true }), el('i', { class: 'guide across', hidden: true })];
    view.append(this.pic, this.ghost, this.dim, this.top, this.lab, this.cap, this.none, ...this.lines); this.tick = this.tick.bind(this);
    button.onclick = () => this.on ? this.halt() : this.start(); view.onclick = e => { if (this.held) { this.held = false; return; } if (!this.cap.contains(e.target) && !this.top.contains(e.target)) button.click(); };
    this.cap.onpointerdown = e => { this.halt(true); const c = this.clip(), first = c.caption_y || R.plan.edit.caption?.y || .73, h = view.clientHeight; drag(e, (x, y) => { this.held = true; c.caption_y = round(clamp(first + y / h, .06, .95), 3); this.over(); }, went => { if (went) return save(); at = this.i; choose('clip'); const t = inTake(c, this.pos), i = c.captions.findIndex(k => t >= k[1] - .02 && t < k[2]); document.querySelector(`[data-cap="${i}"]`)?.focus(); }); };
  }
  clip(i = this.i) { return R.plan.edit.clips[i]; }
  ready(v, i, t) { const c = this.clip(i), u = isShot(c) && fileOf(c); if (!u) return; if (v.dataset.u !== u) { v.src = u; v.dataset.u = u; } if (Math.abs(v.currentTime - t) > .012) v.currentTime = t; v.playbackRate = v.defaultPlaybackRate = speedOf(c); v.muted = !!c.mute || !!this.silent; v.volume = Math.min(1, c.volume ?? 1); }
  go(i, pos, quiet) {
    this.halt(true); const all = R.plan.edit.clips; this.none.hidden = !!all.length; this.i = clamp(i, 0, Math.max(0, all.length - 1)); const c = this.clip(); if (!c) { this.pos = 0; this.pic.style.visibility = 'hidden'; this.cap.replaceChildren(); this.key = ''; this.lab.hidden = true; this.clock.textContent = '0.0 s'; return; } this.pic.style.visibility = '';
    this.pos = clamp(pos, 0, Math.max(0, lengthOf(c) - .02)); if (isShot(c)) this.ready(this.v[this.a], this.i, c.in + this.pos * speedOf(c)); this.face(); this.over(); if (at !== this.i) { at = this.i; if (picked.kind === 'clip' && !quiet) { timeline(); inspect(); } } }
  goto(t, quiet) { this.set = true; const [n, s] = placeAt(Math.max(0, t)) || [1, 0]; this.go(n - 1, s, quiet); }
  nudge(n) { const was = this.i; this.goto(now_() + n / FPS + (n > 0 ? .001 : -.001), true); if (was !== this.i && picked.kind === 'clip') { timeline(); inspect(); } }
  moment() { this.halt(true); const c = this.clip(), f = isShot(c) && fileOf(c); return { at: now_(), clip: this.i + 1, ...(f ? { file: f.split('/').slice(3).join('/'), inside: inTake(c, this.pos) } : {}) }; }
  face() {
    const c = this.clip(); this.v.forEach((v, n) => { v.classList.toggle('on', isShot(c) && n === this.a); }); this.img.classList.toggle('on', !!c.picture); this.card.classList.toggle('on', !!c.card); this.pic.style.filter = filterOf(c);
    if (c.picture) { const u = fileOf(c); if (this.img.getAttribute('src') !== u) this.img.src = u; }
    if (c.card) { const k = c.card; Object.assign(this.card.style, { background: k.back || '#0b0d12', color: k.text || '#fff' }); this.card.replaceChildren(...(k.lines || []).map(t => el('div', {}, t)), k.accent ? el('div', { style: { color: k.color || '#ffb000' } }, k.accent) : '', ...(k.small || []).map(t => el('small', {}, t)), k.button ? el('small', { class: 'go', style: { background: k.color || '#ffb000', color: dark(k.color || '#ffb000') } }, k.button) : '', k.note ? el('small', {}, k.note) : ''); }
  }
  /* how one clip sits in the frame at a moment of it */
  sits(c, pos) { const z = Array.isArray(c.zoom) ? c.zoom : [c.zoom || 1, c.zoom || 1], k = z[0] + (z[1] - z[0]) * clamp(pos / Math.max(.1, lengthOf(c)), 0, 1), o = c.center || [.5, .45]; return { k, x: (o[0] - .5) * (1 - k), y: (o[1] - .5) * (1 - k) }; }
  over() {
    const c = this.clip(); if (!c) return; const pos = this.pos, t = inTake(c, pos), s = R.plan.edit.caption || {}, style = s.style || 'plain', now = !c.card && (c.captions || []).find(k => t >= k[1] - .02 && t < k[2]), wide = R.plan.shape === 'wide' ? 9 / 16 : 1; let key = '', kids = [];
    if (now) { const said = now[0].split(/\s+/).filter(Boolean), when = starts(now); let hot = style === 'plain' ? -1 : 0; if (hot === 0) when.forEach((w, n) => { if (t >= w - .02) hot = n; }); key = [now[0], hot, style, s.accent].join('|'); if (key !== this.key) kids = style === 'one' ? capParts([said[hot] || ''], hot % 2 ? -1 : 0, style, s.accent) : capParts(said, hot, style, s.accent); }
    if (key !== this.key) { this.key = key; this.cap.replaceChildren(...kids); }
    this.cap.hidden = !now; this.cap.style.fontSize = (c.caption_size || s.size || 80) * (style === 'one' ? 1.4 : 1) / 10.8 * wide + 'cqw'; this.cap.style.color = s.color || '#fff'; this.cap.style.top = (c.caption_y || s.y || .73) * 100 + '%'; this.lab.textContent = c.label || ''; this.lab.hidden = !c.label; this.lab.style.top = (c.label_y || .125) * 100 + '%'; this.lab.style.fontSize = 5.2 * wide + 'cqw';
    if (!c.card) { const p = this.sits(c, pos), n = c.picture ? this.img : this.v[this.a]; n.style.transform = `translate(${p.x * 100}%, ${p.y * 100}%) scale(${p.k})${c.flip ? ' scaleX(-1)' : ''}`; }
    this.cross(c, pos); this.titles(now_()); this.mark();
  }
  /* the way in from the clip before, and fades */
  cross(c, pos) {
    const how = this.i && pos < ENTER ? c.enter : '', k = pos / ENTER, g = this.ghost, d = this.dim; let shade = 0, colour = '#000'; this.pic.style.translate = this.pic.style.scale = ''; g.style.translate = ''; g.style.opacity = 1;
    if (how) this.before(); g.hidden = !how || how === 'white' || (how === 'black' && k >= .5) || (how === 'zoom' && k >= .5);
    if (how === 'dissolve') g.style.opacity = 1 - k; else if (how === 'black') shade = k < .5 ? 2 * k : 2 - 2 * k; else if (how === 'white') { shade = 1 - k; colour = '#fff'; } else if (how === 'push') { const x = easing(k) * 100; g.style.translate = `${-x}% 0`; this.pic.style.translate = `${100 - x}% 0`; } else if (how === 'zoom') { this.pic.style.scale = 1 + .3 * (1 - easing(k)); g.style.opacity = Math.max(0, 1 - 2 * k); }
    const long = lengthOf(c), f = Math.min(1, c.fade_in ? pos / c.fade_in : 1, c.fade_out ? (long - pos) / c.fade_out : 1); if (f < 1 && !shade) shade = 1 - f; d.style.background = colour; d.style.opacity = clamp(shade, 0, 1);
  }
  /* the last picture of the clip before, for a crossing */
  before() {
    const p = this.clip(this.i - 1), key = JSON.stringify([this.i, p.shot, p.picture, p.out, filterOf(p), p.zoom, p.center, p.flip, p.look, p.card, fileOf(p)]); if (this.ghostKey === key) return; this.ghostKey = key; this.ghost.style.filter = filterOf(p);
    if (p.card) { const n = el('div', { class: 'card on' }, (p.card.lines || []).map(t => el('div', {}, t))); n.style.background = p.card.back || '#0b0d12'; return this.ghost.replaceChildren(n); }
    const s = this.sits(p, lengthOf(p)), move = `translate(${s.x * 100}%, ${s.y * 100}%) scale(${s.k})${p.flip ? ' scaleX(-1)' : ''}`; if (p.picture) return this.ghost.replaceChildren(el('img', { class: 'still on', src: fileOf(p), alt: '', style: { transform: move } }));
    const c = el('canvas', { class: 'still on', width: 360, height: Math.round(360 * this.view.clientHeight / Math.max(1, this.view.clientWidth)), style: { transform: move } }), g = c.getContext('2d'); this.ghost.replaceChildren(c);
    const paint = v => { const vw = v.videoWidth, vh = v.videoHeight; if (!vw) return; const q = Math.max(c.width / vw, c.height / vh); g.drawImage(v, (c.width - vw * q) / 2, (c.height - vh * q) / 2, vw * q, vh * q); }, spare = this.v[1 - this.a], u = fileOf(p), end = Math.max(p.in, p.out - .05);
    if (spare.dataset.u === u && Math.abs(spare.currentTime - end) < .12) return paint(spare); if (this.on) { const n = el('video', { muted: true, preload: 'auto' }); once(n, 'seeked').then(() => paint(n)).catch(() => { }); n.src = u; n.currentTime = end; return; }
    once(spare, 'seeked').then(() => paint(spare)).catch(() => { }); spare.muted = true; if (spare.dataset.u !== u) { spare.src = u; spare.dataset.u = u; } spare.currentTime = end;
  }
  /* titles, pictures and videos on top; they can be dragged and pulled bigger */
  titles(t) {
    const list = layers(), wide = R.plan.shape === 'wide' ? 9 / 16 : 1; for (const [o, n] of this.tops) if (!list.includes(o)) { n.remove(); this.tops.delete(o); }
    list.forEach((o, z) => {
      const a = secondsAt(o.from, 0), b = secondsAt(o.to, total()), seen = t >= a - .001 && t < b; let n = this.tops.get(o); if (!seen) { if (n) { n.hidden = true; n.querySelector('video')?.pause(); } return; }
      if (!n) { n = this.make(o); this.tops.set(o, n); this.top.append(n); } n.hidden = false; n.style.zIndex = z; n.classList.toggle('picked', picked.o === o && !this.on); const k = o.w >= 1 && !o.text ? 1 : easing((t - a) / .16); n.style.opacity = this.on ? Math.min(1, .25 + k) * (o.opacity ?? 1) : o.opacity ?? 1;
      if (o.text) { const m = n.firstChild; if (m.textContent !== o.text) m.textContent = o.text; const size = (o.size || 90) / 10.8 * wide; n.classList.toggle('boxed', !!o.back); Object.assign(n.style, { fontSize: size + 'cqw', color: o.color || '#fff', background: o.back || 'none' }); m.style.scale = ''; const w = m.scrollWidth, most = this.view.clientWidth * .94; if (w > most) n.style.fontSize = size * most / w + 'cqw'; }
      else { n.classList.toggle('fills', (o.w ?? .4) >= 1); n.style.width = (o.w ?? .4) >= 1 ? '' : (o.w ?? .4) * 100 + '%'; const m = n.firstChild, u = o.picture ? fileOf({ picture: o.picture }) : fileOf({ shot: o.shot }); if (m.getAttribute('src') !== u) m.src = u; if (o.shot) { const want = (o.in || 0) + t - a; if (this.on) { if (m.paused) { m.currentTime = want; m.play().catch(() => { }); } else if (Math.abs(m.currentTime - want) > .3) m.currentTime = want; } else { m.pause(); if (Math.abs(m.currentTime - want) > .03) m.currentTime = want; } } }
      if (!n.classList.contains('fills')) { n.style.left = (o.x ?? .5) * 100 + '%'; n.style.top = (o.y ?? .3) * 100 + '%'; } else n.style.left = n.style.top = '';
    });
  }
  make(o) {
    const n = el('div', { class: 'top_ ' + (o.text ? 'title_' : 'media_') }, o.text ? el('span', { dir: 'auto' }) : o.picture ? el('img', { alt: '' }) : el('video', { muted: true, playsInline: true, preload: 'auto' }), el('b', { class: 'corner', title: 'Pull to make it bigger or smaller' }));
    const box = () => this.view.getBoundingClientRect(), snap = (v, guide) => { const near = Math.abs(v - .5) < .018; guide.hidden = !near; return near ? .5 : round(v, 3); };
    n.onpointerdown = e => { this.halt(true); const x = o.x ?? .5, y = o.y ?? .3, r = box(); drag(e, (dx, dy) => { this.held = true; if ((o.w ?? 0) >= 1) return; o.x = snap(clamp(x + dx / r.width, 0, 1), this.lines[0]); o.y = snap(clamp(y + dy / r.height, 0, 1), this.lines[1]); this.titles(now_()); }, went => { this.lines.forEach(l => { l.hidden = true; }); if (went) save(); this.held = false; choose('layer', o); }); };
    n.lastChild.onpointerdown = e => { const r = n.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2, far = Math.max(8, Math.hypot(e.clientX - cx, e.clientY - cy)), first = o.text ? o.size || 90 : o.w ?? .4; drag(e, (dx, dy, v) => { this.held = true; const k = Math.hypot(v.clientX - cx, v.clientY - cy) / far; if (o.text) o.size = Math.round(clamp(first * k, 24, 400)); else o.w = round(clamp(first * k, .05, 1), 3); this.titles(now_()); }, () => { save(); this.held = false; inspect(); }); };
    return n;
  }
  mark() {
    const t = now_(), n = $('head_'); this.clock.textContent = `${t.toFixed(1)} / ${total().toFixed(1)} s`; if (n) { n.style.transform = `translateX(${t * px}px)`; const b = n.closest('.scroll'); if (this.on && b && (t * px < b.scrollLeft || t * px > b.scrollLeft + b.clientWidth - 40)) b.scrollLeft = t * px - 60; }
    if (shelf_ === 'words' && this.said) { const c = this.clip(), x = inTake(c, this.pos), w = this.said.find(w => w.i === this.i && x >= w.a - .02 && x < w.b); if (w !== this.word) { this.word?.n.classList.remove('now_'); w?.n.classList.add('now_'); this.word = w; } }
  }
  start() { const clips = R.plan.edit.clips; if (!clips.length) return; if (this.i >= clips.length - 1 && this.pos > lengthOf(this.clip()) - .15) { this.i = 0; this.pos = 0; } this.on = true; this.button.textContent = 'Stop'; this.last = now_() - .001; this.tracks = this.silent ? (this.pops = [], []) : this.sound(); this.enter(this.pos); requestAnimationFrame(this.tick); }
  /* music, voices over the picture and sounds, each with the second it begins and ends */
  sound() {
    const E = R.plan.edit, end = total(), loud = (db, full) => Math.min(1, 10 ** ((db - full) / 20));
    const tune = o => { const f = pick('music', o.use, R.plan.music[o.use]?.pick); return f && { a: secondsAt(o.from, 0), b: secondsAt(o.to, end), skip: o.skip || 0, volume: o.voice ? loud(o.volume ?? -19, -19) : loud(o.volume ?? -28, -14), fade: o.voice ? [0, 0] : o.fade || [.05, .3], music: !o.voice, n: new Audio(src('music', f)) }; };
    const voice = o => { const f = pick('takes', o.shot, o.take || R.plan.shots[o.shot]?.take), a = secondsAt(o.at, 0); return f && { a, b: a + (o.out ?? 99) - (o.in || 0), skip: o.in || 0, volume: Math.min(1, o.volume ?? 1), fade: [0, 0], n: new Audio(src('takes', f)) }; };
    const all = [...E.music.map(tune), ...(E.voices || []).map(voice)].filter(Boolean); all.forEach(k => { k.n.preload = 'auto'; }); this.pops = E.sounds.map(o => { const n = new Audio(`/sounds/${o.play}`); n.preload = 'auto'; n.volume = Math.min(1, o.volume ?? 1); return { t: secondsAt(o.at, 0), n }; }); return all;
  }
  mixing(t) { const talk = !!this.key || this.tracks.some(k => !k.music && t >= k.a && t < k.b); for (const k of this.tracks) { if (t < k.a || t >= k.b) { if (!k.n.paused) k.n.pause(); continue; } const want = t - k.a + k.skip; if (k.n.paused && !k.n.ended) { k.n.currentTime = want; k.n.play().catch(() => { }); } else if (Math.abs(k.n.currentTime - want) > .35) k.n.currentTime = want; const f = Math.min(1, k.fade[0] ? (t - k.a) / k.fade[0] : 1, k.fade[1] ? (k.b - t) / k.fade[1] : 1); k.n.volume = clamp(k.volume * f * (k.music && talk ? .5 : 1), 0, 1); } for (const p of this.pops) if (p.t > this.last && p.t <= t) p.n.play().catch(() => { }); this.last = t; }
  enter(pos) { const c = this.clip(), v = this.v[this.a]; this.pos = pos; this.began = performance.now() - pos * 1000; if (isShot(c)) { this.ready(v, this.i, c.in + pos * speedOf(c)); v.play().catch(e => { if (e.name !== 'AbortError') this.halt(); }); } this.face(); this.over(); const next = this.clip(this.i + 1); if (isShot(next) && !(c.enter && pos < ENTER)) this.ready(this.v[1 - this.a], this.i + 1, next.in); else if (isShot(next)) setTimeout(() => this.on && this.clip(this.i + 1) === next && this.ready(this.v[1 - this.a], this.i + 1, next.in), 420); }
  tick() { if (!this.on) return; this.step(); if (this.on) requestAnimationFrame(this.tick); }
  step() {
    this.seen = performance.now(); if (!this.view.isConnected) return this.halt(true); const c = this.clip(), v = this.v[this.a]; this.pos = isShot(c) ? Math.max(0, v.currentTime - c.in) / speedOf(c) : (performance.now() - this.began) / 1000;
    if (isShot(c) && (c.fade_in || c.fade_out)) v.volume = Math.min(1, c.volume ?? 1) * clamp(Math.min(c.fade_in ? this.pos / c.fade_in : 1, c.fade_out ? (lengthOf(c) - this.pos) / c.fade_out : 1), 0, 1);
    if (this.pos >= lengthOf(c) - .01 || (isShot(c) && v.ended)) { v.pause(); if (this.i >= R.plan.edit.clips.length - 1) { this.pos = lengthOf(c) - .02; return this.halt(); } this.i++; if (isShot(this.clip())) this.a = 1 - this.a; this.enter(0); } else this.over(); this.mixing(now_());
  }
  halt(quiet) { const was = this.on; this.on = false; this.v.forEach(v => v.pause()); this.tracks.forEach(k => k.n.pause()); this.button.textContent = 'Play'; if (was) { this.over(); at = this.i; if (!quiet) { timeline(); inspect(); } } }
  stop() { this.halt(true); [...this.v, ...this.top.querySelectorAll('video')].forEach(v => { v.removeAttribute('src'); v.load(); }); }
}
