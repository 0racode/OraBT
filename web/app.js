'use strict';
/* PastQ CBT, web version. Practice mode, CBT exam mode, results and review. Works offline once opened. */

const ENGLISH = 'English Language';
const TYPE_LABELS = {
  'utme': 'UTME', 'wassce': 'WASSCE', 'post-utme': 'Post-UTME', 'post-utme-aaua': 'Post-UTME (AAUA)',
  'model': 'Model', 'neco': 'NECO', 'practice': 'Practice',
};
const typeLabel = (t) => TYPE_LABELS[t] || t;

/* ---------- storage (never throws) ---------- */
const store = {
  get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode or full */ } },
  del(k) { try { localStorage.removeItem(k); } catch (e) { /* ignore */ } },
};

/* ---------- question text (HTML-ish, kept safe) ---------- */
const NAMED = {
  nbsp: ' ', amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", ndash: '–', mdash: '—', hellip: '…',
  lsquo: '‘', rsquo: '’', ldquo: '“', rdquo: '”', times: '×', divide: '÷', plusmn: '±', deg: '°',
  frac12: '½', frac14: '¼', frac34: '¾', le: '≤', ge: '≥', ne: '≠', asymp: '≈', infin: '∞', pi: 'π',
  theta: 'θ', alpha: 'α', beta: 'β', gamma: 'γ', delta: 'δ', lambda: 'λ', mu: 'μ', sigma: 'σ',
  omega: 'ω', Omega: 'Ω', micro: 'µ', sup2: '²', sup3: '³', sup1: '¹', middot: '·', bull: '•',
  rarr: '→', larr: '←', copy: '©', cent: '¢', pound: '£', euro: '€', laquo: '«', raquo: '»',
  sect: '§', para: '¶', radic: '√', sum: '∑', minus: '−', prime: '′', Prime: '″',
  eacute: 'é', egrave: 'è', agrave: 'à', ocirc: 'ô', uuml: 'ü', ouml: 'ö',
};
const ENTITY = /&(#[xX][0-9a-fA-F]+|#[0-9]+|[A-Za-z][A-Za-z0-9]*);/g;
const codePoint = (n) => (n === 160 ? ' ' : n >= 1 && n <= 0x10ffff && !(n >= 0xd800 && n <= 0xdfff) ? String.fromCodePoint(n) : '');
function decodeEntities(input) {
  let s = input;
  for (let i = 0; i < 3; i++) { // repeats so double-encoded text also comes out right
    const next = s.replace(ENTITY, (m, b) => {
      if (b[0] === '#') {
        const n = b[1] === 'x' || b[1] === 'X' ? parseInt(b.slice(2), 16) : parseInt(b.slice(1), 10);
        return Number.isFinite(n) ? codePoint(n) : m;
      }
      return NAMED[b] !== undefined ? NAMED[b] : m;
    });
    if (next === s) return s;
    s = next;
  }
  return s;
}
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const KEEP = new Set(['b', 'strong', 'i', 'em', 'u', 'sub', 'sup']);
const DROP = new Set(['span', 'div', 'font', 'a', 'ul', 'ol', 'li', 'table', 'tr', 'td', 'th', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'center', 'o:p', 'img']);
/** Only b/i/u/sub/sup/br are ever output as markup; everything else is escaped text, so bank text can't inject HTML. */
function richText(src) {
  const re = /<\/?\s*([A-Za-z][A-Za-z0-9:]*)\b[^>]*>/g;
  let out = '', pos = 0, m;
  while ((m = re.exec(src))) {
    const name = m[1].toLowerCase();
    const known = KEEP.has(name) || name === 'br' || name === 'p' || DROP.has(name);
    if (!known) continue;
    out += esc(src.slice(pos, m.index));
    pos = re.lastIndex;
    const closing = m[0][1] === '/';
    if (KEEP.has(name)) out += closing ? `</${name}>` : `<${name}>`;
    else if (name === 'br' || (name === 'p' && closing)) out += '<br>';
  }
  out += esc(src.slice(pos));
  return out.replace(/\n/g, '<br>');
}
/** Maths written as \( ... \) or \[ ... \] is drawn with the bundled KaTeX (works offline). A single $ is money, never maths. */
function mathHtml(tex, display) {
  const t = tex.replace(/\u00a0/g, ' ').trim();
  try {
    if (window.katex) return window.katex.renderToString(t, { displayMode: display, throwOnError: false, trust: false, strict: 'ignore', output: 'htmlAndMathml' });
  } catch (e) { /* fall through to plain text */ }
  return `<code>${esc(t)}</code>`;
}
function rich(input) {
  const src = decodeEntities(String(input == null ? '' : input).trim());
  const re = /\\\(([\s\S]+?)\\\)|\\\[([\s\S]+?)\\\]/g;
  let out = '', pos = 0, m;
  while ((m = re.exec(src))) {
    out += richText(src.slice(pos, m.index));
    out += m[1] !== undefined ? mathHtml(m[1], false) : mathHtml(m[2], true);
    pos = re.lastIndex;
  }
  return out + richText(src.slice(pos));
}
/* ---------- "Explain this answer" (same server explanation the Android app uses) ---------- */
const EXPLAIN_URL = 'https://wyzswbklytklzbcmihsh.supabase.co/functions/v1/explain-question';
const EXPLAIN_KEY = 'sb_publishable_E21JIx3tbNTX9K3bhR6Ieg_fZRL1xqj'; // public, same key as the apps
const EXPL = store.get('explain', {});   // question id -> reply; kept so a saved explanation also opens offline
const EXPL_BUSY = new Set();
const EXPL_ERR = {};
const explainSource = (r) => (r.source === 'bank' ? 'Explanation from the question bank.' : 'AI tutor explanation. Double-check important points with your teacher.');
function explainInner(id) {
  const r = EXPL[id];
  if (r) {
    const sug = r.ai_answer ? ` (it suggests ${esc(String(r.ai_answer).toUpperCase())})` : '';
    return `${r.agrees === false ? `<div class="note warn"><b>Heads up:</b> the AI check couldn't confirm the listed answer${sug}. This question is flagged for review, so treat it with care.</div>` : ''}
      <div class="note info"><b>Explanation</b><br>${rich(r.explanation)}<br><span class="muted small">${explainSource(r)}</span></div>`;
  }
  if (EXPL_BUSY.has(id)) return '<p class="muted small" role="status">Thinking…</p>';
  return `${EXPL_ERR[id] ? `<p class="note bad small">${esc(EXPL_ERR[id])}</p>` : ''}
    <button data-act="explain" data-v="${esc(id)}">${EXPL_ERR[id] ? 'Try again' : 'Explain this answer'}</button>`;
}
/** Explanation for one question: the one saved with it when it is long enough, otherwise an "Explain this answer" button. */
function explainBox(id, solution) {
  const sol = String(solution || '').trim();
  const own = sol ? `<div class="note info"><b>Explanation</b><br>${rich(sol)}</div>` : '';
  if (sol.length >= 20 || !id || !/^[a-z]+-?\d+$/.test(String(id))) return own;
  return `${own}<div class="explain" data-qid="${esc(id)}">${explainInner(id)}</div>`;
}
function paintExplain(id) { // refresh only the explanation box, so the page, scroll position and timers stay as they are
  document.querySelectorAll('.explain').forEach((n) => { if (n.dataset.qid === id) n.innerHTML = explainInner(id); });
}
async function loadExplanation(id) {
  if (EXPL[id] || EXPL_BUSY.has(id)) return;
  EXPL_BUSY.add(id); delete EXPL_ERR[id]; paintExplain(id);
  try {
    const res = await fetch(EXPLAIN_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', apikey: EXPLAIN_KEY, Authorization: 'Bearer ' + EXPLAIN_KEY },
      body: JSON.stringify({ id }),
    });
    let body = {};
    try { body = await res.json(); } catch (e) { /* not JSON */ }
    if (res.ok && body && String(body.explanation || '').trim()) {
      EXPL[id] = body;
      const keys = Object.keys(EXPL);
      if (keys.length > 300) delete EXPL[keys[0]]; // keep the saved copy small
      store.set('explain', EXPL);
    } else {
      EXPL_ERR[id] = (body && body.error) || 'No explanation available for this question.';
    }
  } catch (e) {
    EXPL_ERR[id] = navigator.onLine === false ? "You're offline. Connect to the internet to get an explanation." : 'Could not get an explanation. Check your connection and try again.';
  }
  EXPL_BUSY.delete(id); paintExplain(id);
}
/** Picture links (one per line) saved with a question. Only https links are used. */
function picsHtml(q) {
  return String((q && q.image) || '').split('\n').map((u) => u.trim()).filter((u) => /^https:\/\//.test(u))
    .map((u) => `<img class="qimg" src="${esc(u)}" alt="Picture for this question" loading="lazy" referrerpolicy="no-referrer">`).join('');
}

/* ---------- data ---------- */
let DATA = [];
let DATA_READY = false; // true once the question bank is loaded (the sign-in page can open before that)
const BY_ID = new Map();
let SUBJECTS = []; // [{name, count}]

/* ---------- topics and progress (topic-by-topic study) ---------- */
const TOPICS_URL = 'https://wyzswbklytklzbcmihsh.supabase.co/rest/v1/pastq_topics?select=subject,topic,sort&order=subject,sort';
const TOPICS_KEY = 'sb_publishable_E21JIx3tbNTX9K3bhR6Ieg_fZRL1xqj'; // public, read-only (same key as the apps)
let TOPIC_ORDER = store.get('topicOrder', {}); // subject -> topic names in syllabus order
let BOOK = store.get('qbook', {});             // question id -> 1 when saved for revision
let PROG = store.get('qprog', {});             // question id -> 1 (last answer right) or 0 (last answer wrong)
function loadTopicOrder() {
  fetch(TOPICS_URL, { headers: { apikey: TOPICS_KEY } })
    .then((r) => (r.ok ? r.json() : Promise.reject(new Error('topics'))))
    .then((rows) => {
      const m = {};
      for (const r of rows) { if (!m[r.subject]) m[r.subject] = []; m[r.subject].push(r.topic); }
      TOPIC_ORDER = m; store.set('topicOrder', m);
      if (/^#\/(practice|theory)/.test(location.hash)) route(true);
    }).catch(() => { /* keep the saved order, or alphabetical */ });
}
/** Topics that have questions, in syllabus order ('Other' last). present = Set of topic names. */
function orderedTopics(subject, present) {
  const out = (TOPIC_ORDER[subject] || []).filter((t) => present.has(t));
  for (const t of [...present].sort()) if (t !== 'Other' && !out.includes(t)) out.push(t);
  if (present.has('Other')) out.push('Other');
  return out;
}
const topicOf = (q) => q.topic || '';
/** Per-topic numbers for one subject: {n, tried, right}. Empty map when the subject has no topic list. */
function topicStats(subject) {
  const m = new Map();
  for (const q of DATA) {
    if (q.subject !== subject || !q.topic) continue;
    const c = m.get(q.topic) || { n: 0, tried: 0, right: 0 };
    c.n++;
    if (PROG[q.id] !== undefined) { c.tried++; if (PROG[q.id] === 1) c.right++; }
    m.set(q.topic, c);
  }
  return m;
}
function recordAnswer(q, right) {
  PROG[q.id] = right ? 1 : 0;
  store.set('qprog', PROG);
}
const toggleBook = (id) => { if (BOOK[id]) delete BOOK[id]; else BOOK[id] = 1; store.set('qbook', BOOK); };
/** Revision lists: questions whose last answer was wrong, or that the student saved. */
const revList = (kind) => DATA.filter((q) => (kind === 'saved' ? BOOK[q.id] : PROG[q.id] === 0));
function revisionPage() {
  const w = revList('wrong').length, s = revList('saved').length;
  return `${bar('Revision', '#/')}<div class="page">
    <p class="muted">Go over the questions you got wrong or saved while practising. Saving is done with the star button under a question.</p>
    <button class="tile" data-act="rvStart" data-v="wrong"${w ? '' : ' disabled'}><b>Questions I got wrong</b><span>${w ? `${w} to go over (a right answer takes a question off this list)` : 'Nothing here yet. Wrong answers in practice appear here.'}</span></button>
    <button class="tile" data-act="rvStart" data-v="saved"${s ? '' : ' disabled'}><b>Saved questions</b><span>${s ? `${s} saved` : 'Nothing saved yet'}</span></button></div>`;
}
const SHOW_LABELS = { all: 'All', new: 'Not tried yet', missed: 'Got it wrong' };
/** The topic list shown in practice and in the theory screen: name, size, progress bar. */
function topicPicker(subject, stats, current, act, allLabel, allCount, progressWord) {
  const names = orderedTopics(subject, new Set(stats.keys()));
  if (!names.length) return '';
  const row = (v, title, c) => {
    const pctDone = c && c.n ? Math.round((c.right / c.n) * 100) : 0;
    const sub = c ? `${c.n} question${c.n === 1 ? '' : 's'}${c.tried ? ` · ${progressWord === 'reviewed' ? `${c.right} reviewed` : `${c.right}/${c.tried} right`}` : ''}` : `${allCount} question${allCount === 1 ? '' : 's'}`;
    return `<button class="topic" data-act="${act}" data-v="${esc(v)}" aria-pressed="${current === v}"><b>${esc(title)}</b><span>${esc(sub)}</span>${c ? `<i class="tbar"><i style="width:${pctDone}%"></i></i>` : ''}</button>`;
  };
  const path = act === 'tTopic' ? '#/theory' : '#/practice';
  const search = names.length > 6 ? `<input class="text" type="search" data-tsearch placeholder="Search ${names.length} topics" value="${esc(TQ)}" aria-label="Search topics" autocomplete="off">` : '';
  const link = current ? `<button class="ghost small" data-act="copyTopicLink" data-path="${path}" data-subject="${esc(subject)}" data-v="${esc(current)}">Copy link to this topic</button>` : '';
  return `<h2>Topic</h2>${search}<div class="topics">${row('', allLabel, null)}${names.map((t) => row(t, t, stats.get(t))).join('')}<p class="muted small" id="tnone" hidden>No topic matches your search.</p></div>${link}`;
}
let TQ = ''; // topic search text
const slug = (s) => String(s || '').toLowerCase().replace(/&/g, 'and').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
/** Hide topics that do not match the search box (done in place so typing keeps its focus). */
function applyTopicSearch() {
  const words = TQ.toLowerCase().split(/\s+/).filter(Boolean);
  let shown = 0;
  document.querySelectorAll('.topics .topic').forEach((b) => {
    if (!b.dataset.v) return; // the "All topics" row stays
    const hit = words.every((w) => b.dataset.v.toLowerCase().includes(w));
    b.hidden = !hit; if (hit) shown++;
  });
  const none = document.getElementById('tnone');
  if (none) none.hidden = shown > 0 || !words.length;
}
/** #/practice?subject=biology&topic=basic-ecological-concepts (and #/theory?...) opens that topic directly. */
function applyDeepLink(h) {
  const i = h.indexOf('?');
  if (i < 0 || !/^#\/(practice|theory)\?/.test(h)) return h;
  const path = h.slice(0, i), qp = new URLSearchParams(h.slice(i + 1));
  const subj = SUBJECTS.find((x) => slug(x.name) === slug(qp.get('subject')));
  if (subj) {
    const topic = [...topicStats(subj.name).keys()].find((t) => slug(t) === slug(qp.get('topic'))) || '';
    if (path === '#/practice') Object.assign(S.practice, { subject: subj.name, rev: '', types: new Set(), year: '', topic, show: 'all' });
    else if (typeof T !== 'undefined') Object.assign(T, { subject: subj.name, kind: '', types: new Set(), year: '', topic });
    TQ = '';
  }
  history.replaceState(null, '', location.pathname + location.search + path);
  return path;
}

async function loadData() {
  const res = await fetch('questions.json');
  if (!res.ok) throw new Error('Could not load the question bank (HTTP ' + res.status + ')');
  DATA = await res.json();
  const counts = new Map();
  for (const q of DATA) {
    if (q.type === 'posr-utme-aaua') q.type = 'post-utme-aaua'; // typo in the source data
    BY_ID.set(q.id, q);
    counts.set(q.subject, (counts.get(q.subject) || 0) + 1);
  }
  SUBJECTS = [...counts].map(([name, count]) => ({ name, count })).sort((a, b) => a.name.localeCompare(b.name));
  loadTopicOrder();
  DATA_READY = true;
}
const subjectQs = (subject, types) => DATA.filter((q) => q.subject === subject && (!types || types.size === 0 || types.has(q.type)));
const typesFor = (subject) => [...new Set(DATA.filter((q) => q.subject === subject && q.type).map((q) => q.type))].sort();
const yearsFor = (subject) => [...new Set(DATA.filter((q) => q.subject === subject && q.year).map((q) => q.year))].sort().reverse();
function shuffle(a) {
  a = a.slice();
  for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}
const optionsOf = (q) => ['a', 'b', 'c', 'd', 'e'].filter((l) => String(q[l] || '').trim() !== '');
const isRight = (q, picked) => picked && picked === String(q.answer || '').trim().toLowerCase()[0];

/* ---------- state ---------- */
const S = {
  practice: { subject: '', rev: '', types: new Set(), year: '', topic: '', show: 'all', list: [], i: 0, picked: {} },
  setup: { utme: true, chosen: new Set(), per: 20, types: new Set(), h: 2, m: 0 },
  exam: store.get('exam', null), // in-progress exam, survives a page refresh
  outcome: null,
  review: [],
  reviewFilter: 'all',
  showGrid: false,
};
let tick = null;
const $app = document.getElementById('app');

/* ---------- helpers ---------- */
const fmtTime = (secs) => {
  const s = Math.max(0, Math.round(secs));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  const p = (n) => String(n).padStart(2, '0');
  return h > 0 ? `${h}:${p(m)}:${p(r)}` : `${p(m)}:${p(r)}`;
};
const go = (hash) => { if (location.hash === hash) route(); else location.hash = hash; };
const pct = (a, b) => (b ? Math.round((a / b) * 100) : 0);
function bar(title, back) {
  return `<header class="bar">${back ? `<button class="ghost" data-act="go" data-to="${back}" aria-label="Back">← Back</button>` : ''}<h1>${esc(title)}</h1></header>`;
}
function chips(items, selected, act) {
  return `<div class="chips">${items.map((it) =>
    `<button class="chip" data-act="${act}" data-v="${esc(it.v)}" aria-pressed="${selected(it.v)}"${it.disabled ? ' disabled' : ''}>${esc(it.t)}</button>`).join('')}</div>`;
}
function modal(html) {
  closeModal();
  const bg = document.createElement('div');
  bg.className = 'modal-bg'; bg.id = 'modal';
  bg.innerHTML = `<div class="modal" role="dialog" aria-modal="true">${html}</div>`;
  bg.addEventListener('click', (e) => { if (e.target === bg) closeModal(); });
  document.body.appendChild(bg);
}
const closeModal = () => { const m = document.getElementById('modal'); if (m) m.remove(); };

/* ---------- screens ---------- */
function isIosBrowser() {
  const ua = navigator.userAgent || '';
  const ios = /iPhone|iPad|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  const standalone = window.navigator.standalone === true || matchMedia('(display-mode: standalone)').matches;
  return ios && !standalone;
}

function home() {
  const results = store.get('results', []);
  const e = S.exam;
  const resume = e ? `<button class="tile resume" data-act="go" data-to="#/exam/run"><b>Resume your exam</b><span>${esc(e.title)} · ${e.qs.length} questions · ${Object.keys(e.answers).length} answered</span></button>` : '';
  const tip = isIosBrowser() && !store.get('hideTip', false)
    ? `<div class="note info small">To keep this app on your iPhone: tap <b>Share</b> in Safari, then <b>Add to Home Screen</b>. <button class="ghost" data-act="hideTip">Got it</button></div>` : '';
  return `<div class="page">
    <h1>PastQ CBT</h1>
    <p class="muted small" style="margin:.2rem 0 .6rem">${typeof PQAuth !== 'undefined' && PQAuth.signedIn() ? `Signed in as <b>${esc(PQAuth.name())}</b> <button class="ghost small" data-act="authOut">Sign out</button>` : ''}</p>
    <p class="muted">UTME, WASSCE &amp; Post-UTME past questions. ${DATA.length.toLocaleString()} questions in ${SUBJECTS.length} subjects, available offline.</p>
    ${tip}${resume}
    <button class="tile" data-act="go" data-to="#/practice"><b>Practice</b><span>Pick a subject and get instant feedback</span></button>
    <button class="tile" data-act="go" data-to="#/theory"><b>Theory &amp; practical</b><span>Past theory papers to work on paper, then check the answer</span></button>
    <button class="tile" data-act="go" data-to="#/exam"><b>CBT exam</b><span>Timed exam like the real UTME</span></button>
    <button class="tile" data-act="go" data-to="#/live"><b>Live test</b><span>${typeof L !== 'undefined' && L.cfg ? 'You are in "' + esc(L.cfg.title) + '". Tap to continue' : 'Join your teacher\'s test with a code'}</span></button>
    <button class="tile" data-act="go" data-to="#/revision"><b>Revision</b><span>${revList('wrong').length} got wrong · ${revList('saved').length} saved</span></button>
    <button class="tile" data-act="go" data-to="#/results"><b>Past results</b><span>${results.length ? results.length + ' saved on this phone' : 'Nothing yet'}</span></button>
    <p class="muted small" style="margin-top:1.5rem">Questions come from MySchool, Nigerianscholar (Ulearngo), ALOC, ExamWiseNG and NAIJAPREP, used with permission or open licence. Free, no ads.</p>
  </div>`;
}

/* ----- practice ----- */
function practiceSetup() {
  const p = S.practice;
  const types = p.subject ? typesFor(p.subject) : [];
  const years = p.subject ? yearsFor(p.subject) : [];
  const n = p.subject ? practiceList().length : 0;
  const stats = p.subject ? topicStats(p.subject) : new Map();
  const total = p.subject ? (SUBJECTS.find((x) => x.name === p.subject) || { count: 0 }).count : 0;
  return `${bar('Practice', '#/')}<div class="page">
    <h2 style="margin-top:0">Subject</h2>
    <div class="subjlist">${SUBJECTS.map((s) =>
      `<button class="chip" data-act="pSubject" data-v="${esc(s.name)}" aria-pressed="${p.subject === s.name}">${esc(s.name)}<small>${s.count} questions</small></button>`).join('')}</div>
    ${p.subject ? topicPicker(p.subject, stats, p.topic, 'pTopic', 'All topics', total, 'right') : ''}
    ${p.subject && stats.size ? `<h2>Show</h2>${chips(Object.entries(SHOW_LABELS).map(([v, t]) => ({ v, t })), (v) => p.show === v, 'pShow')}` : ''}
    ${p.subject ? `<h2>Exam type</h2>
      ${chips([{ v: '', t: 'Any' }, ...types.map((t) => ({ v: t, t: typeLabel(t) }))], (v) => (v === '' ? p.types.size === 0 : p.types.has(v)), 'pType')}
      <h2>Year</h2>
      <select data-change="pYear" aria-label="Year"><option value="">Any year</option>${years.map((y) => `<option value="${esc(y)}"${p.year === y ? ' selected' : ''}>${esc(y)}</option>`).join('')}</select>` : ''}
  </div>
  <div class="footer"><p class="muted small">${p.subject ? `${n} question${n === 1 ? '' : 's'} match` : 'Pick a subject to start'}</p>
    <button class="primary full" data-act="pStart"${n ? '' : ' disabled'}>Start practice</button></div>`;
}
const practiceList = () => {
  const p = S.practice;
  if (p.rev) return revList(p.rev);
  return subjectQs(p.subject, p.types)
    .filter((q) => !p.year || q.year === p.year)
    .filter((q) => !p.topic || topicOf(q) === p.topic)
    .filter((q) => p.show === 'new' ? PROG[q.id] === undefined : p.show === 'missed' ? PROG[q.id] === 0 : true);
};
function practiceRun() {
  const p = S.practice;
  if (!p.list.length) return `${bar('Practice', '#/practice')}<div class="page"><p>No questions yet. Go back and pick a subject.</p></div>`;
  const q = p.list[p.i];
  const picked = p.picked[p.i];
  const last = p.i === p.list.length - 1;
  const right = String(q.answer || '').trim().toLowerCase()[0];
  const opts = optionsOf(q).map((l) => {
    let cls = '';
    if (picked) cls = l === right ? 'right' : l === picked ? 'wrong' : '';
    return `<button class="opt ${cls}" data-act="pPick" data-v="${l}"${picked ? ' disabled' : ''}><span class="l">${l.toUpperCase()}</span><span>${rich(q[l])}</span></button>`;
  }).join('');
  const feedback = picked
    ? `<div class="note ${picked === right ? 'good' : 'bad'}">${picked === right ? 'Correct!' : `Wrong. The answer is ${right ? right.toUpperCase() : '?'}.`}</div>
       ${explainBox(q.id, q.solution)}` : '';
  return `${p.rev ? bar(p.rev === 'saved' ? 'Saved questions' : 'Got wrong', '#/revision') : bar(S.practice.subject, '#/practice')}<div class="page">
    <div class="progress"><i style="width:${pct(p.i + 1, p.list.length)}%"></i></div>
    <div class="qmeta"><span>Question ${p.i + 1} of ${p.list.length}${p.rev ? ' · ' + esc(q.subject) : ''}</span><span>${[typeLabel(q.type), q.year].filter(Boolean).join(' · ')}</span></div>
    ${q.topic ? `<p class="muted small" style="margin:.1rem 0 .4rem">Topic: ${esc(q.topic)}</p>` : ''}
    ${q.section && q.section.trim() ? `<div class="section">${rich(q.section)}</div>` : ''}
    <div class="qtext">${rich(q.question)}</div>${picsHtml(q)}${opts}${feedback}
    <p><button class="ghost small" data-act="pBook" aria-pressed="${BOOK[q.id] ? 'true' : 'false'}">${BOOK[q.id] ? '★ Saved for revision' : '☆ Save for revision'}</button></p>
  </div>
  <div class="footer"><div class="row">
    <button class="grow" data-act="pPrev"${p.i === 0 ? ' disabled' : ''}>Previous</button>
    ${last ? `<button class="primary grow" data-act="pFinish">Finish</button>` : `<button class="primary grow" data-act="pNext">Next</button>`}
  </div></div>`;
}
function nextTopicName() {
  const p = S.practice;
  if (!p.topic) return '';
  const names = orderedTopics(p.subject, new Set(topicStats(p.subject).keys()));
  const i = names.indexOf(p.topic);
  return i >= 0 && i < names.length - 1 ? names[i + 1] : '';
}
const nextTopicButton = () => { const t = nextTopicName(); return t ? `<button class="primary full" data-act="pNextTopic" data-v="${esc(t)}">Next topic: ${esc(t)}</button>` : ''; };
function practiceDone() {
  const p = S.practice;
  const answered = Object.keys(p.picked).length;
  const correct = Object.entries(p.picked).filter(([i, l]) => isRight(p.list[i], l)).length;
  return `${bar('Practice finished', '#/practice')}<div class="page"><div class="card score">
    <div class="big">${correct} / ${answered}</div><p class="muted">correct out of ${answered} answered (${p.list.length} questions in this set)</p>
    <p>${pct(correct, answered)}%</p></div>
    ${nextTopicButton()}
    <button class="${nextTopicName() ? '' : 'primary '}full" data-act="pStart"${nextTopicName() ? ' style="margin-top:.5rem"' : ''}>Practise again</button>
    <button class="full" style="margin-top:.5rem" data-act="go" data-to="#/">Home</button></div>`;
}

/* ----- exam setup ----- */
function examQuotas() {
  const s = S.setup;
  return s.utme ? { [ENGLISH]: 60, ...Object.fromEntries([...s.chosen].map((n) => [n, 40])) } : Object.fromEntries([...s.chosen].map((n) => [n, s.per]));
}
function examSetup() {
  const s = S.setup;
  const minutes = (Number(s.h) || 0) * 60 + (Number(s.m) || 0);
  const timeOk = minutes >= 1 && minutes <= 120;
  const max = s.utme ? 3 : 4;
  const subjectsOk = s.utme ? s.chosen.size === 3 : s.chosen.size >= 1;
  const quotas = examQuotas();
  const total = Object.values(quotas).reduce((a, b) => a + b, 0);
  const pool = SUBJECTS.filter((x) => !(s.utme && x.name === ENGLISH));
  const summary = !subjectsOk ? (s.utme ? `Pick ${3 - s.chosen.size} more subject(s) with English` : 'Pick at least one subject')
    : !timeOk ? 'Time must be 1 minute to 2 hours'
    : `${Object.keys(quotas).length} subjects · ${total} questions · ${fmtTime(minutes * 60)}`;
  const allTypes = [...new Set(DATA.map((q) => q.type).filter(Boolean))].sort();
  return `${bar('CBT exam', '#/')}<div class="page">
    ${chips([{ v: 'utme', t: 'UTME (4 subjects)' }, { v: 'custom', t: 'Custom' }], (v) => (v === 'utme') === s.utme, 'xMode')}
    <h2 style="margin-top:0">Subjects ${s.utme ? '<span class="muted small">(English is included. Pick 3 more.)</span>' : `<span class="muted small">(up to ${max})</span>`}</h2>
    <div class="subjlist">${pool.map((x) => {
      const on = s.chosen.has(x.name);
      const off = !on && s.chosen.size >= max;
      return `<button class="chip" data-act="xSubject" data-v="${esc(x.name)}" aria-pressed="${on}"${off ? ' disabled' : ''}>${esc(x.name)}<small>${x.count} questions</small></button>`;
    }).join('')}</div>
    ${s.utme ? '' : `<h2>Questions per subject</h2>${chips([10, 20, 30, 40, 50, 60].map((n) => ({ v: String(n), t: String(n) })), (v) => Number(v) === s.per, 'xPer')}`}
    <h2>Time</h2>
    <div class="field"><input type="number" min="0" max="2" inputmode="numeric" value="${esc(s.h)}" data-input="h" aria-label="Hours"> hours
      <input type="number" min="0" max="59" inputmode="numeric" value="${esc(s.m)}" data-input="m" aria-label="Minutes"> minutes</div>
    <h2>Exam types <span class="muted small">(optional)</span></h2>
    ${chips([{ v: '', t: 'Any' }, ...allTypes.map((t) => ({ v: t, t: typeLabel(t) }))], (v) => (v === '' ? s.types.size === 0 : s.types.has(v)), 'xType')}
  </div>
  <div class="footer"><p class="muted small" id="xSummary">${esc(summary)}</p>
    <button class="primary full" id="xStart" data-act="xStart"${subjectsOk && timeOk ? '' : ' disabled'}>Start exam</button></div>`;
}
function startExam() {
  const s = S.setup;
  const quotas = examQuotas();
  const typeSet = s.types;
  const ids = [];
  const subjects = s.utme ? [ENGLISH, ...s.chosen] : [...s.chosen];
  for (const subject of subjects) {
    const want = quotas[subject];
    let pick = shuffle(subjectQs(subject, typeSet)).slice(0, want);
    if (pick.length < want && typeSet.size) { // not enough of this type: top up from the rest
      const have = new Set(pick.map((q) => q.id));
      pick = pick.concat(shuffle(subjectQs(subject)).filter((q) => !have.has(q.id)).slice(0, want - pick.length));
    }
    ids.push(...pick.map((q) => q.id));
  }
  const minutes = (Number(s.h) || 0) * 60 + (Number(s.m) || 0);
  S.exam = {
    title: s.utme ? 'UTME exam' : 'Custom exam', mode: s.utme ? 'UTME' : 'Custom', subjects, qs: ids,
    answers: {}, i: 0, total: minutes * 60, endAt: Date.now() + minutes * 60000,
  };
  S.showGrid = false;
  store.set('exam', S.exam);
  go('#/exam/run');
}

/* ----- subject groups: used by the exam, the live test and the corrections ----- */
// Questions are grouped by subject in the order each subject first appears. idxs are positions in the original list.
function subjectGroups(list, subjOf) {
  const m = new Map();
  list.forEach((x, i) => { const s = String(subjOf(x) || '').trim() || 'Questions'; if (!m.has(s)) m.set(s, []); m.get(s).push(i); });
  return [...m].map(([subject, idxs]) => ({ subject, idxs }));
}
function subjectTabs(groups, cur, isDone, act) {
  if (groups.length < 2) return '';
  return `<div class="chips subtabs">${groups.map((g) =>
    `<button class="chip" data-act="${act}" data-v="${esc(g.subject)}" aria-pressed="${g.subject === cur}">${esc(g.subject)} <small>${g.idxs.filter(isDone).length}/${g.idxs.length}</small></button>`).join('')}</div>`;
}
// Number boxes for ONE subject, numbered from 1 inside that subject. Answered = filled, not answered = red outline.
function numberRow(idxs, cur, isDone, act, cls) {
  return `<div class="${cls}">${idxs.map((gi, k) =>
    `<button class="${isDone(gi) ? 'done' : 'todo'} ${gi === cur ? 'cur' : ''}" data-act="${act}" data-v="${gi}">${k + 1}</button>`).join('')}</div>`;
}

// Keeps the current question's number box in view inside the sideways-scrolling row.
function centerCurrent() {
  const c = document.querySelector('.qrow button.cur');
  if (c && c.parentElement) c.parentElement.scrollLeft = c.offsetLeft - c.parentElement.clientWidth / 2 + c.offsetWidth / 2;
}

/* ----- exam run ----- */
function examRun() {
  const e = S.exam;
  if (!e) return `${bar('CBT exam', '#/')}<div class="page"><p>No exam in progress.</p><button class="primary" data-act="go" data-to="#/exam">Set up an exam</button></div>`;
  const q = BY_ID.get(e.qs[e.i]);
  const picked = e.answers[e.i];
  const opts = optionsOf(q).map((l) =>
    `<button class="opt ${picked === l ? 'sel' : ''}" data-act="xPick" data-v="${l}" aria-pressed="${picked === l}"><span class="l">${l.toUpperCase()}</span><span>${rich(q[l])}</span></button>`).join('');
  const answered = Object.keys(e.answers).length;
  const last = e.i === e.qs.length - 1;
  const groups = subjectGroups(e.qs, (id) => BY_ID.get(id).subject);
  const g = groups.find((x) => x.idxs.includes(e.i)) || groups[0];
  const isDone = (gi) => !!e.answers[gi];
  e.last = e.last || {}; e.last[g.subject] = e.i; // remembered so a subject tab returns to where you were
  const k = g.idxs.indexOf(e.i);
  const gAnswered = g.idxs.filter(isDone).length;
  return `<header class="bar"><h1>${esc(q.subject)}</h1><span class="timer" id="timer">${fmtTime((e.endAt - Date.now()) / 1000)}</span>
      <button class="ghost" data-act="xGrid">All</button></header>
    <div class="page">
      ${subjectTabs(groups, g.subject, isDone, 'xSubj')}
      ${numberRow(g.idxs, e.i, isDone, 'xJump', 'qrow')}
      <div class="progress"><i style="width:${pct(answered, e.qs.length)}%"></i></div>
      <div class="qmeta"><span>Question ${k + 1} of ${g.idxs.length}</span><span>${gAnswered}/${g.idxs.length} answered${groups.length > 1 ? ` · ${answered}/${e.qs.length} in all` : ''}</span></div>
      ${q.section && q.section.trim() ? `<div class="section">${rich(q.section)}</div>` : ''}
      <div class="qtext">${rich(q.question)}</div>${picsHtml(q)}${opts}
    </div>
    <div class="footer"><div class="row">
      <button class="grow" data-act="xPrev"${e.i === 0 ? ' disabled' : ''}>Previous</button>
      ${last ? `<button class="primary grow" data-act="xSubmit">Submit</button>` : `<button class="primary grow" data-act="xNext">Next</button>`}
    </div></div>`;
}
function gridModal() {
  const e = S.exam;
  const isDone = (gi) => !!e.answers[gi];
  let html = `<h2 style="margin-top:0">All questions</h2><p class="muted small">Filled = answered. Red outline = not answered yet.</p>`;
  for (const g of subjectGroups(e.qs, (id) => BY_ID.get(id).subject)) {
    html += `<p class="muted small" style="margin:.8rem 0 .3rem"><b>${esc(g.subject)}</b> · ${g.idxs.filter(isDone).length}/${g.idxs.length} answered</p>${numberRow(g.idxs, e.i, isDone, 'xJump', 'grid')}`;
  }
  html += `<div class="row" style="margin-top:1rem"><button class="grow" data-act="closeModal">Close</button><button class="primary grow" data-act="xSubmit">Submit exam</button></div>`;
  modal(html);
}
function confirmSubmit() {
  const e = S.exam;
  const left = e.qs.length - Object.keys(e.answers).length;
  modal(`<h2 style="margin-top:0">Submit exam?</h2>
    <p>${left ? `You have <b>${left}</b> unanswered question${left === 1 ? '' : 's'}.` : 'You have answered every question.'} Time left: <b>${fmtTime((e.endAt - Date.now()) / 1000)}</b>.</p>
    ${left ? subjectGroups(e.qs, (id) => BY_ID.get(id).subject).map((g) => { const n = g.idxs.filter((gi) => !e.answers[gi]).length; return n ? `<p class="muted small" style="margin:.1rem 0">${esc(g.subject)}: ${n} not answered</p>` : ''; }).join('') : ''}
    <div class="row"><button class="grow" data-act="closeModal">Keep going</button><button class="danger grow" data-act="xFinal">Submit</button></div>`);
}
function startTimer() {
  stopTimer();
  tick = setInterval(() => {
    const e = S.exam;
    if (!e) return stopTimer();
    const left = (e.endAt - Date.now()) / 1000;
    const el = document.getElementById('timer');
    if (el) { el.textContent = fmtTime(left); el.classList.toggle('low', left <= 300); }
    if (left <= 0) { stopTimer(); submitExam(); }
  }, 1000);
}
function stopTimer() { if (tick) { clearInterval(tick); tick = null; } }

function submitExam() {
  const e = S.exam;
  if (!e) return;
  stopTimer(); closeModal();
  const review = e.qs.map((id, i) => ({ q: BY_ID.get(id), picked: e.answers[i] || null }));
  const correct = review.filter((r) => isRight(r.q, r.picked)).length;
  const used = Math.min(e.total, Math.max(0, Math.round(e.total - (e.endAt - Date.now()) / 1000)));
  const bySubject = new Map();
  for (const r of review) {
    const c = bySubject.get(r.q.subject) || { right: 0, n: 0 };
    c.n++; if (isRight(r.q, r.picked)) c.right++;
    bySubject.set(r.q.subject, c);
  }
  const breakdown = [...bySubject].map(([s, c]) => ({ subject: s, right: c.right, n: c.n }));
  S.outcome = { title: e.title, mode: e.mode, total: review.length, correct, seconds: used, timestamp: Date.now(), breakdown };
  S.review = review; S.reviewFilter = 'all'; S.reviewSubj = null;
  const all = store.get('results', []);
  all.unshift(S.outcome);
  store.set('results', all.slice(0, 100));
  S.exam = null; store.del('exam');
  go('#/result');
}

/* ----- results ----- */
function resultView() {
  const o = S.outcome;
  if (!o) return `${bar('Result', '#/')}<div class="page"><p>No result to show.</p></div>`;
  return `${bar('Your result', '#/')}<div class="page">
    <div class="card score"><div class="big">${pct(o.correct, o.total)}%</div>
      <p><b>${o.correct}</b> out of <b>${o.total}</b> correct</p><p class="muted">Time used: ${fmtTime(o.seconds)}</p></div>
    <div class="card">${o.breakdown.map((b) => `<div class="row"><span class="grow">${esc(b.subject)}</span><b>${b.right}/${b.n}</b></div>`).join('')}</div>
    ${S.review.length ? `<button class="primary full" data-act="go" data-to="#/review">Review answers</button>` : ''}
    <button class="full" style="margin-top:.5rem" data-act="go" data-to="#/">Home</button></div>`;
}
function reviewView() {
  if (!S.review.length) return `${bar('Review', '#/')}<div class="page"><p>Nothing to review.</p></div>`;
  const f = S.reviewFilter;
  // Each question is numbered inside its own subject, and the subject chips switch between subjects.
  const groups = subjectGroups(S.review, (r) => r.q.subject);
  if (!groups.some((g) => g.subject === S.reviewSubj)) S.reviewSubj = groups[0].subject;
  const numbered = S.review.map((r, gi) => ({ ...r, gi }));
  groups.forEach((g) => g.idxs.forEach((gi, k) => { numbered[gi].n = k + 1; }));
  const cur = groups.find((g) => g.subject === S.reviewSubj);
  const rows = cur.idxs.map((gi) => numbered[gi]).filter((r) =>
    f === 'all' ? true : f === 'wrong' ? r.picked && !isRight(r.q, r.picked) : !r.picked);
  const tabs = groups.length < 2 ? '' : `<div class="chips subtabs">${groups.map((g) => {
    const right = g.idxs.filter((gi) => isRight(S.review[gi].q, S.review[gi].picked)).length;
    return `<button class="chip" data-act="rSubj" data-v="${esc(g.subject)}" aria-pressed="${g.subject === S.reviewSubj}">${esc(g.subject)} <small>${right}/${g.idxs.length}</small></button>`;
  }).join('')}</div>`;
  return `${bar('Review answers', '#/result')}<div class="page">
    ${tabs}
    ${numberRow(cur.idxs, -1, (gi) => !!S.review[gi].picked && isRight(S.review[gi].q, S.review[gi].picked), 'rJump', 'qrow')}
    ${chips([{ v: 'all', t: 'All' }, { v: 'wrong', t: 'Wrong' }, { v: 'none', t: 'Unanswered' }], (v) => v === f, 'rFilter')}
    ${rows.length ? rows.map((r) => {
      const right = String(r.q.answer || '').trim().toLowerCase()[0];
      return `<div class="card" id="rv${r.gi}"><div class="qmeta"><span>${esc(r.q.subject)} · Q${r.n}</span><span>${!r.picked ? 'Not answered' : isRight(r.q, r.picked) ? '✓ Correct' : '✗ Wrong'}</span></div>
      ${r.q.section && r.q.section.trim() ? `<div class="section">${rich(r.q.section)}</div>` : ''}
      <div class="qtext" style="font-size:1rem">${rich(r.q.question)}</div>${picsHtml(r.q)}
      ${optionsOf(r.q).map((l) => `<div class="opt ${l === right ? 'right' : l === r.picked ? 'wrong' : ''}"><span class="l">${l.toUpperCase()}</span><span>${rich(r.q[l])}</span></div>`).join('')}
      ${explainBox(r.q.id, r.q.solution)}</div>`;
    }).join('') : '<p class="muted">No questions in this filter.</p>'}</div>`;
}
function pastResults() {
  const list = store.get('results', []);
  const live = typeof savedLiveList === 'function' ? savedLiveList() : [];
  const liveTiles = live.map((e) =>
    `<button class="tile" data-act="go" data-to="#/live/saved/${encodeURIComponent(e.code)}"><b>${esc(e.r.title || 'Live test')} · ${pct(e.r.correct, e.r.total)}%</b><span>Live test · ${e.r.correct}/${e.r.total} correct · ${esc(new Date(e.at).toLocaleString())} · tap for questions and corrections</span></button>`).join('');
  return `${bar('Past results', '#/')}<div class="page">${liveTiles}${list.length ? list.map((o, i) =>
    `<button class="tile" data-act="openResult" data-v="${i}"><b>${esc(o.title)} · ${pct(o.correct, o.total)}%</b><span>${o.correct}/${o.total} correct · ${fmtTime(o.seconds)} · ${esc(new Date(o.timestamp).toLocaleString())}</span></button>`).join('')
    : (live.length ? '' : '<p class="muted">No exams taken yet.</p>')}
    ${list.length ? `<button class="ghost" data-act="clearResults">Clear all results</button>` : ''}</div>`;
}

/* ---------- routing and events ---------- */
function route(keep) {
  // Signing in is compulsory: until the person is signed in, the sign-in page is all that opens.
  if (typeof PQAuth !== 'undefined' && !PQAuth.signedIn()) {
    stopTimer(); closeModal();
    $app.innerHTML = PQAuth.screen();
    if (keep !== true) window.scrollTo(0, 0);
    return;
  }
  const h = applyDeepLink(location.hash || '#/');
  const y = window.scrollY;
  stopTimer();
  closeModal();
  let html;
  const live = typeof liveRoute === 'function' ? liveRoute(h) : null;
  const theory = live === null && typeof theoryRoute === 'function' ? theoryRoute(h) : null;
  if (live !== null) { html = live; } else if (theory !== null) { html = theory; } else switch (h) {
    case '#/practice': html = practiceSetup(); break;
    case '#/practice/run': html = practiceRun(); break;
    case '#/practice/done': html = practiceDone(); break;
    case '#/exam': html = examSetup(); break;
    case '#/exam/run':
      html = examRun();
      if (S.exam) {
        if (S.exam.endAt <= Date.now()) { setTimeout(submitExam, 0); } else startTimer();
      }
      break;
    case '#/result': html = resultView(); break;
    case '#/review': html = reviewView(); break;
    case '#/results': html = pastResults(); break;
    case '#/revision': html = revisionPage(); break;
    default: html = home();
  }
  $app.innerHTML = html;
  window.scrollTo(0, keep === true ? y : 0);
  centerCurrent();
  applyTopicSearch();
}
function refreshExamSetupFooter() { // update summary/button without losing focus in the number inputs
  const tmp = document.createElement('div');
  tmp.innerHTML = examSetup();
  const sum = tmp.querySelector('#xSummary'), btn = tmp.querySelector('#xStart');
  if (sum) document.getElementById('xSummary').textContent = sum.textContent;
  if (btn) document.getElementById('xStart').disabled = btn.disabled;
}
function toggle(set, v) { set.has(v) ? set.delete(v) : set.add(v); }

const ACTIONS = {
  go: (el) => go(el.dataset.to),
  closeModal,
  hideTip: () => { store.set('hideTip', true); route(true); },
  /* practice */
  copyTopicLink: (el) => {
    const u = location.origin + location.pathname + el.dataset.path + '?subject=' + slug(el.dataset.subject) + '&topic=' + slug(el.dataset.v);
    (navigator.clipboard ? navigator.clipboard.writeText(u) : Promise.reject()).then(() => { el.textContent = 'Link copied'; }, () => prompt('Copy this link', u));
  },
  pSubject: (el) => { TQ = ''; Object.assign(S.practice, { subject: el.dataset.v, rev: '', types: new Set(), year: '', topic: '', show: 'all' }); route(true); },
  pTopic: (el) => { S.practice.topic = el.dataset.v; route(true); },
  pShow: (el) => { S.practice.show = el.dataset.v; route(true); },
  pNextTopic: (el) => { const p = S.practice; p.topic = el.dataset.v; p.show = 'all'; p.list = shuffle(practiceList()); p.i = 0; p.picked = {}; go('#/practice/run'); },
  pType: (el) => { const v = el.dataset.v; if (v === '') S.practice.types.clear(); else toggle(S.practice.types, v); route(true); },
  pBook: () => { const p = S.practice; toggleBook(p.list[p.i].id); route(true); },
  rvStart: (el) => { const p = S.practice; Object.assign(p, { rev: el.dataset.v, subject: '', topic: '', year: '', types: new Set(), show: 'all' }); p.list = shuffle(practiceList()); p.i = 0; p.picked = {}; go('#/practice/run'); },
  pStart: () => { const p = S.practice; p.list = shuffle(practiceList()); p.i = 0; p.picked = {}; go('#/practice/run'); },
  pPick: (el) => { const p = S.practice; if (!p.picked[p.i]) { p.picked[p.i] = el.dataset.v; recordAnswer(p.list[p.i], isRight(p.list[p.i], el.dataset.v)); } route(true); },
  pPrev: () => { S.practice.i = Math.max(0, S.practice.i - 1); route(); },
  pNext: () => { S.practice.i = Math.min(S.practice.list.length - 1, S.practice.i + 1); route(); },
  pFinish: () => go('#/practice/done'),
  /* exam setup */
  xMode: (el) => { const u = el.dataset.v === 'utme'; Object.assign(S.setup, { utme: u, chosen: new Set(), h: u ? 2 : 0, m: u ? 0 : 40 }); route(true); },
  xSubject: (el) => { toggle(S.setup.chosen, el.dataset.v); route(true); },
  xPer: (el) => { S.setup.per = Number(el.dataset.v); route(true); },
  xType: (el) => { const v = el.dataset.v; if (v === '') S.setup.types.clear(); else toggle(S.setup.types, v); route(true); },
  xStart: () => {
    if (S.exam && !confirm('You have an exam in progress. Starting a new one will discard it. Continue?')) return;
    startExam();
  },
  /* exam run */
  xPick: (el) => { const e = S.exam; e.answers[e.i] = el.dataset.v; store.set('exam', e); keepTimerRender(true); },
  xPrev: () => { S.exam.i = Math.max(0, S.exam.i - 1); store.set('exam', S.exam); keepTimerRender(); },
  xNext: () => { S.exam.i = Math.min(S.exam.qs.length - 1, S.exam.i + 1); store.set('exam', S.exam); keepTimerRender(); },
  xGrid: gridModal,
  xSubj: (el) => {
    const e = S.exam;
    const g = subjectGroups(e.qs, (id) => BY_ID.get(id).subject).find((x) => x.subject === el.dataset.v);
    if (!g) return;
    e.i = (e.last && g.idxs.includes(e.last[g.subject])) ? e.last[g.subject] : g.idxs[0];
    store.set('exam', e); keepTimerRender(); window.scrollTo(0, 0);
  },
  xJump: (el) => { S.exam.i = Number(el.dataset.v); store.set('exam', S.exam); closeModal(); keepTimerRender(); },
  xSubmit: confirmSubmit,
  xFinal: submitExam,
  /* results */
  rFilter: (el) => { S.reviewFilter = el.dataset.v; route(true); },
  rSubj: (el) => { S.reviewSubj = el.dataset.v; route(); },
  rJump: (el) => {
    S.reviewFilter = 'all'; route(true);
    const t = document.getElementById('rv' + el.dataset.v);
    if (t) t.scrollIntoView({ block: 'start' });
  },
  openResult: (el) => {
    const o = store.get('results', [])[Number(el.dataset.v)];
    if (!o) return;
    S.outcome = o; S.review = []; go('#/result');
  },
  explain: (el) => { loadExplanation(el.dataset.v); },
  clearResults: () => { if (confirm('Delete all saved results from this phone?')) { store.del('results'); store.del('liveSaved'); route(); } },
};
function keepTimerRender(keep) { route(keep); } // route() restarts the timer for the exam screen

document.addEventListener('click', (ev) => {
  const el = ev.target.closest('[data-act]');
  if (!el || el.disabled) return;
  const fn = ACTIONS[el.dataset.act] || (typeof LIVE_ACTIONS !== 'undefined' ? LIVE_ACTIONS[el.dataset.act] : null)
    || (typeof THEORY_ACTIONS !== 'undefined' ? THEORY_ACTIONS[el.dataset.act] : null)
    || (typeof AUTH_ACTIONS !== 'undefined' ? AUTH_ACTIONS[el.dataset.act] : null);
  if (fn) fn(el);
});
document.addEventListener('change', (ev) => {
  const el = ev.target;
  if (el.dataset && el.dataset.change === 'pYear') { S.practice.year = el.value; route(true); }
});
document.addEventListener('input', (ev) => {
  const el = ev.target;
  if (el.dataset && 'tsearch' in el.dataset) { TQ = el.value; applyTopicSearch(); return; }
  if (el.dataset && el.dataset.input) {
    S.setup[el.dataset.input] = el.value;
    refreshExamSetupFooter();
  }
});
window.addEventListener('hashchange', () => route());
document.addEventListener('visibilitychange', () => { // the clock runs on real time, so just refresh when coming back
  if (!document.hidden && S.exam && location.hash === '#/exam/run') route(true);
});

/* ---------- start ---------- */
(async function main() {
  try {
    // The sign-in page opens at once; the question bank loads behind it.
    if (typeof PQAuth !== 'undefined' && !PQAuth.signedIn()) $app.innerHTML = PQAuth.screen();
    await loadData();
    if (typeof PQAuth === 'undefined' || PQAuth.signedIn() || !document.getElementById('authForm')) route();
    if (typeof PQAuth !== 'undefined') PQAuth.validate();
  } catch (err) {
    $app.innerHTML = `<div class="page"><h1>PastQ CBT</h1><div class="note bad">${esc(err.message)}</div>
      <p class="muted">Check your internet connection and open the app again. After one successful load it works offline.</p>
      <button class="primary" onclick="location.reload()">Try again</button></div>`;
  }
  if ('serviceWorker' in navigator && location.protocol.startsWith('http')) {
    navigator.serviceWorker.register('sw.js').catch(() => {});
  }
})();
