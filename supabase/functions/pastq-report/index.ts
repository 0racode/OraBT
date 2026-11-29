import "jsr:@supabase/functions-js/edge-runtime.d.ts";

// Players report a faulty question (wrong answer key, wrong/missing option, typo, missing picture...).
// Reports are stored in pastq_reports. A question moves into the admin review queue (review_status = disputed)
// once TWO different reporters have an open report on it, whatever its current status.
// Admins read the reasons with action admin_reports and the queue size with admin_counts
// (both need the same admin token as pastq-live, and only the MAIN admin's: teacher tokens are refused here,
// because the question bank is shared and only the main admin reviews it).

const URL = Deno.env.get("SUPABASE_URL")!;
const KEY = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const REPORTS_NEEDED = 2;

const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, apikey, content-type, x-admin-token",
};
const json = (b: unknown, s = 200) =>
  new Response(JSON.stringify(b), { status: s, headers: { ...cors, "Content-Type": "application/json" } });
const fail = (m: string, s = 400) => json({ error: m }, s);
const rest = (path: string, init: RequestInit = {}) =>
  fetch(`${URL}/rest/v1/${path}`, {
    ...init,
    headers: { apikey: KEY, Authorization: `Bearer ${KEY}`, "Content-Type": "application/json", ...(init.headers ?? {}) },
  });
const get = async (path: string): Promise<any[]> => {
  const r = await rest(path);
  const v = r.ok ? await r.json() : [];
  return Array.isArray(v) ? v : [];
};
const hex = (buf: ArrayBuffer) => [...new Uint8Array(buf)].map((x) => x.toString(16).padStart(2, "0")).join("");
const sha256 = async (s: string) => hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
const enc = encodeURIComponent;
const clip = (s: unknown, n: number) => String(s ?? "").slice(0, n);
const ID = /^[a-z]+-?\d+$/;
const REASONS = ["wrong_key", "wrong_option", "question_error", "missing_media", "duplicate", "other"];

async function eventCount(kind: string, key: string, minutes: number): Promise<number> {
  const since = new Date(Date.now() - minutes * 60000).toISOString();
  const r = await rest(`pastq_events?kind=eq.${kind}&key=eq.${key}&at=gte.${enc(since)}&select=id`, { headers: { Prefer: "count=exact", Range: "0-0" } });
  return Number((r.headers.get("content-range") ?? "*/0").split("/")[1]) || 0;
}

// Main admin only: account_id is null on the main admin's tokens and set on a teacher's.
async function isAdmin(req: Request): Promise<boolean> {
  const t = req.headers.get("x-admin-token") ?? "";
  if (t.length < 20) return false;
  const rows = await get(`pastq_admin_tokens?token_hash=eq.${await sha256(t)}&account_id=is.null&expires_at=gt.${enc(new Date().toISOString())}&select=token_hash`);
  return rows.length > 0;
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: cors });
  if (req.method !== "POST") return fail("Use POST.", 405);
  let body: any;
  try { body = await req.json(); } catch { return fail("Bad request."); }
  const action = String(body?.action ?? "report");

  try {
    if (action === "admin_reports") {
      if (!(await isAdmin(req))) return fail("Admin sign-in expired. Log in again.", 401);
      const ids: string[] = (Array.isArray(body.ids) ? body.ids : []).map((x: unknown) => String(x)).filter((x: string) => ID.test(x)).slice(0, 50);
      if (ids.length === 0) return json({ reports: {} });
      const rows = await get(`pastq_reports?question_id=in.(${ids.join(",")})&status=eq.open&select=question_id,reason,note,created_at&order=created_at.desc&limit=500`);
      const out: Record<string, any[]> = {};
      for (const r of rows) {
        (out[r.question_id] ??= []);
        if (out[r.question_id].length < 10) out[r.question_id].push({ reason: r.reason, note: r.note, created_at: r.created_at });
      }
      return json({ reports: out });
    }

    if (action === "admin_counts") {
      // How many questions are still waiting for review (disputed + could not verify), plus how many the AI has not checked yet.
      if (!(await isAdmin(req))) return fail("Admin sign-in expired. Log in again.", 401);
      const count = async (filter: string) => {
        const r = await rest(`pastq_questions?${filter}&select=id`, { headers: { Prefer: "count=exact", Range: "0-0" } });
        return Number((r.headers.get("content-range") ?? "*/0").split("/")[1]) || 0;
      };
      const [disputed, unverifiable, unchecked] = await Promise.all([
        count("review_status=eq.disputed"), count("review_status=eq.unverifiable"), count("review_status=eq.unchecked"),
      ]);
      return json({ disputed, unverifiable, unchecked });
    }

    if (action !== "report") return fail("Unknown action.");

    const id = String(body.id ?? "");
    if (!ID.test(id)) return fail("Unknown question.");
    const reason = String(body.reason ?? "");
    if (!REASONS.includes(reason)) return fail("Choose what is wrong with the question.");
    const note = clip(body.note, 300).trim();

    const ip = (await sha256((req.headers.get("x-forwarded-for") ?? "unknown").split(",")[0].trim())).slice(0, 24);
    const device = clip(body.device, 64);
    const reporter = /^[A-Za-z0-9-]{16,64}$/.test(device) ? (await sha256(device)).slice(0, 24) : ip;

    if ((await eventCount("report", ip, 60)) >= 40) return fail("You've sent a lot of reports. Please try again later.", 429);

    const q = (await get(`pastq_questions?id=eq.${id}&select=id,review_status`))[0];
    if (!q) return fail("This question isn't in the cloud library yet. Use Download > Sync from cloud, then report it again.", 404);

    const up = await rest("pastq_reports?on_conflict=question_id,reporter", {
      method: "POST", headers: { Prefer: "resolution=merge-duplicates,return=minimal" },
      body: JSON.stringify({ question_id: id, reason, note, reporter, status: "open", created_at: new Date().toISOString() }),
    });
    if (!up.ok) return fail("Could not save your report. Try again.", 500);
    await rest("pastq_events", { method: "POST", headers: { Prefer: "return=minimal" }, body: JSON.stringify({ kind: "report", key: ip }) });

    // Move the question into the admin review queue once enough different people have reported it.
    let flagged = false;
    if (q.review_status === "disputed" || q.review_status === "unverifiable") {
      flagged = true;
    } else {
      const open = await get(`pastq_reports?question_id=eq.${id}&status=eq.open&select=reporter&limit=10`);
      if (new Set(open.map((r) => r.reporter)).size >= REPORTS_NEEDED) {
        await rest(`pastq_questions?id=eq.${id}`, {
          method: "PATCH", headers: { Prefer: "return=minimal" }, body: JSON.stringify({ review_status: "disputed" }),
        });
        flagged = true;
      }
    }
    return json({ ok: true, flagged });
  } catch (e) {
    return fail((e as Error).message || "Something went wrong.", 500);
  }
});
