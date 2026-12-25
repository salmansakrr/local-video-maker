/* Paid models and rented graphics cards. Everything works without them; nothing here costs money before somebody says yes to a price. */
const answered = new Set();          // questions that were answered: an older look at the studio must not bring them back
let paid_ = null;          // what /api/paid says, asked when it is first needed
const dollars = n => `$${n && n < .1 ? n.toFixed(3) : n.toFixed(2)}`;
const PARTS_ = { film: 'Filming', pictures: 'Pictures', music: 'Music' };
const paidInfo = async fresh => (paid_ && !fresh ? paid_ : paid_ = await api('/paid').catch(() => null));

/* ---- the question before anything is paid ---- */
function askPrice(q, name) {
  if (document.querySelector('dialog.price[open]')) return;
  const over = q.spent + q.cost > q.limit, made = { draw: 'picture', film: 'shot', music: 'tune' }[q.kind] || 'piece', who = Object.entries(q.models).map(([m, n]) => `${n} with ${m}`).join(', ');
  const go = more => guard(async () => { answered.add(q.code); box.close(); await send_(name, { kind: q.kind, items: q.items, then: q.then, ...more }); });
  const box = popup(q.cost ? `This costs about ${dollars(q.cost)}` : 'This is a paid model', el('p', {}, `${q.count} ${made}${q.count === 1 ? '' : 's'} for “${q.title}”: ${who}.`),
    q.unknown ? el('p', { class: 'warn' }, `fal gave no price for ${q.unknown} of them. Those are not sent until they have one.`) : '',
    el('p', { class: over ? 'warn' : 'soft' }, `${dollars(q.spent)} of your ${dollars(q.limit)} for this month is used.${over ? ' This goes over it, so the last ones will not be sent. You can raise the limit under This computer.' : ''}`),
    el('p', { class: 'soft' }, 'The words and the pictures go to fal.ai. The bill comes from fal; a shot that turns out wrong is charged too.'),
    el('div', { class: 'row' }, btn('Pay and make it', go({ pay: q.code }), 'main'), btn('Make it here, free', go({ with: 'here' })), btn('Not now', () => box.close(), 'plain')));
  box.classList.add('price'); const shut = box.onclose; box.onclose = () => { shut(); answered.add(q.code); if (S.asks?.[name]) { delete S.asks[name]; api(`/reels/${name}/no`, {}).catch(() => { }); } };
}
/* starts work; when it would cost money the studio answers with a question instead */
async function send_(name, body) { const d = await api(`/reels/${name}/work`, body); if (d.ask) askPrice(d.ask, name); else if (!d.jobs.length) toast('Everything is already there or being made.'); poll(); return d; }
/* Claude wanted to use a paid model: the person decides */
const claudeAsks = () => { const [name, q] = Object.entries(S.asks || {})[0] || []; if (q && !answered.has(q.code) && !document.querySelector('dialog[open]')) askPrice(q, name); };

/* ---- who makes this one ---- */
function withWhom(part, plan) {
  if (!paid_) { paidInfo().then(d => d?.key && R && !typing() && ['shots', 'pictures'].includes(tab) && draw()); return null; }
  if (!paid_.key) return null;
  const usual = paid_.with[part], name = id => paid_.models[part].find(m => m.id === id)?.name || id;
  return pickOne(part === 'film' ? 'Filmed by' : 'Drawn by', plan.with || '', [['', `As usual: ${usual ? name(usual) : 'this computer'}`], ['here', 'This computer, free'], ...paid_.models[part].map(m => [m.id, `${m.name}, paid`])], v => { v ? plan.with = v : delete plan.with; save(); });
}

/* ---- the panel under This computer ---- */
const rate_ = (m, part, size) => { const p = m.price && typeof m.price === 'object' ? Object.entries(m.price).find(([k]) => k.toLowerCase() === size)?.[1] ?? Object.values(m.price).at(-1) : m.price; return p == null ? 'price shown before each one' : `about ${dollars(p)} ${part === 'film' ? 'a second' : part === 'pictures' ? 'a picture' : m.id.includes('lyria') ? 'a piece' : 'a second'}`; };
function paidBox() {
  const box = el('div', { class: 'panel settings' });
  const put = body => guard(async () => { await api('/paid', body, 'PUT'); await show(); toast('Kept.'); });
  const show = guard(async () => {
    const d = await paidInfo(true); if (!d) return box.remove();
    const key = el('input', { type: 'password', autocomplete: 'off', placeholder: d.key ? 'A key is kept. Put in another one to change it' : 'Paste your key', 'aria-label': 'Key from fal.ai' });
    const row = part => { const m = d.models[part].find(x => x.id === d.with[part]); return el('div', {}, pickOne(PARTS_[part], d.with[part], [['', 'This computer, free'], ...d.models[part].map(x => [x.id, `${x.name}, ${rate_(x, part, d.size)}`])], v => put({ with: { [part]: v } })()), m && el('p', { class: 'soft' }, m.why, m.own && [' ', btn('Remove it from the list', put({ remove: m.id }), 'link')])); };
    const limit = el('input', { type: 'number', min: 0, step: 1, value: d.limit, 'aria-label': 'Limit for a month in dollars', onchange: () => put({ limit: Number(limit.value) || 0 })() });
    box.replaceChildren(...[el('h2', {}, 'Paid models'), el('p', { class: 'soft' }, 'For people without a strong graphics card, or for the one shot that has to be perfect. They run at fal.ai on your own account: you pay fal, we get nothing. The words and pictures of what you make there leave this computer.'),
      el('div', { class: 'row' }, key, btn('Keep it', guard(async () => { if (!key.value.trim()) return toast('Paste the key first.'); await api('/paid', { key: key.value.trim() }, 'PUT'); key.value = ''; await show(); toast('The key works. Nothing was spent.'); }), 'main'), d.key && btn('Forget it', put({ key: '' }), 'plain')),
      el('p', { class: 'soft' }, el('a', { href: 'https://fal.ai/dashboard/keys', target: '_blank', rel: 'noopener' }, 'Get a key at fal.ai'), '. It is kept in your own user folder, not in the studio, and only ever sent to fal.'),
      ...(d.key ? [...Object.keys(PARTS_).map(row), el('p', { class: 'soft' }, 'Every shot and picture can also choose for itself.'),
        el('div', { class: 'grid' }, el('label', {}, 'Limit for a month, in dollars', limit), pickOne('Sharpness', d.size, [['720p', 'HD, cheaper'], ['1080p', 'Full HD'], ['4k', '4K where there is, dearer']], v => put({ size: v })())),
        el('p', {}, `${dollars(d.spent)} used this month.`), tick('Claude may spend up to the limit without asking', d.claude, v => put({ claude: v })()), findBox(d, show), spentBox()] : [])].filter(Boolean));
  });
  show(); return box;
}
function spentBox() { const list = el('div', { class: 'versions' }), box = el('details', { class: 'fold' }, el('summary', {}, 'What was paid for'), el('p', { class: 'soft' }, 'By the prices fal gave before each one. The bill from fal is the truth.'), list);
  box.ontoggle = guard(async () => { if (!box.open) return; const d = await api('/paid?list=1'); list.replaceChildren(...(d.list.length ? d.list.map(b => el('div', { class: 'row' }, el('span', { class: 'num' }, dollars(b.cost)), el('span', { class: 'grow' }, `${b.name}, ${b.about}`), el('span', { class: 'soft' }, { done: 'Made', sent: 'Being made', sending: 'Being sent', ready: 'Made, not fetched yet', failed: 'Failed', stopped: 'Stopped', unsure: 'Look at fal.ai' }[b.state] || '')))
    : [el('p', { class: 'soft' }, 'Nothing yet.')])); }); return box; }
/* any other model fal has */
function findBox(d, done) {
  let part = 'film'; const q = el('input', { placeholder: 'Name of a model, such as Luma or PixVerse', 'aria-label': 'Look for a model' }), found = el('div', { class: 'versions' }), price = el('input', { type: 'number', min: 0, step: 'any', placeholder: 'Only if fal gives none', 'aria-label': 'Price' });
  const add = m => guard(async () => { await api('/paid', { add: { part, id: m.id, name: m.name, price: price.value } }, 'PUT'); await done(); toast(`${m.name || m.id} is in the list.`); });
  const look = guard(async () => { found.replaceChildren(el('p', { class: 'soft' }, 'Looking')); const list = await api(`/paid/find?part=${part}&q=${encodeURIComponent(q.value)}`); found.replaceChildren(...(list.length ? list.slice(0, 24).map(m => el('div', { class: 'row' }, el('div', { class: 'grow' }, el('b', {}, m.name), el('p', { class: 'soft' }, m.why)), btn('Add', add(m)))) : [el('p', { class: 'soft' }, 'fal has nothing by that name.')])); });
  q.onkeydown = e => { if (e.key === 'Enter') look(); };
  return el('details', { class: 'fold' }, el('summary', {}, 'Use another model from fal'), el('div', { class: 'grid' }, pickOne('For', part, Object.entries(PARTS_), v => { part = v; }), el('label', {}, 'Your own price, dollars a second or picture', price)), el('div', { class: 'row' }, q, btn('Look', look)), found);
}

/* ---- a graphics card somewhere else ---- */
function rentBox() {
  const box = el('div', { class: 'panel settings' });
  const show = guard(async () => {
    const d = await api('/rent'), s = d.state, url = el('input', { value: d.url, placeholder: 'https://abc123-8188.proxy.runpod.net', 'aria-label': 'Address of the other computer' }), pass = el('input', { type: 'password', autocomplete: 'off', placeholder: 'Password or token, if it has one', 'aria-label': 'Password' });
    const lacks = s?.answers ? Object.entries(s.ready).filter(([, ok]) => !ok).map(([k]) => PARTS_[k].toLowerCase()) : [];
    box.replaceChildren(...[el('h2', {}, 'A graphics card somewhere else'), el('p', { class: 'soft' }, 'Rent one by the hour, or use a stronger computer at home. The studio and your films stay here; the words and pictures of each shot are sent there to be drawn and filmed.'),
      d.away && (s.answers ? el('p', {}, el('span', { class: 'tape' }, 'Connected'), ` ${s.card}, ${s.gb} GB. ${lacks.length ? `Not ready there: ${lacks.join(', ')}. Run the command below on it.` : 'Everything is ready.'}`) : el('p', { class: 'warn' }, 'It does not answer. Is it running?')),
      d.away && el('p', { class: 'soft' }, 'A rented computer costs money until you stop it at your provider, also when nothing is being filmed.'),
      el('label', {}, 'Its address', url), el('label', {}, 'Password', pass),
      el('div', { class: 'row' }, btn('Connect', guard(async () => { toast('Asking it'); const a = await api('/rent', { url: url.value.trim(), password: pass.value }); pass.value = ''; await show(); toast(a.away === false ? 'Connected to an engine on this computer.' : `Connected: ${a.card}.`); }), 'main'), d.away && btn('Film on this computer again', guard(async () => { await api('/rent', { url: '' }); await show(); toast('Films are made here again.'); }))),
      el('details', { class: 'fold' }, el('summary', {}, 'How to rent one'), el('ol', { class: 'howto' },
        el('li', {}, 'Open an account at a provider that has a ready ComfyUI machine, such as ', el('a', { href: 'https://docs.runpod.io/tutorials/pods/comfyui', target: '_blank', rel: 'noopener' }, 'RunPod'), ' or ', el('a', { href: 'https://docs.vast.ai', target: '_blank', rel: 'noopener' }, 'Vast.ai'), '. You pay them, not us.'),
        el('li', {}, `Start their ComfyUI template on a card with 24 GB or more, such as an RTX 4090, with a volume of at least ${d.gb + 30} GB. Set a password there if it asks for one.`),
        el('li', {}, `Open the terminal of that machine, paste this command and press Enter. It gets the models (${d.gb} GB) and checks each one. `, btn('Copy the command', guard(async () => { await navigator.clipboard.writeText(d.command); toast('Copied. Paste it into the terminal of the rented machine.'); }))),
        el('li', {}, 'Copy the address of its ComfyUI page (port 8188) into the field above and press Connect.'),
        el('li', {}, 'Stop the machine at the provider when you are done.')), el('p', { class: 'soft' }, 'On 25 December 2026 RunPod asked $0.89 an hour for an RTX 4090, and about $0.20 a month for every GB kept on a stopped machine. Look at their page for today.'))].filter(Boolean));
  });
  show(); return box;
}
