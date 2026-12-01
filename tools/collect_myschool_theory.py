#!/usr/bin/env python3
"""Polite collector for myschool.ng THEORY / PRACTICAL past questions
(permission: written, free educational app, credit + link to myschool.ng, remove on request).

Lists https://myschool.ng/classroom/<subject>?type=theory&exam_type=..&exam_year=..&page=N, opens each question page and
writes JSON lines to out/myschool-theory.jsonl in the format tools/import_theory.py reads. MySchool shows no model
answer on these pages, so `answer` is left empty (answers are drafted separately and marked as drafts).
One request every DELAY seconds, honest User-Agent, stops after MAX_MINUTES.

Env: SUBJECTS (slugs, space separated, required), KIND (theory|practical, default theory), EXAM_TYPES (default: any),
     YEARS (default: any), MAX_PAGES, START_PAGE (default 1), MAX_MINUTES, DELAY,
     KNOWN_DIR (folder of earlier *.jsonl results: questions already collected there are not fetched or written again).
"""
import glob, json, os, re, sys, time, urllib.parse
import requests
from bs4 import BeautifulSoup

SITE = "https://myschool.ng"
UA = "PastQ-CBT-research (free educational app; contact via github.com/0racode/OraBT)"
DELAY = float(os.environ.get("DELAY", "3.5"))
MAX_MINUTES = float(os.environ.get("MAX_MINUTES", "300"))
MAX_PAGES = int(os.environ.get("MAX_PAGES", "400"))
START_PAGE = max(1, int(os.environ.get("START_PAGE", "1") or "1"))
KNOWN_DIR = os.environ.get("KNOWN_DIR", "").strip()
KIND = os.environ.get("KIND", "theory").strip().lower() or "theory"
SUBJECTS = os.environ.get("SUBJECTS", "").split()
TYPES = os.environ.get("EXAM_TYPES", "").split() or [""]
YEARS = os.environ.get("YEARS", "").split() or [""]
TYPE_MAP = {"jamb": "utme", "waec": "wassce", "neco": "neco", "post-utme": "post-utme", "nabteb": "nabteb"}
START = time.time()
S = requests.Session(); S.headers["User-Agent"] = UA
last = [0.0]
stats = {"requests": 0, "questions": 0, "skipped": 0, "errors": 0}


def out_of_time():
    return (time.time() - START) / 60 > MAX_MINUTES


def get(url):
    wait = DELAY - (time.time() - last[0])
    if wait > 0:
        time.sleep(wait)
    for attempt in range(4):
        try:
            last[0] = time.time(); stats["requests"] += 1
            r = S.get(url, timeout=40)
            if r.status_code == 200:
                return r.text
            if r.status_code in (404, 410):
                return None
            print(f"  HTTP {r.status_code} for {url}", flush=True)
        except requests.RequestException as e:
            print(f"  error {e} for {url}", flush=True)
        stats["errors"] += 1
        time.sleep(10 * (attempt + 1))
    return None


# Same display names the app already uses (see supabase/functions/pastq-import), so theory and objective questions share subjects.
SUBJECT_NAMES = {
    "literature-in-english": "Literature in English", "christian-religious-knowledge-crk": "Christian Religious Studies",
    "islamic-religious-knowledge-irk": "Islamic Religious Studies", "accounting-principles-of-accounts": "Accounting",
    "accounts-principles-of-accounts": "Accounting", "book-keeping": "Book Keeping", "food-and-nutrition": "Food and Nutrition",
    "catering-craft-practice": "Catering Craft Practice", "physical-education": "Physical Education",
}


def subject_name(slug):
    return SUBJECT_NAMES.get(slug) or slug.replace("-", " ").title()


def list_page_ids(html, subject):
    """[(id, number)] in page order. The number is the 'Question N' label shown on the list page."""
    out, seen = [], set()
    for m in re.finditer(rf'/classroom/{re.escape(subject)}/(\d+)', html):
        qid = m.group(1)
        if qid in seen:
            continue
        seen.add(qid)
        before = html[max(0, m.start() - 900):m.start()]
        nums = re.findall(r"Question\s*(\d+)", re.sub(r"<[^>]+>", " ", before))
        out.append((qid, nums[-1] if nums else ""))
    return out


def list_ids(subject, etype, year):
    ids, seen = [], set()
    for page in range(START_PAGE, MAX_PAGES + 1):
        q = {"type": KIND}
        if etype: q["exam_type"] = etype
        if year: q["exam_year"] = year
        if page > 1: q["page"] = page
        html = get(f"{SITE}/classroom/{subject}?{urllib.parse.urlencode(q)}")
        if html is None:
            break
        new = [p for p in list_page_ids(html, subject) if p[0] not in seen]
        if not new:
            break
        for p in new:
            seen.add(p[0]); ids.append(p)
        if out_of_time():
            break
    return ids


def page_images(soup):
    urls = []
    for im in soup.find_all("img"):
        m = re.search(r"(?:https://myschool\.ng)?/storage/classroom/[^\s,\"']+", (im.get("src") or "") + " " + (im.get("srcset") or ""))
        if m:
            u = urllib.parse.urljoin(SITE, m.group(0))
            if u not in urls:
                urls.append(u)
    return urls


def parse(html, subject, qid, number):
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.find("h1")
    if not h1:
        return None
    stem = h1.get_text("\n", strip=True)
    if not stem:
        return None
    etype = year = ""
    tag = soup.find("a", href=re.compile(r"exam_type=.*exam_year="))
    if tag:
        m = re.search(r"exam_type=([a-z\-]+).*exam_year=(\d+)", tag["href"])
        if m:
            etype, year = m.group(1), m.group(2)
    return dict(subject=subject_name(subject), exam_type=TYPE_MAP.get(etype, etype), year=year, kind=KIND,
                number=number, question=stem, parts=[], answer="",
                image="\n".join(page_images(soup)), source="myschool.ng",
                source_url=f"{SITE}/classroom/{subject}/{qid}?type={KIND}", src_id=qid)


def main():
    if not SUBJECTS:
        sys.exit("Set SUBJECTS (e.g. SUBJECTS='biology chemistry').")
    os.makedirs("out", exist_ok=True)
    path = "out/myschool-theory.jsonl"
    done = set()
    if os.path.exists(path):
        for line in open(path):
            done.add(json.loads(line)["src_id"])
    if KNOWN_DIR:
        for known in glob.glob(os.path.join(KNOWN_DIR, "*.jsonl")):
            for line in open(known, encoding="utf-8"):
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("kind") == KIND and r.get("src_id"):
                    done.add(str(r["src_id"]))
        print(f"{len(done)} {KIND} questions already collected earlier; they will be skipped.", flush=True)
    with open(path, "a") as f:
        for subject in SUBJECTS:
            for etype in TYPES:
                for year in YEARS:
                    if out_of_time():
                        break
                    ids = list_ids(subject, etype, year)
                    print(f"{subject} {KIND} {etype or 'any'} {year or 'any'}: {len(ids)} questions listed", flush=True)
                    for qid, number in ids:
                        if qid in done or out_of_time():
                            continue
                        html = get(f"{SITE}/classroom/{subject}/{qid}?type={KIND}")
                        rec = parse(html, subject, qid, number) if html else None
                        if rec:
                            f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush()
                            stats["questions"] += 1; done.add(qid)
                        else:
                            stats["skipped"] += 1
    print("DONE", json.dumps(stats), f"{(time.time()-START)/60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
