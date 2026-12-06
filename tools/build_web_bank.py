#!/usr/bin/env python3
"""Builds the question bank the WEB app uses: the whole cloud library (pastq_questions), not only the questions bundled in the
Android app. Run by the "Publish web app" workflow at every deploy.

Usage: build_web_bank.py OUT.json

- Reads the public table through the same read-only publishable key the apps use (no secret needed).
- Leaves out questions whose answer key is disputed or unverifiable (they stay in the cloud and come back once the admin confirms
  them, because the next build picks them up).
- Writes the same fields as the bundled questions.json; empty optional fields (e, image, section, solution) are left out to save space.
- Exits with an error if the library looks truncated, so the workflow can fall back to the bundled questions instead of publishing
  a half-empty bank.
Env: MIN_QUESTIONS (default 15000).
"""
import collections, json, os, sys, time, urllib.error, urllib.request

BASE = "https://wyzswbklytklzbcmihsh.supabase.co/rest/v1/pastq_questions"
KEY = "sb_publishable_E21JIx3tbNTX9K3bhR6Ieg_fZRL1xqj"  # public, read-only (same key as the apps)
FIELDS = ["id", "subject", "question", "a", "b", "c", "d", "e", "answer", "section", "solution", "type", "year", "image", "topic"]
OPTIONAL = {"e", "section", "solution", "image", "topic"}
# "topic" (topic-by-topic study) is read when the column exists; if the library has no such column yet the bank is built without it.
PAGE = 1000
MIN_QUESTIONS = int(os.environ.get("MIN_QUESTIONS", "15000"))


def fetch(offset, fields=None):
    url = (f"{BASE}?select={','.join(fields or FIELDS)}&review_status=not.in.(disputed,unverifiable)"
           f"&order=id.asc&limit={PAGE}&offset={offset}")
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={"apikey": KEY, "Authorization": f"Bearer {KEY}"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 400 and fields is None and "topic" in FIELDS:
                print("  library has no topic column; building without topics", file=sys.stderr)
                FIELDS.remove("topic")
                return fetch(offset)
            print(f"  page at {offset}: {e} (try {attempt + 1}/5)", file=sys.stderr)
            time.sleep(2 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            print(f"  page at {offset}: {e} (try {attempt + 1}/5)", file=sys.stderr)
            time.sleep(2 * (attempt + 1))
    raise SystemExit(f"Could not read the question library at offset {offset}")


def main(out):
    rows, seen, offset = [], set(), 0
    while True:
        page = fetch(offset)
        for q in page:
            if q["id"] in seen:
                continue
            seen.add(q["id"])
            rows.append({k: v for k, v in q.items() if v is not None and not (k in OPTIONAL and str(v).strip() == "")})
        if len(page) < PAGE:
            break
        offset += PAGE
    if len(rows) < MIN_QUESTIONS:
        raise SystemExit(f"Only {len(rows)} questions came back (expected at least {MIN_QUESTIONS}); not writing {out}")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, separators=(",", ":"))
    size = os.path.getsize(out)
    print(f"{len(rows)} questions in {len({q['subject'] for q in rows})} subjects, {size / 1e6:.1f} MB -> {out}")
    print("with topic:", sum(1 for q in rows if q.get("topic")))
    print("by type:", dict(collections.Counter(q.get("type", "") for q in rows).most_common()))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
