'use strict';
const $ = id => document.getElementById(id), main = $('main'), FPS = 24;
let S = { reels: [], jobs: [] }, R = null, tab = 'idea', timer = null, finished = new Set(), waiting = null, wanted = null, C = { here: true, ready: true, pays: '' };

const el = (tag, set = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(set)) {
    if (k === 'class') n.className = v; else if (k === 'style') Object.assign(n.style, v);
    else if (k.startsWith('on')) n.addEventListener(k.slice(2), v); else if (k in n && typeof v !== 'string') n[k] = v; else if (v !== null && v !== undefined) n.setAttribute(k, v);
  }
  n.append(...kids.flat(3).filter(k => k !== null && k !== undefined && k !== false)); return n;
};
const btn = (text, onclick, cls = '', more = {}) => el('button', { type: 'button', class: cls, onclick, ...more }, text);
const toast = text => { const t = $('toast'); t.textContent = text; t.hidden = false; clearTimeout(t.t); t.t = setTimeout(() => t.hidden = true, 7000); };
async function api(path, body, method) {
  const r = await fetch('/api' + path, body === undefined ? {} : { method: method || 'POST', headers: { 'X-Reel': '1', 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const d = await r.json().catch(() => ({ error: 'The studio gave no answer.' }));
  if (!r.ok) { const e = new Error(d.error || 'That did not work.'); e.stale = d.stale; throw e; }
  return d;
}
const guard = f => async (...a) => { try { return await f(...a); } catch (e) { toast(e.message); if (e.stale) open(R.name, true); } };
const src = (kind, file) => `/files/${R.name}/${kind}/${file}`;
const pick = (kind, id, n) => { const all = R.files[kind][id] || []; return (n && all.find(f => f.replace(/\.\w+$/, '') === `${id}_${n}`)) || all[all.length - 1]; };
const number = f => Number(f.replace(/\.\w+$/, '').split('_').pop());
const typing = () => /INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName || '');

/* saving: the plan is one file, written a moment after the last change */
const write = guard(async () => { clearTimeout(waiting); waiting = null; const d = await api(`/reels/${R.name}`, { plan: R.plan, seen: R.changed }, 'PUT'); R.changed = d.changed; R.problems = d.problems; });
function save(now) { history_.mark(); clearTimeout(waiting); if (now) return write(); waiting = setTimeout(write, 500); }
const work = guard(async (kind, items = []) => { if (waiting) await write(); const d = await api(`/reels/${R.name}/work`, { kind, items }); if (!d.jobs.length) toast('Everything is already there.'); poll(); });
const NAMES = { draw: 'Drawing', film: 'Filming', music: 'Making music', firstcut: 'First cut', cut: 'Making the video', draft: 'Making a draft', watch: 'Watching it', watchtake: 'Checking' };

async function poll() {
  clearTimeout(timer);
  try {
    S = await api('');
    const busy = S.jobs.filter(j => ['waiting', 'working', 'stopping'].includes(j.state)), first = !poll.ran; poll.ran = true;
    offline = false; bar(); getting();
    const ended = S.jobs.filter(j => ['done', 'failed'].includes(j.state) && !finished.has(j.id));
    ended.forEach(j => finished.add(j.id));
    if (!first) for (const j of ended) { if (j.state === 'failed') toast(`${NAMES[j.kind]} ${j.item}: ${j.note}`); else if (j.kind === 'firstcut' && j.result.notes.length) toast(j.result.notes.join(' ')); }
    const mine = R && S.reels.find(r => r.name === R.name), cut = ended.find(j => j.reel === R?.name && j.state === 'done' && ['cut', 'draft', 'watch'].includes(j.kind));
    if (!first && R && !waiting && !typing() && !playing() && (ended.some(j => j.reel === R.name) || (mine && Math.abs(mine.changed - R.changed) > .001))) { if (cut) tab = 'watch'; await open(R.name, true); }
    if (!R && main.dataset.view === 'shelf') shelves();
    timer = setTimeout(poll, busy.length || S.reels.some(r => r.claude) ? 1500 : 4000);
  } catch { offline = true; bar(); timer = setTimeout(poll, 4000); }
}

/* the bar at the bottom: what is being made this moment, how far it is, and how much is left */
let offline = false, came = 0;
const ING = { ...NAMES, music: 'Making the music' };
const span = s => s < 50 ? `${Math.max(5, Math.ceil(s / 5) * 5)} s` : s < 3300 ? `${Math.round(s / 60)} min` : `${Math.floor(s / 3600)} h ${Math.round(s % 3600 / 300) * 5} min`;
function bar() { came = performance.now(); const n = S.now; $('now').hidden = !n && !offline; document.body.classList.toggle('making', !$('now').hidden);
  if (offline) { $('nowwhat').textContent = 'The studio is not running'; $('nowreel').textContent = 'It comes back by itself when it is started'; $('nowstill').hidden = $('pause').hidden = true; $('nowleft').textContent = ''; $('nowfill').style.width = 0; return; }
  if (!n) return;
  const what = n.working ? `${ING[n.kind]}${n.kind === 'film' ? ` shot ${n.item}` : ''}${n.name && n.kind !== 'music' && !(n.kind === 'film' && n.name === n.item) ? (n.kind === 'film' ? `: ${n.name}` : ` ${n.name}`) : ''}` : 'Paused';
  if ($('nowwhat').textContent !== what) $('nowwhat').textContent = what;
  $('nowreel').textContent = `${n.title}  ·  ${n.made} of ${n.total} pieces made${n.tries > 1 ? `  ·  try ${n.tries}` : ''}`;
  const u = n.still ? `/files/${n.reel}/pictures/${n.still}` : ''; if (u && $('nowstill').getAttribute('src') !== u) $('nowstill').src = u; $('nowstill').hidden = !u;
  $('pause').hidden = false; $('pause').textContent = n.paused ? 'Continue filming' : 'Pause'; move(); }
function move() { const n = S.now; if (!n || offline) return; if (!n.working) { $('nowfill').style.width = 0; $('nowleft').textContent = `${n.waiting} waiting`; return; }
  const gone = n.gone + (performance.now() - came) / 1000, k = gone / n.expect, done = Math.round(100 * (k < .9 ? k : .9 + .09 * (1 - Math.exp(-(k - .9) * 3)))), left = n.expect - gone;
  $('nowfill').style.width = done + '%'; $('nowtrack').setAttribute('aria-valuenow', done);
  $('nowleft').textContent = `${left > 0 ? `${span(left)} left` : 'Taking longer than usual'}${n.waiting ? `, then ${n.waiting} more in about ${span(n.later)}` : ''}`; }
setInterval(move, 1000);
/* a model on its way: seen from every page */
const GB = n => (n / 1e9).toFixed(1), pace = f => f.speed ? `${(f.speed / 1e6).toFixed(1)} MB a second, ${span((f.size - f.have) / f.speed)} left` : 'Measuring the speed';
function getting() { const g = S.getting; $('getting').hidden = !g || !!(g.note && !g.name); if (!g || !g.name) return; $('gettext').textContent = `Downloading ${g.files > 1 ? `${g.files} files` : 'a model'}: ${GB(g.have)} of ${GB(g.size)} GB${g.speed ? `, ${span((g.size - g.have) / g.speed)} left` : ''}`; $('getfill').style.width = 100 * g.have / g.size + '%'; $('getting').title = `${g.name}\n${pace(g)}`; }
let films = true;
async function engine() { const n = $('engine'); try { const e = await api('/engine'); films = !!(e.engine || e.installed); if ($('films')) $('films').hidden = films; n.className = 'engine' + (e.engine ? ' on' : ''); n.textContent = e.engine ? 'Video engine ready' : e.installed ? 'Video engine starts when you film' : 'Editing only: no video engine here'; } catch { n.textContent = ''; } setTimeout(engine, 30000); }

/* ---- bringing in your own files ---- */
const send = (name, file, told) => new Promise((ok, no) => { const x = new XMLHttpRequest(); x.open('POST', `/api/reels/${name}/bring?file=${encodeURIComponent(file.name)}`); x.setRequestHeader('X-Reel', '1');
  x.upload.onprogress = e => told(e.loaded < e.total ? `Bringing in ${file.name}: ${Math.round(100 * e.loaded / e.total)}%` : `Getting ${file.name} ready`); x.onerror = () => no(new Error(`${file.name} did not arrive.`));
  x.onload = () => { let d = {}; try { d = JSON.parse(x.responseText); } catch { } x.status < 300 ? ok(d) : no(new Error(d.error || `${file.name} could not be used.`)); }; x.send(file); });
const bring = guard(async files => { files = [...files]; if (!files.length) return; let name = R?.name; if (!name) name = (await api('/reels', { title: files[0].name.replace(/\.\w+$/, '').replace(/[_-]+/g, ' ').slice(0, 40) + (/[a-z0-9]/i.test(files[0].name.replace(/\.\w+$/, '')) ? '' : 'My reel'), shape: 'tall' }).catch(() => api('/reels', { title: `My reel ${new Date().toISOString().slice(5, 16).replace(/[-T:]/g, ' ')}`, shape: 'tall' }))).name;
  let shots = 0; for (const f of files) { try { if ((await send(name, f, toast)).kind === 'shot') shots++; } catch (e) { toast(e.message); } }
  if (R?.name === name) await open(name, true); else { wanted = 'edit'; location.hash = name; await new Promise(r => setTimeout(r, 400)); }
  if (shots && R && !R.plan.edit.clips.length) { tab = 'edit'; toast('Listening, cutting the silences and writing the captions'); await work('firstcut'); draw(); } else if (shots) toast('They are under Shots. Press “New first cut” to use them.'); });
const chooser = multiple => { const n = el('input', { type: 'file', accept: 'video/*,image/*,audio/*', hidden: true, onchange: () => { bring(n.files); n.value = ''; } }); n.multiple = multiple; return n; };
let over = 0;
addEventListener('dragenter', e => { if (e.dataTransfer?.types.includes('Files')) { over++; $('drop').hidden = false; } });
addEventListener('dragleave', e => { if (e.dataTransfer?.types.includes('Files') && --over <= 0) { over = 0; $('drop').hidden = true; } });
addEventListener('dragover', e => { if (e.dataTransfer?.types.includes('Files')) e.preventDefault(); });
addEventListener('drop', e => { if (!e.dataTransfer?.files.length) return; e.preventDefault(); over = 0; $('drop').hidden = true; bring(e.dataTransfer.files); });

/* ---- the first page: one question ---- */
const IDEAS = ['My cat has a job interview and everyone takes it seriously', 'A man finds out his plant has been texting his mother', 'An advert for my bakery where the bread refuses to be sold'];
function home() {
  main.dataset.view = 'shelf';
  const ask = el('textarea', { rows: 3, id: 'ask', placeholder: IDEAS[Math.floor(Math.random() * IDEAS.length)], 'aria-label': 'What should your film be about?' }), shape = el('select', { 'aria-label': 'Shape' }, [['tall', 'Tall, for phones'], ['wide', 'Wide'], ['square', 'Square']].map(([v, t]) => el('option', { value: v }, t))), files = chooser(true);
  const go = btn('Make it', guard(async () => { const text = ask.value.trim() || ask.placeholder; go.disabled = true; try { const d = await api('/reels', { title: await title(text), shape: shape.value }); await api(`/reels/${d.name}/talk`, { text }); location.hash = d.name; } finally { go.disabled = false; } }), 'main');
  ask.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); go.click(); } };
  main.replaceChildren(el('section', { class: 'hello' }, el('h1', {}, 'What should your film be about?'), ask, el('div', { class: 'row' }, go, shape, el('span', { class: 'grow' }), btn('Use my own videos', () => files.click()), btn('Start empty', guard(async () => { const d = await api('/reels', { title: `Untitled ${new Date().toISOString().slice(5, 16).replace(/[-T:]/g, ' ')}`, shape: shape.value }); location.hash = d.name; }), 'plain'), files), el('p', { class: 'soft', id: 'pays' }, pays()), el('p', { class: 'soft', id: 'films', hidden: films }, 'Drawing and filming are not installed on this computer yet. ', btn('See what fits it', () => location.hash = '/computer', 'link'))),
    el('div', { class: 'shelf', id: 'shelf' }));
  shelves(true);
}
async function title(text) { const base = text.replace(/[^\p{L}\p{N}' ]/gu, ' ').split(/\s+/).filter(Boolean).slice(0, 6).join(' ') || 'My film', latin = /[a-z0-9]/i.test(base) ? base : 'My film', taken = new Set(S.reels.map(r => r.title)); let t = latin, n = 2; while (taken.has(t)) t = `${latin} ${n++}`; return t; }
const pays = () => !C.here ? 'To make films from a sentence you need Claude Code on this computer (claude.com/claude-code). Your own videos work without it.' : !C.ready ? 'Claude Code is here, but nobody is signed in. Run “claude” once in a terminal.' : C.pays === 'credit' ? 'Claude writes and directs. This uses your Claude API credit; the cost is shown beside each film.' : 'Claude writes and directs, on your own Claude plan. Everything else happens on this computer.';
function shelves(fresh) { const box = $('shelf'); if (!box) return; const key = JSON.stringify(S.reels.map(r => [r.name, r.title, r.filmed, r.done, r.claude, r.error])); if (!fresh && box.dataset.key === key) return; box.dataset.key = key;
  box.replaceChildren(...S.reels.map(r => el('button', { class: 'can', type: 'button', onclick: () => location.hash = r.name }, el('div', { class: 'frame' }, cover(r)), el('span', {}, el('span', { class: 'tape' }, r.title)), el('small', {}, r.error || (r.claude ? 'Claude is working on it' : r.done ? 'Finished' : r.shots ? `${r.filmed} of ${r.shots} shots` : 'Just an idea'))))); }
const covers = {};
function cover(r) { const box = el('span', {}, r.done || r.filmed ? '' : 'Nothing filmed yet'); (covers[r.name + r.filmed + r.done] ||= api(`/reels/${r.name}`).catch(() => null)).then(d => { if (!d) return; const cut = d.files.cut.reel?.at(-1), take = Object.values(d.files.takes).find(t => t.length)?.at(-1), pic = Object.values(d.files.pictures).find(p => p.length)?.at(-1); if (cut || take) box.replaceWith(el('video', { src: `/files/${r.name}/${cut ? 'cut/' + cut : 'takes/' + take}#t=0.5`, muted: true, preload: 'metadata' })); else if (pic) box.replaceWith(el('img', { src: `/files/${r.name}/pictures/${pic}`, alt: '' })); }); return box; }

/* ---- one reel ---- */
const open = guard(async (name, keep) => {
  R = await api(`/reels/${name}`); main.dataset.view = 'reel';
  if (wanted) { tab = wanted; wanted = null; } else if (!keep) { at = 0; tab = R.watch ? 'watch' : R.plan.edit.clips.length ? 'edit' : Object.keys(R.plan.shots).length ? 'shots' : 'idea'; }
  keep ? history_.mark(true) : history_.clear(); draw(); talkTo(name);
});
function draw() {
  stopPlayer();
  const p = R.plan, count = k => Object.values(R.files[k]).filter(f => f.length).length, y = scrollY, files = chooser(true);
  const tabs = [['idea', 'Story'], ['pictures', 'Pictures', `${count('pictures')}/${Object.keys(p.pictures).length}`], ['shots', 'Shots', `${count('takes')}/${Object.keys(p.shots).length}`], ['edit', 'Edit', p.edit.clips.length || ''], ['watch', 'Watch']];
  const todo = count('pictures') < Object.keys(p.pictures).length || count('takes') < Object.keys(p.shots).length || count('music') < Object.keys(p.music).length;
  const name = el('input', { class: 'title', 'aria-label': 'Title' }); name.value = p.title || R.name; name.oninput = () => { p.title = name.value; save(); };
  let room = $('room'); if (!room || room.dataset.reel !== R.name) { room = el('div', { class: 'room', id: 'room' }, el('div', { class: 'work', id: 'work' }), el('aside', { class: 'claude', id: 'claude', 'aria-label': 'Claude' })); room.dataset.reel = R.name; main.replaceChildren(room); }
  $('work').replaceChildren(
    el('div', { class: 'head' }, name, el('div', { class: 'row' }, btn('Bring in files', () => files.click()), files, todo && btn('Make everything missing', () => work('all'), tab === 'edit' ? '' : 'main'))),
    el('div', { class: 'steps', role: 'tablist' }, tabs.map(([k, t, n]) => el('button', { type: 'button', role: 'tab', 'aria-selected': String(tab === k), onclick: () => { tab = k; draw(); } }, t, n ? el('b', { class: 'num' }, String(n)) : null))),
    R.problems.length ? el('div', { class: 'warn' }, 'Fix these before drawing or filming', el('ul', {}, R.problems.map(t => el('li', {}, t)))) : '',
    { idea, pictures, shots, edit, watch }[tab]());
  scrollTo(0, y);
}
const field = (label, obj, key, more = {}) => { const { area, number: num, after, ...rest } = more, n = area ? el('textarea', { rows: area, ...rest }) : el('input', { type: num ? 'number' : 'text', ...rest }); n.value = obj[key] ?? ''; n.addEventListener('input', () => { obj[key] = num ? (n.value === '' ? undefined : Number(n.value)) : n.value; after ? after() : save(); }); return el('label', {}, label, n); };

function idea() { const i = R.plan.idea ||= {}; return el('div', { class: 'idea' }, field('What stops the thumb in the first second', i, 'hook', { area: 2 }), field('The story, beat by beat', i, 'story', { area: 7 }), field('What people should feel', i, 'feeling'), field('The one thing they should remember', i, 'point'), field('The look of every shot', R.plan, 'look', { area: 3 }), field('Never show', R.plan, 'avoid', { area: 2 }), el('div', { class: 'row' }, btn('Take this film off the shelf', guard(async () => { if (!confirm(`Take “${R.plan.title || R.name}” off the shelf? Its folder is moved to “removed”, not deleted.`)) return; const name = R.name; stopPlayer(); clearTimeout(talkTimer); main.replaceChildren(); R = null; try { await api(`/reels/${name}`, {}, 'DELETE'); } finally { location.hash = ''; poll(); } }), 'plain'))); }

function item(kind, id, plan, face, job, extra) {
  const group = { pictures: 'pictures', takes: 'shots' }[kind], all = R.files[kind][id] || [], key = kind === 'takes' ? 'take' : 'pick', now = pick(kind, id, plan[key]);
  const first = kind === 'takes' && R.plan.pictures[plan.picture], opening = first && pick('pictures', plan.picture, first.pick);          // an unfilmed shot shows the picture it will open on
  const busy = S.jobs.find(j => j.reel === R.name && j.item === id && j.kind === job && ['waiting', 'working'].includes(j.state));
  return el('article', { class: 'item' }, el('div', { class: 'frame ' + (R.plan.shape === 'tall' ? '' : R.plan.shape) }, now ? face(src(kind, now)) : [opening && el('img', { class: 'soon', src: src('pictures', opening), alt: '' }), el('span', {}, busy ? (busy.state === 'working' ? NAMES[job] : 'Waiting its turn') : 'Not made yet')]), el('div', {}, el('span', { class: 'tape' }, plan.title || id)),
    all.length > 1 && el('div', { class: 'tries', role: 'group', 'aria-label': 'Versions' }, all.map(f => el('button', { type: 'button', 'aria-pressed': String(f === now), 'aria-label': `Version ${number(f)}`, onclick: () => { R.plan[group][id][key] = number(f); save(); draw(); } }, String(number(f))))),
    extra, plan.own ? null : [field('Words', plan, 'words', { area: 5 }), el('div', { class: 'row' }, btn(now ? 'Try another' : { draw: 'Draw it', film: 'Film it' }[job], () => work(job, [id]), '', { disabled: !!busy }))]);
}
const empty = text => el('p', { class: 'say' }, text);
function pictures() { const e = Object.entries(R.plan.pictures); return e.length ? el('div', { class: 'wall' }, e.map(([id, p]) => item('pictures', id, p, u => el('img', { src: u, alt: p.words || id, loading: 'lazy' }), 'draw', p.from?.length ? el('p', { class: 'soft' }, 'Drawn from ' + p.from.map(f => R.plan.pictures[f]?.title || f).join(' and ')) : null))) : empty('No pictures yet. Every filmed shot opens on a picture, so faces and places stay the same. Tell Claude your idea and it plans them, or bring in your own.'); }
function shots() { const e = Object.entries(R.plan.shots); return e.length ? el('div', { class: 'wall' }, e.map(([id, s]) => item('takes', id, s, u => el('video', { src: u + '#t=0.1', controls: true, preload: 'metadata', playsInline: true }), 'film', el('p', { class: 'soft' }, s.own ? 'Your own video' : [s.say ? `“${s.say}”` : 'Nobody speaks', `${s.seconds || 4} s`].join('  ·  '))))) : empty('No shots yet. Tell Claude your idea, or drop your own videos anywhere on this page.'); }

/* ---- watching ---- */
function watch() {
  const cut = R.files.cut.reel?.at(-1) || R.files.cut.draft?.at(-1), w = R.watch;
  if (!cut) return empty('There is no finished video yet. Make it on the Edit page.');
  const mark = `?${Date.now()}`, v = el('video', { src: src('cut', cut), controls: true, playsInline: true });
  const go = t => { v.currentTime = t; v.play(); };
  return el('div', { class: 'watch' }, el('div', { class: 'screen' }, v, el('div', { class: 'bar' }, el('a', { class: 'button main', href: src('cut', cut), download: `${R.name}.mp4` }, 'Save the video'), noteButton(() => { v.pause(); return { at: v.currentTime, file: `cut/${cut}` }; })), el('div', { class: 'bar' }, btn(w ? 'Check again' : 'Check it', () => work('watch'), 'plain'))),
    w ? el('div', {}, el('h2', {}, w.wrong.length ? 'Fix before you post' : 'Nothing is broken'), w.file !== cut && el('p', { class: 'soft' }, 'This check is of an older version. Press Check again.'), el('ul', { class: 'found' }, w.wrong.map(t => el('li', { class: 'bad' }, t)), !w.wrong.length && el('li', { class: 'ok' }, `${w.seconds} seconds, ${w.cuts.length} cuts, ${w.loudness} LUFS. No black, frozen or silent parts that matter.`), w.think_about.map(t => el('li', { class: 'think' }, t)), el('li', {}, w.not_checked)), el('h2', { style: { marginTop: '24px' } }, 'What is heard'), el('div', { class: 'heard' }, w.heard.map(([t, x]) => el('button', { type: 'button', class: 'line', onclick: () => go(t) }, el('span', { class: 'num' }, t.toFixed(1)), x))), el('div', { class: 'sheets' }, w.sheets.map((s, i) => el('img', { src: src('cut', `watch/sheet_${i + 1}.jpg`) + mark, alt: `Stills, sheet ${i + 1}`, loading: 'lazy' })))) : empty('The check looks at five stills a second, listens to every word and measures loudness, black or frozen parts and captions over faces.'));
}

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
    ...a.notes.map(n => el('p', { class: 'say' }, n)), el('div', { id: 'install' }), el('div', { id: 'models' }));
  installer(need, a);
  modelList(a);
});
/* the button that installs what is missing */
let installTimer = null;
const installer = guard(async (need, a) => {
  clearTimeout(installTimer); const box = $('install'); if (!box) return; const i = (await api('/downloads')).install, ask = on => guard(async () => { await api('/downloads', { install: on }); installer(need, a); });
  const inside = i?.running ? [el('h2', {}, i.step), el('p', { class: 'soft' }, `${i.minutes ? `Running for ${i.minutes} min. ` : ''}The engine alone is a few gigabytes and says nothing while it comes. You can use the rest of the studio meanwhile.`), el('div', { class: 'row' }, el('span', { class: 'pulse' }), btn('Stop', ask(false)))]
    : i && !i.ok ? [el('h2', {}, i.stopped ? 'Stopped' : 'The installation stopped'), i.stopped ? null : el('p', { class: 'code' }, i.last.join(' ')), el('div', { class: 'row' }, btn('Go on', ask(true), 'main'))]
      : i?.ok ? [el('h2', {}, 'Installed'), el('p', { class: 'soft' }, 'Pictures, filming and music are ready. The engine starts by itself with the first picture.')]
        : need ? [el('h2', {}, 'Get what is missing'), el('p', { class: 'soft' }, `At most ${a.download_gb} GB, with the versions marked “Best for this computer”. It carries on where it stopped if something goes wrong.`), el('div', { class: 'row' }, btn('Install everything that fits', ask(true), 'main'))] : [];
  box.replaceChildren(inside.length ? el('div', { class: 'panel', style: { marginTop: '24px', maxWidth: '760px' } }, ...inside.filter(Boolean)) : ''); if (i?.running) installTimer = setTimeout(() => installer(need, a), 3000);
});
/* every version there is, with what is coming and buttons that work */
let listTimer = null;
const modelList = guard(async a => {
  clearTimeout(listTimer); const box = $('models'); if (!box) return; const d = await api('/downloads'); if (!$('models')) return;
  const ask = body => guard(async () => { await api('/downloads', body); await modelList(a); poll(); });
  const line = (part, v) => { const fs = v.files.map(k => d.files[k]), missing = fs.filter(f => f.state !== 'here'), coming = fs.find(f => f.state === 'coming'), waits = fs.some(f => f.state === 'waiting'), here = !missing.length, best = a[part]?.choice === v.id, need = missing.reduce((s, f) => s + f.size - f.have, 0);
    return el('div', { class: 'model' }, el('div', {}, el('b', {}, v.name), best && el('span', { class: 'tape' }, 'Best for this computer'), v.use && el('span', { class: 'soft' }, 'In use'),
      coming ? el('div', { class: 'coming' }, el('div', { class: 'track', role: 'progressbar', 'aria-valuemin': 0, 'aria-valuemax': 100, 'aria-valuenow': Math.round(100 * coming.have / coming.size) }, el('i', { style: { width: 100 * coming.have / coming.size + '%' } })), el('small', { class: 'soft num' }, `${GB(coming.have)} of ${GB(coming.size)} GB. ${pace(coming)}`)) : el('small', { class: 'soft num' }, here ? `${v.gb} GB, on this computer` : need < v.gb * .98e9 ? `${GB(need)} GB still to download, the rest is here` : `${v.gb} GB to download`)),
      coming ? (coming.ours ? btn('Stop', ask({ stop: true })) : el('small', { class: 'soft' }, 'Coming in')) : waits ? el('small', { class: 'soft' }, 'Waits its turn') : here ? (v.use ? '' : btn('Use this one', ask({ part, choice: v.id, use: true }), 'plain')) : btn(fs.some(f => f.state === 'half') ? 'Go on downloading' : 'Download', ask({ part, choice: v.id }))); };
  box.replaceChildren(el('h2', {}, 'Models'), d.note ? el('p', { class: 'warn' }, d.note) : '', ...[['film', 'Filming'], ['pictures', 'Pictures'], ['music', 'Music']].map(([k, t]) => el('div', { class: 'models' }, el('h3', {}, t), el('div', {}, d.sets[k].map(v => line(k, v))))), el('p', { class: 'soft' }, `Kept in ${d.folder}. A download goes on where it stopped, also after a restart.`));
  listTimer = setTimeout(() => $('models') && modelList(a), Object.values(d.files).some(f => f.state === 'coming') ? 2000 : 8000);
});

function begin() {
  $('computer').onclick = $('getting').onclick = () => location.hash = '/computer';
  $('nowgo').onclick = () => { const n = S.now; if (!n) return; tab = { draw: 'pictures', film: 'shots', watchtake: 'shots', watch: 'watch' }[n.kind] || 'edit'; if (R?.name === n.reel) draw(); else { wanted = tab; location.hash = n.reel; } };
  $('home').onclick = () => location.hash = '';
  $('pause').onclick = guard(async () => { await api('/pause', { on: !S.paused }); poll(); });
  const route = () => { const name = decodeURIComponent(location.hash.slice(1)); stopPlayer(); if (name === '/computer') { R = null; machine(); } else if (/^[a-z0-9][a-z0-9-]*$/.test(name)) open(name); else { R = null; home(); } };
  addEventListener('hashchange', route); addEventListener('beforeunload', () => waiting && write());
  poll().then(route); engine(); api('/claude').then(c => { C = c; if ($('pays')) $('pays').textContent = pays(); }).catch(() => { });
}
