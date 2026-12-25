'use strict';
/* The bench: grab it, cut it, undo it. Nothing here changes a filmed file; it only changes the plan. */
let at = 0, player = null, side_ = 'clip';
const lengthOf = c => c.card ? Number(c.seconds || 2.8) : Math.max(0, (c.out ?? 4) - (c.in ?? 0));
const total = () => R.plan.edit.clips.reduce((a, c) => a + lengthOf(c), 0);
const startOf = i => R.plan.edit.clips.slice(0, i).reduce((a, c) => a + lengthOf(c), 0);
const round = (n, d = 2) => Number(n.toFixed(d));
const stopPlayer = () => { player?.stop(); player = null; };
const playing = () => !!player?.on;
const nameOf = c => c.card ? 'End card' : R.plan.shots[c.shot]?.title || c.shot;
const mostOf = c => { const f = player?.file(c), v = player?.v.find(x => x.dataset.u === f && x.duration); return v ? v.duration : lengths[f] || R.plan.shots[c.shot]?.seconds || c.out + 1; };

/* ---- undo ---- */
const history_ = {
  past: [], next: [], now: '', when: 0,
  clear() { this.past = []; this.next = []; this.now = R ? JSON.stringify(R.plan) : ''; },
  mark(alone) { const s = JSON.stringify(R.plan); if (s === this.now) return; if (alone || Date.now() - this.when > 700) { this.past.push(this.now); if (this.past.length > 200) this.past.shift(); } this.when = Date.now(); this.now = s; this.next = []; this.show(); },
  step(from, to) { const s = this[from].pop(); if (!s) return; const t = player ? startOf(player.i) + player.pos : 0; this[to].push(this.now); this.now = s; R.plan = JSON.parse(s); this.when = 0; clearTimeout(waiting); waiting = setTimeout(write, 200); draw(); if (player && R.plan.edit.clips.length) player.goto(t); this.show(); },
  show() { for (const [id, list] of [['undo', this.past], ['redo', this.next]]) if ($(id)) $(id).disabled = !list.length; },
};

/* ---- the plan, cut up ---- */
/* sounds and music point at clip numbers, so when clips move they must follow the picture they were put on */
const refs = () => { const e = R.plan.edit; return [...e.sounds.map(o => [o, 'at']), ...e.music.flatMap(o => [[o, 'from'], [o, 'to']]), ...(e.voices || []).map(o => [o, 'at'])].filter(([o, k]) => Array.isArray(o[k])); };
function reshape(change) {
  const e = R.plan.edit, held = refs().map(([o, k]) => ({ o, k, clip: e.clips[o[k][0] - 1], n: o[k][0], plus: o[k][1] || 0 }));
  const moved = change(e.clips) || new Map();          // clip -> function(seconds) giving [the clip it is on now, seconds]
  for (const h of held) {
    let clip = h.clip, plus = h.plus; if (moved.has(clip)) [clip, plus] = moved.get(clip)(plus);
    const n = e.clips.indexOf(clip);
    if (n >= 0) h.o[h.k] = [n + 1, round(plus)];
    else if (e.music.includes(h.o)) h.o[h.k] = h.k === 'to' && h.n > e.clips.length ? 'end' : [Math.min(h.n, Math.max(1, e.clips.length)), 0];
    else { for (const list of [e.sounds, e.voices || []]) { const j = list.indexOf(h.o); if (j >= 0) list.splice(j, 1); } }
  }
}
/* when each word is said; the same sum the studio makes when nobody timed it */
function starts(k) { const said = k[0].split(/\s+/).filter(Boolean); if (k[3]?.length === said.length) return k[3]; const all = said.reduce((a, w) => a + w.length + 1, 0) || 1; let n = 0; return said.map(w => { const t = k[1] + (k[2] - k[1]) * n / all; n += w.length + 1; return t; }); }
function capsBetween(caps, a, b) {
  return (caps || []).flatMap(k => { const said = k[0].split(/\s+/).filter(Boolean), when = starts(k), keep = said.map((_, i) => i).filter(i => when[i] >= a - .06 && when[i] < b - .06); if (!keep.length) return [];
    const last = keep.at(-1); return [[keep.map(i => said[i]).join(' '), round(Math.max(a, keep[0] === 0 ? k[1] : when[keep[0]])), round(Math.min(b, last + 1 < said.length ? when[last + 1] : k[2])), keep.map(i => round(Math.max(a, when[i])))]]; });
}
function part(c, a, b) { const z = c.zoom || [1, 1], full = Math.max(.1, c.out - c.in), at_ = t => round(z[0] + (z[1] - z[0]) * (t - c.in) / full, 3); return { ...structuredClone(c), in: round(a), out: round(b), zoom: [at_(a), at_(b)], captions: capsBetween(c.captions, a, b) }; }
/* takes a..b (seconds in the take) out of a clip; what is left becomes one or two clips */
function takeOut(clip, a, b) {
  reshape(clips => { const i = clips.indexOf(clip), left = a - clip.in > .24 ? part(clip, clip.in, a) : null, right = clip.out - b > .24 ? part(clip, b, clip.out) : null; if (left && right && a === b) delete right.label;
    if (!left && !right && clips.length === 1) return; clips.splice(i, 1, ...[left, right].filter(Boolean)); const L = a - clip.in, Rr = b - clip.in;
    return new Map([[clip, s => right && (s >= Rr || !left) ? [right, Math.max(0, s - Rr)] : left ? [left, Math.min(s, L)] : [null, 0]]]); });
}
function splitHere() { const c = player?.clip(); if (!c) return; if (c.card) return toast('An end card cannot be split.'); const t = c.in + player.pos; if (t - c.in < .25 || c.out - t < .25) return toast('Too close to the edge of the clip to split here.'); const all = startOf(player.i) + player.pos; takeOut(c, t, t); save(); draw(); player.goto(all + .02); }
function removeClip() { const e = R.plan.edit; if (!e.clips.length) return; reshape(clips => { clips.splice(at, 1); }); at = Math.max(0, Math.min(at, e.clips.length - 1)); save(); draw(); }
function reorder(from, to) { if (from === to) return; reshape(clips => { const [c] = clips.splice(from, 1); clips.splice(to, 0, c); }); at = to; save(); draw(); }

/* ---- pointer dragging, one way for everything ---- */
function drag(e, move, end) { if (e.button) return; e.preventDefault(); e.stopPropagation(); const x = e.clientX, y = e.clientY; let went = false; const n = e.currentTarget; n.setPointerCapture(e.pointerId);
  const mv = v => { if (!went && Math.hypot(v.clientX - x, v.clientY - y) < 4) return; went = true; move(v.clientX - x, v.clientY - y, v); }, up = v => { n.removeEventListener('pointermove', mv); n.removeEventListener('pointerup', up); n.removeEventListener('pointercancel', up); end?.(went, v); };
  n.addEventListener('pointermove', mv); n.addEventListener('pointerup', up); n.addEventListener('pointercancel', up); }

/* ---- the edit page ---- */
const CAPS = [['plain', 'Plain'], ['light', 'Lights up'], ['box', 'On a box'], ['one', 'One word']], INKS = ['#ffd84d', '#4de1ff', '#7dff8a', '#ff6bb0', '#ff7a3d', '#ffffff'];
function edit() {
  const E = R.plan.edit, clips = E.clips; at = Math.min(at, Math.max(0, clips.length - 1));
  if (!clips.length) return el('div', {}, empty(Object.values(R.files.takes).some(f => f.length) ? 'The first cut listens to every shot, trims the silence and writes the captions.' : 'There is nothing to cut yet. Drop your own videos anywhere on this page, or tell Claude what to film.'), el('div', { class: 'row', style: { marginTop: '18px' } }, btn('Make the first cut', () => work('firstcut'), 'main')));
  const view = el('div', { class: `view ${R.plan.shape}` }), clock = el('span', { class: 'num soft' }), play = btn('Play', () => { }, 'main', { title: 'Space' }), panel = el('div', { class: 'panel' }), line = el('div', { class: 'time', id: 'time' });
  player = new Player(view, clock, play);
  const page = el('div', { class: 'bench' },
    el('div', { class: 'screen' }, view),
    el('div', { class: 'side' }, el('div', { class: 'tabs', role: 'tablist' }, [['clip', 'This clip'], ['words', 'Words'], ['caps', 'Captions'], ['sound', 'Music and sounds']].map(([k, t]) => el('button', { type: 'button', role: 'tab', 'aria-selected': String(side_ === k), onclick: e => { side_ = k; [...e.target.parentNode.children].forEach(n => n.setAttribute('aria-selected', String(n === e.target))); fill(); } }, t))), panel),
    el('div', { class: 'cutting' }, el('div', { class: 'row tools' }, play, clock, noteButton(() => player.moment()), el('span', { class: 'grow' }), btn('Undo', () => history_.step('past', 'next'), 'plain', { id: 'undo', title: 'Ctrl Z' }), btn('Redo', () => history_.step('next', 'past'), 'plain', { id: 'redo', title: 'Ctrl Shift Z' }), btn('Split', splitHere, '', { title: 'S' }), btn('Take out', removeClip, '', { title: 'Delete' }), btn('Quick draft', () => work('draft')), btn('Make the video', () => work('cut'), 'main')), line,
      el('div', { class: 'row soft' }, el('span', {}, 'Space plays, S splits, Delete takes out, arrows go one picture on.'), el('span', { class: 'grow' }), btn('Add an end card', () => { clips.push({ card: { lines: ['Your last line'], accent: '', small: [], button: '' }, seconds: 2.8 }); at = clips.length - 1; side_ = 'clip'; save(); draw(); player.go(at, 0); }, 'plain'), btn('New first cut', () => { if (confirm('Start the edit again from the shots? Undo brings this one back.')) work('firstcut'); }, 'plain'))));
  const fill = player.fill = () => panel.replaceChildren(...{ clip: clipPanel, words: wordsPanel, caps: capsPanel, sound: soundPanel }[side_]());
  player.line = line; player.moved = i => { if (i === at) return; at = i; line.querySelectorAll('.clip').forEach((n, j) => n.setAttribute('aria-current', String(j === at))); if (player.on) return; timeline(line); if (side_ === 'clip') fill(); };
  player.halted = () => { if (side_ === 'clip') fill(); };
  setTimeout(() => { if (!line.isConnected || player?.line !== line) return; timeline(line); let wide = line.clientWidth; new ResizeObserver(() => { if (line.isConnected && player && !player.on && Math.abs(line.clientWidth - wide) > 2) { wide = line.clientWidth; timeline(line); } }).observe(line); if (!player.set) player.go(at, player.firstWord(at)); fill(); history_.show(); });
  return page;
}
/* after any change that keeps the same clips: picture, line and file */
const changed = quiet => { if (player?.line) timeline(player.line); player?.over(); if (!quiet) save(); };

/* ---- the line: clips, music and sounds against the seconds ---- */
let px = 60;
function timeline(box) {
  const E = R.plan.edit, all = total(), keep = box.scrollLeft; px = Math.min(160, Math.max(34, (box.clientWidth - 24) / Math.max(1, all)));
  const inner = el('div', { class: 'inner', style: { width: all * px + 'px' } }), step = px > 70 ? 1 : px > 40 ? 2 : 5, ruler = el('div', { class: 'ruler' });
  for (let s = 0; s <= all; s += step) ruler.append(el('span', { class: 'num', style: { left: s * px + 'px' } }, String(s)));
  const scrub = e => player.goto((e.clientX - inner.getBoundingClientRect().left) / px, true);
  ruler.onpointerdown = e => { player.halt(); scrub(e); drag(e, (x, y, v) => scrub(v), () => player.halted()); };
  let x = 0; const row = el('div', { class: 'cliprow' });
  E.clips.forEach((c, i) => {
    const w = lengthOf(c) * px, n = el('div', { class: 'clip', role: 'button', tabIndex: 0, 'aria-label': `Clip ${i + 1}: ${nameOf(c)}, ${lengthOf(c).toFixed(1)} seconds`, 'aria-current': String(i === at), style: { left: x + 'px', width: Math.max(8, w - 2) + 'px' } }, w > 46 && el('span', { class: 'tape' }, nameOf(c)));
    x += w; const f = player.file(c); if (f) thumb(f, ((c.in || 0) + (c.out || 2)) / 2).then(u => n.style.backgroundImage = `url(${u})`);
    n.onkeydown = e => { if (e.key === 'Enter') player.go(i, 0, true); };
    n.onpointerdown = e => { player.halt(); let to = i, mark; drag(e, (dx, dy, v) => { n.classList.add('held'); n.style.transform = `translateX(${dx}px)`; const t = (v.clientX - inner.getBoundingClientRect().left) / px; to = E.clips.findIndex((k, j) => t < startOf(j) + lengthOf(k) / 2); if (to < 0) to = E.clips.length; mark ||= row.appendChild(el('i', { class: 'mark' })); mark.style.left = startOf(to) * px + 'px'; },
      (went, v) => { if (went) { if (v.type === 'pointercancel') return timeline(box); reorder(i, to > i ? to - 1 : to); } else { at = i; player.goto((v.clientX - inner.getBoundingClientRect().left) / px, true); timeline(box); if (side_ === 'clip') player.fill(); } }); };
    if (i === at) for (const end of c.card ? ['out'] : ['in', 'out']) n.append(el('b', { class: 'handle ' + end, onpointerdown: e => { player.halt(); const first = c.card ? lengthOf(c) : c[end], most = c.card ? 10 : mostOf(c); drag(e, dx => { const v = round(Math.round((first + dx / px) * FPS) / FPS, 3); if (c.card) c.seconds = Math.min(most, Math.max(.8, v)); else if (end === 'in') c.in = Math.max(0, Math.min(v, c.out - .3)); else c.out = Math.min(most, Math.max(v, c.in + .3)); n.style.width = lengthOf(c) * px - 2 + 'px'; player.go(i, end === 'in' ? 0 : lengthOf(c) - .05, true); }, () => { timeline(box); player.fill(); save(); }); } }));
    row.append(n);
  });
  const lane = (cls, list, body) => el('div', { class: 'lane ' + cls }, list.map(body));
  const music = lane('tunes', E.music, o => { const a = secondsAt(o.from, 0), b = secondsAt(o.to, all), n = el('div', { class: 'tune', style: { left: a * px + 'px', width: Math.max(10, (b - a) * px - 2) + 'px' } }, R.plan.music[o.use]?.title || o.use);
    const grab = key => e => { player.halt(); const first = secondsAt(o[key], key === 'to' ? all : 0); drag(e, dx => { const t = Math.min(all, Math.max(0, first + dx / px)); if (key === 'from') { const v = Math.min(t, secondsAt(o.to, all) - .3); n.style.left = v * px + 'px'; n.style.width = (secondsAt(o.to, all) - v) * px + 'px'; n.t = v; } else { const v = Math.max(t, secondsAt(o.from, 0) + .3); n.style.width = (v - secondsAt(o.from, 0)) * px + 'px'; n.t = v; } }, went => { if (went) { o[key] = key === 'to' && n.t > all - .1 ? 'end' : placeAt(n.t); changed(); } side_ = 'sound'; player.fill(); }); };
    n.append(el('b', { class: 'handle in', onpointerdown: grab('from') }), el('b', { class: 'handle out', onpointerdown: grab('to') })); n.onclick = () => showSide('sound'); return n; });
  const sounds = lane('pins', E.sounds, o => { const n = el('button', { type: 'button', class: 'sound', style: { left: secondsAt(o.at, 0) * px + 'px' }, 'aria-label': `${o.play} at ${secondsAt(o.at, 0).toFixed(1)} seconds` }, o.play); n.onpointerdown = e => { const first = secondsAt(o.at, 0); let t = first; drag(e, dx => { t = Math.min(all - .05, Math.max(0, first + dx / px)); n.style.left = t * px + 'px'; }, went => { if (went) { o.at = placeAt(t); changed(); } else hearSound(o.play, o.volume); }); }; return n; });
  inner.append(ruler, row, music, sounds, el('i', { class: 'head_', id: 'head_' })); box.replaceChildren(inner); box.scrollLeft = keep; player.mark();
}
const secondsAt = (v, none) => v === 'end' ? total() : Array.isArray(v) ? startOf(v[0] - 1) + (v[1] || 0) : v === undefined ? none : Number(v) || 0;
function placeAt(t) { const clips = R.plan.edit.clips; let a = 0; for (let i = 0; i < clips.length; i++) { const l = lengthOf(clips[i]); if (t < a + l || i === clips.length - 1) return [i + 1, round(t - a)]; a += l; } return 0; }
const showSide = k => { side_ = k; document.querySelectorAll('.side [role=tab]').forEach((n, i) => n.setAttribute('aria-selected', String(['clip', 'words', 'caps', 'sound'][i] === k))); player.fill(); };
const hearSound = (name, volume = .6) => { const a = new Audio(`/sounds/${name}`); a.volume = Math.min(1, volume); a.play().catch(() => { }); };

/* ---- the four panels ---- */
function clipPanel() {
  const c = R.plan.edit.clips[at]; if (!c) return [];
  if (c.card) { const k = c.card, lines = (label, key) => { const n = el('textarea', { rows: 2 }); n.value = (k[key] || []).join('\n'); n.oninput = () => { k[key] = n.value.split('\n').filter(Boolean); player.face(); save(); }; return el('label', {}, label, n); }, f = () => { player.face(); save(); }; return [lines('Big lines', 'lines'), field('Big line in colour', k, 'accent', { after: f }), lines('Small lines', 'small'), field('Button', k, 'button', { after: f }), field('Note', k, 'note', { after: f })]; }
  c.captions ||= []; c.zoom = Array.isArray(c.zoom) ? c.zoom : [c.zoom || 1, c.zoom || 1];
  const caps = el('div', { class: 'caps' }), rows = () => caps.replaceChildren(...c.captions.map((k, i) => { const n = el('input', { 'aria-label': 'Caption', 'data-cap': i }); n.value = k[0]; n.onfocus = () => { if (!player.on) player.go(at, k[1] - c.in + .05, true); }; n.oninput = () => { k[0] = n.value; if (k[3]?.length !== n.value.split(/\s+/).filter(Boolean).length) k.length = 3; player.over(); save(); };
    const time = (j, label) => { const t = el('input', { type: 'number', step: .05, 'aria-label': label }); t.value = round(k[j] - c.in); t.onchange = () => { k[j] = round(c.in + Number(t.value)); k.length = 3; player.over(); save(); }; return t; };
    return el('div', {}, n, time(1, 'Appears at second'), time(2, 'Leaves at second'), btn('×', () => { c.captions.splice(i, 1); rows(); player.over(); save(); }, 'plain', { 'aria-label': 'Remove caption' })); }));
  const options = (label, key, list) => { const n = el('select', {}, list.map(([v, t]) => el('option', { value: v }, t))); n.value = c[key] === true ? '1' : c[key] || list[0][0]; n.onchange = () => { if (key === 'mute') n.value ? c.mute = true : delete c.mute; else c[key] = n.value; player.go(at, player.pos, true); save(); }; return el('label', {}, label, n); };
  const zoom = (label, i) => { const n = el('input', { type: 'range', min: 1, max: 1.8, step: .01 }); n.value = c.zoom[i]; n.oninput = () => { c.zoom[i] = Number(n.value); player.go(at, i ? lengthOf(c) - .05 : 0, true); save(); }; return el('label', {}, label, n); };
  rows();
  return [el('div', { class: 'row' }, el('h2', {}, nameOf(c)), el('span', { class: 'grow' }), btn('Add a caption', () => { const from = c.in + player.pos; c.captions.push(['New words', round(from), round(Math.min(c.out, from + 1))]); c.captions.sort((a, b) => a[1] - b[1]); rows(); player.over(); save(); }, 'plain')), caps,
    el('div', { class: 'grid' }, zoom('Zoom at the start', 0), zoom('Zoom at the end', 1)), el('div', { class: 'grid' }, options('Colour', 'look', [['warm', 'Warm'], ['bright', 'Bright'], ['cold', 'Cold'], ['none', 'As filmed']]), options('Voice', 'voice', [['', 'As filmed'], ...S.voices.map(v => [v, v === 'tape' ? 'Old tape' : 'Phone line'])]), options('Sound of this clip', 'mute', [['', 'On'], ['1', 'Off']]), field('Label at the top', c, 'label', { after: () => { player.over(); save(); } }))];
}
/* cut the film by its words: mark them, press Delete, the picture goes with them */
function wordsPanel() {
  const words = R.plan.edit.clips.flatMap((c, i) => c.card ? [] : (c.captions || []).flatMap(k => { const said = k[0].split(/\s+/).filter(Boolean), when = starts(k); return said.map((w, j) => ({ c, i, w, a: when[j], b: j + 1 < said.length ? when[j + 1] : k[2] })); }));
  if (!words.length) return [empty('Nobody speaks in this edit yet.')];
  let from = -1, to = -1; const box = el('div', { class: 'script' }), cut = btn('Cut these words out', () => remove(), 'main', { disabled: true });
  const marks = () => { const [a, b] = [Math.min(from, to), Math.max(from, to)]; nodes.forEach((n, j) => n.classList.toggle('on', from >= 0 && j >= a && j <= b)); cut.disabled = from < 0; };
  const remove = () => { if (from < 0) return; const [a, b] = [Math.min(from, to), Math.max(from, to)], gone = new Map(); words.slice(a, b + 1).forEach(w => { const g = gone.get(w.c); gone.set(w.c, g ? [g[0], w.b] : [w.a, w.b]); });
    if (gone.size === R.plan.edit.clips.length && words.length === b - a + 1) return toast('That is the whole film.');
    for (const [c, [x, y]] of gone) { const its = words.filter(w => w.c === c); takeOut(c, its[0].a === x ? c.in : round(x), its.at(-1).b === y ? c.out : round(y)); } save(); draw(); toast(`${b - a + 1 === 1 ? 'One word' : `${b - a + 1} words`} cut out. Undo brings ${b - a + 1 === 1 ? 'it' : 'them'} back.`); };
  const nodes = words.map((w, j) => { const n = el('span', { class: 'word', 'data-i': j }, w.w); w.n = n; return n; });
  words.forEach((w, j) => { if (j && words[j - 1].i !== w.i) box.append(el('br')); box.append(nodes[j], ' '); });
  box.onpointerdown = e => { const n = e.target.closest('.word'); if (!n) { from = to = -1; return marks(); } e.preventDefault(); box.focus(); const j = Number(n.dataset.i); if (e.shiftKey && from >= 0) to = j; else { from = to = j; player.go(words[j].i, words[j].a - words[j].c.in + .02, true); } marks();
    const mv = v => { const o = document.elementFromPoint(v.clientX, v.clientY)?.closest?.('.script .word'); if (o) { to = Number(o.dataset.i); marks(); } }, up = () => { removeEventListener('pointermove', mv); removeEventListener('pointerup', up); }; addEventListener('pointermove', mv); addEventListener('pointerup', up); };
  box.tabIndex = 0; box.setAttribute('role', 'textbox'); box.setAttribute('aria-readonly', 'true'); box.setAttribute('aria-label', 'Everything said. Mark words and press Delete to cut them out.');
  box.onkeydown = e => { if (['Delete', 'Backspace'].includes(e.key)) { e.preventDefault(); e.stopPropagation(); remove(); } else if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { e.preventDefault(); e.stopPropagation(); const d = e.key === 'ArrowRight' ? 1 : -1; to = Math.min(words.length - 1, Math.max(0, to + d)); if (!e.shiftKey) { from = to; player.go(words[to].i, words[to].a - words[to].c.in + .02, true); } marks(); } };
  player.said = words;
  return [el('p', { class: 'soft' }, 'Mark words and cut them out. The picture and the voice go with them.'), box, el('div', { class: 'row' }, cut)];
}
function capsPanel() {
  const E = R.plan.edit, s = E.caption ||= {}, show = () => { player.over(); save(); }, tiles = el('div', { class: 'looks', role: 'group', 'aria-label': 'Caption style' });
  const draw_ = () => { tiles.replaceChildren(...CAPS.map(([k, t]) => el('button', { type: 'button', 'aria-pressed': String((s.style || 'plain') === k), onclick: () => { s.style = k; draw_(); show(); } }, el('span', { class: 'cap demo' }, ...capParts(k === 'one' ? ['words'] : ['your', 'words'], k === 'one' ? 0 : 1, k, s.accent)), el('small', {}, t)))); ink.hidden = !s.style || s.style === 'plain'; };
  const ink = el('div', { class: 'inks', role: 'group', 'aria-label': 'Colour of the spoken word' }, INKS.map(c => el('button', { type: 'button', 'aria-label': c, style: { background: c }, onclick: () => { s.accent = c; draw_(); show(); } })));
  const size = el('input', { type: 'range', min: 50, max: 120, step: 2 }); size.value = s.size || 80; size.oninput = () => { s.size = Number(size.value); show(); };
  draw_();
  return [tiles, ink, el('label', {}, 'Size', size), el('p', { class: 'soft' }, 'Drag a caption up or down on the picture to place it.'), el('div', { class: 'row' }, btn('Use this height on every clip', () => { const y = R.plan.edit.clips[at]?.caption_y || .73; E.clips.forEach(c => { if (!c.card) c.caption_y = y; }); show(); toast('Every caption sits at this height now.'); }))];
}
function soundPanel() {
  const E = R.plan.edit, tunes = Object.keys(R.plan.music), files = chooser(true);
  const slider = (o, label, key, min, max, step, none) => { const n = el('input', { type: 'range', min, max, step }); n.value = o[key] ?? none; n.oninput = () => { o[key] = Number(n.value); save(); }; return el('label', {}, label, n); };
  const row = (o, list, names, key) => { const n = el('select', { 'aria-label': key === 'use' ? 'Tune' : 'Sound' }, names.map(v => el('option', { value: v }, R.plan.music[v]?.title && key === 'use' ? R.plan.music[v].title : v))); n.value = o[key]; n.onchange = () => { o[key] = n.value; if (key === 'play') hearSound(o.play, o.volume); changed(); }; return [n, key === 'use' ? slider(o, 'Loudness', 'volume', -40, -14, 1, -28) : slider(o, 'Loudness', 'volume', .1, 1.5, .1, 1), btn('×', () => { list.splice(list.indexOf(o), 1); changed(); player.fill(); }, 'plain', { 'aria-label': 'Remove' })]; };
  return [el('div', {}, el('div', { class: 'row' }, el('h2', {}, 'Music'), el('span', { class: 'grow' }), btn('Bring a song', () => files.click(), 'plain'), files, btn('Add', () => { E.music.push({ use: tunes[0], from: 0, to: 'end', volume: -28, fade: [.4, .4] }); changed(); player.fill(); }, 'plain', { disabled: !tunes.length })), E.music.length ? el('div', { class: 'lines' }, E.music.map(o => el('div', {}, row(o, E.music, tunes, 'use')))) : el('p', { class: 'soft' }, tunes.length ? 'No music in this edit.' : 'No tune yet. Bring a song you may use, or ask Claude for one.')),
    el('div', {}, el('h2', {}, 'Sounds'), el('p', { class: 'soft' }, 'Press one to put it where the picture stands now. Drag it on the line below.'), el('div', { class: 'row chips' }, S.sounds.map(s => btn(s, () => { hearSound(s); E.sounds.push({ play: s, at: placeAt(startOf(player.i) + player.pos), volume: .6 }); changed(); player.fill(); }))), E.sounds.length ? el('div', { class: 'lines' }, E.sounds.map(o => el('div', {}, row(o, E.sounds, S.sounds, 'play')))) : '')];
}

/* ---- small pictures for the line ---- */
const thumbs = {}, lengths = {}; let queue_ = Promise.resolve(), film_ = null;
const once = (n, name, ms = 8000) => new Promise((ok, no) => { const t = setTimeout(no, ms); n.addEventListener(name, () => { clearTimeout(t); ok(); }, { once: true }); n.addEventListener('error', () => { clearTimeout(t); no(); }, { once: true }); });
function thumb(url, when) { return thumbs[url + when.toFixed(1)] ||= queue_ = queue_.then(async () => { try {          // one player reads them all, so twenty clips of one long video open it once
  film_ ||= el('video', { muted: true, preload: 'auto' }); if (film_.dataset.u !== url) { film_.dataset.u = url; const ready = once(film_, 'loadeddata'); film_.src = url; await ready; lengths[url] = film_.duration; }
  if (Math.abs(film_.currentTime - when) > .01) { const there = once(film_, 'seeked'); film_.currentTime = when; await there; }
  const c = el('canvas', { width: 108, height: Math.round(108 * film_.videoHeight / film_.videoWidth) }); c.getContext('2d').drawImage(film_, 0, 0, c.width, c.height); return c.toDataURL('image/jpeg', .7); } catch { film_ = null; delete thumbs[url + when.toFixed(1)]; return ''; } }); }
const dark = c => { const n = parseInt((c || '#ffd84d').slice(1), 16); return .3 * (n >> 16) + .59 * (n >> 8 & 255) + .11 * (n & 255) > 140 ? '#121216' : '#fff'; };
function capParts(said, hot, style, accent = '#ffd84d') { return said.flatMap((w, n) => { const on = n === hot && style !== 'plain'; return [el('span', on ? { style: style === 'box' ? { background: accent, color: dark(accent), borderRadius: '.16em', padding: '0 .1em', margin: '0 -.1em', textShadow: 'none' } : { color: accent } } : {}, w), ' ']; }); }

/* ---- plays the takes one after another with everything on top, so a change is seen without making the video ---- */
const LOOK = { warm: 'brightness(1.04) sepia(.07)', bright: 'brightness(1.15)', cold: 'brightness(1.04) hue-rotate(5deg)' };
class Player {
  constructor(view, clock, button) {
    Object.assign(this, { view, clock, button, i: 0, pos: 0, on: false, a: 0, moved() { }, halted() { }, fill() { }, tracks: [] });
    this.v = [0, 1].map(() => el('video', { playsInline: true, preload: 'auto' })); this.cap = el('div', { class: 'cap', title: 'Drag to move, press to change the words' }); this.lab = el('div', { class: 'lab' }); this.card = el('div', { class: 'card', hidden: true });
    view.append(...this.v, this.card, this.lab, this.cap); button.onclick = () => this.on ? this.halt() : this.start(); view.onclick = e => { if (e.target !== this.cap && !this.cap.contains(e.target)) button.click(); }; this.tick = this.tick.bind(this);
    this.cap.onpointerdown = e => { this.halt(); const c = this.clip(), first = c.caption_y || .73, h = view.clientHeight; drag(e, (x, y) => { c.caption_y = round(Math.min(.95, Math.max(.06, first + y / h)), 3); this.over(); }, went => { if (went) return save(); showSide('clip'); const t = c.in + this.pos, i = c.captions.findIndex(k => t >= k[1] - .02 && t < k[2]); document.querySelector(`[data-cap="${i}"]`)?.focus(); }); };
  }
  clip(i = this.i) { return R.plan.edit.clips[i]; }
  file(c) { const f = c && !c.card && pick('takes', c.shot, c.take || R.plan.shots[c.shot]?.take); return f ? src('takes', f) : ''; }
  firstWord(i) { const c = this.clip(i); return c && !c.card && c.captions?.[0] ? Math.min(lengthOf(c) - .05, Math.max(0, c.captions[0][1] - c.in + .05)) : 0; }
  ready(v, i, t) { const c = this.clip(i), u = this.file(c); if (!u) return; if (v.dataset.u !== u) { v.src = u; v.dataset.u = u; } if (Math.abs(v.currentTime - t) > .012) v.currentTime = t; v.muted = !!c.mute; v.volume = Math.min(1, c.volume ?? 1); }
  go(i, pos, quiet) { this.halt(quiet); this.i = Math.min(Math.max(0, i), R.plan.edit.clips.length - 1); const c = this.clip(); if (!c) return; this.pos = Math.min(Math.max(0, pos), Math.max(0, lengthOf(c) - .02)); if (!c.card) this.ready(this.v[this.a], this.i, c.in + this.pos); this.face(); this.over(); this.moved(this.i); }
  goto(t, quiet) { this.set = true; const [n, s] = placeAt(Math.max(0, t)); this.go(n - 1, s, quiet); }
  moment() { this.halt(); const c = this.clip(), f = this.file(c); return { at: startOf(this.i) + this.pos, clip: this.i + 1, ...(f ? { file: f.split('/').slice(3).join('/'), inside: c.in + this.pos } : {}) }; }
  face() { const c = this.clip(); this.v.forEach((v, n) => { v.classList.toggle('on', !c.card && n === this.a); v.style.filter = c.card ? '' : LOOK[c.look ?? 'warm'] || ''; }); this.card.hidden = !c.card; if (c.card) { const k = c.card; Object.assign(this.card.style, { background: k.back || '#0b0d12', color: k.text || '#fff' }); this.card.replaceChildren(...(k.lines || []).map(t => el('div', {}, t)), k.accent ? el('div', { style: { color: k.color || '#ffb000' } }, k.accent) : '', ...(k.small || []).map(t => el('small', {}, t)), k.button ? el('small', { style: { color: k.color || '#ffb000' } }, k.button) : ''); } }
  over() {
    const c = this.clip(); if (!c) return; const v = this.v[this.a], t = (c.in || 0) + this.pos, s = R.plan.edit.caption || {}, style = s.style || 'plain', now = !c.card && (c.captions || []).find(k => t >= k[1] - .02 && t < k[2]); let key = '', kids = [];
    if (now) { const said = now[0].split(/\s+/).filter(Boolean), when = starts(now); let hot = style === 'plain' ? -1 : 0; if (hot === 0) when.forEach((w, n) => { if (t >= w - .02) hot = n; }); key = [now[0], hot, style, s.accent].join('|'); if (key !== this.key) kids = style === 'one' ? capParts([said[hot] || ''], hot % 2 ? -1 : 0, style, s.accent) : capParts(said, hot, style, s.accent); }
    if (key !== this.key) { this.key = key; this.cap.replaceChildren(...kids); }
    this.cap.style.fontSize = (c.caption_size || s.size || 80) * (style === 'one' ? 1.4 : 1) / 10.8 * (R.plan.shape === 'wide' ? 9 / 16 : 1) + 'cqw'; this.cap.style.color = s.color || '#fff'; this.cap.style.top = (c.caption_y || s.y || .73) * 100 + '%'; this.lab.textContent = c.label || ''; this.lab.hidden = !c.label; this.lab.style.top = (c.label_y || .125) * 100 + '%';
    if (!c.card) { const z = Array.isArray(c.zoom) ? c.zoom : [c.zoom || 1, c.zoom || 1], k = this.pos / Math.max(.1, lengthOf(c)); v.style.transform = `scale(${z[0] + (z[1] - z[0]) * Math.min(1, Math.max(0, k))})`; const o = c.center || [.5, .45]; v.style.transformOrigin = `${o[0] * 100}% ${o[1] * 100}%`; }
    this.mark();
  }
  mark() { const t = startOf(this.i) + this.pos, n = $('head_'); this.clock.textContent = `${t.toFixed(1)} of ${total().toFixed(1)} s`; if (n) { n.style.transform = `translateX(${t * px}px)`; const b = this.line; if (this.on && b && (t * px < b.scrollLeft || t * px > b.scrollLeft + b.clientWidth - 40)) b.scrollLeft = t * px - 60; }
    if (side_ === 'words' && this.said) { const c = this.clip(), x = (c.in || 0) + this.pos, w = this.said.find(w => w.i === this.i && x >= w.a - .02 && x < w.b); if (w !== this.word) { this.word?.n.classList.remove('now_'); w?.n.classList.add('now_'); this.word = w; } } }
  start() { const clips = R.plan.edit.clips; if (this.i >= clips.length - 1 && this.pos > lengthOf(this.clip()) - .15) { this.i = 0; this.pos = 0; } this.on = true; this.button.textContent = 'Stop'; this.last = startOf(this.i) + this.pos - .001; this.tracks = this.sound(); this.enter(this.pos); requestAnimationFrame(this.tick); }
  /* music, voices over the picture and sounds, each with the second it begins and ends */
  sound() {
    const E = R.plan.edit, end = total(), loud = db => Math.min(1, 10 ** ((db + 14) / 20));
    const tune = o => { const f = pick('music', o.use, R.plan.music[o.use]?.pick); return f && { a: secondsAt(o.from, 0), b: secondsAt(o.to, end), skip: o.skip || 0, volume: loud(o.volume ?? -28), fade: o.fade || [.05, .3], music: true, n: new Audio(src('music', f)) }; };
    const voice = o => { const f = pick('takes', o.shot, o.take || R.plan.shots[o.shot]?.take), a = secondsAt(o.at, 0); return f && { a, b: a + (o.out ?? 99) - (o.in || 0), skip: o.in || 0, volume: Math.min(1, o.volume ?? 1), fade: [0, 0], n: new Audio(src('takes', f)) }; };
    const all = [...E.music.map(tune), ...(E.voices || []).map(voice)].filter(Boolean); all.forEach(k => { k.n.preload = 'auto'; }); this.pops = E.sounds.map(o => { const n = new Audio(`/sounds/${o.play}`); n.preload = 'auto'; n.volume = Math.min(1, o.volume ?? 1); return { t: secondsAt(o.at, 0), n }; }); return all;
  }
  mixing(t) { const talk = !!this.key; for (const k of this.tracks) { if (t < k.a || t >= k.b) { if (!k.n.paused) k.n.pause(); continue; } const want = t - k.a + k.skip; if (k.n.paused && !k.n.ended) { k.n.currentTime = want; k.n.play().catch(() => { }); } else if (Math.abs(k.n.currentTime - want) > .35) k.n.currentTime = want; const f = Math.min(1, k.fade[0] ? (t - k.a) / k.fade[0] : 1, k.fade[1] ? (k.b - t) / k.fade[1] : 1); k.n.volume = Math.max(0, Math.min(1, k.volume * f * (k.music && talk ? .5 : 1))); } for (const p of this.pops) if (p.t > this.last && p.t <= t) p.n.play().catch(() => { }); this.last = t; }
  enter(pos) { const c = this.clip(), v = this.v[this.a]; this.pos = pos; this.began = performance.now() - pos * 1000; if (!c.card) { this.ready(v, this.i, c.in + pos); v.play().catch(e => { if (e.name !== 'AbortError') this.halt(); }); } this.face(); this.over(); this.moved(this.i); const next = this.clip(this.i + 1); if (next && !next.card) this.ready(this.v[1 - this.a], this.i + 1, next.in); }
  tick() { if (!this.on) return; this.step(); if (this.on) requestAnimationFrame(this.tick); }
  step() { this.seen = performance.now(); if (!this.view.isConnected) return this.halt(); const c = this.clip(), v = this.v[this.a]; this.pos = c.card ? (performance.now() - this.began) / 1000 : Math.max(0, v.currentTime - c.in); if (this.pos >= lengthOf(c) - .01 || (!c.card && v.ended)) { v.pause(); if (this.i >= R.plan.edit.clips.length - 1) { this.pos = lengthOf(c) - .02; return this.halt(); } this.i++; if (!this.clip().card) this.a = 1 - this.a; this.enter(0); } else this.over(); this.mixing(startOf(this.i) + this.pos); }
  halt(quiet) { const was = this.on; this.on = false; this.v.forEach(v => v.pause()); this.tracks.forEach(k => k.n.pause()); this.button.textContent = 'Play'; if (was) { this.over(); if (!quiet) { this.i === at || (at = this.i); if (this.line) timeline(this.line); this.halted(); } } }
  stop() { this.halt(true); this.v.forEach(v => { v.removeAttribute('src'); v.load(); }); }
}

/* ---- keys ---- */
addEventListener('keydown', e => {
  if (!R || main.dataset.view !== 'reel') return; const mod = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
  if (mod && !typing() && (k === 'z' || k === 'y')) { e.preventDefault(); return k === 'y' || e.shiftKey ? history_.step('next', 'past') : history_.step('past', 'next'); }
  if (mod || e.altKey || typing() || tab !== 'edit' || !player) return;
  if (e.key === ' ' && !/BUTTON/.test(document.activeElement?.tagName || '')) { e.preventDefault(); player.on ? player.halt() : player.start(); }
  else if (k === 's') splitHere(); else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); removeClip(); }
  else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { e.preventDefault(); player.goto(startOf(player.i) + player.pos + (e.key === 'ArrowLeft' ? -1 : 1) * (e.shiftKey ? 1 : 1 / FPS) + .001, true); }
});
setInterval(() => player?.on && performance.now() - (player.seen || 0) > 100 && player.step(), 100);          // a tab in the background gets no pictures, but the film must go on

