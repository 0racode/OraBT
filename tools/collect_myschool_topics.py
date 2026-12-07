#!/usr/bin/env python3
"""Collect the Topic dropdown of every MySchool subject (names only, no questions).

Reads https://myschool.ng/classroom (to find the subject slugs) and then one page per subject, slowly, with an honest User-Agent.
Writes out/myschool-topics.json:
  { "<slug>": { "topics": [...names...], "selects": {"<select name/id>": [[value, label], ...]}, "topic_links": [...], "status": 200 } }
`topics` is the best guess (the select whose name/id mentions "topic"); `selects` and `topic_links` keep everything the page
offered so the guess can be checked by a person. Environment: SUBJECTS (space separated slugs; empty = every subject found),
DELAY (seconds between requests, default 4).
"""
import json, os, re, sys, time, urllib.parse
import requests
from bs4 import BeautifulSoup

SITE = "https://myschool.ng"
UA = "PastQ-CBT-research (free educational app; contact via github.com/0racode/OraBT)"
DELAY = float(os.environ.get("DELAY", "4"))
WANT = os.environ.get("SUBJECTS", "").split()
S = requests.Session(); S.headers["User-Agent"] = UA
last = [0.0]


def get(url):
    wait = DELAY - (time.time() - last[0])
    if wait > 0:
        time.sleep(wait)
    for attempt in range(3):
        try:
            last[0] = time.time()
            r = S.get(url, timeout=40)
            if r.status_code == 200:
                return r.status_code, r.text
            if r.status_code in (404, 410):
                return r.status_code, None
            print(f"  HTTP {r.status_code} for {url}", flush=True)
        except requests.RequestException as e:
            print(f"  error {e} for {url}", flush=True)
        time.sleep(10 * (attempt + 1))
    return 0, None


def clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


def nuxt_topics(html):
    """The page is a Nuxt app: its data is a flattened JSON array (devalue format) in <script id="__NUXT_DATA__">.
    The subject's `topics` entry is a {slug: name} object in MySchool's own order."""
    m = re.search(r'<script[^>]*id="__NUXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return {}
    try:
        a = json.loads(m.group(1))
    except json.JSONDecodeError:
        return {}

    def res(i):
        v = a[i]
        if isinstance(v, list):
            if len(v) == 2 and v[0] in ("ShallowReactive", "Reactive", "Ref", "ShallowRef"):
                return res(v[1])
            return [res(x) if isinstance(x, int) else x for x in v]
        if isinstance(v, dict):
            return {k: (res(x) if isinstance(x, int) else x) for k, x in v.items()}
        return v

    for v in a:
        if isinstance(v, dict) and "topics" in v and "practice_questions" in v:
            t = res(v["topics"])
            return t if isinstance(t, dict) else {}
    return {}


def parse(html):
    soup = BeautifulSoup(html, "html.parser")
    selects = {}
    for i, sel in enumerate(soup.find_all("select")):
        name = sel.get("name") or sel.get("id") or f"select{i}"
        selects[name] = [[o.get("value", ""), clean(o.get_text())] for o in sel.find_all("option")]
    links = sorted({a["href"] for a in soup.find_all("a", href=True) if re.search(r"[?&]topic", a["href"], re.I)})
    topics = []
    for name, opts in selects.items():
        if "topic" in name.lower():
            topics = [lab for val, lab in opts if val and not re.match(r"^(all|select|choose|any)\b", lab, re.I)]
            break
    return topics, selects, links[:200]


def main():
    os.makedirs("out", exist_ok=True)
    slugs = WANT
    if not slugs:
        status, html = get(f"{SITE}/classroom")
        if not html:
            sys.exit(f"Could not read {SITE}/classroom (status {status})")
        slugs = sorted({m for m in re.findall(r'href="(?:https://myschool\.ng)?/classroom/([a-z0-9-]+)"', html)
                        if m not in ("novels", "theory", "practical")})
        print(f"{len(slugs)} subjects found: {' '.join(slugs)}", flush=True)
    result = {}
    for slug in slugs:
        status, html = get(f"{SITE}/classroom/{urllib.parse.quote(slug)}")
        if not html:
            result[slug] = {"status": status, "topics": [], "selects": {}, "topic_links": []}
            print(f"{slug}: no page (status {status})", flush=True)
            continue
        if os.environ.get("DUMP"):
            os.makedirs("out/html", exist_ok=True)
            open(f"out/html/{slug}.html", "w", encoding="utf-8").write(html)
        topics, selects, links = parse(html)
        nt = nuxt_topics(html)
        if nt:
            topics = list(nt.values())
        result[slug] = {"status": status, "topics": topics, "topic_slugs": list(nt.keys()), "selects": selects, "topic_links": links}
        print(f"{slug}: {len(topics)} topics, selects: {', '.join(f'{k}({len(v)})' for k, v in selects.items()) or 'none'}", flush=True)
    with open("out/myschool-topics.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
