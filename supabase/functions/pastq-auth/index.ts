import "jsr:@supabase/functions-js/edge-runtime.d.ts";

// PastQ accounts: sign up, log in, reset password (maths question, then an on-screen code, or an admin code), profile, log out. Own session tokens; passwords hashed with PBKDF2.
// verify_jwt is off because this function does its own authentication (session token) and rate limiting.
// A first name is required at sign-up and cannot be blanked later (it is the name shown in live tests and on leaderboards).
//
// Teachers: a signed-in account can ask to become a teacher (teacher_request). The main admin decides in the pastq-live
// function (admin_teacher_decide). The role is only ever changed by that decision, never from this function or the app.
// Everything the app needs to show about it comes back from `me` (role) and `teacher_status` (the latest request).

const URL = Deno.env.get("SUPABASE_URL")!;
const KEY = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const ITER = 300000;
const SESSION_DAYS = 30;
const REAPPLY_DAYS = 3; // after a rejection (or after being removed) a person waits this long before asking again

const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, apikey, content-type",
};
const json = (b: unknown, s = 200) =>
  new Response(JSON.stringify(b), { status: s, headers: { ...cors, "Content-Type": "application/json" } });

const rest = (path: string, init: RequestInit = {}) =>
  fetch(`${URL}/rest/v1/${path}`, {
    ...init,
    headers: { apikey: KEY, Authorization: `Bearer ${KEY}`, "Content-Type": "application/json", ...(init.headers ?? {}) },
  });

const b64 = (buf: Uint8Array) => btoa(String.fromCharCode(...buf));
const unb64 = (s: string) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const b64url = (buf: Uint8Array) => b64(buf).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const hex = (buf: ArrayBuffer) => [...new Uint8Array(buf)].map((x) => x.toString(16).padStart(2, "0")).join("");
const sha256 = async (s: string) => hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));

async function pbkdf2(password: string, salt: Uint8Array, iter: number) {
  const k = await crypto.subtle.importKey("raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveBits"]);
  return new Uint8Array(await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt, iterations: iter }, k, 256));
}
async function hashPassword(pw: string) {
  const salt = crypto.getRandomValues(new Uint8Array(16));
  return `pbkdf2$${ITER}$${b64(salt)}$${b64(await pbkdf2(pw, salt, ITER))}`;
}
async function verifyPassword(pw: string, stored: string) {
  const [alg, it, s, h] = stored.split("$");
  if (alg !== "pbkdf2") return false;
  const got = await pbkdf2(pw, unb64(s), Number(it));
  const want = unb64(h);
  if (got.length !== want.length) return false;
  let diff = 0;
  for (let i = 0; i < got.length; i++) diff |= got[i] ^ want[i];
  return diff === 0;
}
let dummyHash: string | null = null;

const iso = (msAgo: number) => new Date(Date.now() - msAgo).toISOString();
const enc = encodeURIComponent;

async function countEvents(kind: string, key: string, msAgo: number) {
  const r = await rest(`pastq_events?kind=eq.${kind}&key=eq.${enc(key)}&at=gte.${enc(iso(msAgo))}&select=id`, {
    headers: { Prefer: "count=exact", Range: "0-0" },
  });
  return Number((r.headers.get("content-range") ?? "*/0").split("/")[1]) || 0;
}
const addEvent = (kind: string, key: string) =>
  rest("pastq_events", { method: "POST", headers: { Prefer: "return=minimal" }, body: JSON.stringify({ kind, key }) });

async function newSession(accountId: string) {
  const token = b64url(crypto.getRandomValues(new Uint8Array(32)));
  await rest("pastq_sessions", {
    method: "POST",
    headers: { Prefer: "return=minimal" },
    body: JSON.stringify({
      token_hash: await sha256(token),
      account_id: accountId,
      expires_at: new Date(Date.now() + SESSION_DAYS * 86400000).toISOString(),
    }),
  });
  return token;
}

type Account = { id: string; email: string; first_name: string; last_name: string; role: string };
const profile = (a: Account) => ({ email: a.email, first_name: a.first_name, last_name: a.last_name, role: a.role ?? "student" });

async function authed(req: Request): Promise<{ account: Account; tokenHash: string } | null> {
  const m = /^Bearer\s+(\S+)$/.exec(req.headers.get("authorization") ?? "");
  if (!m) return null;
  const tokenHash = await sha256(m[1]);
  const r = await rest(
    `pastq_sessions?token_hash=eq.${tokenHash}&expires_at=gt.${enc(new Date().toISOString())}` +
      `&select=pastq_accounts(id,email,first_name,last_name,role)`,
  );
  const rows = await r.json();
  const account = Array.isArray(rows) ? rows[0]?.pastq_accounts : null;
  return account ? { account, tokenHash } : null;
}

const cleanName = (v: unknown) => String(v ?? "").trim().replace(/\s+/g, " ").slice(0, 40);
const cleanText = (v: unknown, n: number) => String(v ?? "").trim().replace(/\s+/g, " ").slice(0, n);

// The account's most recent teacher request, if any.
async function latestRequest(accountId: string) {
  const r = await rest(
    `pastq_teacher_requests?account_id=eq.${accountId}&select=id,org_name,status,decision_note,created_at,decided_at&order=created_at.desc&limit=1`,
  );
  const rows = r.ok ? await r.json() : [];
  return Array.isArray(rows) ? rows[0] ?? null : null;
}
// When a person who was turned down (or removed) may ask again; null when they may ask now.
function reapplyAfter(req: any): string | null {
  if (!req || (req.status !== "rejected" && req.status !== "revoked") || !req.decided_at) return null;
  const at = new Date(req.decided_at).getTime() + REAPPLY_DAYS * 86400000;
  return at > Date.now() ? new Date(at).toISOString() : null;
}


// ----- Forgot password without the admin -----
// 1. reset_start: email + first name. The reply is always a small maths question (same whether or not they matched, so nothing leaks yet).
// 2. reset_challenge: the answer. If right and the email and first name matched, a 6-digit code is made and sent back to show on screen.
// 3. reset_password: email + that code + new password.
// The question is signed (HMAC) so the server keeps no state; the answer is never in the token. Tries are limited per email and per device.
const hmac = async (msg: string) => {
  const k = await crypto.subtle.importKey("raw", new TextEncoder().encode("pastq-reset:" + KEY), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return hex(await crypto.subtle.sign("HMAC", k, new TextEncoder().encode(msg)));
};
function mathQuestion() {
  const r = (n: number) => crypto.getRandomValues(new Uint32Array(1))[0] % n;
  const kind = r(3);
  let a: number, b: number, q: string, ans: number;
  if (kind === 0) { a = 10 + r(40); b = 10 + r(40); q = `${a} + ${b}`; ans = a + b; }
  else if (kind === 1) { a = 30 + r(60); b = 10 + r(a - 15); q = `${a} - ${b}`; ans = a - b; }
  else { a = 3 + r(8); b = 3 + r(8); q = `${a} × ${b}`; ans = a * b; }
  return { q, ans };
}

// The question is written by AI (so it varies), but the answer is always worked out here by a tiny safe calculator,
// never taken from the AI. Anything odd (not a plain sum, non-whole answer, too big) is thrown away and a local question is used.
function evalExpr(src: string): number | null {
  const t = src.replace(/\s+/g, "").replace(/[x*]/gi, "×").replace(/−/g, "-");
  if (!t || t.length > 30 || !/^[\d+\-×()]+$/.test(t)) return null;
  let i = 0;
  const num = (): number | null => {
    if (t[i] === "(") { i++; const v = add(); if (v === null || t[i] !== ")") return null; i++; return v; }
    const m = /^\d{1,2}/.exec(t.slice(i)); if (!m) return null; i += m[0].length; return Number(m[0]);
  };
  const mul = (): number | null => {
    let v = num(); if (v === null) return null;
    while (t[i] === "×") { i++; const w = num(); if (w === null) return null; v *= w; }
    return v;
  };
  const add = (): number | null => {
    let v = mul(); if (v === null) return null;
    while (t[i] === "+" || t[i] === "-") { const op = t[i++]; const w = mul(); if (w === null) return null; v = op === "+" ? v + w : v - w; }
    return v;
  };
  const v = add();
  return v !== null && i === t.length && Number.isInteger(v) && v >= 0 && v <= 999 ? v : null;
}
async function vaultSecret(name: string): Promise<string | null> {
  try {
    const r = await rest("rpc/pastq_secret", { method: "POST", body: JSON.stringify({ secret_name: name }) });
    if (!r.ok) return null;
    const v = await r.json();
    return typeof v === "string" && v ? v : null;
  } catch { return null; }
}
async function aiMathQuestion(): Promise<{ q: string; ans: number }> {
  try {
    const key = Deno.env.get("GROQ_API_KEY") || await vaultSecret("GROQ_API_KEY");
    if (key && (await countEvents("reset_ai", "all", 86400000)) < 300) {
      await addEvent("reset_ai", "all");
      const res = await fetch("https://api.groq.com/openai/v1/chat/completions", {
        method: "POST", signal: AbortSignal.timeout(6000),
        headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
        body: JSON.stringify({
          model: "llama-3.3-70b-versatile", temperature: 1, max_tokens: 60, response_format: { type: "json_object" },
          messages: [
            { role: "system", content: 'You write one easy mental-arithmetic expression for a 12 year old, to prove a person is not a robot. Use whole numbers under 100 and only + - × and optional brackets, for example (12 + 8) × 3 or 64 - 27 + 5. The result must be a whole number from 0 to 999. Reply ONLY with JSON: {"expr":"..."}' },
            { role: "user", content: `Make a different one. Seed: ${crypto.randomUUID()}` },
          ],
        }),
      });
      if (res.ok) {
        const text = String((await res.json())?.choices?.[0]?.message?.content ?? "");
        const expr = String(JSON.parse(text.slice(text.indexOf("{"), text.lastIndexOf("}") + 1))?.expr ?? "");
        const ans = evalExpr(expr);
        if (ans !== null && /[+\-×x*]/i.test(expr)) return { q: expr.replace(/\s+/g, " ").replace(/[x*]/gi, "×").trim(), ans };
      }
    }
  } catch { /* fall back to a local question */ }
  return mathQuestion();
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: cors });
  if (req.method !== "POST") return json({ error: "Use POST." }, 405);

  let body: Record<string, unknown> = {};
  try { body = await req.json(); } catch { return json({ error: "Bad request." }, 400); }
  const action = String(body.action ?? "");
  const ipRaw = (req.headers.get("x-forwarded-for") ?? "unknown").split(",")[0].trim();
  const ip = (await sha256(ipRaw)).slice(0, 24);

  // Housekeeping: drop old log rows and expired sessions.
  if (Math.random() < 0.05) {
    await rest(`pastq_events?at=lt.${enc(iso(2 * 86400000))}`, { method: "DELETE" });
    await rest(`pastq_sessions?expires_at=lt.${enc(new Date().toISOString())}`, { method: "DELETE" });
  }

  if (action === "signup") {
    const email = String(body.email ?? "").trim().toLowerCase();
    const password = String(body.password ?? "");
    const firstName = cleanName(body.first_name);
    if (firstName.length < 2) return json({ error: "Enter your first name (at least 2 letters)." }, 400);
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email) || email.length > 254) return json({ error: "Enter a valid email address." }, 400);
    if (password.length < 6 || password.length > 128) return json({ error: "Password must be 6 to 128 characters." }, 400);
    if ((await countEvents("signup", ip, 3600000)) >= 5) return json({ error: "Too many sign-ups from this device. Try again later." }, 429);

    const res = await rest("pastq_accounts", {
      method: "POST",
      headers: { Prefer: "return=representation" },
      body: JSON.stringify({
        email, password_hash: await hashPassword(password),
        first_name: firstName, last_name: cleanName(body.last_name),
      }),
    });
    if (res.status === 409) return json({ error: "That email is already registered. Try logging in." }, 409);
    if (!res.ok) return json({ error: "Could not create the account." }, 500);
    const account: Account = (await res.json())[0];
    await addEvent("signup", ip);
    return json({ token: await newSession(account.id), profile: profile(account) });
  }

  if (action === "login") {
    const email = String(body.email ?? "").trim().toLowerCase();
    const password = String(body.password ?? "");
    if (!email || !password || password.length > 128) return json({ error: "Wrong email or password." }, 401);
    if ((await countEvents("login_fail", email, 900000)) >= 5 || (await countEvents("login_fail_ip", ip, 900000)) >= 20) {
      return json({ error: "Too many failed attempts. Wait 15 minutes and try again." }, 429);
    }
    const r = await rest(`pastq_accounts?email=eq.${enc(email)}&select=id,email,first_name,last_name,role,password_hash`);
    const row = (await r.json())?.[0];
    if (!dummyHash) dummyHash = await hashPassword("not-a-real-password");
    const ok = await verifyPassword(password, row?.password_hash ?? dummyHash);
    if (!row || !ok) {
      await addEvent("login_fail", email);
      await addEvent("login_fail_ip", ip);
      return json({ error: "Wrong email or password." }, 401);
    }
    return json({ token: await newSession(row.id), profile: profile(row) });
  }

  if (action === "reset_start") {
    const email = String(body.email ?? "").trim().toLowerCase();
    const first = cleanName(body.first_name).toLowerCase();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email) || email.length > 254) return json({ error: "Enter the email address of your account." }, 400);
    if (first.length < 2) return json({ error: "Enter your first name." }, 400);
    if ((await countEvents("reset_start", email, 3600000)) >= 6 || (await countEvents("reset_start_ip", ip, 3600000)) >= 15) {
      return json({ error: "Too many tries. Wait a while and try again." }, 429);
    }
    await addEvent("reset_start", email);
    await addEvent("reset_start_ip", ip);
    const acct = (await (await rest(`pastq_accounts?email=eq.${enc(email)}&select=id,first_name`)).json())?.[0];
    const match = !!acct && String(acct.first_name ?? "").trim().toLowerCase() === first;
    const { q, ans } = await aiMathQuestion();
    const payload: Record<string, unknown> = { e: email, m: match, x: Date.now() + 5 * 60000, n: b64url(crypto.getRandomValues(new Uint8Array(9))) };
    payload.a = await hmac(`ans:${payload.n}:${ans}`);
    const pl = b64url(new TextEncoder().encode(JSON.stringify(payload)));
    return json({ question: q, challenge: `${pl}.${await hmac(pl)}` });
  }

  if (action === "reset_challenge") {
    const [pl, sig] = String(body.challenge ?? "").split(".");
    if (!pl || !sig || sig !== (await hmac(pl))) return json({ error: "That question has expired. Start again." }, 400);
    let payload: any;
    try { payload = JSON.parse(new TextDecoder().decode(unb64(pl.replace(/-/g, "+").replace(/_/g, "/")))); } catch { return json({ error: "That question has expired. Start again." }, 400); }
    if (!payload || payload.x < Date.now()) return json({ error: "That question has expired. Start again." }, 400);
    if ((await countEvents("reset_issue", payload.e, 3600000)) >= 3 || (await countEvents("reset_fail_ip", ip, 900000)) >= 20) {
      return json({ error: "Too many tries. Wait a while and try again." }, 429);
    }
    const given = String(body.answer ?? "").trim();
    if (!/^-?\d{1,4}$/.test(given) || payload.a !== (await hmac(`ans:${payload.n}:${Number(given)}`))) {
      await addEvent("reset_fail_ip", ip);
      return json({ error: "That answer is not right. Try again with a new question." }, 400);
    }
    if (!payload.m) {
      await addEvent("reset_fail_ip", ip);
      return json({ error: "We could not find an account with that email and first name. Check them and try again." }, 404);
    }
    const acct = (await (await rest(`pastq_accounts?email=eq.${enc(payload.e)}&select=id`)).json())?.[0];
    if (!acct) return json({ error: "We could not find an account with that email and first name. Check them and try again." }, 404);
    const code = String(100000 + (crypto.getRandomValues(new Uint32Array(1))[0] % 900000));
    await rest(`pastq_reset_codes?account_id=eq.${acct.id}`, { method: "DELETE" });
    const ins = await rest("pastq_reset_codes", {
      method: "POST", headers: { Prefer: "return=minimal" },
      body: JSON.stringify({ account_id: acct.id, code_hash: await sha256("pastq-reset:" + code), expires_at: new Date(Date.now() + 15 * 60000).toISOString() }),
    });
    if (!ins.ok) return json({ error: "Could not make a code. Try again." }, 500);
    await addEvent("reset_issue", payload.e);
    return json({ ok: true, code, minutes: 15 });
  }

  // Forgot password: the admin gives the person a one-time code (pastq-live admin_reset_code). The code works once,
  // for 30 minutes, and five wrong tries burn it. Signing in again is needed on every other device afterwards.
  if (action === "reset_password") {
    const email = String(body.email ?? "").trim().toLowerCase();
    const code = String(body.code ?? "").replace(/\s+/g, "");
    const newPw = String(body.new_password ?? "");
    const bad = () => json({ error: "That code is wrong or has expired. Ask the admin for a new one." }, 400);
    if (!email || !/^\d{6}$/.test(code)) return bad();
    if (newPw.length < 6 || newPw.length > 128) return json({ error: "New password must be 6 to 128 characters." }, 400);
    if ((await countEvents("reset_fail", email, 900000)) >= 8 || (await countEvents("reset_fail_ip", ip, 900000)) >= 20) {
      return json({ error: "Too many tries. Wait 15 minutes and try again." }, 429);
    }
    const acct = (await (await rest(`pastq_accounts?email=eq.${enc(email)}&select=id`)).json())?.[0];
    const row = acct
      ? (await (await rest(`pastq_reset_codes?account_id=eq.${acct.id}&expires_at=gt.${enc(new Date().toISOString())}&select=id,code_hash,attempts&limit=1`)).json())?.[0]
      : null;
    if (!row || row.attempts >= 5 || row.code_hash !== (await sha256("pastq-reset:" + code))) {
      await addEvent("reset_fail", email);
      await addEvent("reset_fail_ip", ip);
      if (row) {
        if (row.attempts + 1 >= 5) await rest(`pastq_reset_codes?id=eq.${row.id}`, { method: "DELETE" });
        else await rest(`pastq_reset_codes?id=eq.${row.id}`, { method: "PATCH", headers: { Prefer: "return=minimal" }, body: JSON.stringify({ attempts: row.attempts + 1 }) });
      }
      return bad();
    }
    await rest(`pastq_reset_codes?account_id=eq.${acct.id}`, { method: "DELETE" });
    await rest(`pastq_accounts?id=eq.${acct.id}`, { method: "PATCH", headers: { Prefer: "return=minimal" }, body: JSON.stringify({ password_hash: await hashPassword(newPw) }) });
    await rest(`pastq_sessions?account_id=eq.${acct.id}`, { method: "DELETE" });
    return json({ ok: true });
  }

  const a = await authed(req);
  if (!a) return json({ error: "Please sign in again." }, 401);

  if (action === "me") return json({ profile: profile(a.account) });

  if (action === "update_profile") {
    const firstName = cleanName(body.first_name);
    if (firstName.length < 2) return json({ error: "Your first name is required (at least 2 letters)." }, 400);
    // Only the two name fields are written, so nothing sent from the app can ever change the role.
    const res = await rest(`pastq_accounts?id=eq.${a.account.id}`, {
      method: "PATCH",
      headers: { Prefer: "return=representation" },
      body: JSON.stringify({ first_name: firstName, last_name: cleanName(body.last_name) }),
    });
    if (!res.ok) return json({ error: "Could not save your profile." }, 500);
    return json({ profile: profile((await res.json())[0]) });
  }

  if (action === "change_password") {
    const oldPw = String(body.old_password ?? "");
    const newPw = String(body.new_password ?? "");
    if (newPw.length < 6 || newPw.length > 128) return json({ error: "New password must be 6 to 128 characters." }, 400);
    if ((await countEvents("login_fail", a.account.email, 900000)) >= 5) return json({ error: "Too many failed attempts. Wait 15 minutes." }, 429);
    const r = await rest(`pastq_accounts?id=eq.${a.account.id}&select=password_hash`);
    const row = (await r.json())?.[0];
    if (!row || !(await verifyPassword(oldPw, row.password_hash))) {
      await addEvent("login_fail", a.account.email);
      return json({ error: "Current password is wrong." }, 401);
    }
    await rest(`pastq_accounts?id=eq.${a.account.id}`, { method: "PATCH", headers: { Prefer: "return=minimal" }, body: JSON.stringify({ password_hash: await hashPassword(newPw) }) });
    await rest(`pastq_sessions?account_id=eq.${a.account.id}&token_hash=neq.${a.tokenHash}`, { method: "DELETE" });
    return json({ ok: true });
  }

  if (action === "logout") {
    await rest(`pastq_sessions?token_hash=eq.${a.tokenHash}`, { method: "DELETE" });
    return json({ ok: true });
  }

  if (action === "delete_account") {
    await rest(`pastq_accounts?id=eq.${a.account.id}`, { method: "DELETE" });
    return json({ ok: true });
  }

  // ----- teachers -----

  // Where the person stands: their role, and their latest request (pending, approved, rejected or removed).
  if (action === "teacher_status") {
    const latest = await latestRequest(a.account.id);
    return json({ role: a.account.role ?? "student", request: latest, reapply_after: reapplyAfter(latest) });
  }

  if (action === "teacher_request") {
    if (a.account.role === "teacher") return json({ error: "You are already a teacher." }, 409);
    const org = cleanText(body.org_name, 120);
    const phone = cleanText(body.phone, 30);
    const reason = cleanText(body.reason, 600);
    if (org.length < 2) return json({ error: "Enter your school or organisation." }, 400);
    if (phone && !/^[0-9+()\-\s]{6,30}$/.test(phone)) return json({ error: "That phone number does not look right." }, 400);
    if (reason.length < 10) return json({ error: "Tell the admin briefly why you want to be a teacher." }, 400);
    if ((await countEvents("teacher_req", a.account.id, 86400000)) >= 3) return json({ error: "You have sent several requests today. Try again tomorrow." }, 429);

    const last = await latestRequest(a.account.id);
    if (last?.status === "pending") return json({ error: "Your request is already waiting for the admin." }, 409);
    const wait = reapplyAfter(last);
    if (wait) return json({ error: "You can ask again after your waiting period.", reapply_after: wait }, 429);

    const res = await rest("pastq_teacher_requests", {
      method: "POST", headers: { Prefer: "return=representation" },
      body: JSON.stringify({ account_id: a.account.id, org_name: org, phone, reason }),
    });
    if (res.status === 409) return json({ error: "Your request is already waiting for the admin." }, 409);
    if (!res.ok) return json({ error: "Could not send your request. Try again." }, 500);
    await addEvent("teacher_req", a.account.id);
    const row = (await res.json())[0];
    return json({ ok: true, request: { id: row.id, org_name: row.org_name, status: row.status, decision_note: row.decision_note, created_at: row.created_at, decided_at: row.decided_at } });
  }

  // Takes back a request that has not been decided yet.
  if (action === "teacher_cancel") {
    await rest(`pastq_teacher_requests?account_id=eq.${a.account.id}&status=eq.pending`, { method: "DELETE", headers: { Prefer: "return=minimal" } });
    return json({ ok: true });
  }

  return json({ error: "Unknown action." }, 400);
});
