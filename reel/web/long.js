'use strict';
/* Shorts from one long video: what was said, the moments worth cutting out, and the button that makes them. */
let L = null, picked_ = new Set(), longKey = '', stopAt = null, open__ = new Set();
const clock_ = s => { s = Math.max(0, Math.round(s)); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60); return (h ? `${h}:${String(m).padStart(2, '0')}` : m) + ':' + String(s % 60).padStart(2, '0'); };
const long_ = id => `long:${id}`, longJobs = id => S.jobs.filter(j => j.reel === long_(id) && ['waiting', 'working', 'stopping'].includes(j.state));
const LONG_KINDS = ['read', 'choose', 'short'];

/* bringing one in */
const sendLong = guard(async file => {
  if (!file) return; const mb = file.size / 1e6; let told = 0; toast(`Bringing in ${file.name}`);
  const d = await new Promise((ok, no) => { const x = new XMLHttpRequest(); x.open('POST', `/api/long?file=${encodeURIComponent(file.name)}`); x.setRequestHeader('X-Reel', '1'); x.setRequestHeader('Content-Type', 'application/octet-stream');
    x.upload.onprogress = e => { const now = Math.round(100 * e.loaded / e.total); if (now !== told) { told = now; toast(now < 100 ? `Bringing in ${file.name}: ${now}% of ${mb > 1000 ? (mb / 1000).toFixed(1) + ' GB' : Math.round(mb) + ' MB'}` : 'Opening it'); } }; x.onerror = () => no(new Error(`${file.name} did not arrive.`));
    x.onload = () => { let a = {}; try { a = JSON.parse(x.responseText); } catch { } x.status < 300 ? ok(a) : no(new Error(a.error || 'That video could not be used.')); }; x.send(file); });
  $('toast').hidden = true; location.hash = `/long/${d.id}`; poll();
});
const longChooser = () => { const n = el('input', { type: 'file', accept: 'video/*,.mkv', hidden: true, onchange: () => { sendLong(n.files[0]); n.value = ''; } }); return n; };
const howLong_ = f => new Promise(ok => { const v = document.createElement('video'), u = URL.createObjectURL(f), end = s => { URL.revokeObjectURL(u); ok(s); }; v.preload = 'metadata'; v.onloadedmetadata = () => end(v.duration || 0); v.onerror = () => end(0); setTimeout(() => ok(0), 4000); v.src = u; });
/* one long video dropped on the first page: two things can be meant */
async function longOrWhole(files) {
  if (R || files.length !== 1 || !/^video\//.test(files[0].type) || await howLong_(files[0]) < 300) return false;
  return new Promise(ok => { const box = popup('This is a long video', el('p', {}, 'Find the best moments and make shorts of them, or open the whole video in the editor?'), el('div', { class: 'row' }, btn('Make shorts from it', () => { ok(true); box.close(); sendLong(files[0]); }, 'main'), btn('Edit the whole video', () => { ok(false); box.close(); }))); box.addEventListener('close', () => ok(true)); });
}
/* the long videos on the first page */
function longShelf() {
  const box = $('longs'); if (!box) return; const all = S.longs || [], key = JSON.stringify([all, all.map(d => longJobs(d.id).length)]); if (box.dataset.key === key) return; box.dataset.key = key; box.hidden = !all.length;
  box.replaceChildren(el('h2', {}, 'Long videos'), el('div', { class: 'longs' }, all.map(d => el('button', { type: 'button', class: 'long_', onclick: () => location.hash = `/long/${d.id}` }, el('b', {}, d.title), el('small', { class: 'soft num' }, `${clock_(d.seconds)}  ·  ${!d.ready ? longJobs(d.id).length ? `Listening, ${Math.round(100 * d.heard / d.seconds)}%` : 'Not heard yet' : `${d.moments} moments${d.made ? `, ${d.made} made into shorts` : ''}`}`)))));
}

/* ---- the page of one long video ---- */
const longPage = guard(async id => {
  main.dataset.view = 'long'; if (L?.id !== id) { picked_ = new Set(); open__ = new Set(); } L = await api(`/long/${id}`); if (main.dataset.view !== 'long') return;
  if (!picked_.size) L.moments.filter(m => !m.reel).slice(0, 3).forEach(m => picked_.add(m.id));
  drawLong();
});
const change_ = async body => { L = await api(`/long/${L.id}`, body); const have = new Set(L.moments.map(m => m.id)); picked_ = new Set([...picked_].filter(i => have.has(i))); drawLong(); poll(); };
/* called with every look at the studio: only draws again when something really changed */
const longTick = guard(async () => {
  if (!L || main.dataset.view !== 'long') return; const mine = (S.longs || []).find(d => d.id === L.id), jobs_ = longJobs(L.id), key = JSON.stringify([mine, jobs_.map(j => [j.id, j.state]), L.moments.map(m => m.reel && [S.reels.find(r => r.name === m.reel)?.done, S.jobs.some(j => j.reel === m.reel && ['waiting', 'working'].includes(j.state))])]);
  const now = jobs_.find(j => j.kind === 'read'), n = $('hearing'); if (now && n) n.textContent = now.note && now.note !== 'Starting' ? now.note : 'Getting ready to listen'; if (now && $('hearfill') && mine) $('hearfill').style.width = `${Math.max(2, 100 * (Number(now.note?.match(/, (\d+) of/)?.[1] || 0) * 60 || mine.heard) / mine.seconds)}%`;
  if (key === longKey || typing()) return; longKey = key; const d = await api(`/long/${L.id}`); if (main.dataset.view !== 'long' || d.id !== L.id) return; const fresh = !L.moments.length && d.moments.length; L = d; const have = new Set(L.moments.map(m => m.id)); picked_ = new Set([...picked_].filter(i => have.has(i) && !L.moments.find(m => m.id === i).reel)); if (fresh || (!picked_.size && d.by !== L.by)) L.moments.filter(m => !m.reel).slice(0, 3).forEach(m => picked_.add(m.id)); drawLong();
});
const said_ = m => L.sentences.slice(m.from - 1, m.to), span_ = m => { const s = said_(m); return s.length ? [s[0][1], s.at(-1)[2]] : [0, 0]; };
function playLong(a, b) { const v = $('longvideo'); if (!v) return; stopAt = b; v.currentTime = Math.max(0, a - .1); v.play(); if (innerWidth < 980) v.scrollIntoView({ block: 'start', behavior: 'smooth' }); }
function drawLong() {
  const old = $('longvideo'), y = scrollY, jobs_ = longJobs(L.id), reading = jobs_.some(j => j.kind === 'read'), choosing = jobs_.some(j => j.kind === 'choose');
  const v = old?.dataset.id === L.id ? old : el('video', { id: 'longvideo', 'data-id': L.id, src: `/api/long/${L.id}/file`, controls: true, preload: 'metadata', playsInline: true, onloadedmetadata: () => { const m = L?.moments[0]; if (m && !v.currentTime) v.currentTime = span_(m)[0]; }, ontimeupdate: () => { if (stopAt !== null && v.currentTime >= stopAt + .25) { v.pause(); stopAt = null; } markNow(); }, onseeking: () => { if (stopAt !== null && v.currentTime > stopAt + 1) stopAt = null; }, onerror: () => { if (!v.dataset.told) { v.dataset.told = '1'; toast('Your browser cannot play this kind of video, but shorts can still be made from it.'); } } });
  const go = [...picked_].filter(i => L.moments.some(m => m.id === i && !m.reel)), busy = i => jobs_.some(j => j.kind === 'short' && j.item === i);
  const makeIt = btn(go.length ? `Make ${go.length} short${go.length === 1 ? '' : 's'}` : 'Tick the ones you want', () => guard(async () => { makeIt.disabled = true; await change_({ make: go.filter(i => !busy(i)) }); picked_ = new Set(); drawLong(); toast(`${go.length === 1 ? 'It is' : 'They are'} being made. You can leave this page.`); })(), 'main', { disabled: !go.length });
  const choice = (label, value, list, key) => pickOne(label, value, list, v => guard(change_)({ [key]: v }));
  const head_ = el('div', { class: 'intro' }, el('div', {}, el('h1', {}, L.title), el('p', { class: 'say num' }, `${clock_(L.seconds)} long. ${L.ready ? `${L.sentences.length} sentences heard.` : ''} ${L.cost ? `Claude has used $${L.cost.toFixed(2)} on it.` : ''}`)), el('div', { class: 'row' }, btn('Take off the shelf', guard(async () => { if (!confirm(`Take “${L.title}” off the shelf? It is moved to “removed”, not deleted. The shorts stay.`)) return; v.removeAttribute('src'); v.load(); await api(`/long/${L.id}`, {}, 'DELETE'); L = null; location.hash = ''; poll(); }), 'plain'), L.ready && makeIt));
  const right_ = !L.ready ? el('div', { class: 'panel' }, el('h2', { id: 'hearing' }, reading ? 'Getting ready to listen' : 'It has not been heard to the end'), reading ? el('div', { class: 'track' }, el('i', { id: 'hearfill', style: { width: `${100 * L.heard / L.seconds}%` } })) : '', el('p', { class: 'soft' }, 'The studio listens to the whole video once and writes down every word. After that it looks for the best moments. You can close this page; it goes on, also after a restart.'), reading ? '' : el('div', { class: 'row' }, btn('Go on listening', () => guard(change_)({ read: true }), 'main')))
    : el('div', { class: 'moments' },
      el('div', { class: 'row wants' }, choice('Shape', L.shape, [['tall', 'Tall, 9:16'], ['square', 'Square'], ['wide', 'Wide, 16:9']], 'shape'), choice('Captions', L.caption, [['light', 'Spoken word lights up'], ['box', 'Spoken word on a box'], ['one', 'One big word'], ['plain', 'Plain']], 'caption'),
        el('label', { class: 'tick' }, el('input', { type: 'checkbox', checked: L.headline, onchange: e => guard(change_)({ headline: e.target.checked }) }), 'Title on the first 3 seconds')),
      el('div', { class: 'row found_' }, el('h2', {}, `${L.moments.length} moments`), el('small', { class: 'soft' }, L.by === 'claude' ? 'Chosen by Claude' : 'Found by wording, voice and pace'), el('span', { class: 'grow' }), choosing ? el('span', { class: 'soft' }, 'Claude is reading it') : S.owner && C.here && C.ready ? btn('Let Claude choose', guard(async () => { if (C.pays === 'credit' && !confirm(`Claude reads everything that is said (about ${Math.max(1, Math.round(L.sentences.reduce((n, s) => n + s[3].length, 0) / 4000))},000 tokens) and chooses. This uses your Claude API credit; the page shows afterwards what it cost. Go on?`)) return; await change_({ claude: lengthWish }); }), '', { title: 'Claude understands what is said, so it finds jokes and stories the studio cannot' }) : '', pickOne('Length', lengthWish, [['short', '12 to 28 seconds'], ['normal', '24 to 58 seconds'], ['long', '50 to 90 seconds']], v_ => { lengthWish = v_; if (L.by !== 'claude' || confirm('Choose again without Claude, in this length?')) guard(change_)({ again: v_ }); })),
      ...L.moments.map(m => momentCard(m, busy(m.id))),
      el('details', { class: 'all_', open: open__.has('all') }, el('summary', { onclick: () => open__.has('all') ? open__.delete('all') : open__.add('all') }, 'Everything that was said'), el('p', { class: 'soft' }, 'Press a sentence to hear it. Mark a stretch of it to make your own moment.'), allSaid()));
  main.replaceChildren(head_, el('div', { class: 'longwork' }, el('div', { class: 'longleft' }, v, L.ready ? strip() : ''), right_)); scrollTo(0, y); markNow();
}
let lengthWish = 'normal';
/* where in the long video the moments are */
function strip() { return el('div', { class: 'longstrip', title: 'Where the moments are', onclick: e => { const b = e.currentTarget.getBoundingClientRect(); stopAt = null; $('longvideo').currentTime = L.seconds * (e.clientX - b.left) / b.width; } }, L.moments.map((m, i) => { const [a, b] = span_(m); return el('button', { type: 'button', class: picked_.has(m.id) ? 'on' : '', 'aria-label': `Moment ${i + 1}: ${m.title}`, title: m.title, style: { left: `${100 * a / L.seconds}%`, width: `${Math.max(.8, 100 * (b - a) / L.seconds)}%` }, onclick: e => { e.stopPropagation(); playLong(a, b); } }); }), el('i', { id: 'stripnow' })); }
function markNow() { const v = $('longvideo'), n = $('stripnow'); if (!v || !n) return; n.style.left = `${100 * v.currentTime / L.seconds}%`; document.querySelectorAll('.msaid [data-a]').forEach(s => s.classList.toggle('said_now', v.currentTime >= Number(s.dataset.a) - .15 && v.currentTime < Number(s.dataset.b))); }
function momentCard(m, busy) {
  const [a, b] = span_(m), film = m.reel && S.reels.find(r => r.name === m.reel), cutting = m.reel && S.jobs.some(j => j.reel === m.reel && j.kind === 'cut' && ['waiting', 'working'].includes(j.state)), said = said_(m), wide_ = open__.has(m.id);
  const nudge = (which, by) => guard(async () => { const to = { from: m.from, to: m.to }; to[which] += by; if (to.from < 1 || to.to > L.sentences.length || to.from > to.to) return; await change_({ edit: { id: m.id, ...to } }); const [x, y] = span_(L.moments.find(k => k.id === m.id)); which === 'from' ? playLong(x, x + 3) : playLong(Math.max(x, y - 3), y); });
  const name = el('input', { class: 'mname', 'aria-label': 'Title', value: m.title }); name.value = m.title; name.onchange = guard(() => change_({ edit: { id: m.id, title: name.value.trim() || m.title } }));
  return el('article', { class: 'moment' + (m.reel ? ' made' : picked_.has(m.id) ? ' on' : '') },
    m.reel ? el('span', { class: 'done_' }, icon('M5 12l5 5 9-10')) : el('input', { type: 'checkbox', checked: picked_.has(m.id), disabled: busy, 'aria-label': `Make a short of “${m.title}”`, onchange: e => { e.target.checked ? picked_.add(m.id) : picked_.delete(m.id); drawLong(); } }),
    el('div', {}, m.reel ? el('b', { class: 'mname' }, m.title) : name, el('small', { class: 'soft num' }, `${clock_(b - a)} long, at ${clock_(a)}${m.why ? `  ·  ${m.why}` : ''}`),
      el('p', { class: 'msaid' + (wide_ ? ' whole' : '') }, said.map(s => el('span', { 'data-a': s[1], 'data-b': s[2] }, s[3] + ' '))),
      el('div', { class: 'row' }, btn('Play', () => playLong(a, b)), m.reel ? [film ? btn(film.done ? 'Open it' : 'Open in the editor', () => { wanted = film.done ? 'watch' : 'edit'; location.hash = m.reel; }, 'main') : '', film?.done ? btn('Plan its posting', () => { newPost = m.reel; location.hash = '/plan'; }) : '', el('span', { class: 'soft' }, cutting ? 'Making the video' : film?.done ? 'Finished' : '')]
        : busy ? el('span', { class: 'soft' }, 'Being made') : [el('span', { class: 'nudge' }, 'Start', btn('Earlier', nudge('from', -1), 'plain', { title: 'One sentence more at the beginning' }), btn('Later', nudge('from', 1), 'plain', { title: 'One sentence less at the beginning' })), el('span', { class: 'nudge' }, 'End', btn('Earlier', nudge('to', -1), 'plain', { title: 'One sentence less at the end' }), btn('Later', nudge('to', 1), 'plain', { title: 'One sentence more at the end' }))],
        said.length > 2 ? btn(wide_ ? 'Less' : 'All of it', () => { wide_ ? open__.delete(m.id) : open__.add(m.id); drawLong(); }, 'plain') : '')));
}
/* the whole text; a stretch marked with the mouse becomes a moment */
function allSaid() {
  const box = el('div', { class: 'everything' }, L.sentences.map(s => el('span', { 'data-n': s[0], onclick: () => { if (getSelection().isCollapsed) playLong(s[1], s[2]); } }, s[3] + ' '))), mine = btn('Make this a moment', guard(async () => { const [a, b] = mine.range; mine.hidden = true; await change_({ moments: [{ from: a, to: b, why: 'Chosen by you' }] }); L.moments.slice(-1).forEach(m => picked_.add(m.id)); drawLong(); }), 'main', { hidden: true });
  const marked = () => { if (!box.isConnected) return document.removeEventListener('selectionchange', marked); const g = getSelection(), at = n => Number((n?.nodeType === 3 ? n.parentElement : n)?.dataset?.n || 0), a = at(g.anchorNode), b = at(g.focusNode); mine.hidden = g.isCollapsed || !a || !b; mine.range = [Math.min(a, b), Math.max(a, b)]; };
  setTimeout(() => document.addEventListener('selectionchange', marked));
  return el('div', {}, box, el('div', { class: 'row sticky_' }, mine));
}
