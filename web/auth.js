'use strict';
/* Accounts on the web. Signing in is compulsory: nothing else opens until the person has created an account or signed in.
   These are the same PastQ accounts as in the Android app (the pastq-auth function), so one account works in both.
   Once signed in, the app keeps working offline: the session is only checked with the server when there is a connection,
   and the person is signed out only when the server says the session is no longer valid. */

const AUTH_URL = 'https://wyzswbklytklzbcmihsh.supabase.co/functions/v1/pastq-auth';
const AUTH_KEY = 'sb_publishable_E21JIx3tbNTX9K3bhR6Ieg_fZRL1xqj'; // public key, same one the apps use

/** The PastQ mark (mirrored p and q) with the wordmark, used on the sign-in page and the home page. */
const brandHtml = () => `<div class="brand"><svg viewBox="20 20 68 68" width="56" height="56" aria-hidden="true"><defs><linearGradient id="bg1" gradientUnits="userSpaceOnUse" x1="0" y1="28" x2="0" y2="80"><stop offset="0" stop-color="#A8F0C6"/><stop offset="1" stop-color="#4FBF86"/></linearGradient></defs><path fill="none" stroke="url(#bg1)" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" d="M28.0,32.0 V77.0 M28.0,45.0 a13.0,13.0 0 1,0 26.0,0 a13.0,13.0 0 1,0 -26.0,0 M80.0,32.0 V77.0 M54.0,45.0 a13.0,13.0 0 1,0 26.0,0 a13.0,13.0 0 1,0 -26.0,0"/></svg><h1><span class="bl">Past</span><span class="bq">Q</span></h1></div>`;
const A = { mode: 'in', step: 1, question: '', challenge: '', answer: '', code: '', info: '', first: '', last: '', email: '', password: '', busy: false, error: '', session: null };

function authRead() {
  try {
    const v = JSON.parse(localStorage.getItem('account') || 'null');
    return v && typeof v.token === 'string' && v.token.length >= 20 && v.profile ? v : null;
  } catch (e) { return null; }
}
function authWrite(s) {
  try { if (s) localStorage.setItem('account', JSON.stringify(s)); else localStorage.removeItem('account'); } catch (e) { /* private mode */ }
}
A.session = authRead();

async function authCall(body, token) {
  let res;
  try {
    res = await fetch(AUTH_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', apikey: AUTH_KEY, Authorization: 'Bearer ' + (token || AUTH_KEY) },
      body: JSON.stringify(body),
    });
  } catch (e) {
    const err = new Error("Can't reach the server. Check your internet connection and try again.");
    err.offline = true;
    throw err;
  }
  let data = null;
  try { data = await res.json(); } catch (e) { /* not JSON */ }
  if (!res.ok) {
    const err = new Error((data && data.error) || 'Server error ' + res.status + '.');
    err.status = res.status;
    throw err;
  }
  return data || {};
}

const PQAuth = {
  signedIn: () => !!A.session,
  token: () => (A.session ? A.session.token : ''),
  profile: () => (A.session ? A.session.profile : null),
  /** The player's full name as it appears on live-test boards. */
  name() {
    const p = this.profile();
    if (!p) return '';
    return [p.first_name, p.last_name].filter(Boolean).join(' ').trim() || p.email || '';
  },
  /** The sign-up / sign-in page. */
  screen() {
    const up = A.mode === 'up', rs = A.mode === 'reset', st = A.step;
    return `<div class="page auth">
      ${brandHtml()}
      <p class="muted">${rs ? (st === 1 ? 'Enter the email and first name on your account. We will ask a quick maths question, then give you a code.' : st === 2 ? 'Answer this to continue.' : 'Your code is below. It works once and lasts 15 minutes. Type a new password to finish.') : up ? 'Create your free account to continue.' : 'Sign in to continue.'} The same account works in the Android app.</p>
      ${A.info ? `<p class="note info" role="status">${esc(A.info)}</p>` : ''}
      ${rs ? '' : `<div class="chips" role="tablist">
        <button class="chip" role="tab" data-act="authMode" data-v="in" aria-pressed="${!up}">Sign in</button>
        <button class="chip" role="tab" data-act="authMode" data-v="up" aria-pressed="${up}">Create account</button>
      </div>`}
      <form id="authForm" novalidate>
        ${up || (rs && st === 1) ? `<div class="field"><label class="grow">${rs ? 'Your first name' : 'First name'}<br><input class="text" data-af="first" value="${esc(A.first)}" maxlength="40" autocomplete="given-name"></label></div>
        ${rs ? '' : `<div class="field"><label class="grow">Last name<br><input class="text" data-af="last" value="${esc(A.last)}" maxlength="40" autocomplete="family-name"></label></div>`}` : ''}
        <div class="field"><label class="grow">Email<br><input class="text" type="email" inputmode="email" data-af="email" value="${esc(A.email)}" maxlength="254" autocomplete="${up ? 'email' : 'username'}" autocapitalize="none" spellcheck="false"></label></div>
        ${rs && st === 2 ? `<p class="qbig"><b>What is ${esc(A.question)} ?</b></p><div class="field"><label class="grow">Your answer<br><input class="text" inputmode="numeric" data-af="answer" value="${esc(A.answer)}" maxlength="5" autocomplete="off"></label></div>` : ''}
        ${rs && st === 3 ? `<div class="field"><label class="grow">6-digit code<br><input class="text" inputmode="numeric" data-af="code" value="${esc(A.code)}" maxlength="6" autocomplete="one-time-code"></label></div>` : ''}
        ${rs && st < 3 ? '' : `<div class="field"><label class="grow">${rs ? 'New password' : 'Password'}${up || rs ? ' (at least 6 characters)' : ''}<br><input class="text" type="password" data-af="password" value="${esc(A.password)}" maxlength="128" autocomplete="${up || rs ? 'new-password' : 'current-password'}"></label></div>`}
        ${A.error ? `<p class="note bad" role="alert">${esc(A.error)}</p>` : ''}
        <button class="primary full" type="submit"${A.busy ? ' disabled' : ''}>${A.busy ? 'Please wait…' : rs ? (st === 1 ? 'Continue' : st === 2 ? 'Get my code' : 'Set new password') : up ? 'Create account' : 'Sign in'}</button>
      </form>
      ${rs ? `<p class="muted small" style="margin-top:1rem">${st === 1 ? '<button class="ghost small" data-act="authCode">I already have a code from the admin</button> ' : ''}<button class="ghost small" data-act="authMode" data-v="in">Back to sign in</button></p>`
      : `<p class="muted small" style="margin-top:1rem">${up ? 'Already have an account?' : 'New here?'}
        <button class="ghost small" data-act="authMode" data-v="${up ? 'in' : 'up'}">${up ? 'Sign in' : 'Create an account'}</button>
        ${up ? '' : '<button class="ghost small" data-act="authMode" data-v="reset">Forgot password?</button>'}</p>`}
    </div>`;
  },
  /** Called when the server says the saved session is no longer valid. */
  expire(message) {
    A.session = null; authWrite(null);
    A.mode = 'in'; A.password = ''; A.busy = false; A.error = message || 'Please sign in again.';
    route();
  },
  /** Quietly checks the saved session when there is a connection. Offline, the saved account keeps working. */
  async validate() {
    if (!A.session) return;
    try {
      const r = await authCall({ action: 'me' }, A.session.token);
      if (r.profile) { A.session = { token: A.session.token, profile: r.profile }; authWrite(A.session); }
    } catch (e) {
      if (e.status === 401) this.expire('Your session has ended. Please sign in again.');
    }
  },
  async signOut() {
    const t = A.session && A.session.token;
    A.session = null; authWrite(null);
    A.mode = 'in'; A.password = ''; A.error = '';
    if (t) authCall({ action: 'logout' }, t).catch(() => {});
    route();
  },
};
window.PQAuth = PQAuth;

/** Forgot password: 1 email + first name, 2 maths question, 3 code + new password. */
async function resetStep(email) {
  const st = A.step;
  if (st === 1 && A.first.trim().length < 2) { A.error = 'Enter your first name.'; return route(); }
  if (st === 2 && !/^-?\d{1,5}$/.test(A.answer.trim())) { A.error = 'Type the answer as a number.'; return route(); }
  if (st === 3 && !/^\d{6}$/.test(A.code.trim())) { A.error = 'Enter the 6-digit code.'; return route(); }
  if (st === 3 && A.password.length < 6) { A.error = 'Password must be at least 6 characters.'; return route(); }
  A.busy = true; A.error = ''; route();
  try {
    if (st === 1) {
      const r = await authCall({ action: 'reset_start', email, first_name: A.first.trim() });
      A.question = r.question; A.challenge = r.challenge; A.answer = ''; A.step = 2;
    } else if (st === 2) {
      try {
        const r = await authCall({ action: 'reset_challenge', challenge: A.challenge, answer: A.answer.trim() });
        A.code = r.code; A.step = 3;
      } catch (e) {
        A.error = e.message; A.answer = '';
        try { const q = await authCall({ action: 'reset_start', email, first_name: A.first.trim() }); A.question = q.question; A.challenge = q.challenge; } catch (_) { /* keep the old question */ }
      }
    } else {
      await authCall({ action: 'reset_password', email, code: A.code.trim(), new_password: A.password });
      A.mode = 'in'; A.step = 1; A.code = ''; A.password = ''; A.info = 'Password changed. Sign in with your new password.';
    }
  } catch (e) { A.error = e.message; }
  A.busy = false; route();
}

async function authSubmit() {
  if (A.busy) return;
  const up = A.mode === 'up', rs = A.mode === 'reset';
  const email = A.email.trim().toLowerCase();
  if (up && A.first.trim().length < 2) { A.error = 'Enter your first name (at least 2 letters).'; return route(); }
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)) { A.error = 'Enter a valid email address.'; return route(); }
  if (rs) return resetStep(email);
  if (up ? A.password.length < 6 : !A.password) { A.error = up ? 'Password must be at least 6 characters.' : 'Enter your password.'; return route(); }
  A.busy = true; A.error = ''; route();
  try {
    const r = await authCall(up
      ? { action: 'signup', email, password: A.password, first_name: A.first.trim(), last_name: A.last.trim() }
      : { action: 'login', email, password: A.password });
    if (!r.token || !r.profile) throw new Error(up ? 'Could not create the account.' : 'Could not sign in.');
    A.session = { token: r.token, profile: r.profile }; authWrite(A.session);
    A.password = ''; A.busy = false; A.error = '';
    if (typeof DATA_READY !== 'undefined' && DATA_READY) route();
    else $app.innerHTML = '<p class="boot">Loading questions…</p>'; // main() opens the app as soon as the questions are in
  } catch (e) {
    A.busy = false; A.error = e.message;
    route();
  }
}

const AUTH_ACTIONS = {
  authMode: (el) => { A.mode = el.dataset.v === 'up' ? 'up' : el.dataset.v === 'reset' ? 'reset' : 'in'; A.step = 1; A.error = ''; A.info = ''; A.password = ''; route(); },
  authCode: () => { A.step = 3; A.code = ''; A.error = ''; route(); },
  authOut: () => { if (confirm('Sign out of PastQ on this device?')) PQAuth.signOut(); },
};

document.addEventListener('input', (ev) => {
  const el = ev.target;
  if (el.dataset && el.dataset.af) A[el.dataset.af] = el.value;
});
document.addEventListener('submit', (ev) => {
  if (ev.target && ev.target.id === 'authForm') { ev.preventDefault(); authSubmit(); }
});
