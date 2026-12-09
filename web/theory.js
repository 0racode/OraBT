'use strict';
/* PastQ CBT web: Theory & practical past questions.
   Practice only: nothing is marked or scored and it is not part of the CBT exam. Students work the question on paper,
   then tap to reveal the answer. Reads the public, read-only pastq_theory table. Uses helpers from app.js. */

const THEORY_URL = 'https://wyzswbklytklzbcmihsh.supabase.co/rest/v1/pastq_theory';
const THEORY_KEY = 'sb_publishable_E21JIx3tbNTX9K3bhR6Ieg_fZRL1xqj'; // public, read-only key (same as the Android app)
const KIND_LABELS = { theory: 'Theory', practical: 'Practical' };
const kindLabel = (k) => KIND_LABELS[k] || k;

const THEORY_FN = 'https://wyzswbklytklzbcmihsh.supabase.co/functions/v1/pastq-theory';
async function theoryAdmin(body) { // main admin only; the token comes from the live-test admin sign-in (live.js)
  if (typeof L === 'undefined' || !L.admin) throw new Error('Sign in as admin first.');
  let res;
  try {
    res = await fetch(THEORY_FN, { method: 'POST', headers: { 'Content-Type': 'application/json', apikey: THEORY_KEY, Authorization: 'Bearer ' + THEORY_KEY, 'x-admin-token': L.admin }, body: JSON.stringify(body) });
  } catch (e) { throw new Error("Can't reach the server. Check your internet connection."); }
  let data = null; try { data = await res.json(); } catch (e) { /* not JSON */ }
  if (!res.ok) { if (res.status === 401) L.admin = null; throw new Error((data && data.error) || 'Server error ' + res.status + '.'); }
  return data || {};
}
const TA = { status: null, drafts: [], busy: false, msg: '', error: '' };

let TDONE = store.get('theoryDone', {}); // ids of questions whose answer the student has opened
const T = {
  state: 'idle',   // idle | loading | ready | error  (the light index of every theory question)
  index: [], error: '', offline: false,
  subject: '', kind: '', types: new Set(), year: '', topic: '',
  rows: {},        // subject -> full rows, loaded when a subject is opened
  list: [], i: 0, shown: false,
  asking: '', askMsg: '',   // id of the question whose answer is being drafted on the server; a note when none could be made
};

// A question with no answer gets one drafted on the server when the student taps "Show answer"; it is saved there for everybody.
async function theoryAsk(q) {
  if (!q || hasAnswer(q) || filled(q.image) || T.asking === q.id) return;
  T.asking = q.id; T.askMsg = '';
  let d = null;
  try {
    const res = await fetch(THEORY_FN, { method: 'POST', headers: { 'Content-Type': 'application/json', apikey: THEORY_KEY, Authorization: 'Bearer ' + THEORY_KEY }, body: JSON.stringify({ action: 'answer', id: q.id }) });
    d = await res.json();
  } catch (e) { d = null; }
  if (d && d.answer) { q.answer = d.answer; q.answer_status = d.answer_status || 'ai_draft'; }
  else T.askMsg = d && d.reason === 'picture' ? '' : "The answer isn't ready yet. Please try again a little later.";
  if (T.asking === q.id) T.asking = '';
  route(true);
}

/* ---------- data ---------- */
async function theoryGet(query) {
  const out = [];
  for (let page = 0; page < 30; page++) {
    const res = await fetch(`${THEORY_URL}?${query}&limit=1000&offset=${page * 1000}`, { headers: { apikey: THEORY_KEY } });
    if (!res.ok) throw new Error('Could not load theory questions (HTTP ' + res.status + ')');
    const rows = await res.json();
    out.push(...rows);
    if (rows.length < 1000) break;
  }
  return out;
}

function theoryLoadIndex() {
  if (T.state === 'loading' || T.state === 'ready') return;
  T.state = 'loading';
  theoryGet('select=id,subject,exam_type,year,kind,topic&order=id.asc')
    .then((rows) => { T.index = rows; T.state = 'ready'; T.offline = false; store.set('theoryIndex', rows); })
    .catch((e) => {
      const cached = store.get('theoryIndex', null);
      if (cached) { T.index = cached; T.state = 'ready'; T.offline = true; } else { T.state = 'error'; T.error = e.message; }
    })
    .finally(() => { if (location.hash.startsWith('#/theory')) route(true); });
}

const numberOf = (q) => { const n = parseInt(q.number, 10); return Number.isFinite(n) ? n : 1e9; };
async function theoryLoadRows(subject) {
  if (T.rows[subject]) return T.rows[subject];
  const cacheKey = 'theory:' + subject;
  let rows;
  try {
    rows = await theoryGet(`subject=eq.${encodeURIComponent(subject)}&select=*&order=year.desc,id.asc`);
    store.set(cacheKey, rows);
  } catch (e) {
    rows = store.get(cacheKey, null);
    if (!rows) throw e;
  }
  rows.sort((a, b) => (b.year || '').localeCompare(a.year || '') || numberOf(a) - numberOf(b) || a.id.localeCompare(b.id));
  T.rows[subject] = rows;
  return rows;
}

const theoryMatches = (r) => (!T.topic || (r.topic || '') === T.topic) && (!T.kind || r.kind === T.kind) && (T.types.size === 0 || T.types.has(r.exam_type)) && (!T.year || r.year === T.year);
const theoryList = () => (T.rows[T.subject] || []).filter(theoryMatches);
const plain = (s) => decodeEntities(String(s || '')).replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim();
const partsOf = (q) => (Array.isArray(q.parts) ? q.parts : []).map((p) => (typeof p === 'string' ? { text: p } : p || {}));
const filled = (s) => String(s || '').trim() !== '';
const hasAnswer = (q) => filled(q.answer) || partsOf(q).some((p) => filled(p.answer));
const metaOf = (q) => [typeLabel(q.exam_type), q.year, q.number ? 'Question ' + q.number : '', kindLabel(q.kind)].filter(Boolean).join(' · ');

/* ---------- screens ---------- */
function theorySetup() {
  theoryLoadIndex();
  const head = bar('Theory & practical', '#/');
  if (T.state === 'idle' || T.state === 'loading') return `${head}<div class="page"><p class="muted">Loading…</p></div>`;
  if (T.state === 'error') {
    return `${head}<div class="page"><div class="note bad">${esc(T.error)}</div>
      <p class="muted">Theory questions need an internet connection the first time you open them.</p>
      <button class="primary" data-act="tRetry">Try again</button></div>`;
  }
  if (!T.index.length) {
    return `${head}<div class="page"><div class="note info">Theory and practical past questions are being added. Please check back soon.</div></div>`;
  }
  const counts = new Map();
  for (const r of T.index) counts.set(r.subject, (counts.get(r.subject) || 0) + 1);
  const subjects = [...counts].sort((a, b) => a[0].localeCompare(b[0]));
  const inSubj = T.subject ? T.index.filter((r) => r.subject === T.subject) : [];
  const kinds = [...new Set(inSubj.map((r) => r.kind))].sort();
  const types = [...new Set(inSubj.map((r) => r.exam_type).filter(Boolean))].sort();
  const years = [...new Set(inSubj.map((r) => r.year).filter(Boolean))].sort().reverse();
  const n = inSubj.filter(theoryMatches).length;
  const tstats = new Map();
  for (const r of inSubj) {
    if (!r.topic) continue;
    const c = tstats.get(r.topic) || { n: 0, tried: 0, right: 0 };
    c.n++; if (TDONE[r.id]) { c.tried++; c.right++; }
    tstats.set(r.topic, c);
  }
  return `${head}<div class="page">
    ${typeof L !== 'undefined' && L.admin ? `<button class="tile" data-act="go" data-to="#/theory/admin"><b>Admin: answers</b><span>Draft and confirm model answers</span></button>` : ''}
    <p class="muted small">Work the question on paper first, then check the answer here. Nothing is marked or saved.${T.offline ? ' You are offline, so this is the list from your last visit.' : ''}</p>
    <h2 style="margin-top:0">Subject</h2>
    <div class="subjlist">${subjects.map(([name, c]) =>
      `<button class="chip" data-act="tSubject" data-v="${esc(name)}" aria-pressed="${T.subject === name}">${esc(name)}<small>${c} question${c === 1 ? '' : 's'}</small></button>`).join('')}</div>
    ${T.subject ? `
      ${topicPicker(T.subject, tstats, T.topic, 'tTopic', 'All topics', inSubj.length, 'reviewed')}
      ${kinds.length > 1 ? `<h2>Paper</h2>${chips([{ v: '', t: 'Any' }, ...kinds.map((k) => ({ v: k, t: kindLabel(k) }))], (v) => T.kind === v, 'tKind')}` : ''}
      ${types.length ? `<h2>Exam type</h2>${chips([{ v: '', t: 'Any' }, ...types.map((t) => ({ v: t, t: typeLabel(t) }))], (v) => (v === '' ? T.types.size === 0 : T.types.has(v)), 'tType')}` : ''}
      ${years.length ? `<h2>Year</h2><select data-change="tYear" aria-label="Year"><option value="">Any year</option>${years.map((y) => `<option value="${esc(y)}"${T.year === y ? ' selected' : ''}>${esc(y)}</option>`).join('')}</select>` : ''}` : ''}
  </div>
  <div class="footer"><p class="muted small">${T.subject ? `${n} question${n === 1 ? '' : 's'} match` : 'Pick a subject to start'}</p>
    <button class="primary full" data-act="tStart"${n ? '' : ' disabled'}>Show questions</button></div>`;
}

function theoryListView() {
  if (!T.list.length) return `${bar('Theory & practical', '#/theory')}<div class="page"><p>No questions to show. Go back and pick a subject.</p></div>`;
  return `${bar(T.subject, '#/theory')}<div class="page">
    <p class="muted small">${T.list.length} question${T.list.length === 1 ? '' : 's'}. Tap one to open it.</p>
    ${T.list.map((q, i) => {
      const text = plain(q.question) || plain((partsOf(q)[0] || {}).text);
      return `<button class="tile" data-act="tOpen" data-v="${i}"><b>${esc(metaOf(q))}</b><span>${esc(text.length > 120 ? text.slice(0, 120) + '…' : text)}</span></button>`;
    }).join('')}</div>`;
}

function theoryQuestionView() {
  if (!T.list.length) return theoryListView();
  const q = T.list[T.i];
  const parts = partsOf(q);
  const imgs = String(q.image || '').split('\n').map((s) => s.trim()).filter((u) => /^https:\/\//.test(u));
  const answered = hasAnswer(q);
  const partHtml = parts.map((p) => `<div class="card">
      <p style="margin:0 0 .4rem"><b>${esc(p.label ? '(' + p.label + ') ' : '')}</b>${rich(p.text)}${p.marks ? ` <span class="muted small">[${esc(p.marks)} mark${Number(p.marks) === 1 ? '' : 's'}]</span>` : ''}</p>
      ${T.shown && filled(p.answer) ? `<div class="note good"><b>Answer</b><br>${rich(p.answer)}</div>` : ''}</div>`).join('');
  const specs = filled(q.specimens) ? `<div class="note info"><b>List of specimens</b><br><span class="muted small">Your school sets these out for the practical and labels them A, B, C… If you practise alone, picture each one.</span><div style="margin-top:.4rem">${rich(q.specimens)}</div></div>` : '';
  const ansImgs = T.shown ? String(q.answer_image || '').split('\n').map((s) => s.trim()).filter((u) => /^https:\/\//.test(u))
    .map((u) => `<img class="qimg" src="${esc(u)}" alt="Figure from the marking scheme" loading="lazy" referrerpolicy="no-referrer">`).join('') : '';
  const draft = q.answer_status === 'ai_draft' ? `<div class="note warn small">AI-drafted answer, not yet checked by a teacher. Compare it with your textbook or teacher.</div>` : '';
  const overall = T.shown && filled(q.answer) ? `${draft}<div class="note ${q.answer_status === 'ai_draft' ? 'info' : 'good'}"><b>${parts.length ? 'Model answer' : 'Answer'}</b><br>${rich(q.answer)}</div>` : '';
  const none = T.shown && !answered ? (T.asking === q.id ? `<div class="note info">Preparing an answer… this can take a few seconds.</div>`
    : `<div class="note warn">${esc(T.askMsg || 'No model answer has been added for this question yet.')}</div>`) : '';
  const link = /^https:\/\//.test(q.source_url || '') ? `<a href="${esc(q.source_url)}" target="_blank" rel="noopener noreferrer">${esc(q.source || q.source_url)}</a>` : esc(q.source || '');
  const last = T.i === T.list.length - 1;
  return `${bar(T.subject, '#/theory/list')}<div class="page">
    <div class="qmeta"><span>${T.i + 1} of ${T.list.length}</span><span>${esc(metaOf(q))}</span></div>
    ${q.topic ? `<p class="muted small" style="margin:.1rem 0 .4rem">Topic: ${esc(q.topic)}</p>` : ''}
    ${specs}
    ${filled(q.question) ? `<div class="qtext">${rich(q.question)}</div>` : ''}
    ${imgs.map((u) => `<img class="qimg" src="${esc(u)}" alt="Diagram for this question" loading="lazy" referrerpolicy="no-referrer">`).join('')}
    ${partHtml}${overall}${ansImgs}${none}
    ${link ? `<p class="muted small">Source: ${link}</p>` : ''}
  </div>
  <div class="footer">
    <button class="${T.shown ? '' : 'primary '}full" data-act="tReveal">${T.shown ? 'Hide answer' : 'Show answer'}</button>
    <div class="row">
      <button class="grow" data-act="tPrev"${T.i === 0 ? ' disabled' : ''}>Previous</button>
      <button class="grow" data-act="tNext"${last ? ' disabled' : ''}>Next</button>
    </div></div>`;
}

function theoryAdminView() {
  const head = bar('Theory answers (admin)', '#/theory');
  if (typeof L === 'undefined' || !L.admin) {
    return `${head}<div class="page"><p>Sign in as admin to draft and confirm answers.</p><button class="primary full" data-act="go" data-to="#/live/admin">Go to admin sign-in</button></div>`;
  }
  if (!TA.status && !TA.busy) { TA.busy = true; theoryAdmin({ action: 'status' }).then((r) => { TA.status = r; }).catch((e) => { TA.error = e.message; }).finally(() => { TA.busy = false; route(true); }); }
  const st = TA.status;
  const cards = TA.drafts.map((d, i) => `<div class="card">
      <p class="muted small" style="margin:0">${esc(metaOf({ ...d, exam_type: d.exam_type }))} · ${esc(d.subject)}${d.review_status === 'unsure' ? ' · <b>AI unsure</b>' : ''}</p>
      <div class="qtext" style="font-size:1rem">${rich(d.question)}</div>
      <textarea class="text" rows="8" data-tdraft="${i}" style="width:100%">${esc(d.answer)}</textarea>
      <div class="row" style="margin-top:.5rem"><button class="primary grow" data-act="tConfirm" data-v="${i}">Confirm</button><button class="grow" data-act="tDiscard" data-v="${i}">Discard</button></div></div>`).join('');
  return `${head}<div class="page">
    ${TA.error ? `<div class="note bad">${esc(TA.error)}</div>` : ''}${TA.msg ? `<div class="note info">${esc(TA.msg)}</div>` : ''}
    ${st ? `<div class="card"><b>${st.total}</b> questions · <b>${st.no_answer}</b> without answer · <b>${st.ai_draft}</b> AI drafts to review · <b>${st.confirmed}</b> confirmed
      <p class="muted small" style="margin:.4rem 0 0">${st.skipped_with_picture} with a picture are skipped (the AI cannot see pictures). AI calls today: ${st.ai_calls_today}/${st.ai_daily_limit}.</p></div>` : '<p class="muted">Loading…</p>'}
    <button class="primary full" data-act="tDraft"${TA.busy ? ' disabled' : ''}>${TA.busy ? 'Working…' : 'Draft 5 answers with AI'}</button>
    <button class="full" style="margin-top:.5rem" data-act="tLoadDrafts"${TA.busy ? ' disabled' : ''}>Review drafts</button>
    <p class="muted small">Drafts show a warning to students until you confirm them. Check each answer against the marking scheme or your textbook.</p>
    ${cards}</div>`;
}

/* ---------- routing and events (hooked from app.js) ---------- */
function theoryRoute(h) {
  switch (h) {
    case '#/theory': return theorySetup();
    case '#/theory/list': return theoryListView();
    case '#/theory/q': return theoryQuestionView();
    case '#/theory/admin': return theoryAdminView();
    default: return null;
  }
}

const THEORY_ACTIONS = {
  tRetry: () => { T.state = 'idle'; route(true); },
  tSubject: (el) => { TQ = ''; Object.assign(T, { subject: el.dataset.v, kind: '', types: new Set(), year: '', topic: '' }); route(true); },
  tTopic: (el) => { T.topic = el.dataset.v; route(true); },
  tKind: (el) => { T.kind = el.dataset.v; route(true); },
  tType: (el) => { const v = el.dataset.v; if (v === '') T.types.clear(); else toggle(T.types, v); route(true); },
  tStart: (el) => {
    el.disabled = true; el.textContent = 'Loading…';
    theoryLoadRows(T.subject)
      .then(() => { T.list = theoryList(); T.i = 0; T.shown = false; go('#/theory/list'); })
      .catch((e) => { alert(e.message + '\nCheck your internet connection and try again.'); route(true); });
  },
  tOpen: (el) => { T.i = Number(el.dataset.v); T.shown = false; T.askMsg = ''; go('#/theory/q'); },
  tPrev: () => { T.i = Math.max(0, T.i - 1); T.shown = false; T.askMsg = ''; route(); },
  tNext: () => { T.i = Math.min(T.list.length - 1, T.i + 1); T.shown = false; T.askMsg = ''; route(); },
  tReveal: () => { T.shown = !T.shown; if (T.shown) { TDONE[T.list[T.i].id] = 1; store.set('theoryDone', TDONE); theoryAsk(T.list[T.i]); } T.askMsg = T.shown ? T.askMsg : ''; route(true); },
  tDraft: async () => {
    TA.busy = true; TA.error = ''; TA.msg = ''; route(true);
    try {
      const r = await theoryAdmin({ action: 'draft', limit: 5 });
      TA.msg = `Drafted ${r.drafted} answer${r.drafted === 1 ? '' : 's'}${r.unsure ? ` (${r.unsure} the AI was unsure about)` : ''}.${r.errors && r.errors.length ? ' Problems: ' + r.errors.join('; ') : ''}`;
      TA.status = await theoryAdmin({ action: 'status' });
    } catch (e) { TA.error = e.message; }
    TA.busy = false; route(true);
  },
  tLoadDrafts: async () => {
    TA.busy = true; TA.error = ''; TA.msg = ''; route(true);
    try { TA.drafts = (await theoryAdmin({ action: 'drafts' })).drafts || []; if (!TA.drafts.length) TA.msg = 'No drafts waiting for review.'; } catch (e) { TA.error = e.message; }
    TA.busy = false; route(true);
  },
  tConfirm: async (el) => {
    const i = Number(el.dataset.v), d = TA.drafts[i]; if (!d) return;
    const box = document.querySelector(`[data-tdraft="${i}"]`);
    try { await theoryAdmin({ action: 'confirm', id: d.id, answer: box ? box.value : undefined }); TA.drafts.splice(i, 1); TA.status = null; TA.error = ''; } catch (e) { TA.error = e.message; }
    route(true);
  },
  tDiscard: async (el) => {
    const i = Number(el.dataset.v), d = TA.drafts[i]; if (!d) return;
    if (!confirm('Discard this AI draft?')) return;
    try { await theoryAdmin({ action: 'discard', id: d.id }); TA.drafts.splice(i, 1); TA.status = null; TA.error = ''; } catch (e) { TA.error = e.message; }
    route(true);
  },
};

document.addEventListener('change', (ev) => {
  const el = ev.target;
  if (el.dataset && el.dataset.change === 'tYear') { T.year = el.value; route(true); }
});
