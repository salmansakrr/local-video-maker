'use strict';
/* The timeline: film, titles, music, voices and sounds against the seconds */
let px = 60, zoomed = 0, snapping = true;
/* one thing at a time per row; what overlaps goes on the next row */
function rows(list, a, b) { const out = []; for (const o of [...list].sort((x, y) => a(x) - a(y))) { const r = out.find(r => b(r.at(-1)) <= a(o) + .02); r ? r.push(o) : out.push([o]); } return out; }
/* the seconds something jumps to while it is dragged */
function snapTo(t, not) { if (!snapping) return t; const spots = [0, total(), now_(), ...R.plan.edit.clips.map((_, i) => startOf(i)), ...layers().filter(o => o !== not).flatMap(o => [secondsAt(o.from, 0), secondsAt(o.to, total())])], near = spots.reduce((a, s) => Math.abs(s - t) < Math.abs(a - t) ? s : a, Infinity); return Math.abs(near - t) * px < 8 ? near : t; }
const waves = {}, waveOf = url => waves[url] ||= fetch(`/api/reels/${R.name}/wave?file=${encodeURIComponent(url.split('/').slice(3).join('/'))}`).then(r => r.ok ? r.json() : []).catch(() => []);
function wave(n, url, from, long, speed = 1) { const w = Math.round(long * px); if (w < 6 || !url) return; waveOf(url).then(all => { if (!all.length || !n.isConnected) return; const h = 20, c = el('canvas', { class: 'wave', width: Math.min(4000, w), height: h }), g = c.getContext('2d'); g.fillStyle = '#ffffff'; for (let x = 0; x < c.width; x += 2) { const v = all[Math.floor((from + x / c.width * long * speed) * 20)] || 0; g.fillRect(x, h - Math.max(1, v / 99 * h), 1.4, h); } n.prepend(c); }); }
function timeline() {
  if (!board?.line) return;
  const box = board.line, E = R.plan.edit, all = total(), old = box.querySelector('.scroll'), keep = old?.scrollLeft || 0, seen = Math.max(200, box.clientWidth - 78), fit = Math.min(160, (seen - 30) / Math.max(1, all)); px = fit * (Math.max(1, 300 / fit) ** zoomed);
  if (!E.clips.length) return box.replaceChildren(el('div', { class: 'nothing' }, el('b', {}, 'Your film goes here'), el('span', { class: 'soft' }, 'Drag a video or picture down here, drop files from your computer, or ask Claude.'), Object.values(R.files.takes).some(f => f.length) && btn('Cut it for me', () => work('firstcut'), 'main', { title: 'Listens to every shot, takes out the silence and writes the captions' })));
  const inner = el('div', { class: 'inner', style: { width: all * px + 'px' } }), labels = el('div', { class: 'names' }, el('span', { style: { height: '24px' } })), step = [.5, 1, 2, 5, 10, 15, 30, 60].find(s => s * px > 42) || 120, ruler = el('div', { class: 'ruler' }), sec = e => (e.clientX - inner.getBoundingClientRect().left) / px;
  for (let s = 0; s <= all; s += step) ruler.append(el('span', { class: 'num', style: { left: s * px + 'px' } }, s >= 60 ? `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}` : String(s)));
  ruler.onpointerdown = e => { player.halt(true); player.goto(sec(e), true); drag(e, (x, y, v) => player.goto(sec(v), true), () => { timeline(); inspect(); }); };
  const track = (name, height, node) => { labels.append(el('span', { style: { height: height + 'px' } }, name)); inner.append(node); };
  inner.append(ruler);
  /* titles, pictures and videos on top */
  const A = o => secondsAt(o.from, 0), B = o => secondsAt(o.to, all);
  const span_ = (o, kind, cls, name) => { const a = A(o), b = Math.max(a + .1, B(o)), n = el('div', { class: `strip ${cls}`, role: 'button', tabIndex: 0, 'aria-current': String(picked.o === o), 'aria-label': name, title: name, style: { left: a * px + 'px', width: Math.max(10, (b - a) * px - 2) + 'px' } }, el('span', {}, name)), long = b - a, put = (x, y) => { n.style.left = x * px + 'px'; n.style.width = Math.max(8, (y - x) * px - 2) + 'px'; n.t = [x, y]; };
    const finish = went => { if (went && n.t) { o.from = placeAt(n.t[0]); o.to = kind === 'music' && n.t[1] > all - .06 ? 'end' : n.t[1] > all - .02 ? 'end' : placeAt(n.t[1]); save(); } choose(kind, o); };
    n.onpointerdown = e => { player.halt(true); drag(e, dx => { let x = clamp(a + dx / px, 0, Math.max(0, all - .1)); const s = snapTo(x, o), t = snapTo(x + long, o); x = s !== x ? s : t - long; x = clamp(x, 0, Math.max(0, all - long)); put(x, Math.min(all, x + long)); }, finish); };
    n.onkeydown = e => { if (e.key === 'Enter') choose(kind, o); };
    for (const side_ of ['in', 'out']) n.append(el('b', { class: 'handle ' + side_, onpointerdown: e => { player.halt(true); drag(e, dx => { if (side_ === 'in') { const x = clamp(snapTo(a + dx / px, o), 0, b - .2); if (o.shot) n.skip = round(Math.max(0, (o.in || 0) + x - a)); if (kind === 'music') n.skip = round(Math.max(0, (o.skip || 0) + x - a)); put(x, b); } else put(a, clamp(snapTo(b + dx / px, o), a + .2, all)); }, went => { if (went && n.skip !== undefined) o[kind === 'music' ? 'skip' : 'in'] = n.skip; finish(went); }); } }));
    return n; };
  const top = rows(layers(), A, B); top.reverse().forEach((r, i) => track(i ? '' : 'On top', 26, el('div', { class: 'lane' }, r.map(o => span_(o, 'layer', o.text ? 'words_' : 'over_', o.text ? o.text.split('\n')[0] : o.picture ? R.plan.pictures[o.picture]?.title || o.picture : R.plan.shots[o.shot]?.title || o.shot)))));
  /* the film itself */
  const row = el('div', { class: 'cliprow' }), wide = R.plan.shape === 'wide' ? 116 : R.plan.shape === 'square' ? 66 : 38, share = Math.max(1, Math.floor(70 / E.clips.length)); let x = 0;
  E.clips.forEach((c, i) => {
    const w = lengthOf(c) * px, n = el('div', { class: 'clip', role: 'button', tabIndex: 0, 'aria-label': `Clip ${i + 1}: ${nameOf(c)}, ${lengthOf(c).toFixed(1)} seconds`, 'aria-current': String(i === at && picked.kind === 'clip'), style: { left: x + 'px', width: Math.max(8, w - 2) + 'px' } }), f = fileOf(c); x += w;
    if (c.card) n.style.background = c.card.back || '#0b0d12';
    if (f && c.picture) n.style.backgroundImage = `url(${f})`;
    if (f && isShot(c)) { const many = clamp(Math.ceil(w / wide), 1, share), film = el('div', { class: 'strip_' }); for (let k = 0; k < many; k++) { const s = el('i'); film.append(s); thumb(f, Math.round((c.in + (k + .5) / many * (c.out - c.in)) * 5) / 5).then(u => s.style.backgroundImage = `url(${u})`); } n.append(film); if (!c.mute) wave(n, f, c.in, lengthOf(c), speedOf(c)); }
    if (w > 40) n.append(el('span', { class: 'tape' }, nameOf(c))); const marks = [speedOf(c) !== 1 && `${speedOf(c)}×`, c.mute && 'silent', c.flip && 'mirrored'].filter(Boolean).join(', '); if (marks && w > 70) n.append(el('span', { class: 'marks num' }, marks));
    n.onkeydown = e => { if (e.key === 'Enter') { at = i; player.go(i, 0, true); choose('clip'); } };
    n.onpointerdown = e => { player.halt(true); let to = i, mark; drag(e, (dx, dy, v) => { n.classList.add('held'); n.style.transform = `translateX(${dx}px)`; to = dropAt(sec(v)); mark ||= row.appendChild(el('i', { class: 'mark' })); mark.style.left = startOf(to) * px + 'px'; },
      (went, v) => { if (went) { if (v.type === 'pointercancel') return timeline(); picked = { kind: 'clip' }; reorder(i, to > i ? to - 1 : to); } else { at = i; player.goto(sec(v), true); at = i; choose('clip'); } }); };
    if (i === at && picked.kind === 'clip') for (const end of isShot(c) ? ['in', 'out'] : ['out']) n.append(el('b', { class: 'handle ' + end, onpointerdown: e => { player.halt(true); const first = isShot(c) ? c[end] : lengthOf(c), most = isShot(c) ? mostOf(c) : 20, v0 = speedOf(c); drag(e, dx => { const v = round(Math.round((first + dx / px * v0) * FPS) / FPS, 3); if (!isShot(c)) c.seconds = clamp(v, .5, most); else if (end === 'in') c.in = clamp(v, 0, c.out - .3); else c.out = clamp(v, c.in + .3, most); n.style.width = lengthOf(c) * px - 2 + 'px'; player.go(i, end === 'in' ? 0 : lengthOf(c) - .05, true); at = i; }, () => { at = i; save(); timeline(); inspect(); }); } }));
    row.append(n);
    if (i) { const has = !!c.enter; row.append(el('button', { type: 'button', class: 'join' + (has ? ' has' : ''), style: { left: (x - w) + 'px' }, title: has ? `Crossing: ${CROSS.find(k => k[0] === c.enter)?.[1]}` : 'Put a crossing on this cut', 'aria-label': `The cut before clip ${i + 1}`, onclick: () => { at = i; picked = { kind: 'clip' }; shelf_ = 'cross'; player.go(i, 0, true); at = i; timeline(); library(); inspect(); } })); }
  });
  track('Film', 74, row);
  /* recorded voices, lines from other shots, music, sounds */
  const said = [...E.music.filter(o => o.voice).map(o => ({ o, a: A(o), b: B(o) })), ...(E.voices || []).map(o => { const a = secondsAt(o.at, 0); return { o, a, b: Math.min(all, a + (o.out ?? 3) - (o.in || 0)), spoken: true }; })];
  rows(said, k => k.a, k => k.b).forEach((r, i) => track(i ? '' : 'Voice', 30, el('div', { class: 'lane low' }, r.map(k => { if (!k.spoken) { const n = span_(k.o, 'music', 'voice_', R.plan.music[k.o.use]?.title || k.o.use), f = pick('music', k.o.use, R.plan.music[k.o.use]?.pick); setTimeout(() => f && wave(n, src('music', f), k.o.skip || 0, k.b - k.a)); return n; } const n = pinned_(k.o, 'spoken', `“${R.plan.shots[k.o.shot]?.say || k.o.shot}”`, 'strip voice_'); n.style.width = Math.max(20, (k.b - k.a) * px - 2) + 'px'; return n; }))));
  rows(E.music.filter(o => !o.voice), A, B).forEach((r, i) => track(i ? '' : 'Music', 30, el('div', { class: 'lane low' }, r.map(o => { const n = span_(o, 'music', 'tune_', R.plan.music[o.use]?.title || o.use), f = pick('music', o.use, R.plan.music[o.use]?.pick); setTimeout(() => f && wave(n, src('music', f), o.skip || 0, B(o) - A(o))); return n; }))));
  function pinned_(o, kind, name, cls) { const n = el('button', { type: 'button', class: cls, 'aria-current': String(picked.o === o), style: { left: secondsAt(o.at, 0) * px + 'px' }, 'aria-label': `${name} at ${secondsAt(o.at, 0).toFixed(1)} seconds` }, el('span', {}, name)); n.onpointerdown = e => { player.halt(true); const first = secondsAt(o.at, 0); let t = first; drag(e, dx => { t = clamp(snapTo(first + dx / px, o), 0, all - .05); n.style.left = t * px + 'px'; }, went => { if (went) { o.at = placeAt(t); save(); } else if (kind === 'sound') hearSound(o.play, o.volume); choose(kind, o); }); }; return n; }
  rows(E.sounds, o => secondsAt(o.at, 0), o => secondsAt(o.at, 0) + 62 / px).forEach((r, i) => track(i ? '' : 'Sounds', 28, el('div', { class: 'lane' }, r.map(o => pinned_(o, 'sound', o.play, 'sound')))));
  inner.append(el('i', { class: 'head_', id: 'head_' }, el('b')));
  const scroll = el('div', { class: 'scroll' }, inner); scroll.onwheel = e => { if (!e.ctrlKey) return; e.preventDefault(); zoomed = clamp(zoomed - e.deltaY / 900, 0, 1); if ($('zoom')) $('zoom').value = zoomed * 100; const t = sec(e), off = e.clientX - scroll.getBoundingClientRect().left; timeline(); const s = board.line.querySelector('.scroll'); s.scrollLeft = t * px - off; };
  inner.onpointerdown = e => { if (e.target !== inner && !e.target.classList.contains('lane')) return; player.halt(true); player.goto(sec(e), true); drag(e, (a, b, v) => player.goto(sec(v), true), () => timeline()); };
  box.replaceChildren(labels, scroll); scroll.scrollLeft = keep; player?.mark();
}
/* the clip number a dropped thing should get */
const dropAt = t => { const clips = R.plan.edit.clips, i = clips.findIndex((k, j) => t < startOf(j) + lengthOf(k) / 2); return i < 0 ? clips.length : i; };
/* dragging something from the shelf down to the line */
function carry(e, name, still, drop) {
  let ghost = null, spot = null, mark = null; const line = board.line;
  drag(e, (dx, dy, v) => {
    ghost ||= document.body.appendChild(el('div', { class: 'ghost' }, still && el('img', { src: still, alt: '' }), name)); ghost.style.transform = `translate(${v.clientX + 12}px, ${v.clientY + 12}px)`;
    const r = line.getBoundingClientRect(), inside = v.clientX > r.left && v.clientX < r.right && v.clientY > r.top && v.clientY < r.bottom, inner = line.querySelector('.inner'), film = line.querySelector('.cliprow'); mark?.remove(); mark = null; spot = null; line.classList.toggle('over', inside && !inner); if (!inside) return;
    if (!inner) { spot = { n: 0, t: 0 }; return; } const t = clamp((v.clientX - inner.getBoundingClientRect().left) / px, 0, total()), n = dropAt(t); spot = { n, t, above: v.clientY < film.getBoundingClientRect().top - 2 }; if (!spot.above) { mark = film.appendChild(el('i', { class: 'mark' })); mark.style.left = startOf(n) * px + 'px'; }
  }, went => { ghost?.remove(); mark?.remove(); line.classList.remove('over'); if (!went) drop(null); else if (spot) drop(spot); });
}
/* ---- small pictures for the line ---- */
const thumbs = {}, lengths = {}; let queue_ = Promise.resolve(), film_ = null;
const once = (n, name, ms = 8000) => new Promise((ok, no) => { const t = setTimeout(no, ms); n.addEventListener(name, () => { clearTimeout(t); ok(); }, { once: true }); n.addEventListener('error', () => { clearTimeout(t); no(); }, { once: true }); });
function thumb(url, when) { return thumbs[url + when.toFixed(1)] ||= queue_ = queue_.then(async () => { try {          // one player reads them all, so twenty clips of one long video open it once
  film_ ||= el('video', { muted: true, preload: 'auto' }); if (film_.dataset.u !== url) { film_.dataset.u = url; const ready = once(film_, 'loadeddata'); film_.src = url; await ready; lengths[url] = film_.duration; }
  if (Math.abs(film_.currentTime - when) > .01) { const there = once(film_, 'seeked'); film_.currentTime = when; await there; }
  const c = el('canvas', { width: 108, height: Math.round(108 * film_.videoHeight / film_.videoWidth) }); c.getContext('2d').drawImage(film_, 0, 0, c.width, c.height); return c.toDataURL('image/jpeg', .7); } catch { film_ = null; delete thumbs[url + when.toFixed(1)]; return ''; } }); }
