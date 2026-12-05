#!/usr/bin/env python3
"""For library questions that mention a figure but have no picture, re-open their WAEC page and list every picture on it.

Reads the rows from Supabase (public read key), fetches each WAEC source_url slowly (DELAY seconds apart, honest User-Agent), and
writes out/recheck.json: per question the page's pictures (absolute URLs, site logos/icons dropped) and how much of the library's
question text is found on the page (proof it is the same question). Nothing is written to the library here.
"""
import json, os, re, sys, time, urllib.parse
import requests
from bs4 import BeautifulSoup
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import merge_waec as mw
import import_theory as it

DELAY = float(os.environ.get("DELAY", "3"))
UA = "PastQ-CBT (free educational app; github.com/0racode/OraBT) - checking pictures of questions already listed"
FIG = r"(\[figure|figure [0-9]|fig\.? ?[0-9]|(diagram|graph|figure|picture|photograph|map|circuit)[^.]{0,40}(below|above|shown|given|provided|drawn)|(below|above|shown)[^.]{0,30}(diagram|graph|figure|picture|photograph|map|circuit)|the (diagram|graph|figure|picture|photograph|map))"
SKIP = re.compile(r"(logo|banner|icon|button|spacer|bullet|arrow|header|footer|facebook|twitter|youtube|nav|menu)", re.I)


def rows():
    out, off = [], 0
    while True:
        q = (f"{it.PROJECT_URL}/rest/v1/pastq_theory?select=id,subject,year,kind,number,question,parts,source_url"
             f"&image=eq.&source_url=like.*waeconline*&order=id.asc&limit=1000&offset={off}")
        r = mw.get_json(q, mw.READ_KEY)
        out += r
        if len(r) < 1000:
            return out
        off += 1000


def main():
    s = requests.Session(); s.headers["User-Agent"] = UA
    todo = [r for r in rows() if re.search(FIG, mw.full_text(r), re.I)]
    print(len(todo), "WAEC questions mention a figure and have no picture", flush=True)
    res, cache, last = [], {}, 0.0
    for n, r in enumerate(todo, 1):
        url = r["source_url"]
        if url not in cache:
            time.sleep(max(0, DELAY - (time.time() - last)))
            last = time.time()
            try:
                resp = s.get(url, timeout=40)
                cache[url] = (resp.status_code, resp.content.decode("utf-8", "replace") if resp.status_code == 200 else "")
            except requests.RequestException as e:
                cache[url] = (0, "")
        code, html = cache[url]
        imgs, found = [], 0.0
        if html:
            soup = BeautifulSoup(html, "html.parser")
            for img in soup.find_all("img"):
                src = (img.get("src") or "").strip()
                if src and not SKIP.search(src):
                    full = urllib.parse.urljoin(url, src)
                    if full not in imgs:
                        imgs.append(full)
            page = set(mw.words(soup.get_text(" ")))
            mine = mw.words(r["question"])[:40]
            found = round(sum(1 for w in mine if w in page) / max(1, len(mine)), 2)
        res.append({"id": r["id"], "subject": r["subject"], "year": r["year"], "kind": r["kind"], "number": r["number"],
                    "url": url, "http": code, "images": imgs, "text_found": found,
                    "q": " ".join(re.sub(r"<[^>]+>", " ", r["question"]).split())[:140]})
        if n % 20 == 0:
            print(f"  {n}/{len(todo)}", flush=True)
    os.makedirs("out", exist_ok=True)
    json.dump(res, open("out/recheck.json", "w"), indent=1)
    have = [x for x in res if x["images"]]
    print(f"done: {len(have)} page(s) show picture(s); {sum(1 for x in res if x['http'] != 200)} page(s) not reachable")


if __name__ == "__main__":
    main()
