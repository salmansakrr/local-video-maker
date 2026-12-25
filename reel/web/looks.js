'use strict';
/* Filters, fonts and ready-made looks. The numbers come from the studio (looks.py and letters.py), so the page shows what the film will get. */
let LOOKS = { none: { title: 'As it is' } }, FACE = { clean: 1 };
const readLooks = () => api('/looks').then(d => { LOOKS = d.looks; FACE = d.faces; document.fonts && Object.keys(FACE).forEach(f => document.fonts.load(`20px "${f}"`).catch(() => { })); }).catch(() => { });
const SVG = 'http://www.w3.org/2000/svg', svg = (tag, set, ...kids) => { const n = document.createElementNS(SVG, tag); for (const [k, v] of Object.entries(set)) n.setAttribute(k, v); n.append(...kids); return n; };
let filters_ = null;
const box_ = () => { if (!filters_) { filters_ = svg('svg', { width: 0, height: 0, style: 'position:absolute', 'aria-hidden': 'true' }); document.body.append(filters_); } return filters_; };
const plate = (id, ...kids) => { const n = svg('filter', { id, 'color-interpolation-filters': 'sRGB', x: 0, y: 0, width: 1, height: 1 }, ...kids); box_().append(n); return n; };
/* a filter as a browser filter, made once for every setting it is used at. `c` brings warmth, tint, dark and light parts and sharpness; the sums are those of looks.py */
function lookUrl(name, power = 1, c = {}) {
  const l = LOOKS[name]?.mix ? LOOKS[name] : LOOKS.none, extra = ['warmth', 'tint', 'shadows', 'highlights', 'sharp'].map(k => c[k] || 0); if (name === 'none' || power <= 0) power = 0; if (!l.mix || (!power && !extra.some(Boolean))) return '';
  const id = 'look-' + [name, Math.round(power * 100), ...extra.map(v => Math.round(v * 100))].join('_').replace(/[^\w-]/g, '-'); if ($(id)) return `url(#${id})`; if (box_().children.length > 400) [...box_().children].slice(0, 200).forEach(n => n.id.startsWith('look-') && n.remove());
  const m = l.mix.map((r, i) => r.map((v, j) => ((i === j ? 1 - power : 0) + v * power).toFixed(4)).join(' ') + ' 0 0').join(' ') + ' 0 0 0 1 0', [warm, tint, low, high, sharp] = extra, gain = [1 + .14 * warm + .04 * tint, 1 - .1 * tint, 1 - .16 * warm + .04 * tint];
  const line = (curve, i) => curve.map((v, n) => { v = n / 16 * (1 - power) + v * power; return clamp((v + low * 1.1 * v * (1 - v) ** 2.5 + high * 1.1 * (1 - v) * v ** 2.5) * gain[i], 0, 1).toFixed(4); }).join(' '), a = sharp * .35;
  plate(id, svg('feColorMatrix', { type: 'matrix', values: m }), svg('feComponentTransfer', {}, ...['R', 'G', 'B'].map((k, i) => svg('feFunc' + k, { type: 'table', tableValues: line(l.curves[i], i) }))), ...(a ? [svg('feConvolveMatrix', { order: 3, preserveAlpha: 'true', kernelMatrix: `0 ${-a} 0 ${-a} ${1 + 4 * a} ${-a} 0 ${-a} 0` })] : [])); return `url(#${id})`;
}
function splitUrl(d) { let n = $('fx-split'); if (!n) { const only = (k, r) => svg('feColorMatrix', { in: 'SourceGraphic', type: 'matrix', values: [0, 1, 2].map(i => [0, 1, 2].map(j => i === j && i === k ? 1 : 0).join(' ') + ' 0 0').join(' ') + ' 0 0 0 1 0', result: r }); n = plate('fx-split', only(0, 'r'), svg('feOffset', { in: 'r', dx: 0, result: 'r2' }), only(2, 'b'), svg('feOffset', { in: 'b', dx: 0, result: 'b2' }), only(1, 'g'), svg('feBlend', { in: 'r2', in2: 'g', mode: 'screen', result: 'rg' }), svg('feBlend', { in: 'rg', in2: 'b2', mode: 'screen' })); } const o = n.querySelectorAll('feOffset'); o[0].setAttribute('dx', d.toFixed(2)); o[1].setAttribute('dx', (-d).toFixed(2)); return 'url(#fx-split)'; }
function dreamUrl(blur, power) { let n = $('fx-dream'); if (!n) n = plate('fx-dream', svg('feGaussianBlur', { in: 'SourceGraphic', stdDeviation: 5 }), svg('feComponentTransfer', { result: 'glow' }, ...['R', 'G', 'B'].map(k => svg('feFunc' + k, { type: 'linear', slope: .4 }))), svg('feBlend', { in: 'SourceGraphic', in2: 'glow', mode: 'screen' })); n.querySelector('feGaussianBlur').setAttribute('stdDeviation', blur.toFixed(2)); n.querySelectorAll('feComponentTransfer > *').forEach(f => f.setAttribute('slope', power.toFixed(3))); return 'url(#fx-dream)'; }
const lookOf = c => c.look ?? (c.picture ? 'none' : 'warm');
const filterOf = c => c.card ? '' : [lookUrl(lookOf(c), c.look_power ?? 1, c), c.bright && `brightness(${c.bright})`, c.contrast && `contrast(${c.contrast})`, c.colour !== undefined && `saturate(${c.colour})`].filter(Boolean).join(' ');
const cornersOf = c => { const k = c.card ? 0 : Math.min(1, (LOOKS[lookOf(c)]?.corners || 0) * (c.look_power ?? 1) + (c.corners || 0)); return k ? `radial-gradient(ellipse farthest-corner, transparent 45%, rgba(0,0,0,${k}))` : 'none'; };

/* how letters look: the same names and sizes as letters.py */
const FONTS = [['clean', 'Clean'], ['tall', 'Tall'], ['comic', 'Comic'], ['hand', 'Marker'], ['elegant', 'Elegant'], ['typed', 'Typed']];
const EDGES = [['shadow', 'Soft shadow'], ['outline', 'Outline'], ['glow', 'Glow'], ['plate', 'Dark bar']];
const letters = (n, s, scale = 1) => { const f = s.font || 'clean', edge = s.edge || 'shadow', glow = s.accent || (s.text !== undefined ? '#ff2fa0' : '#ffd84d'); n.style.fontFamily = `"${f}", Manrope, "Noto Color Emoji", "Segoe UI Emoji", sans-serif`; n.style.fontWeight = f === 'clean' || f === 'elegant' ? 800 : 400; n.style.textTransform = s.upper ? 'uppercase' : ''; n.dataset.edge = s.back ? 'none' : edge; n.style.setProperty('--glow', glow); return (FACE[f] || 1) * scale; };

const READY = [
  ['Clean', {}], ['Karaoke', { style: 'light' }], ['Boxed', { style: 'box' }],
  ['Shout', { style: 'light', font: 'tall', edge: 'outline', upper: true, move: 'pop', accent: '#7dff8a', size: 92 }], ['One word', { style: 'one', font: 'tall', edge: 'outline', upper: true, move: 'pop' }],
  ['Comic', { style: 'light', font: 'comic', edge: 'outline', move: 'pop', accent: '#ff7a3d', size: 88 }], ['Neon', { style: 'light', edge: 'glow', accent: '#ff2fa0', color: '#ffffff' }],
  ['Marker', { style: 'box', font: 'hand', accent: '#ffd84d', size: 88 }], ['Story', { font: 'elegant', size: 78 }], ['Typed', { font: 'typed', edge: 'plate', size: 66 }], ['Subtitles', { edge: 'plate', size: 58, y: .84 }], ['Pop', { style: 'box', font: 'tall', upper: true, move: 'pop', accent: '#4de1ff', size: 88 }],
];
const TITLES = [
  ['Title', { size: 120 }], ['Small line', { size: 56, y: .8 }], ['On white', { size: 64, color: '#121216', back: '#ffffff', move: 'pop' }], ['On colour', { size: 72, color: '#121216', back: '#f3d34a', move: 'pop' }],
  ['Huge', { size: 230, move: 'pop' }, '7'], ['Red alert', { size: 80, color: '#ffffff', back: '#c62828', y: .2, move: 'drop' }],
  ['Poster', { size: 170, font: 'tall', upper: true, edge: 'outline', move: 'pop' }, 'Big words'], ['Comic', { size: 150, font: 'comic', color: '#ffd84d', edge: 'outline', move: 'pop' }, 'Boom!'], ['Neon', { size: 120, edge: 'glow', accent: '#ff2fa0', leave: true }, 'Tonight'],
  ['Elegant', { size: 120, font: 'elegant', leave: true }, 'The end'], ['Typewriter', { size: 76, font: 'typed', move: 'type', edge: 'plate' }, 'Three days later'], ['Note', { size: 92, font: 'hand', color: '#121216', back: '#fff3a6', move: 'side' }, 'Read this'],
  ['Message', { size: 54, color: '#ffffff', back: '#2f7cf6', y: .42, move: 'rise' }, 'Where are you?'],
];
const STICKERS = '😂 🤣 😭 😱 😳 🤯 😍 😎 🥶 🤡 💀 👀 👇 👉 🔥 💯 ❤️ 💔 ⭐ ✨ 💥 ⚡ ✅ ❌ ❓ ❗ 🎬 🎄 🎁 🏆 💰 📱 ☎️ 🍿 🐴 🐱'.split(' ');
const MOVES = [['fade', 'Fades in'], ['rise', 'Rises'], ['drop', 'Drops in'], ['side', 'Slides in'], ['pop', 'Pops'], ['type', 'Types itself'], ['none', 'Is just there']];
/* the same bounce as in the film: past its size and back */
const spring = k => { k = clamp(k, 0, 1) - 1; return .6 + .4 * (1 + 3.6 * k ** 3 + 2.6 * k ** 2); };

function filterShelf() {
  const c = R.plan.edit.clips[at], can = c && !c.card, u = can && fileOf(c), now = can ? lookOf(c) : '', put = (k, all) => { (all ? R.plan.edit.clips.filter(x => !x.card) : [c]).forEach(x => { x.look = k; if (all) c.look_power !== undefined ? x.look_power = c.look_power : delete x.look_power; }); player.face(); player.over(); save(); library(true); inspect(); };
  const tile = ([k, l]) => { const img = el('span', { class: 'frame ' + (R.plan.shape === 'tall' ? 'short' : R.plan.shape) }); if (u) { const pic = el('img', { alt: '', style: { filter: lookUrl(k) } }); if (c.picture) pic.src = u; else thumb(u, Math.round((c.in + (c.out - c.in) / 2) * 5) / 5).then(t => { if (t) pic.src = t; }); img.append(pic, el('i', { style: { background: l.corners ? `radial-gradient(ellipse farthest-corner, transparent 45%, rgba(0,0,0,${l.corners}))` : 'none' } })); } return el('button', { type: 'button', disabled: !can, 'aria-pressed': String(now === k), onclick: () => put(k) }, img, el('small', {}, l.title)); };
  return [head2('Filters'), el('p', { class: 'soft' }, can ? `On “${nameOf(c)}”.` : 'Choose a clip on the line first.'), el('div', { class: 'filters' }, Object.entries(LOOKS).map(tile)), can && now !== 'none' ? slider('How strong', c.look_power ?? 1, 0, 1, .05, percent, v => { v === 1 ? delete c.look_power : c.look_power = v; player.face(); player.over(); save(); }) : '', el('div', { class: 'row' }, btn('Use it on the whole film', () => put(now, true), '', { disabled: !can }))];
}

/* ---- tools that do the boring part ---- */
const pulses = {}, pulseOf = (url, find = '') => pulses[url + find] ||= api(`/reels/${R.name}/pulse?file=${encodeURIComponent(url.split('/').slice(3).join('/'))}&find=${find}`).catch(() => []);
/* the beats of a tune, in seconds of the film */
async function beatsIn(o) { const f = pick('music', o.use, R.plan.music[o.use]?.pick); if (!f) return []; const a = secondsAt(o.from, 0), b = secondsAt(o.to, total()), skip = o.skip || 0; return (await pulseOf(src('music', f))).map(t => a + t - skip).filter(t => t >= a - .02 && t <= b + .02); }
/* every cut moves to the nearest beat it can reach without cutting off a word or running out of filmed material */
const cutToBeat = guard(async o => {
  const beats = await beatsIn(o); if (beats.length < 4) return toast('No steady beat was found in this tune.'); let moved = 0;
  for (const c of R.plan.edit.clips) if (isShot(c)) await lengthOfFile(fileOf(c));
  reshape(clips => { let a = 0; const last = beats.at(-1), from = beats[0]; clips.forEach((c, i) => { const long = lengthOf(c), v = speedOf(c), end = a + long; if (i < clips.length - 1 && !c.card && end >= from - .1 && end <= last + .3) {
    const said = isShot(c) ? Math.max(c.in, ...(c.captions || []).map(k => (k[3]?.at(-1) ?? k[1]) + .25)) : 0, least = Math.max(.35, isShot(c) ? (said - c.in) / v : 0), most = isShot(c) ? (mostOf(c) - c.in) / v : 20, spot = beats.filter(t => t - a >= least && t - a <= most).sort((x, y) => Math.abs(x - end) - Math.abs(y - end))[0];
    if (spot !== undefined && Math.abs(spot - end) < 1.2) { if (isShot(c)) c.out = round(c.in + (spot - a) * v, 3); else c.seconds = round(spot - a, 3); if (Math.abs(spot - end) > .02) moved++; } } a += lengthOf(c); }); });
  done(); toast(moved ? `${moved} cuts now land on the beat. Undo brings the old ones back.` : 'Every cut it can move is on the beat already.'); });
/* the studio looks for the face and writes the movement; it is ordinary keys, so everything can be changed by hand afterwards */
const followFace = guard(async list => { R.plan.edit.clips.forEach(c => delete c.follow); list.forEach(c => { c.follow = true; }); history_.mark(true); await write(); await work('follow'); toast('Looking for who talks. It takes about half as long as the clip.'); });
/* takes the silent parts out of clips; what is left are jump cuts */
const noSilence = guard(async (list, close) => {
  let cuts = 0, saved_ = 0; for (const c0 of [...list]) { if (!isShot(c0)) continue; const loud = await pulseOf(fileOf(c0), 'voice'); if (!loud.length) continue; const inside = loud.filter(([a, b]) => b > c0.in && a < c0.out); if (!inside.length) continue;
    const gaps = [], pad = .12; let t = c0.in; for (const [a, b] of inside) { if (a - t > .5) gaps.push([t === c0.in ? t : t + pad, a - pad]); t = Math.max(t, b); } if (c0.out - t > .5) gaps.push([t + pad + .1, c0.out]);
    const i = R.plan.edit.clips.indexOf(c0); for (const [a, b] of gaps.reverse()) { if (b - a < .25) continue; const c = R.plan.edit.clips[i]; takeOut(c, Math.max(a, c.in), Math.min(b, c.out)); cuts++; saved_ += (b - a) / speedOf(c0); }
    if (close) { const n = R.plan.edit.clips.length; let k = 0; for (let j = i; j < n && R.plan.edit.clips[j].shot === c0.shot && k < 60; j++, k++) if (k % 2) R.plan.edit.clips[j].zoom = [1.14, 1.14]; } }
  done(); toast(cuts ? `${cuts} silent parts taken out, ${saved_.toFixed(1)} seconds shorter. Undo brings them back.` : 'There is no silence worth cutting.'); });
/* nothing stays still: every clip slowly moves in or out */
const slowZoom = () => { R.plan.edit.clips.forEach((c, i) => { if (!c.card) c.zoom = i % 2 ? [1.1, 1] : [1, 1.1]; }); done(); toast('Every clip slowly moves in or out now.'); };
function toolShelf() {
  const E = R.plan.edit, voiced = E.clips.filter(isShot), tune = E.music.find(o => !o.voice), c = E.clips[at];
  const one = (title, text, ...buttons) => el('div', { class: 'tool_' }, el('b', {}, title), el('p', { class: 'soft' }, text), el('div', { class: 'row' }, buttons)), none = !voiced.length;
  return [head2('Quick tools'),
    one('Follow the face', 'Keeps whoever is talking in the picture. For a wide video in a tall film, or somebody who walks about.', btn('This clip', () => followFace([c]), '', { disabled: !isShot(c) }), btn('Every clip', () => followFace(R.plan.edit.clips.filter(isShot)), '', { disabled: !R.plan.edit.clips.some(isShot) })),
    one('Cut out the silence', 'Finds the pauses between the words and takes them out.', btn('This clip', () => noSilence([c]), '', { disabled: !isShot(c) }), btn('Every clip', () => noSilence(voiced), '', { disabled: none })),
    one('Jump cuts', 'The same, and every other piece comes closer, so the cuts look meant.', btn('This clip', () => noSilence([c], true), '', { disabled: !isShot(c) }), btn('Every clip', () => noSilence(voiced, true), '', { disabled: none })),
    one('Cut to the beat', tune ? `Moves the cuts to the beat of “${R.plan.music[tune.use]?.title || tune.use}”. No word is cut off.` : 'Put music in the film first.', btn('Do it', () => cutToBeat(tune), '', { disabled: !tune })),
    one('Captions for everything', 'Listens to every clip and writes what is said.', btn('Write them', e => hearClips(voiced, e.target), '', { disabled: none })),
    one('Clean the voices', 'Takes fans, hiss and hum out of every clip. You hear it in the finished video.', btn(voiced.length && voiced.every(k => k.clean) ? 'Leave them as they were' : 'Clean them', () => { const on = !voiced.every(k => k.clean); voiced.forEach(k => { on ? k.clean = true : delete k.clean; }); done(); }, '', { disabled: none })),
    one('Keep it moving', 'Every clip slowly moves in or out, so nothing stands still.', btn('Do it', slowZoom, '', { disabled: !E.clips.length }))];
}
