#!/usr/bin/env python3
"""Refreshes the questions bundled in the Android app (app/src/main/assets/questions.json) from the cloud library.

The SET of bundled questions stays the same (so the APK does not grow); every bundled question that is in the cloud gets the cloud's
current text, options, answer key, section, solution, picture, type and year. A bundled question is left exactly as it is when
the cloud copy is disputed or unverifiable (its key is being reviewed) or when it is not in the cloud.

Usage: refresh_bundle.py [--topics-only] [BUNDLE.json]     (default app/src/main/assets/questions.json; rewritten in place)
With --topics-only nothing but each question's "topic" is touched (the app's topic-by-topic practice); every other field stays as bundled.
Run by the "Refresh app bundle" workflow, because only the workflow can reach the cloud.
"""
import collections, json, sys, time, urllib.error, urllib.request

BASE = "https://wyzswbklytklzbcmihsh.supabase.co/rest/v1/pastq_questions"
KEY = "sb_publishable_E21JIx3tbNTX9K3bhR6Ieg_fZRL1xqj"  # public, read-only (same key as the apps)
FIELDS = ["id", "subject", "question", "a", "b", "c", "d", "e", "answer", "section", "solution", "type", "year", "image", "topic", "review_status"]
ORDER = ["id", "subject", "question", "a", "b", "c", "d", "e", "answer", "section", "solution", "type", "year", "image", "topic"]  # bundle key order
OPTIONAL = {"e", "image", "topic"}  # only present in the bundle when not empty
PAGE = 1000
MIN_CLOUD = 15000


def fetch(offset):
    url = f"{BASE}?select={','.join(FIELDS)}&order=id.asc&limit={PAGE}&offset={offset}"
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={"apikey": KEY, "Authorization": f"Bearer {KEY}"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            print(f"  page at {offset}: {e} (try {attempt + 1}/5)", file=sys.stderr)
            time.sleep(2 * (attempt + 1))
    raise SystemExit(f"Could not read the question library at offset {offset}")


def main(path, topics_only=False):
    bundle = json.load(open(path, encoding="utf-8"))
    cloud, offset = {}, 0
    while True:
        page = fetch(offset)
        for q in page:
            cloud[q["id"]] = q
        if len(page) < PAGE:
            break
        offset += PAGE
    if len(cloud) < MIN_CLOUD:
        raise SystemExit(f"Only {len(cloud)} cloud questions came back (expected at least {MIN_CLOUD}); bundle not changed")

    if topics_only:
        n = 0
        for q in bundle:
            t = (cloud.get(q["id"]) or {}).get("topic") or ""
            if t and q.get("topic") != t:
                q["topic"] = t
                n += 1
            elif not t and "topic" in q:
                del q["topic"]
        json.dump(bundle, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        print(f"{len(bundle)} bundled questions; topic set or changed on {n}; with a topic now: {sum(1 for q in bundle if q.get('topic'))}")
        return

    out, changed, kept_review, missing = [], collections.Counter(), 0, 0
    for old in bundle:
        c = cloud.get(old["id"])
        if c is None:
            missing += 1
            out.append(old)
            continue
        if c.get("review_status") in ("disputed", "unverifiable"):
            kept_review += 1
            out.append(old)
            continue
        new = {}
        for k in ORDER:
            v = c.get(k)
            v = "" if v is None else v
            if k in OPTIONAL and str(v).strip() == "":
                continue
            new[k] = v
        for k in ORDER:
            if old.get(k, "") != new.get(k, ""):
                changed[k] += 1
        out.append(new)
    if missing > len(bundle) * 0.05:
        raise SystemExit(f"{missing} bundled questions are not in the cloud library; refusing to continue")
    json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"{len(out)} bundled questions; cloud has {len(cloud)}")
    print(f"left as they were: {kept_review} (answer key under review), {missing} (not in cloud)")
    print("fields changed (number of questions):", dict(changed) or "none")
    print("with section now:", sum(1 for q in out if q.get("section")))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(args[0] if args else "app/src/main/assets/questions.json", topics_only="--topics-only" in sys.argv)
