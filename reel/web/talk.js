'use strict';
/* Claude beside the film: what was said, what it is doing now, and notes pinned to a moment */
let T = null, talkTimer = null, pinned = null, talked = '';
const talkTo = guard(async name => { clearTimeout(talkTimer); if (!R || R.name !== name) return; try { T = await api(`/reels/${name}/talk`); C = T.claude; side(); } finally { talkTimer = setTimeout(() => talkTo(name), T?.state === 'thinking' ? 1500 : T?.wants ? 3000 : 7000); } });
const tell = guard(async text => { text = text.trim(); if (!text) return; const moment = pinned; await api(`/reels/${R.name}/talk`, { text, moment }); pinned = null; talked = ''; const box = $('tell'); if (box) box.value = ''; pinShow(); talkTo(R.name); poll(); });
function side() {
  const box = $('claude'); if (!box) return;
  if (!$('said')) {
    const input = el('textarea', { id: 'tell', rows: 2, placeholder: 'Tell Claude what to make or change', 'aria-label': 'Message to Claude', oninput: e => talked = e.target.value }); input.value = talked;
    input.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); tell(input.value); } };
    box.replaceChildren(el('div', { class: 'said', id: 'said' }), el('div', { class: 'doing', id: 'doing', role: 'status', 'aria-live': 'polite' }), el('div', { class: 'pin', id: 'pin', hidden: true }), el('div', { class: 'tell' }, input, btn('Send', () => tell(input.value), 'main')), el('small', { class: 'soft', id: 'cost' })); pinShow();
  }
  const said = $('said'), key = T.messages.length + ':' + (T.messages.at(-1)?.text.length || 0), low = said.scrollHeight - said.scrollTop - said.clientHeight < 60;
  if (said.dataset.key !== key) { said.dataset.key = key;
    said.replaceChildren(...(T.messages.length ? T.messages.map(m => el('div', { class: 'msg ' + m.who }, m.still && el('img', { src: `/files/${R.name}/notes/${m.still}`, alt: `The moment at ${m.moment} seconds` }), m.moment !== undefined && el('b', { class: 'num' }, `At ${m.moment} s`), ...paragraphs(m.text))) : [el('p', { class: 'soft' }, 'Say what you want in your own words. Claude writes it, draws it, films it and cuts it, and you can change anything on the way.'), ...(R.plan.edit.clips.length ? ['Make it faster and funnier', 'Fix the captions', 'Add music that fits'] : ['Write me three ideas first', 'Make a 30 second comedy about a normal day at work']).map(t => btn(t, () => tell(t), 'hint'))]));
    if (low || !said.dataset.seen) said.scrollTop = said.scrollHeight; said.dataset.seen = 1; }
  const n = $('doing'); n.replaceChildren(...(T.state === 'thinking' ? [el('span', { class: 'pulse' }), el('span', {}, T.doing || 'Thinking'), btn('Stop', () => api(`/reels/${R.name}/talk/stop`, {}).then(() => talkTo(R.name)), 'plain')] : T.wants && S.jobs.some(j => j.reel === R.name && ['waiting', 'working'].includes(j.state)) ? [el('span', {}, 'Claude goes on as soon as this work is ready.'), btn('Stop', () => api(`/reels/${R.name}/talk/stop`, {}).then(() => talkTo(R.name)), 'plain')] : []));
  $('cost').textContent = !C.here || !C.ready ? pays() : C.pays === 'credit' ? `Your Claude API credit: $${T.cost.toFixed(2)} on this film` : '';
}
const paragraphs = text => text.replace(/\*\*(.+?)\*\*/g, '$1').replace(/`/g, '').split(/\n{2,}/).map(p => el('p', {}, p.split('\n').flatMap((l, i) => i ? [el('br'), l] : [l])));
/* a note on a moment: stop anywhere, say what is wrong */
const noteButton = where => btn('Something is wrong here', () => { pinned = where(); pinShow(); const t = $('tell'); if (t) { t.focus(); t.scrollIntoView({ block: 'nearest' }); } });
function pinShow() { const n = $('pin'); if (!n) return; n.hidden = !pinned; if (pinned) { n.replaceChildren(el('span', { class: 'tape num' }, `At ${pinned.at.toFixed(1)} s`), el('span', { class: 'soft' }, 'Claude sees this exact picture'), btn('×', () => { pinned = null; pinShow(); }, 'plain', { 'aria-label': 'Remove the note' })); $('tell').placeholder = 'What is wrong here?'; } else if ($('tell')) $('tell').placeholder = 'Tell Claude what to make or change'; }
