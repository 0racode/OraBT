#!/usr/bin/env python3
"""Classify questions into topics with Gemini, by reading each question (not by keywords).

  SUPABASE_SERVICE_KEY=... python3 tools/ai_topics.py --subject Biology --table theory            # dry run
  SUPABASE_SERVICE_KEY=... python3 tools/ai_topics.py --subject Biology --table theory --apply

Rows come from public.pastq_questions (--table questions) or public.pastq_theory (--table theory), ordered by id.
The topic names are read from public.pastq_topics, so the model can only answer with a name that exists (or "Other").
Results are saved with pastq_set_topics. It never calls pastq_assign_topics, so other rows are left alone.
The Gemini key is read from the Supabase vault (the same key the pastq-theory function uses); it is never printed.

Options:
  --offset N --limit N   work on a slice of the ordered rows (default: all)
  --only-other           only rows whose topic is currently 'Other' or empty
  --batch N              questions per Gemini call (default 25)
  --max-calls N          stop after this many Gemini calls (default 60) so the shared free quota is never drained
"""
import argparse, json, os, sys, time, urllib.parse, urllib.request, urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import import_theory as it

URL = it.PROJECT_URL
MODELS = os.environ.get("GEMINI_MODELS", "gemini-2.5-flash,gemini-3.5-flash,gemini-3.5-flash-lite,gemini-3.1-flash-lite").split(",")
STEM_CHARS = 700


def rest(path, key, body=None, method=None):
    headers = it.auth_headers(key, {"Content-Type": "application/json"})
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(f"{URL}/rest/v1/{path}", data=data, headers=headers,
                                 method=method or ("POST" if data is not None else "GET"))
    return json.loads(urllib.request.urlopen(req, timeout=120).read().decode("utf-8") or "null")


def fetch_rows(table, subject, key, offset, limit, only_other, only_unsorted=False):
    tbl = "pastq_questions" if table == "questions" else "pastq_theory"
    cols = "id,question,a,b,c,d,e,answer,topic" if table == "questions" else "id,kind,question,parts,topic"
    rows, off = [], offset
    while True:
        n = 500 if limit is None else min(500, offset + limit - off)
        if n <= 0:
            break
        q = f"{tbl}?select={cols}&subject=eq.{urllib.parse.quote(subject)}{'&topic_ai=eq.false' if only_unsorted else ''}&order=id&offset={off}&limit={n}"
        page = rest(q, key)
        rows += page
        if len(page) < n:
            break
        off += n
    if only_other:
        rows = [r for r in rows if not r.get("topic") or r["topic"] == "Other"]
    return rows


def describe(table, r):
    stem = (r.get("question") or "").strip()[:STEM_CHARS]
    if table == "questions":
        opts = "; ".join(f"{k.upper()}) {r[k]}" for k in "abcde" if r.get(k))
        return f"[{r['id']}] {stem}\n   options: {opts[:400]}\n   answer: {r.get('answer')}"
    parts = r.get("parts")
    extra = f"\n   parts: {json.dumps(parts, ensure_ascii=False)[:500]}" if parts else ""
    return f"[{r['id']}] ({r.get('kind') or ''}) {stem}{extra}"


SYSTEM = ("You sort Nigerian secondary-school past exam questions (WAEC, NECO, UTME) into syllabus topics. For each question choose the ONE "
          "topic of the main concept it tests, judged by what is being asked, not by words that merely appear. Use 'Other' only when no "
          "topic fits (it must be rare). Where the question depends on a missing diagram, decide from the wording. "
          "Tie-break: pick the topic where a teacher would teach the concept (e.g. an enzyme in the stomach belongs to digestion).")


def load_hints(subject):
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "topic_hints.json"), encoding="utf-8") as f:
            return json.load(f).get(subject, {})
    except (OSError, json.JSONDecodeError):
        return {}


def ask_gemini(key, topics, items_text, ids, hints=None):
    hints = hints or {}
    topic_lines = "\n".join(f"- {t}" + (f": {hints[t]}" if t in hints else "") for t in topics)
    schema = {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
        "id": {"type": "STRING", "enum": ids},
        "topic": {"type": "STRING", "enum": topics + ["Other"]}}, "required": ["id", "topic"]}}
    body = {"systemInstruction": {"parts": [{"text": SYSTEM + "\n\nTopics (name: what belongs in it):\n" + topic_lines}]},
            "contents": [{"role": "user", "parts": [{"text": items_text}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "responseSchema": schema}}
    last = None
    for m in MODELS:
        req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                                     data=json.dumps(body).encode("utf-8"),
                                     headers={"x-goog-api-key": key, "Content-Type": "application/json"})
        try:
            res = json.loads(urllib.request.urlopen(req, timeout=180).read().decode("utf-8"))
            return json.loads(res["candidates"][0]["content"]["parts"][0]["text"]), m
        except urllib.error.HTTPError as e:
            last = e.code
            if e.code in (429, 503):
                continue  # this model is out of quota or busy: try the next one
            raise
        except (KeyError, IndexError, json.JSONDecodeError) as e:
            last = repr(e)
            continue
    raise RuntimeError(f"No Gemini model answered (last: {last})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--subject", required=True, help="a subject name, or 'all' for every subject in pastq_topics")
    ap.add_argument("--table", choices=["questions", "theory"], required=True)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--only-other", action="store_true")
    ap.add_argument("--only-unsorted", action="store_true", help="only rows the AI has not sorted yet (topic_ai is false): resumes an earlier run")
    ap.add_argument("--batch", type=int, help="questions per call (default 40 objective, 25 theory)")
    ap.add_argument("--max-calls", type=int, default=60, help="Gemini calls in this whole run")
    ap.add_argument("--max-failures", type=int, default=6, help="stop after this many failed calls in a row (the daily quota is probably used up)")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    batch = a.batch or (40 if a.table == "questions" else 25)

    key = os.environ.get("SUPABASE_SERVICE_KEY")
    if not key:
        sys.exit("SUPABASE_SERVICE_KEY is not set.")
    gem = rest("rpc/pastq_secret", key, {"secret_name": "GEMINI_API_KEY"})
    if not gem:
        sys.exit("No GEMINI_API_KEY in the vault.")
    if a.subject == "all":
        subjects = []
        for t in rest("pastq_topics?select=subject&order=subject", key):
            if t["subject"] not in subjects:
                subjects.append(t["subject"])
    else:
        subjects = [a.subject]

    state = {"calls": 0, "fails": 0, "stop": False}
    grand = {}
    for subject in subjects:
        if state["stop"]:
            break
        run_subject(a, subject, a.table, batch, key, gem, state, grand)
    total = sum(grand.values()) or 1
    print(f"\nAll subjects: {sum(grand.values())} rows answered; 'Other' {grand.get('Other', 0)} ({100 * grand.get('Other', 0) / total:.1f}%); Gemini calls {state['calls']}", flush=True)
    if state["stop"]:
        print("Run stopped early (call limit or repeated failures). Start it again with --only-unsorted to continue.", flush=True)


def run_subject(a, subject, table, batch, key, gem, state, grand):
    topics = [t["topic"] for t in rest(f"pastq_topics?select=topic,sort&subject=eq.{urllib.parse.quote(subject)}&order=sort", key)]
    if not topics:
        print(f"{subject}: no topic list, skipped", flush=True)
        return
    hints = load_hints(subject)
    rows = fetch_rows(table, subject, key, a.offset, a.limit, a.only_other, a.only_unsorted)
    print(f"\n== {subject} / {table}: {len(rows)} rows to classify; {len(topics)} topics; apply={a.apply}", flush=True)
    counts, changed = {}, 0
    for i in range(0, len(rows), batch):
        if state["calls"] >= a.max_calls:
            print(f"Stopped at the call limit ({a.max_calls}).", flush=True)
            state["stop"] = True
            break
        if state["fails"] >= a.max_failures:
            print(f"{state['fails']} failed calls in a row: stopping.", flush=True)
            state["stop"] = True
            break
        chunk = rows[i:i + batch]
        ids = [r["id"] for r in chunk]
        state["calls"] += 1
        try:
            out, model = ask_gemini(gem, topics, "\n\n".join(describe(table, r) for r in chunk), ids, hints)
        except Exception as e:  # a failed chunk is left as it was (and is picked up by --only-unsorted later)
            state["fails"] += 1
            print(f"rows {a.offset + i}-{a.offset + i + len(chunk) - 1}: skipped ({e})", flush=True)
            time.sleep(15)
            continue
        state["fails"] = 0
        idset = set(ids)
        by_id = {o["id"]: o["topic"] for o in out if o.get("id") in idset}
        old = {r["id"]: r.get("topic") for r in chunk}
        items = [{"table": table, "id": k, "topic": v} for k, v in by_id.items()]
        for v in by_id.values():
            counts[v] = counts.get(v, 0) + 1
            grand[v] = grand.get(v, 0) + 1
        changed += sum(1 for k, v in by_id.items() if old.get(k) != v)
        saved = "dry run"
        if a.apply and items:
            n = rest("rpc/pastq_set_topics", key, {"items": items})
            saved = f"saved {n}/{len(items)}"
        print(f"rows {a.offset + i}-{a.offset + i + len(chunk) - 1} via {model}: {len(by_id)} answered, {len(chunk) - len(by_id)} missing, {saved}", flush=True)
        time.sleep(4)  # stay well under the free per-minute limit
    total = sum(counts.values()) or 1
    print(f"{subject} / {table}: 'Other' {counts.get('Other', 0)} ({100 * counts.get('Other', 0) / total:.1f}%), topic changed on {changed} rows", flush=True)
    for t, n in sorted(counts.items(), key=lambda x: -x[1])[:30]:
        print(f"  {n:4d}  {t}", flush=True)


if __name__ == "__main__":
    main()
