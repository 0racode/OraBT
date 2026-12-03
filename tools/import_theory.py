#!/usr/bin/env python3
"""Import theory / practical past questions into Supabase (table public.pastq_theory).

Usage:
  python3 tools/import_theory.py FILE.json|FILE.jsonl|FILE.csv            # dry run: validates and prints a summary
  SUPABASE_SERVICE_KEY=... python3 tools/import_theory.py FILE --apply     # writes to Supabase

Only import questions from sources that gave permission (see THIRD_PARTY.md) and always fill `source`
(and `source_url` when there is a page to link to). The service key is read from the environment only; never commit it.
Re-running is safe: each question gets a stable id from its content, so the same question is updated, not duplicated.

Fields (names are case-insensitive; CSV needs a header row):
  subject*, question* (or at least one part), exam_type, year, kind (theory|practical, default theory), number,
  parts (JSON list of {"label","text","marks","answer"}; in CSV a JSON string), answer, answer_status, image, answer_image,
  specimens (the list of specimens given for a practical paper), source, source_url
"""
import csv, hashlib, json, os, re, sys, urllib.request, urllib.error

PROJECT_URL = os.environ.get("SUPABASE_URL", "https://wyzswbklytklzbcmihsh.supabase.co")
TYPE_MAP = {"jamb": "utme", "waec": "wassce", "wassce": "wassce", "utme": "utme", "neco": "neco",
            "post-utme": "post-utme", "postutme": "post-utme", "post utme": "post-utme"}
KINDS = {"theory", "practical"}
SUBJECT_ALIASES = {"christian religious knowledge crk": "Christian Religious Studies", "islamic religious knowledge irk": "Islamic Religious Studies",
                   "literature in english": "Literature in English", "accounts principles of accounts": "Accounting",
                   "accounting principles of accounts": "Accounting", "food and nutrition": "Food and Nutrition"}
BATCH = 200


def norm(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def load(path):
    text = open(path, encoding="utf-8-sig").read()
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        return [{(k or "").strip().lower(): v for k, v in r.items()} for r in csv.DictReader(text.splitlines())]
    if ext == ".jsonl":
        return [json.loads(l) for l in text.splitlines() if l.strip()]
    data = json.loads(text)
    if isinstance(data, dict):
        data = data.get("questions", [])
    return [{str(k).lower(): v for k, v in r.items()} for r in data]


def clean_parts(raw, problems, where):
    if raw in (None, "", []):
        return []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            problems.append(f"{where}: parts is not valid JSON"); return []
    if not isinstance(raw, list):
        problems.append(f"{where}: parts must be a list"); return []
    out = []
    for p in raw:
        if isinstance(p, str):
            p = {"text": p}
        if not isinstance(p, dict) or not norm(p.get("text")):
            problems.append(f"{where}: a part has no text"); continue
        out.append({"label": norm(p.get("label")), "text": str(p["text"]).strip(),
                    "marks": p.get("marks") if p.get("marks") not in ("", None) else None,
                    "answer": str(p.get("answer") or "").strip()})
    return out


def build(raw, n, problems):
    where = f"row {n}"
    subject = norm(raw.get("subject"))
    subject = SUBJECT_ALIASES.get(subject.lower(), subject)
    question = str(raw.get("question") or "").strip()
    parts = clean_parts(raw.get("parts"), problems, where)
    if not subject:
        problems.append(f"{where}: no subject"); return None
    if not question and not parts:
        problems.append(f"{where}: no question text"); return None
    kind = norm(raw.get("kind") or "theory").lower()
    if kind not in KINDS:
        problems.append(f"{where}: kind must be theory or practical, got '{kind}'"); return None
    et = norm(raw.get("exam_type")).lower()
    et = TYPE_MAP.get(et, et)
    year = norm(raw.get("year"))
    number = norm(raw.get("number"))
    images = [u.strip() for u in str(raw.get("image") or "").replace(",", "\n").split() if u.strip()]
    bad = [u for u in images if not u.startswith("https://")]
    if bad:
        problems.append(f"{where}: image links must start with https:// (dropped {len(bad)})")
    status = norm(raw.get("answer_status")).lower()
    if status not in ("", "ai_draft", "confirmed"):
        problems.append(f"{where}: answer_status must be ai_draft or confirmed, got '{status}'"); status = ""
    has_ans = bool(str(raw.get("answer") or "").strip() or any(p["answer"] for p in parts))
    status = status if has_ans else ""
    key = "|".join([subject.lower(), et, year, kind, number, norm(question or parts[0]["text"]).lower()])
    return {
        "id": "theory-" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:14],
        "subject": subject, "exam_type": et, "year": year, "kind": kind, "number": number,
        "question": question, "parts": parts, "answer": str(raw.get("answer") or "").strip(),
        "image": "\n".join(u for u in images if u.startswith("https://")),
        "source": norm(raw.get("source")), "source_url": norm(raw.get("source_url")),
        "answer_status": status,
        "specimens": str(raw.get("specimens") or "").strip(),
        "answer_image": "\n".join(u.strip() for u in str(raw.get("answer_image") or "").replace(",", "\n").split() if u.strip().startswith("https://")),
    }


def has_answer(r):
    return bool(r["answer"] or any(p["answer"] for p in r["parts"]))


def auth_headers(key, extra):
    # New-style secret keys (sb_secret_...) are not JWTs: send them as the apikey only. Legacy service_role keys (JWTs)
    # are also sent as the bearer token, as before.
    h = {"apikey": key, **extra}
    if not key.startswith("sb_secret_"):
        h["Authorization"] = f"Bearer {key}"
    return h


def post(batch, key, label):
    body = json.dumps(batch).encode("utf-8")
    req = urllib.request.Request(
        f"{PROJECT_URL}/rest/v1/pastq_theory?on_conflict=id", data=body, method="POST",
        headers=auth_headers(key, {"Content-Type": "application/json", "Prefer": "resolution=merge-duplicates,return=minimal"}))
    try:
        urllib.request.urlopen(req, timeout=60).read()
    except urllib.error.HTTPError as e:
        sys.exit(f"Upload failed ({label}): HTTP {e.code} {e.read().decode('utf-8', 'replace')[:300]}")


def upload(rows, key):
    # Rows that arrive WITHOUT an answer must never blank an answer that is already stored (an AI draft or a confirmed one),
    # so they are sent without the answer columns; a re-import then only refreshes the question text, picture and source.
    with_ans = [r for r in rows if has_answer(r)]
    without = [{k: v for k, v in r.items() if k not in ("answer", "answer_status")} for r in rows if not has_answer(r)]
    done = 0
    for name, group in (("with answers", with_ans), ("without answers", without)):
        for i in range(0, len(group), BATCH):
            post(group[i:i + BATCH], key, name)
            done += len(group[i:i + BATCH])
            print(f"  uploaded {done}/{len(rows)}", flush=True)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(__doc__)
    apply = "--apply" in sys.argv
    problems, rows, seen = [], [], set()
    for n, raw in enumerate(load(args[0]), start=1):
        row = build(raw, n, problems)
        if row and row["id"] not in seen:
            seen.add(row["id"]); rows.append(row)
        elif row:
            problems.append(f"row {n}: duplicate of an earlier row, skipped")
    no_source = sum(1 for r in rows if not r["source"])
    no_answer = sum(1 for r in rows if not r["answer"] and not any(p["answer"] for p in r["parts"]))
    print(f"{len(rows)} valid question(s); {len(problems)} problem(s).")
    by = {}
    for r in rows:
        by[(r["subject"], r["kind"])] = by.get((r["subject"], r["kind"]), 0) + 1
    for (s, k), c in sorted(by.items()):
        print(f"  {s} ({k}): {c}")
    if no_source:
        print(f"WARNING: {no_source} question(s) have no source credit. Fill `source` before publishing.")
    if no_answer:
        print(f"Note: {no_answer} question(s) have no model answer yet (the app will say so).")
    for p in problems[:30]:
        print("  -", p)
    if not apply:
        print("Dry run only. Add --apply (with SUPABASE_SERVICE_KEY set) to write to Supabase.")
        return
    key = os.environ.get("SUPABASE_SERVICE_KEY", "")
    if not key:
        sys.exit("Set SUPABASE_SERVICE_KEY in your shell first (Supabase dashboard > Settings > API Keys). Do not commit it.")
    if not rows:
        sys.exit("Nothing to upload.")
    upload(rows, key)
    print("Done.")


if __name__ == "__main__":
    main()
