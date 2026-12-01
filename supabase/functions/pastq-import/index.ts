import "jsr:@supabase/functions-js/edge-runtime.d.ts";

// Temporary: loads a MySchool collection file from the project's public data branch (written permission on file).
// mode "images": only attaches picture links to questions that are already in the library.
// mode "sections": only fills in the instruction/passage (section) of questions already in the library that have none.
// Most questions have 4 options (a-d); NECO ones commonly have a 5th (e), kept when present.
const URL_ = Deno.env.get("SUPABASE_URL")!;
const KEY = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const rest = (path: string, init: RequestInit = {}, ms = 30000) =>
  fetch(`${URL_}/rest/v1/${path}`, { ...init, signal: AbortSignal.timeout(ms), headers: { apikey: KEY, Authorization: `Bearer ${KEY}`, "Content-Type": "application/json", ...(init.headers ?? {}) } });

const SUBJECT: Record<string, string> = {
  "biology": "Biology", "chemistry": "Chemistry", "physics": "Physics", "mathematics": "Mathematics",
  "english-language": "English Language", "economics": "Economics", "government": "Government", "commerce": "Commerce",
  "accounting-principles-of-accounts": "Accounting", "accounts-principles-of-accounts": "Accounting", "geography": "Geography", "literature-in-english": "Literature in English",
  "christian-religious-knowledge-crk": "Christian Religious Studies", "islamic-religious-knowledge-irk": "Islamic Religious Studies",
  "civic-education": "Civic Education", "agricultural-science": "Agricultural Science", "history": "History",
  "further-mathematics": "Further Mathematics", "insurance": "Insurance",
  // Added 2026-11-30: the other subjects MySchool offers
  "animal-husbandry": "Animal Husbandry", "fine-arts": "Fine Arts", "music": "Music", "french": "French", "yoruba": "Yoruba",
  "igbo": "Igbo", "arabic": "Arabic", "home-economics": "Home Economics", "hausa": "Hausa", "book-keeping": "Book Keeping",
  "data-processing": "Data Processing", "catering-craft-practice": "Catering Craft Practice", "computer-studies": "Computer Studies",
  "marketing": "Marketing", "physical-education": "Physical Education", "office-practice": "Office Practice",
  "technical-drawing": "Technical Drawing", "food-and-nutrition": "Food and Nutrition", "home-management": "Home Management",
};
const TYPE: Record<string, string> = { jamb: "utme", waec: "wassce", neco: "neco" };
const clean = (s: unknown) => String(s ?? "").replace(/\s+/g, " ").trim();
const pics = (s: unknown) => String(s ?? "").split("\n").map((u) => u.trim()).filter((u) => /^https:\/\/myschool\.ng\/storage\/classroom\//.test(u)).join("\n");

// Instruction/passage text shown above a question. Keeps line breaks and the light markup the apps understand (b, i, u, sub, sup).
const sec = (s: unknown) => String(s ?? "").replace(/\r/g, "").replace(/[ \t]+\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim().slice(0, 20000);

async function work(file: string, mode: string) {
  console.log("start", file, mode);
  const r = await fetch(`https://raw.githubusercontent.com/0racode/OraBT/collected/myschool/${file}`, { signal: AbortSignal.timeout(30000) });
  if (!r.ok) throw new Error(`fetch ${r.status}`);
  const rows = (await r.text()).split("\n").filter((l) => l.trim()).map((l) => JSON.parse(l));

  if (mode === "images") {
    const items = rows.map((x) => ({ id: `ms${x.src_id}`, image: pics(x.image) })).filter((x) => x.image);
    console.log("pictures", items.length);
    let total = 0;
    for (let i = 0; i < items.length; i += 200) {
      const res = await rest("rpc/pastq_set_images", { method: "POST", body: JSON.stringify({ items: items.slice(i, i + 200) }) });
      const t = await res.text();
      console.log("images batch", i, res.status, t.slice(0, 100));
      if (!res.ok) return;
      total += Number(t) || 0;
    }
    console.log("done, attached", total);
    return;
  }

  if (mode === "sections") {
    const items = rows.map((x) => ({ id: `ms${x.src_id}`, section: sec(x.section) })).filter((x) => x.section);
    console.log("sections", items.length);
    let total = 0;
    for (let i = 0; i < items.length; i += 100) {
      const res = await rest("rpc/pastq_set_sections", { method: "POST", body: JSON.stringify({ items: items.slice(i, i + 100) }) });
      const t = await res.text();
      console.log("sections batch", i, res.status, t.slice(0, 100));
      if (!res.ok) return;
      total += Number(t) || 0;
    }
    console.log("done, filled", total);
    return;
  }

  const out: any[] = [];
  const ids = new Set<string>();
  for (const x of rows) {
    const subject = SUBJECT[String(x.subject)];
    const type = TYPE[String(x.exam_type)];
    if (!subject || !type) continue;
    const e = clean(x.e);
    const q = { question: clean(x.question), a: clean(x.a), b: clean(x.b), c: clean(x.c), d: clean(x.d), e, answer: String(x.answer ?? "").toLowerCase() };
    // Short questions are real (a Yoruba or Hausa phrase, a single word, an IPA sound), so they are kept. Skipped: an empty
    // stem and text with no letter in it. A bare number such as "...1..." or "-71-" is a gap in a passage: kept only when the
    // question comes with that passage (section). A stem that is only punctuation but comes with a picture (the question IS
    // the picture) gets a standing instruction.
    const section = sec(x.section);
    const gap = /^[\s.\-_]*\d+[\s.\-_]*$/.test(q.question);
    if (/^[\s.\-_]*$/.test(q.question) && pics(x.image)) q.question = "Study the picture, then choose the correct answer.";
    else if (q.question.length < 3 || (gap && !section) || (!gap && !/\p{L}/u.test(q.question))) continue;
    if (!q.a || !q.b || !q.c || !q.d || ["a", "b", "c", "d", "e"].indexOf(q.answer) < 0) continue;
    if (q.answer === "e" && !q.e) continue;
    const id = `ms${x.src_id}`;
    if (ids.has(id)) continue;
    ids.add(id);
    const sol = clean(x.explanation);
    out.push({ id, subject, ...q, section, solution: sol.length >= 20 ? sol : "", type, year: String(x.year ?? ""), image: pics(x.image), review_status: "unchecked" });
  }
  console.log("prepared", out.length);
  for (let i = 0; i < out.length; i += 500) {
    const t0 = Date.now();
    const res = await rest("pastq_questions?on_conflict=id", {
      method: "POST", headers: { Prefer: "resolution=ignore-duplicates,return=minimal" }, body: JSON.stringify(out.slice(i, i + 500)),
    });
    console.log("batch", i, res.status, Date.now() - t0, "ms", res.ok ? "" : (await res.text()).slice(0, 200));
    if (!res.ok) return;
  }
  console.log("done", out.length);
}

Deno.serve(async (req) => {
  const body = await req.json().catch(() => ({}));
  const file = String(body.file ?? "");
  if (!/^run-\d+\.jsonl$/.test(file)) return new Response(JSON.stringify({ error: "bad file" }), { status: 400 });
  const mode = body.mode === "images" ? "images" : body.mode === "sections" ? "sections" : "full";
  const p = work(file, mode).catch((e) => console.log("FAILED", (e as Error).message));
  const rt = (globalThis as any).EdgeRuntime;
  if (rt?.waitUntil) rt.waitUntil(p);
  return new Response(JSON.stringify({ started: true, file, mode }), { status: 202, headers: { "Content-Type": "application/json" } });
});
