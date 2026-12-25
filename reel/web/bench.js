'use strict';
/* The edit: what can be done to the plan. Nothing here changes a filmed file. */
let at = 0, player = null, picked = { kind: 'clip' }, shelf_ = 'media', right_ = 'claude', board = null;
const speedOf = c => c.card || c.picture ? 1 : Math.min(4, Math.max(.25, c.speed || 1)), isShot = c => !!c && !c.card && !c.picture;
const lengthOf = c => c.card ? Number(c.seconds || 2.8) : c.picture ? Number(c.seconds || 3) : Math.max(0, ((c.out ?? 4) - (c.in ?? 0)) / speedOf(c));
const inTake = (c, pos) => (isShot(c) ? c.in || 0 : 0) + pos * speedOf(c);          // seconds in the clip -> seconds in the filmed take, where captions live
const total = () => R.plan.edit.clips.reduce((a, c) => a + lengthOf(c), 0), startOf = i => R.plan.edit.clips.slice(0, i).reduce((a, c) => a + lengthOf(c), 0);
const round = (n, d = 2) => Number(n.toFixed(d)), clamp = (n, a, b) => Math.min(b, Math.max(a, n));
const stopPlayer = () => { player?.stop(); player = null; }, playing = () => !!player?.on, now_ = () => player ? startOf(player.i) + player.pos : 0;
const nameOf = c => c.card ? 'End card' : c.picture ? R.plan.pictures[c.picture]?.title || c.picture : R.plan.shots[c.shot]?.title || c.shot;
const fileOf = c => { if (!c || c.card) return ''; const f = c.picture ? pick('pictures', c.picture, c.pick || R.plan.pictures[c.picture]?.pick) : pick('takes', c.shot, c.take || R.plan.shots[c.shot]?.take); return f ? src(c.picture ? 'pictures' : 'takes', f) : ''; };
const mostOf = c => lengths[fileOf(c)] || R.plan.shots[c.shot]?.seconds || c.out + 1;
const layers = () => R.plan.edit.layers ||= [];

/* ---- undo ---- */
const history_ = {
  past: [], next: [], now: '', when: 0,
  clear() { this.past = []; this.next = []; this.now = R ? JSON.stringify(R.plan) : ''; },
  mark(alone) { const s = JSON.stringify(R.plan); if (s === this.now) return; if (alone || Date.now() - this.when > 700) { this.past.push(this.now); if (this.past.length > 200) this.past.shift(); } this.when = Date.now(); this.now = s; this.next = []; this.show(); },
  step(from, to) { const s = this[from].pop(); if (!s) return; const t = now_(); this[to].push(this.now); this.now = s; R.plan = JSON.parse(s); this.when = 0; picked = { kind: 'clip' }; clearTimeout(waiting); waiting = setTimeout(write, 200); saved(); if (tab === 'edit' && player) refresh(t); else draw(); this.show(); },
  show() { for (const [id, list] of [['undo', this.past], ['redo', this.next]]) if ($(id)) $(id).disabled = !list.length; },
};

/* ---- the plan, cut up ---- */
/* sounds, music and titles point at clip numbers, so when clips move they follow the picture they were put on */
const refs = () => { const e = R.plan.edit; return [...e.sounds.map(o => [o, 'at']), ...e.music.filter(o => !o.voice).flatMap(o => [[o, 'from'], [o, 'to']]), ...(e.voices || []).map(o => [o, 'at'])].filter(([o, k]) => Array.isArray(o[k])); };
function reshape(change) {
  const e = R.plan.edit, held = refs().map(([o, k]) => ({ o, k, clip: e.clips[o[k][0] - 1], n: o[k][0], plus: o[k][1] || 0 }));
  const whole = [[layers(), o => o], [e.music, o => o.voice && o]].flatMap(([list, is]) => list.filter(is).map(o => ({ list, o, long: secondsAt(o.to, total()) - secondsAt(o.from, 0), spot: Array.isArray(o.from) ? o.from : placeAt(Number(o.from) || 0) || [1, 0] })).map(h => ({ ...h, clip: e.clips[h.spot[0] - 1] })));          // these keep their length
  const moved = change(e.clips) || new Map(), follow = (clip, plus) => { if (moved.has(clip)) [clip, plus] = moved.get(clip)(plus); return [e.clips.indexOf(clip), plus]; };          // clip -> function(seconds) giving [the clip it is on now, seconds]
  for (const h of held) {
    const [n, plus] = follow(h.clip, h.plus);
    if (n >= 0) h.o[h.k] = [n + 1, round(plus)];
    else if (e.music.includes(h.o)) h.o[h.k] = h.k === 'to' && h.n > e.clips.length ? 'end' : [Math.min(h.n, Math.max(1, e.clips.length)), 0];
    else for (const list of [e.sounds, e.voices || []]) { const j = list.indexOf(h.o); if (j >= 0) list.splice(j, 1); }
  }
  for (const h of whole) { const [n, plus] = follow(h.clip, h.spot[1] || 0); if (n < 0) h.list.splice(h.list.indexOf(h.o), 1); else { h.o.from = [n + 1, round(plus)]; h.o.to = h.o.to === 'end' ? 'end' : placeAt(secondsAt(h.o.from, 0) + h.long); } }
}
/* when each word is said; the same sum the studio makes when nobody timed it */
function starts(k) { const said = k[0].split(/\s+/).filter(Boolean); if (k[3]?.length === said.length) return k[3]; const all = said.reduce((a, w) => a + w.length + 1, 0) || 1; let n = 0; return said.map(w => { const t = k[1] + (k[2] - k[1]) * n / all; n += w.length + 1; return t; }); }
function capsBetween(caps, a, b) {
  return (caps || []).flatMap(k => { const said = k[0].split(/\s+/).filter(Boolean), when = starts(k), keep = said.map((_, i) => i).filter(i => when[i] >= a - .06 && when[i] < b - .06); if (!keep.length) return [];
    const last = keep.at(-1); return [[keep.map(i => said[i]).join(' '), round(Math.max(a, keep[0] === 0 ? k[1] : when[keep[0]])), round(Math.min(b, last + 1 < said.length ? when[last + 1] : k[2])), keep.map(i => round(Math.max(a, when[i])))]]; });
}
function part(c, a, b) {          // a and b: seconds in the take, or in the still
  const first = isShot(c) ? c.in : 0, full = Math.max(.1, isShot(c) ? c.out - c.in : lengthOf(c)), z = Array.isArray(c.zoom) ? c.zoom : [c.zoom || 1, c.zoom || 1], at_ = t => round(z[0] + (z[1] - z[0]) * (t - first) / full, 3), out = { ...structuredClone(c), zoom: [at_(a), at_(b)], captions: capsBetween(c.captions, a, b) };
  if (a > first + .01) { delete out.enter; delete out.fade_in; delete out.label; } if (b < first + full - .01) delete out.fade_out;
  if (c.picture) { out.seconds = round(b - a); out.captions = out.captions.map(k => [k[0], round(k[1] - a), round(k[2] - a)]); } else { out.in = round(a); out.out = round(b); } return out;
}
/* takes a..b out of a clip; what is left becomes one or two clips */
function takeOut(clip, a, b) {
  const s0 = isShot(clip) ? clip.in : 0, s1 = isShot(clip) ? clip.out : lengthOf(clip), v = speedOf(clip);
  reshape(clips => { const i = clips.indexOf(clip), left = a - s0 > .24 * v ? part(clip, s0, a) : null, right = s1 - b > .24 * v ? part(clip, b, s1) : null;
    if (!left && !right && clips.length === 1) return; clips.splice(i, 1, ...[left, right].filter(Boolean)); const L = (a - s0) / v, Rr = (b - s0) / v;
    return new Map([[clip, s => right && (s >= Rr || !left) ? [right, Math.max(0, s - Rr)] : left ? [left, Math.min(s, L)] : [null, 0]]]); });
}
function splitHere() {
  const t = now_(), o = picked.o;
  if (['layer', 'music'].includes(picked.kind)) { const list = picked.kind === 'layer' ? layers() : R.plan.edit.music, a = secondsAt(o.from, 0), b = secondsAt(o.to, total()); if (t < a + .1 || t > b - .1) return toast('Put the white line on it first.'); const two = structuredClone(o); two.from = placeAt(t); if (o.shot) two.in = round((o.in || 0) + t - a); if (picked.kind === 'music') two.skip = round((o.skip || 0) + t - a); o.to = placeAt(t); list.splice(list.indexOf(o) + 1, 0, two); return done(); }
  const c = player?.clip(); if (!c) return; if (c.card) return toast('An end card cannot be split.'); if (player.pos < .25 || lengthOf(c) - player.pos < .25) return toast('Too close to the edge of the clip to split here.');
  const s = inTake(c, player.pos); takeOut(c, s, s); at = player.i + 1; picked = { kind: 'clip' }; save(); refresh(t + .02);
}
const homeOf = kind => ({ layer: layers(), music: R.plan.edit.music, sound: R.plan.edit.sounds, spoken: R.plan.edit.voices ||= [] })[kind];
const thing = () => { if (picked.kind === 'clip') return R.plan.edit.clips[at]; if (homeOf(picked.kind).includes(picked.o)) return picked.o; picked = { kind: 'clip' }; return R.plan.edit.clips[at]; };
const done = t => { save(); refresh(t); };
function takeAway() { const e = R.plan.edit, o = thing(); if (!o) return; if (picked.kind === 'clip') { const t = startOf(at); reshape(clips => { clips.splice(at, 1); }); at = clamp(at, 0, Math.max(0, e.clips.length - 1)); return done(t); } const list = homeOf(picked.kind); list.splice(list.indexOf(o), 1); picked = { kind: 'clip' }; done(); }
function twice() { const o = thing(); if (!o) return; const two = structuredClone(o); if (picked.kind === 'clip') { reshape(clips => { clips.splice(at + 1, 0, two); }); at++; return done(startOf(at)); } const list = homeOf(picked.kind); if (o.at !== undefined) two.at = placeAt(secondsAt(o.at, 0) + .5); else { const long = secondsAt(o.to, total()) - secondsAt(o.from, 0), a = Math.min(now_(), total() - .3); two.from = placeAt(a); two.to = placeAt(a + long); } list.push(two); picked = { kind: picked.kind, o: two }; done(); }
function reorder(from, to) { if (from === to) return refresh(); reshape(clips => { const [c] = clips.splice(from, 1); clips.splice(to, 0, c); }); at = to; save(); refresh(startOf(to) + .01); }
let clipboard_ = null;
const copyIt = () => { const o = thing(); if (o) { clipboard_ = { kind: picked.kind, o: structuredClone(o) }; toast('Copied. Ctrl V puts it where the white line is.'); } };
function pasteIt() { if (!clipboard_) return; const { kind } = clipboard_, o = structuredClone(clipboard_.o), t = now_(); if (kind === 'clip') { putClip(o, R.plan.edit.clips.length ? at + 1 : 0); return; } if (o.at !== undefined) o.at = placeAt(t); else { const long = Math.max(.5, secondsAt(o.to, total()) - secondsAt(o.from, 0)); o.from = placeAt(t); o.to = placeAt(t + long); } homeOf(kind).push(o); picked = { kind, o }; done(); }

/* ---- putting things in ---- */
const putClip = (clip, where = R.plan.edit.clips.length ? at + 1 : 0) => { reshape(clips => { clips.splice(where, 0, clip); }); at = where; picked = { kind: 'clip' }; save(); refresh(startOf(where) + .01); };
const putOnTop = (o, seconds = 3, t = now_()) => { const all = total(); if (!all) return toast('Put a clip in the film first.'); const a = clamp(t, 0, all - .3); Object.assign(o, { from: placeAt(a), to: placeAt(Math.min(all, a + seconds)) }); layers().push(o); picked = { kind: 'layer', o }; right_ = 'change'; done(a + .2); };
const clipFrom = async (kind, id) => kind === 'pictures' ? { picture: id, seconds: 3, zoom: [1, 1.08], captions: [] } : { shot: id, in: 0, out: round(await lengthOfFile(fileOf({ shot: id })) || R.plan.shots[id].seconds || 4), captions: [], zoom: [1, 1], ...(R.plan.shots[id].own ? { look: 'none' } : {}) };
const lengthOfFile = async url => { if (!url) return 0; if (!lengths[url]) { const v = el('video', { preload: 'metadata', muted: true }), ok = once(v, 'loadedmetadata'); v.src = url; try { await ok; lengths[url] = v.duration; } catch { return 0; } } return lengths[url]; };

/* ---- pointer dragging, one way for everything ---- */
function drag(e, move, end) { if (e.button) return; e.preventDefault(); e.stopPropagation(); const x = e.clientX, y = e.clientY; let went = false; const n = e.currentTarget; n.setPointerCapture(e.pointerId);
  const mv = v => { if (!went && Math.hypot(v.clientX - x, v.clientY - y) < 4) return; went = true; move(v.clientX - x, v.clientY - y, v); }, up = v => { n.removeEventListener('pointermove', mv); n.removeEventListener('pointerup', up); n.removeEventListener('pointercancel', up); end?.(went, v); };
  n.addEventListener('pointermove', mv); n.addEventListener('pointerup', up); n.addEventListener('pointercancel', up); }

/* ---- the workspace ---- */
const icon = (d, size = 22) => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('width', size); s.setAttribute('height', size); s.setAttribute('aria-hidden', 'true'); s.classList.add('icon'); p.setAttribute('d', d); s.append(p); return s; };
function edit() {
  at = clamp(at, 0, Math.max(0, R.plan.edit.clips.length - 1));
  const view = el('div', { class: `view ${R.plan.shape}` }), clock = el('span', { class: 'num clock' }), play = btn('Play', () => { }, 'main play', { title: 'Space' });
  const tool = (text, f, title, more) => btn(text, f, 'plain', { title, ...more });
  board = { rail: el('div', { class: 'rail', role: 'tablist', 'aria-label': 'What to put in' }), shelf: el('div', { class: 'shelf_' }), line: el('div', { class: 'time', id: 'time' }), stage: el('div', { class: 'stage' }) };
  player = new Player(view, clock, play);
  board.stage.append(el('div', { class: 'fit' }, view), el('div', { class: 'transport' }, clock, el('div', { class: 'row' }, tool('‹', () => player.nudge(-1), 'One picture back (left arrow)', { 'aria-label': 'One picture back' }), play, tool('›', () => player.nudge(1), 'One picture on (right arrow)', { 'aria-label': 'One picture on' })), el('div', { class: 'row end' }, noteButton(() => player.moment()), tool('Full screen', () => view.requestFullscreen?.(), 'F'))));
  const zoom = el('input', { type: 'range', min: 0, max: 100, 'aria-label': 'Size of the timeline', class: 'zoom', id: 'zoom' }); zoom.value = zoomed * 100; zoom.oninput = () => { zoomed = zoom.value / 100; timeline(); };
  const page = el('div', { class: 'benchwork' }, el('div', { class: 'library' }, board.rail, board.shelf), board.stage,
    el('div', { class: 'cutting' }, el('div', { class: 'tools' }, tool('Undo', () => history_.step('past', 'next'), 'Ctrl Z', { id: 'undo' }), tool('Redo', () => history_.step('next', 'past'), 'Ctrl Shift Z', { id: 'redo' }), el('i', { class: 'bar_' }), tool('Split', splitHere, 'S'), tool('Duplicate', twice, 'Ctrl D'), tool('Delete', takeAway, 'Delete'), el('span', { class: 'grow' }), el('label', { class: 'check' }, el('input', { type: 'checkbox', checked: snapping, onchange: e => { snapping = e.target.checked; } }), 'Snap'), tool('Keys', keysHelp, '?'), el('span', { class: 'soft' }, 'Size'), zoom), board.line));
  setTimeout(() => { if (!board.line.isConnected) return; let wide = board.line.clientWidth; new ResizeObserver(() => { if (player && !player.on && board.line.isConnected && Math.abs(board.line.clientWidth - wide) > 2) { wide = board.line.clientWidth; timeline(); } }).observe(board.line); library(); rightSide(); const t = player.set ? now_() : startOf(at) + firstWord(at); timeline(); player.goto(t, true); history_.show(); });
  return page;
}
const firstWord = i => { const c = R.plan.edit.clips[i]; return c && !c.card && c.captions?.[0] ? clamp((c.captions[0][1] - inTake(c, 0)) / speedOf(c) + .05, 0, lengthOf(c) - .05) : 0; };
/* after a change: everything on the page again, without starting the page anew */
function refresh(t = now_()) { if (tab !== 'edit' || !player) return draw(); player.halt(true); at = clamp(at, 0, Math.max(0, R.plan.edit.clips.length - 1)); timeline(); const keep = picked.kind === 'clip' ? at : null; player.goto(Math.min(t, Math.max(0, total() - .02)), true); if (keep !== null) at = keep; timeline(); library(true); rightSide(); history_.show(); }
const changed = quiet => { timeline(); player?.over(); if (!quiet) save(); };
function choose(kind, o, open_ = true) { picked = { kind, o }; if (open_) right_ = 'change'; timeline(); rightSide(); player?.over(); }
const secondsAt = (v, none) => v === 'end' ? total() : Array.isArray(v) ? startOf(v[0] - 1) + (v[1] || 0) : v === undefined ? none : Number(v) || 0;
function placeAt(t) { const clips = R.plan.edit.clips; let a = 0; for (let i = 0; i < clips.length; i++) { const l = lengthOf(clips[i]); if (t < a + l || i === clips.length - 1) return [i + 1, round(t - a)]; a += l; } return 0; }
const hearSound = (name, volume = .6) => { const a = new Audio(`/sounds/${name}`); a.volume = Math.min(1, volume); a.play().catch(() => { }); };

/* ---- the finished file ---- */
function exportBox() {
  const E = R.plan.edit, x = E.export ||= {}, cut = R.files.cut.reel?.at(-1), box = el('dialog', { class: 'box' });
  const choice = (label, key, list, none) => { const n = el('select', {}, list.map(([v, t]) => el('option', { value: v }, t))); n.value = String(x[key] ?? none); n.onchange = () => { x[key] = key === 'size' ? Number(n.value) : n.value; save(); }; return el('label', {}, label, n); };
  const shape = { tall: '9:16', wide: '16:9', square: '1:1' }[R.plan.shape];
  const busy = S.jobs.find(j => j.reel === R.name && ['cut', 'draft'].includes(j.kind) && ['waiting', 'working'].includes(j.state));
  box.append(...[el('div', { class: 'row' }, el('h2', {}, 'Export'), el('span', { class: 'grow' }), btn('Close', () => box.close(), 'plain')), E.clips.length ? el('p', { class: 'soft' }, `${total().toFixed(1)} seconds, ${shape}, 24 pictures a second, loud enough for phones. No watermark.`) : el('p', { class: 'warn' }, 'There is nothing in the film yet.'),
    el('div', { class: 'grid' }, choice('Size', 'size', [['1080', 'Full HD (1080)'], ['720', 'HD (720), smaller']], '1080'), choice('File', 'file', [['best', 'Best quality'], ['small', 'Small, for messages']], 'best')),
    el('div', { class: 'row' }, btn(busy ? 'It is being made' : 'Make the video', async () => { box.close(); await work('cut'); }, 'main', { disabled: !E.clips.length || !!busy }), btn('Quick draft first', async () => { box.close(); await work('draft'); }, '', { disabled: !E.clips.length || !!busy })),
    el('hr'), el('h3', {}, 'Goes with it'), el('div', { class: 'row' }, el('a', { class: 'button quiet', href: `/api/reels/${R.name}/subtitles`, download: `${R.name}.srt` }, 'Subtitles (.srt)'), cut ? el('a', { class: 'button quiet', href: `/api/reels/${R.name}/cover?at=${round(Math.max(0, now_()))}`, download: `${R.name}-cover.jpg` }, 'Cover picture, from the white line') : el('span', { class: 'soft' }, 'A cover picture, once the video is made.')),
    (R.files.cut.reel || []).length ? [el('h3', {}, 'Already made'), el('div', { class: 'made' }, [...R.files.cut.reel].reverse().slice(0, 6).map(f => el('a', { href: src('cut', f), download: `${R.name}-${number(f)}.mp4` }, `Version ${number(f)}`))), el('div', { class: 'row' }, btn('Open the folder', guard(() => api(`/reels/${R.name}/show`, {})), 'plain'))] : ''].flat(2));
  document.body.append(box); box.onclose = () => box.remove(); box.onclick = e => { if (e.target === box) box.close(); }; if (waiting) write(); box.showModal();
}
const KEYS = [['Space', 'Play and stop'], ['Left, right', 'One picture back or on. With Shift, one second'], ['Home, End', 'To the start, to the end'], ['Up, down', 'To the clip before or after'], ['S', 'Split where the white line is'], ['Delete', 'Take out what is chosen'], ['Ctrl D', 'Make a second one of it'], ['Ctrl C, Ctrl V', 'Copy and paste'], ['Ctrl Z, Ctrl Shift Z', 'Undo and redo'], ['I, O', 'Begin or end this clip at the white line'], ['M', 'Mute this clip'], ['F', 'Full screen'], ['+ and −', 'Make the timeline bigger or smaller']];
function keysHelp() { const box = el('dialog', { class: 'box' }, el('div', { class: 'row' }, el('h2', {}, 'Keys'), el('span', { class: 'grow' }), btn('Close', () => box.close(), 'plain')), el('dl', { class: 'keys' }, KEYS.flatMap(([k, t]) => [el('dt', {}, k), el('dd', {}, t)]))); document.body.append(box); box.onclose = () => box.remove(); box.onclick = e => { if (e.target === box) box.close(); }; box.showModal(); }
addEventListener('keydown', e => {
  if (!R || main.dataset.view !== 'reel' || document.querySelector('dialog[open]')) return; const mod = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
  if (mod && !typing() && (k === 'z' || k === 'y')) { e.preventDefault(); return k === 'y' || e.shiftKey ? history_.step('next', 'past') : history_.step('past', 'next'); }
  if (e.altKey || typing() || tab !== 'edit' || !player) return; const stop = f => { e.preventDefault(); f(); };
  if (mod) return k === 'd' ? stop(twice) : k === 'c' && !String(getSelection()) ? stop(copyIt) : k === 'v' ? stop(pasteIt) : undefined;
  if (e.key === ' ') { if (!/BUTTON|A/.test(document.activeElement?.tagName || '') || document.activeElement.closest('.bench')) stop(() => player.on ? player.halt() : player.start()); }
  else if (k === 's') splitHere(); else if (e.key === 'Delete' || e.key === 'Backspace') stop(takeAway); else if (k === 'f') player.view.requestFullscreen?.(); else if (e.key === '?') keysHelp();
  else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') stop(() => player.nudge((e.key === 'ArrowLeft' ? -1 : 1) * (e.shiftKey ? FPS : 1)));
  else if (e.key === 'Home') stop(() => player.goto(0, true)); else if (e.key === 'End') stop(() => player.goto(total(), true));
  else if (e.key === 'ArrowUp' || e.key === 'ArrowDown') stop(() => { const i = clamp(player.i + (e.key === 'ArrowUp' ? -1 : 1), 0, R.plan.edit.clips.length - 1); at = i; picked = { kind: 'clip' }; player.go(i, 0, true); timeline(); inspect(); });
  else if (k === 'm') { const c = player.clip(); if (isShot(c)) { c.mute ? delete c.mute : c.mute = true; done(); toast(c.mute ? 'This clip is silent now.' : 'This clip is heard again.'); } }
  else if (k === 'i' || k === 'o') { const c = player.clip(); if (!isShot(c)) return; const s = inTake(c, player.pos); if (k === 'i' ? c.out - s < .3 : s - c.in < .3) return; at = player.i; k === 'i' ? c.in = round(s) : c.out = round(s); done(startOf(at) + (k === 'i' ? 0 : lengthOf(c) - .05)); }
  else if (e.key === '+' || e.key === '=' || e.key === '-') { zoomed = clamp(zoomed + (e.key === '-' ? -.12 : .12), 0, 1); if ($('zoom')) $('zoom').value = zoomed * 100; timeline(); }
});
setInterval(() => player?.on && performance.now() - (player.seen || 0) > 100 && player.step(), 100);          // a tab in the background gets no pictures, but the film must go on
