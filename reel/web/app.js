'use strict';
const main = document.getElementById('main'), FPS = 24;
let S = { reels: [], jobs: [] }, R = null, tab = 'idea', at = 0, timer = null, finished = new Set(), player = null;

const el = (tag, set = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(set)) {
    if (k === 'class') n.className = v; else if (k === 'style') Object.assign(n.style, v);
    else if (k.startsWith('on')) n.addEventListener(k.slice(2), v); else if (k in n && typeof v !== 'string') n[k] = v; else if (v !== null && v !== undefined) n.setAttribute(k, v);
  }
  n.append(...kids.flat().filter(k => k !== null && k !== undefined && k !== false)); return n;
};
const toast = text => { const t = document.getElementById('toast'); t.textContent = text; t.hidden = false; clearTimeout(t.t); t.t = setTimeout(() => t.hidden = true, 6000); };
async function api(path, body, method) {
  const r = await fetch('/api' + path, body === undefined ? {} : { method: method || 'POST', headers: { 'X-Reel': '1', 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const d = await r.json().catch(() => ({ error: 'The studio gave no answer.' }));
  if (!r.ok) { const e = new Error(d.error || 'That did not work.'); e.stale = d.stale; throw e; }
  return d;
}
const guard = f => async (...a) => { try { return await f(...a); } catch (e) { toast(e.message); if (e.stale) open(R.name); } };
const src = (kind, file) => `/files/${R.name}/${kind}/${file}`;
const pick = (kind, id, n) => { const all = R.files[kind][id] || []; return (n && all.find(f => f.replace(/\.\w+$/, '') === `${id}_${n}`)) || all[all.length - 1]; };
const number = f => Number(f.replace(/\.\w+$/, '').split('_').pop());

/* saving: the plan is one file, written a moment after the last key */
let waiting = null, wanted = null;
function save(now) { clearTimeout(waiting); const go = guard(async () => { waiting = null; const d = await api(`/reels/${R.name}`, { plan: R.plan, seen: R.changed }, 'PUT'); R.changed = d.changed; R.problems = d.problems; }); if (now) return go(); waiting = setTimeout(go, 500); }
const work = guard(async (kind, items = []) => { if (waiting) await save(true); const d = await api(`/reels/${R.name}/work`, { kind, items }); if (!d.jobs.length) toast('Everything is already there.'); poll(); });
const NAMES = { draw: 'Drawing', film: 'Filming', music: 'Making music', firstcut: 'First cut', cut: 'Making the video', draft: 'Making a draft', watch: 'Watching it', watchtake: 'Checking' };

async function poll() {
  clearTimeout(timer);
  try {
    S = await api('');
    const busy = S.jobs.filter(j => ['waiting', 'working', 'stopping'].includes(j.state));
    offline = false; bar();
    const ended = S.jobs.filter(j => ['done', 'failed'].includes(j.state) && !finished.has(j.id)); const first = !finished.size && !poll.ran; poll.ran = true;
    ended.forEach(j => finished.add(j.id));
    if (!first) for (const j of ended) { if (j.state === 'failed') toast(`${NAMES[j.kind]} ${j.item}: ${j.note}`); else if (j.kind === 'firstcut' && j.result.notes.length) toast(j.result.notes.join(' ')); }
    if (!first && R && ended.some(j => j.reel === R.name) && !waiting) { const typing = main.contains(document.activeElement) && /INPUT|TEXTAREA/.test(document.activeElement.tagName); if (!typing) await open(R.name, true); }
    if (!R && main.dataset.view === 'shelf') shelf();
    timer = setTimeout(poll, busy.length ? 1500 : 5000);
  } catch { offline = true; bar(); timer = setTimeout(poll, 4000); }
}
/* the bar at the bottom: what is being made this moment, how far it is, and how much is left */
let offline = false, came = 0;
const $ = id => document.getElementById(id), ING = { ...NAMES, draw: 'Drawing', film: 'Filming', music: 'Making the music', watchtake: 'Checking' };
const span = s => s < 50 ? `${Math.max(5, Math.ceil(s / 5) * 5)} s` : s < 3300 ? `${Math.round(s / 60)} min` : `${Math.floor(s / 3600)} h ${Math.round(s % 3600 / 300) * 5} min`;
function bar() { came = performance.now(); const n = S.now; $('now').hidden = !n && !offline; document.body.classList.toggle('making', !$('now').hidden);
  if (offline) { $('nowwhat').textContent = 'The studio is not running'; $('nowreel').textContent = 'It comes back by itself when it is started'; $('nowstill').hidden = $('pause').hidden = true; $('nowleft').textContent = ''; $('nowfill').style.width = 0; return; }
  if (!n) return;
  const what = n.working ? `${ING[n.kind]}${n.kind === 'film' ? ` shot ${n.item}` : ''}${n.name && n.kind !== 'music' && !(n.kind === 'film' && n.name === n.item) ? (n.kind === 'film' ? `: ${n.name}` : ` ${n.name}`) : ''}` : 'Paused';
  if ($('nowwhat').textContent !== what) $('nowwhat').textContent = what;
  $('nowreel').textContent = `${n.title}  ·  ${n.made} of ${n.total} pieces made${n.tries > 1 ? `  ·  try ${n.tries}` : ''}`;
  const u = n.still ? `/files/${n.reel}/pictures/${n.still}` : ''; if (u && $('nowstill').getAttribute('src') !== u) $('nowstill').src = u; $('nowstill').hidden = !u;
  $('pause').hidden = false; $('pause').textContent = n.paused ? 'Continue' : 'Pause'; move(); }
function move() { const n = S.now; if (!n || offline) return; if (!n.working) { $('nowfill').style.width = 0; $('nowleft').textContent = `${n.waiting} waiting`; return; }
  const gone = n.gone + (performance.now() - came) / 1000, k = gone / n.expect, done = Math.round(100 * (k < .9 ? k : .9 + .09 * (1 - Math.exp(-(k - .9) * 3)))), left = n.expect - gone;
  $('nowfill').style.width = done + '%'; $('nowtrack').setAttribute('aria-valuenow', done);
  $('nowleft').textContent = `${left > 0 ? `${span(left)} left` : 'Taking longer than usual'}${n.waiting ? `, then ${n.waiting} more in about ${span(n.later)}` : ''}`; }
setInterval(move, 1000);
async function engine() { const n = document.getElementById('engine'); try { const e = await api('/engine'); n.className = 'engine' + (e.engine ? ' on' : ''); n.textContent = e.engine ? 'Video engine ready' : e.installed ? 'Video engine starts when you film' : 'Editing only: no video engine here'; } catch { n.textContent = ''; } setTimeout(engine, 30000); }

/* ---- all reels ---- */
function shelf() {
  if (main.dataset.view === 'shelf' && main.contains(document.activeElement)) return;
  main.dataset.view = 'shelf';
  const title = el('input', { placeholder: 'What is it about?', 'aria-label': 'Title', required: true }), shape = el('select', { 'aria-label': 'Shape' }, ...[['tall', 'Tall'], ['wide', 'Wide'], ['square', 'Square']].map(([v, t]) => el('option', { value: v }, t)));
  main.replaceChildren(
    el('h1', {}, S.reels.length ? 'Your reels' : 'Make your first reel'),
    el('p', { class: 'say' }, 'Tell Claude the idea and watch it happen here, or start one yourself.'),
    el('form', { class: 'start', onsubmit: guard(async e => { e.preventDefault(); const d = await api('/reels', { title: title.value, shape: shape.value }); location.hash = d.name; }) }, title, shape, el('button', { class: 'main', type: 'submit' }, 'Start')),
    el('div', { class: 'shelf' }, S.reels.map(r => el('button', { class: 'can', type: 'button', onclick: () => location.hash = r.name }, el('div', { class: 'frame' }, cover(r)), el('span', {}, el('span', { class: 'tape' }, r.title)), el('small', {}, r.error || (r.done ? 'Finished' : r.shots ? `${r.filmed} of ${r.shots} shots filmed` : 'Just an idea'))))));
}
const covers = {};
function cover(r) { const box = el('span', {}, r.done || r.filmed ? '' : 'Nothing filmed yet'); (covers[r.name] ||= api(`/reels/${r.name}`).catch(() => null)).then(d => { if (!d) return; const cut = d.files.cut.reel?.at(-1), take = Object.values(d.files.takes).find(t => t.length)?.at(-1), pic = Object.values(d.files.pictures).find(p => p.length)?.at(-1); if (cut || take) box.replaceWith(el('video', { src: `/files/${r.name}/${cut ? 'cut/' + cut : 'takes/' + take}#t=0.5`, muted: true, preload: 'metadata' })); else if (pic) box.replaceWith(el('img', { src: `/files/${r.name}/pictures/${pic}`, alt: '' })); }); return box; }

/* ---- one reel ---- */
const open = guard(async (name, keep) => { R = await api(`/reels/${name}`); main.dataset.view = 'reel'; if (wanted) { tab = wanted; wanted = null; } else if (!keep) { at = 0; tab = R.watch ? 'watch' : R.plan.edit.clips.length ? 'edit' : Object.keys(R.plan.shots).length ? 'shots' : 'idea'; } draw(); });
function draw() {
  player?.stop(); player = null;
  const p = R.plan, count = k => Object.values(R.files[k]).filter(f => f.length).length, y = scrollY;
  const tabs = [['idea', 'Idea'], ['pictures', 'Pictures', `${count('pictures')}/${Object.keys(p.pictures).length}`], ['shots', 'Shots', `${count('takes')}/${Object.keys(p.shots).length}`], ['edit', 'Edit', p.edit.clips.length || ''], ['watch', 'Watch']];
  const todo = count('pictures') < Object.keys(p.pictures).length || count('takes') < Object.keys(p.shots).length || count('music') < Object.keys(p.music).length;
  main.replaceChildren(
    el('div', { class: 'head' }, el('h1', {}, p.title || R.name), todo && el('button', { class: tab === 'edit' ? '' : 'main', type: 'button', onclick: () => work('all') }, 'Make everything missing')),
    el('div', { class: 'steps', role: 'tablist' }, tabs.map(([k, t, n]) => el('button', { type: 'button', role: 'tab', 'aria-selected': String(tab === k), onclick: () => { tab = k; draw(); } }, t, n ? el('b', { class: 'num' }, String(n)) : null))),
    R.problems.length ? el('div', { class: 'warn' }, 'Fix these before drawing or filming', el('ul', {}, R.problems.map(t => el('li', {}, t)))) : '',
    { idea, pictures, shots, edit, watch }[tab]());
  scrollTo(0, y);
}
const field = (label, obj, key, more = {}) => { const { area, number: num, list, ...rest } = more, n = area ? el('textarea', { rows: area, ...rest }) : el('input', { type: num ? 'number' : 'text', ...rest }); n.value = obj[key] ?? ''; n.addEventListener('input', () => { obj[key] = num ? (n.value === '' ? undefined : Number(n.value)) : n.value; save(); more.after?.(); }); return el('label', {}, label, n); };

function idea() { const i = R.plan.idea ||= {}; return el('div', { class: 'idea' }, field('What stops the thumb in the first second', i, 'hook', { area: 2 }), field('The story, beat by beat', i, 'story', { area: 7 }), field('What people should feel', i, 'feeling'), field('The one thing they should remember', i, 'point'), field('The look of every shot', R.plan, 'look', { area: 3 }), field('Never show', R.plan, 'avoid', { area: 2 })); }

function item(kind, id, plan, face, job, extra) {
  const group = { pictures: 'pictures', takes: 'shots' }[kind], all = R.files[kind][id] || [], key = kind === 'takes' ? 'take' : 'pick', now = pick(kind, id, plan[key]);
  const first = kind === 'takes' && R.plan.pictures[plan.picture], opening = first && pick('pictures', plan.picture, first.pick);          // an unfilmed shot shows the picture it will open on
  const busy = S.jobs.find(j => j.reel === R.name && j.item === id && j.kind === job && ['waiting', 'working'].includes(j.state));
  return el('article', { class: 'item' }, el('div', { class: 'frame ' + (R.plan.shape === 'tall' ? '' : R.plan.shape) }, now ? face(src(kind, now)) : [opening && el('img', { class: 'soon', src: src('pictures', opening), alt: '' }), el('span', {}, busy ? (busy.state === 'working' ? NAMES[job] : 'Waiting its turn') : 'Not made yet')]), el('div', {}, el('span', { class: 'tape' }, plan.title || id)),
    all.length > 1 && el('div', { class: 'tries', role: 'group', 'aria-label': 'Versions' }, all.map(f => el('button', { type: 'button', 'aria-pressed': String(f === now), 'aria-label': `Version ${number(f)}`, onclick: () => { R.plan[group][id][key] = number(f); save(); draw(); } }, String(number(f))))),
    extra, field('Words', plan, 'words', { area: 5 }), el('div', { class: 'row' }, el('button', { type: 'button', disabled: !!busy, onclick: () => work(job, [id]) }, now ? 'Try another' : { draw: 'Draw it', film: 'Film it' }[job])));
}
const empty = text => el('p', { class: 'say' }, text);
function pictures() { const e = Object.entries(R.plan.pictures); return e.length ? el('div', { class: 'wall' }, e.map(([id, p]) => item('pictures', id, p, u => el('img', { src: u, alt: p.words || id, loading: 'lazy' }), 'draw', p.from?.length ? el('p', { class: 'soft' }, 'Drawn from ' + p.from.join(', ')) : null))) : empty('No pictures yet. Every shot opens on a picture, so faces and places stay the same. Ask Claude to plan them from your idea.'); }
function shots() { const e = Object.entries(R.plan.shots); return e.length ? el('div', { class: 'wall' }, e.map(([id, s]) => item('takes', id, s, u => el('video', { src: u + '#t=0.1', controls: true, preload: 'metadata', playsInline: true }), 'film', el('p', { class: 'soft' }, [s.say ? `“${s.say}”` : 'Nobody speaks', `${s.seconds || 4} s`].join('  ·  '))))) : empty('No shots yet. Ask Claude to turn your idea into shots.'); }

/* ---- the bench ---- */
const lengthOf = c => c.card ? Number(c.seconds || 2.8) : Math.max(0, (c.out ?? 4) - (c.in ?? 0));
const total = () => R.plan.edit.clips.reduce((a, c) => a + lengthOf(c), 0);
function edit() {
  const clips = R.plan.edit.clips; at = Math.min(at, Math.max(0, clips.length - 1));
  if (!clips.length) return el('div', {}, empty('The first cut listens to every shot, trims the silence and writes the captions with your exact spelling.'), el('div', { class: 'row', style: { marginTop: '18px' } }, el('button', { class: 'main', type: 'button', onclick: () => work('firstcut') }, 'Make the first cut')));
  const view = el('div', { class: 'view', style: { aspectRatio: { tall: '9/16', wide: '16/9', square: '1' }[R.plan.shape] } }), clock = el('span', { class: 'num soft' }), play = el('button', { type: 'button', class: 'main' }, 'Play'), strip = el('div', { class: 'strip' }), panel = el('div', { class: 'panel' });
  player = new Player(view, clock, play, i => { if (i !== at) { at = i; marks(); } });
  const marks = () => { [...strip.children].forEach((n, i) => n.setAttribute('aria-current', String(i === at))); strip.children[at]?.scrollIntoView({ block: 'nearest', inline: 'nearest' }); };
  const choose = i => { at = i; marks(); player.show(i); inspector(); };
  const lay = () => { strip.replaceChildren(...clips.map((c, i) => { const n = el('button', { class: 'clip', type: 'button', 'aria-label': `Clip ${i + 1}: ${c.card ? 'end card' : c.shot}`, style: { width: Math.max(46, lengthOf(c) * 34) + 'px' }, onclick: () => choose(i) }, el('span', { class: 'len num' }, lengthOf(c).toFixed(1)), el('span', { class: 'tape' }, c.card ? 'End card' : R.plan.shots[c.shot]?.title || c.shot)); const f = !c.card && pick('takes', c.shot, c.take || R.plan.shots[c.shot]?.take); if (f) thumb(src('takes', f), ((c.in || 0) + (c.out || 2)) / 2).then(u => n.style.backgroundImage = `url(${u})`); return n; })); marks(); };
  const again = () => { lay(); player.show(at, true); save(); };
  function inspector() {
    const c = clips[at], move = d => { const j = at + d; if (j < 0 || j >= clips.length) return; [clips[at], clips[j]] = [clips[j], clips[at]]; at = j; again(); inspector(); };
    const tools = el('div', { class: 'row' }, el('h2', {}, c.card ? 'End card' : R.plan.shots[c.shot]?.title || c.shot), el('span', { class: 'grow' }), el('button', { type: 'button', onclick: () => move(-1), disabled: !at }, 'Earlier'), el('button', { type: 'button', onclick: () => move(1), disabled: at === clips.length - 1 }, 'Later'), el('button', { type: 'button', class: 'plain', onclick: () => { clips.splice(at, 1); save(); draw(); } }, 'Take out'));
    if (c.card) { const k = c.card, lines = (label, key) => { const n = el('textarea', { rows: 2 }); n.value = (k[key] || []).join('\n'); n.oninput = () => { k[key] = n.value.split('\n').filter(Boolean); again(); }; return el('label', {}, label, n); }; panel.replaceChildren(tools, el('div', { class: 'grid' }, lines('Big lines', 'lines'), field('Big line in colour', k, 'accent', { after: again }), lines('Small lines', 'small'), field('Button', k, 'button', { after: again }), field('Note', k, 'note', { after: again }), field('Seconds', c, 'seconds', { number: 1, step: .1, min: 1, max: 8, after: again }))); return; }
    const most = R.plan.shots[c.shot]?.seconds || 5, fill = el('i'), put = () => { fill.style.left = c.in / most * 100 + '%'; fill.style.right = 100 - Math.min(100, c.out / most * 100) + '%'; time.textContent = `${c.in.toFixed(2)} to ${c.out.toFixed(2)} s`; }, time = el('span', { class: 'soft num' });
    const end = (key, label) => { const n = el('input', { type: 'range', min: 0, max: most, step: .04, 'aria-label': label }); n.value = c[key]; n.oninput = () => { const v = Number(n.value); c[key] = key === 'in' ? Math.min(v, c.out - .3) : Math.max(v, c.in + .3); n.value = c[key]; put(); lay(); player.seek(at, key === 'in' ? c.in : c.out - .05); save(); }; return n; };
    c.in ??= 0; c.out ??= most; c.captions ||= []; c.zoom = Array.isArray(c.zoom) ? c.zoom : [c.zoom || 1, c.zoom || 1];
    const caps = el('div', { class: 'caps' }), rows = () => caps.replaceChildren(...c.captions.map((k, i) => { const cell = (j, more) => { const n = el('input', more); n.value = k[j]; n.oninput = () => { k[j] = j ? Number(n.value) : n.value; player.show(at, true); save(); }; return n; }; return el('div', {}, cell(0, { 'aria-label': 'Caption' }), cell(1, { type: 'number', step: .05, 'aria-label': 'From second' }), cell(2, { type: 'number', step: .05, 'aria-label': 'To second' }), el('button', { type: 'button', 'aria-label': 'Remove caption', onclick: () => { c.captions.splice(i, 1); rows(); again(); } }, '×')); }));
    const options = (label, key, list) => { const n = el('select', {}, list.map(([v, t]) => el('option', { value: v }, t))); n.value = c[key] || list[0][0]; n.onchange = () => { c[key] = n.value; again(); }; return el('label', {}, label, n); };
    const zoom = (label, i) => { const n = el('input', { type: 'number', min: 1, max: 2, step: .01 }); n.value = c.zoom[i]; n.oninput = () => { c.zoom[i] = Math.max(1, Number(n.value) || 1); again(); }; return el('label', {}, label, n); };
    put(); rows();
    panel.replaceChildren(tools, el('div', {}, el('div', { class: 'row', style: { marginBottom: '8px' } }, 'Start and stop', time), el('div', { class: 'trim' }, fill, end('in', 'Start'), end('out', 'Stop'))),
      el('div', {}, el('div', { class: 'row', style: { marginBottom: '8px' } }, 'Captions', el('span', { class: 'grow' }), el('button', { type: 'button', class: 'plain', onclick: () => { const from = c.captions.at(-1)?.[2] ?? c.in; c.captions.push(['New words', Number(from.toFixed(2)), Number(Math.min(c.out, from + 1).toFixed(2))]); rows(); again(); } }, 'Add a caption')), caps),
      el('div', { class: 'grid' }, field('Label at the top', c, 'label', { after: again }), field('Caption height', c, 'caption_y', { number: 1, step: .01, min: .1, max: .95, after: again }), zoom('Zoom from', 0), zoom('Zoom to', 1), options('Colour', 'look', [['warm', 'Warm'], ['bright', 'Bright'], ['cold', 'Cold'], ['none', 'As filmed']]), options('Voice', 'voice', [['', 'As filmed'], ...S.voices.map(v => [v, v === 'tape' ? 'Old tape' : 'Phone line'])]), options('Sound of this shot', 'mute', [['', 'On'], ['1', 'Off']])));
  }
  const moments = () => [['0', 'Start'], ...clips.map((c, i) => [String(i + 1), `${i + 1}. ${c.card ? 'End card' : R.plan.shots[c.shot]?.title || c.shot}`]), ['end', 'End']];
  const when = (o, key, label) => { const n = el('select', { 'aria-label': label }, moments().map(([v, t]) => el('option', { value: v }, t))), v = o[key]; n.value = v === 'end' ? 'end' : Array.isArray(v) ? String(v[0]) : '0'; n.onchange = () => { const plus = Array.isArray(o[key]) ? o[key][1] || 0 : 0; o[key] = n.value === 'end' ? 'end' : n.value === '0' ? 0 : [Number(n.value), plus]; save(); }; return el('label', {}, label, n); };
  const lines = (title, list, names, field_, make, cells) => { const box = el('div', { class: 'lines' }), rows = () => box.replaceChildren(...list.map((o, i) => { const n = el('select', { 'aria-label': title }, names.map(v => el('option', { value: v }, v))); n.value = o[field_]; n.onchange = () => { o[field_] = n.value; save(); }; return el('div', {}, el('label', {}, title, n), ...cells(o), el('button', { type: 'button', 'aria-label': 'Remove', onclick: () => { list.splice(i, 1); rows(); save(); } }, '×')); })); rows(); return el('div', {}, el('div', { class: 'row', style: { marginBottom: '8px' } }, el('h2', {}, title), el('span', { class: 'grow' }), el('button', { type: 'button', class: 'plain', disabled: !names.length, onclick: () => { list.push(make()); rows(); save(); } }, 'Add')), box); };
  const E = R.plan.edit, tunes = Object.keys(R.plan.music);
  const box = el('div', { class: 'bench' }, el('div', { class: 'screen' }, view, el('div', { class: 'bar' }, play, clock)),
    el('div', {}, el('div', { class: 'row', style: { marginBottom: '14px' } }, el('button', { class: 'main', type: 'button', onclick: () => work('cut') }, 'Make the video'), el('button', { type: 'button', onclick: () => work('draft') }, 'Quick draft'), el('button', { type: 'button', class: 'plain', onclick: () => { clips.push({ card: { lines: ['Your last line'], accent: '', small: [], button: '' }, seconds: 2.8 }); at = clips.length - 1; save(); draw(); } }, 'Add end card'), el('button', { type: 'button', class: 'plain', onclick: () => { if (confirm('Start the edit again from the shots? Your trims and captions are replaced.')) work('firstcut'); } }, 'New first cut')),
      strip, panel, el('div', { class: 'panel' }, lines('Music', E.music, tunes, 'use', () => ({ use: tunes[0], from: 0, to: 'end', volume: -28, fade: [.4, .4] }), o => [when(o, 'from', 'From'), when(o, 'to', 'Until'), field('Loudness', o, 'volume', { number: 1 })]), lines('Sounds', E.sounds, S.sounds, 'play', () => ({ play: 'whoosh', at: [at + 1, 0], volume: .6 }), o => [when(o, 'at', 'At the start of'), (() => { const n = el('input', { type: 'number', step: .1 }); n.value = Array.isArray(o.at) ? o.at[1] || 0 : 0; n.oninput = () => { if (Array.isArray(o.at)) { o.at[1] = Number(n.value); save(); } }; return el('label', {}, 'Plus seconds', n); })(), field('Volume', o, 'volume', { number: 1, step: .1 })])),
      el('p', { class: 'soft', style: { marginTop: '12px' } }, 'Play shows pictures, voices and captions at once. Music and sounds are added when you make the video.')));
  lay(); inspector(); player.show(at); return box;
}
const thumbs = {};
function thumb(url, when) { return thumbs[url + when.toFixed(1)] ||= new Promise(done => { const v = el('video', { src: url, muted: true, preload: 'auto' }); v.onloadeddata = () => v.currentTime = when; v.onseeked = () => { const c = el('canvas', { width: 90, height: Math.round(90 * v.videoHeight / v.videoWidth) }); c.getContext('2d').drawImage(v, 0, 0, c.width, c.height); done(c.toDataURL('image/jpeg', .7)); v.removeAttribute('src'); v.load(); }; }); }

/* plays the takes one after another with the edit on top, so a change is seen without making the video */
class Player {
  constructor(view, clock, button, moved) {
    Object.assign(this, { view, clock, button, moved, i: 0, on: false, a: 0 });
    this.v = [0, 1].map(() => el('video', { playsInline: true, preload: 'auto' })); this.cap = el('div', { class: 'cap' }); this.lab = el('div', { class: 'lab' }); this.card = el('div', { class: 'card', hidden: true });
    view.append(...this.v, this.card, this.lab, this.cap); button.onclick = () => this.on ? this.halt() : this.start(); this.tick = this.tick.bind(this);
  }
  clip(i = this.i) { return R.plan.edit.clips[i]; }
  file(c) { const f = c && !c.card && pick('takes', c.shot, c.take || R.plan.shots[c.shot]?.take); return f ? src('takes', f) : ''; }
  ready(v, i, t) { const c = this.clip(i), u = this.file(c); if (!u) return; if (v.dataset.u !== u) { v.src = u; v.dataset.u = u; } v.currentTime = t ?? c.in ?? 0; v.muted = !!c.mute; }
  show(i, stay) { if (stay && this.i === i && this.on) return this.over(); this.halt(); this.i = i; const c = this.clip(); if (!c) return; if (!c.card) { const v = this.v[this.a], t = stay && v.dataset.u === this.file(c) ? Math.min(c.out, Math.max(c.in, v.currentTime)) : (c.captions?.[0]?.[1] ?? c.in) + .05; this.ready(v, i, t); this.t = t; } this.face(); this.over(); }
  seek(i, t) { this.halt(); this.i = i; this.ready(this.v[this.a], i, t); this.t = t; this.face(); this.over(); }
  face() { const c = this.clip(); this.v.forEach((v, n) => v.classList.toggle('on', !c.card && n === this.a)); this.card.hidden = !c.card; if (c.card) { const k = c.card; Object.assign(this.card.style, { background: k.back || '#0b0d12', color: k.text || '#fff' }); this.card.replaceChildren(...(k.lines || []).map(t => el('div', {}, t)), k.accent ? el('div', { style: { color: k.color || '#ffb000' } }, k.accent) : '', ...(k.small || []).map(t => el('small', {}, t)), k.button ? el('small', { style: { color: k.color || '#ffb000' } }, k.button) : ''); } }
  over() { const c = this.clip(), v = this.v[this.a], t = this.on && !c.card ? v.currentTime : this.t ?? c.in; const now = !c.card && (c.captions || []).find(k => t >= k[1] - .02 && t < k[2]); this.cap.textContent = now ? now[0] : ''; this.cap.style.top = (c.caption_y || .73) * 100 + '%'; this.lab.textContent = c.label || ''; this.lab.hidden = !c.label; this.lab.style.top = (c.label_y || .125) * 100 + '%';
    if (!c.card) { const z = c.zoom || [1, 1], k = (t - c.in) / Math.max(.1, c.out - c.in), s = z[0] + (z[1] - z[0]) * Math.min(1, Math.max(0, k)); v.style.transform = `scale(${s})`; const o = c.center || [.5, .45]; v.style.transformOrigin = `${o[0] * 100}% ${o[1] * 100}%`; }
    const before = R.plan.edit.clips.slice(0, this.i).reduce((a, x) => a + lengthOf(x), 0) + (c.card ? (this.on ? (performance.now() - this.began) / 1000 : 0) : t - c.in); this.clock.textContent = `${Math.max(0, before).toFixed(1)} of ${total().toFixed(1)} s`; }
  start() { if (this.i >= R.plan.edit.clips.length - 1) this.i = 0; this.on = true; this.button.textContent = 'Stop'; this.enter(); requestAnimationFrame(this.tick); }
  enter() { const c = this.clip(), v = this.v[this.a]; this.began = performance.now(); if (!c.card) { this.ready(v, this.i); v.play().catch(() => this.halt()); } this.face(); this.over(); this.moved(this.i); const next = this.clip(this.i + 1); if (next && !next.card) this.ready(this.v[1 - this.a], this.i + 1); }
  tick() { if (!this.on || !this.view.isConnected) return this.halt(); const c = this.clip(), v = this.v[this.a]; const over = c.card ? performance.now() - this.began > lengthOf(c) * 1000 : v.currentTime >= c.out || v.ended; if (over) { v.pause(); if (this.i >= R.plan.edit.clips.length - 1) return this.halt(); this.i++; if (!this.clip().card) this.a = 1 - this.a; this.enter(); } this.over(); requestAnimationFrame(this.tick); }
  halt() { if (this.on) this.t = this.v[this.a].currentTime; this.on = false; this.v.forEach(v => v.pause()); this.button.textContent = 'Play'; }
  stop() { this.halt(); this.v.forEach(v => { v.removeAttribute('src'); v.load(); }); }
}

/* ---- watching ---- */
function watch() {
  const cut = R.files.cut.reel?.at(-1) || R.files.cut.draft?.at(-1), w = R.watch;
  if (!cut) return empty('There is no finished video yet. Make it on the Edit page.');
  const mark = `?${Date.now()}`;
  return el('div', { class: 'watch' }, el('div', { class: 'screen' }, el('video', { src: src('cut', cut), controls: true, playsInline: true }), el('div', { class: 'bar' }, el('a', { href: src('cut', cut), download: `${R.name}.mp4` }, el('button', { type: 'button', tabIndex: -1 }, 'Save the file')), el('button', { type: 'button', class: w ? '' : 'main', onclick: () => work('watch') }, w ? 'Check again' : 'Check it'))),
    w ? el('div', {}, el('h2', {}, w.wrong.length ? 'Fix before you post' : 'Nothing is broken'), w.file !== cut && el('p', { class: 'soft' }, 'This check is of an older version. Press Check again.'), el('ul', { class: 'found' }, w.wrong.map(t => el('li', { class: 'bad' }, t)), !w.wrong.length && el('li', { class: 'ok' }, `${w.seconds} seconds, ${w.cuts.length} cuts, ${w.loudness} LUFS. No black, frozen or silent parts that matter.`), w.think_about.map(t => el('li', { class: 'think' }, t)), el('li', {}, w.not_checked)), el('div', { class: 'sheets' }, w.sheets.map((s, i) => el('img', { src: src('cut', `watch/sheet_${i + 1}.jpg`) + mark, alt: `Stills, sheet ${i + 1}`, loading: 'lazy' }))), el('h2', { style: { marginTop: '24px' } }, 'What is heard'), el('div', { class: 'heard' }, w.heard.map(([t, x]) => el('p', {}, el('span', { class: 'num' }, t.toFixed(1)), x)))) : empty('The check looks at five stills a second, listens to every word and measures loudness, black or frozen parts and captions over faces.'));
}

$('nowgo').onclick = () => { const n = S.now; if (!n) return; tab = { draw: 'pictures', film: 'shots', watchtake: 'shots', watch: 'watch' }[n.kind] || 'edit'; if (R?.name === n.reel) draw(); else { wanted = tab; location.hash = n.reel; } };
/* ---- this computer: what suits it, what is here ---- */
const PROOF = { tested: 'We use this ourselves', reported: 'Others report it works', untested: 'Nobody has shown it yet' };
const machine = guard(async () => {
  main.dataset.view = 'machine'; main.replaceChildren(el('h1', {}, 'This computer'), el('p', { class: 'say' }, 'Looking at it'));
  const d = await api('/computer'), c = d.computer, a = d.advice; if (main.dataset.view !== 'machine') return;
  const row = (part, title) => { const x = a[part], here = d.ready[part], files = here && Object.values(here)[0];
    return el('div', { class: 'part' }, el('h2', {}, title), el('div', {}, el('b', {}, x?.choice ? x.name : here ? files : 'Not on this computer'), el('p', { class: 'soft' }, x?.why || 'It needs an NVIDIA card.'), here && el('p', { class: 'soft' }, `In use now: ${files}`)),
      el('div', { class: 'soft num' }, x?.choice ? [`${x.gb} GB`, el('br'), PROOF[x.proof]] : ''), el('span', { class: here ? 'tape' : 'soft' }, here ? 'Ready' : x?.choice ? 'Not installed' : '')); };
  const need = Object.keys(d.ready).some(k => !d.ready[k] && a[k]?.choice);
  main.replaceChildren(el('h1', {}, c.card.name || 'No graphics card for filming'), el('p', { class: 'say' }, [c.card.kind === 'nvidia' && `${c.card.gb} GB on the card`, `${c.ram_gb} GB of memory`, `${c.free_gb} GB free for models`].filter(Boolean).join(', ')),
    el('div', { class: 'parts' }, row('film', 'Filming'), row('pictures', 'Pictures'), row('music', 'Music'), el('div', { class: 'part' }, el('h2', {}, 'Editing'), el('div', {}, el('b', {}, 'Edit, captions, sounds, watching'), el('p', { class: 'soft' }, 'Works on any computer.')), el('div'), el('span', { class: 'tape' }, 'Ready'))),
    ...a.notes.map(n => el('p', { class: 'say' }, n)),
    need ? el('div', { class: 'panel', style: { marginTop: '24px', maxWidth: '760px' } }, el('h2', {}, 'Get what is missing'), el('p', { class: 'soft' }, 'Ask Claude to set up Reel Studio, or run this in the studio folder. It carries on where it stopped.'), el('p', {}, el('span', { class: 'code' }, 'python install.py --auto'))) : '');
});
$('computer').onclick = () => location.hash = '/computer';
document.getElementById('home').onclick = () => location.hash = '';
document.getElementById('pause').onclick = guard(async () => { await api('/pause', { on: !S.paused }); poll(); });
const route = () => { const name = decodeURIComponent(location.hash.slice(1)); player?.stop(); player = null; if (name === '/computer') { R = null; machine(); } else if (/^[a-z0-9][a-z0-9-]*$/.test(name)) open(name); else { R = null; main.dataset.view = ''; for (const k in covers) delete covers[k]; shelf(); } };
addEventListener('hashchange', route); addEventListener('beforeunload', () => waiting && save(true));
poll().then(route); engine();
