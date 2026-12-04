#!/usr/bin/env python3
"""Polite collector for WAEC's own past-question site, https://www.waeconline.org.ng/e-learning/
(public educational pages: questions, the Chief Examiner's expected answers, specimen lists and figures).

Layout of the site (checked 2026-12-03, robots.txt is a 404 = no restrictions):
  index.htm                      -> every subject's main page  (<Folder>/<...>main.html)
  <Folder>/<...>main.html        -> accordion of sessions ("MAY/JUN. WASSCE 2008", "WASSCE FOR SCHOOL CANDIDATES 2023", ...),
                                    each with links "Paper 1/2/3"
  paper link (…mc.html)          -> General Comments page, which lists the question pages (ul.pagenum: 1, 2, 4 / 1A, 2A ...)
  question page                  -> div.topcontent = the question (the first page of a practical paper also has the LIST OF SPECIMENS),
                                    div.bottomcontent = examiner's comments + "The expected answers include: ..."

Writes JSON lines to out/waec.jsonl in the format tools/import_theory.py / tools/merge_waec.py read:
  subject, exam_type, year, kind, number, question, answer, answer_status=confirmed, image, answer_image, specimens, source, source_url
Paper 2 = theory; Paper 3 = practical for the subjects listed in PRACTICAL (and Paper 1 up to 2013, when the sciences filed the practical there);
other Paper 1s are skipped (the site has no objective papers).
One request every DELAY seconds, honest User-Agent, stops after MAX_MINUTES.

Env: SUBJECTS (names or folders, space separated, e.g. "Biology Physics"; empty = every subject in the app's list),
     MAX_MINUTES, DELAY, YEARS (optional filter), KNOWN_DIR (folder of earlier waec*.jsonl: pages already collected are skipped),
     DUMP_DIR (optional: also save the raw HTML of every page fetched).
"""
import glob, html as htmllib, json, os, re, sys, time, urllib.parse
import requests
from bs4 import BeautifulSoup, NavigableString, Tag

SITE = "https://www.waeconline.org.ng/e-learning/"
UA = "PastQ-CBT-research (free educational app; contact via github.com/0racode/OraBT)"
DELAY = float(os.environ.get("DELAY", "3"))
MAX_MINUTES = float(os.environ.get("MAX_MINUTES", "300"))
KNOWN_DIR = os.environ.get("KNOWN_DIR", "").strip()
DUMP_DIR = os.environ.get("DUMP_DIR", "").strip()
YEARS = set(os.environ.get("YEARS", "").split())
WANT = [s.lower() for s in os.environ.get("SUBJECTS", "").split()]
START = time.time()
S = requests.Session(); S.headers["User-Agent"] = UA
last = [0.0]
stats = {"requests": 0, "questions": 0, "skipped": 0, "errors": 0}

# WAEC's name -> the name the app already uses (see tools/import_theory.py SUBJECT_ALIASES and pastq-import).
NAME_MAP = {"general mathematics": "Mathematics", "c.r.k": "Christian Religious Studies", "islamic studies": "Islamic Religious Studies",
            "literature": "Literature in English", "book keeping": "Book Keeping", "financial accounting": "Accounting",
            "visual art": "Fine Arts", "home management": "Home Economics"}
# Subjects whose Paper 3 is a practical / alternative to practical. Everything else keeps Paper 3 out (oral, coursework, ...).
PRACTICAL = {"biology", "chemistry", "physics", "agricultural science", "animal husbandry", "geography", "fisheries", "computer studies",
             "data processing", "catering craft practice", "food and nutrition", "basic electronics", "basic electricity", "health education",
             "food & nutrition", "clothing and textiles", "garment making", "home management", "visual art", "technical drawing", "photography"}
# The app's subject list: only these are collected when SUBJECTS is empty.
DEFAULT_FOLDERS = ["Biology", "Chemistry", "Physics", "Agriculture", "AHusbandry", "Geography", "Mathematics", "Further", "English",
                   "Literature", "Economics", "Government", "Commerce", "Civic", "CRK", "Islamic", "Computer", "DataProcessing",
                   "Marketing", "Insurance", "Office", "CateringCraft", "Yoruba", "History", "Financial", "BookKeeping", "Food", "Fisheries",
                   "Arabic", "French", "Hausa", "Igbo", "Music", "Physical", "Visual", "Home"]


def out_of_time():
    return (time.time() - START) / 60 > MAX_MINUTES


def get(url, tag=""):
    wait = DELAY - (time.time() - last[0])
    if wait > 0:
        time.sleep(wait)
    for attempt in range(4):
        try:
            last[0] = time.time(); stats["requests"] += 1
            r = S.get(url, timeout=40)
            if r.status_code == 200:
                try:
                    text = r.content.decode("utf-8")
                except UnicodeDecodeError:
                    text = r.content.decode("cp1252", "replace")
                if DUMP_DIR:
                    os.makedirs(DUMP_DIR, exist_ok=True)
                    open(os.path.join(DUMP_DIR, urllib.parse.quote(url, safe="")[-120:]), "w", encoding="utf-8").write(text)
                return text
            if r.status_code in (404, 410):
                return None
            print(f"  HTTP {r.status_code} for {url}", flush=True)
        except requests.RequestException as e:
            print(f"  error {e} for {url}", flush=True)
        stats["errors"] += 1
        time.sleep(10 * (attempt + 1))
    return None


def norm(s):
    return re.sub(r"\s+", " ", str(s or "").replace("\xa0", " ")).strip()


# ---------- HTML -> the small subset of markup the app understands (b, i, u, sub, sup, br) ----------
INLINE = {"b": "b", "strong": "b", "i": "i", "em": "i", "u": "u", "sub": "sub", "sup": "sup"}


class Ctx:
    def __init__(self, base):
        self.base, self.images, self.letters = base, [], False

    def figure(self, src):
        url = urllib.parse.urljoin(self.base, src.strip())
        if not url.startswith("https://"):
            url = "https://" + url.split("://", 1)[-1]
        if url not in self.images:
            self.images.append(url)
        return f"[Figure {self.images.index(url) + 1}]"


def inline(node, ctx):
    out = []
    for ch in node.children:
        if isinstance(ch, NavigableString):
            if ch.__class__.__name__ in ("Comment", "Doctype", "CData", "ProcessingInstruction", "Declaration"):
                continue
            out.append(htmllib.escape(str(ch).replace("\xa0", " "), quote=False))
        elif isinstance(ch, Tag):
            n = ch.name.lower()
            if n == "br":
                out.append("\n")
            elif n == "img":
                if ch.get("src"):
                    out.append(" " + ctx.figure(ch["src"]) + " ")
            elif n in INLINE:
                inner = inline(ch, ctx)
                out.append(f"<{INLINE[n]}>{inner}</{INLINE[n]}>" if inner.strip() else inner)
            elif n in ("script", "style"):
                continue
            elif n == "table":
                out.append("\n" + table_text(ch, ctx) + "\n")
            elif n in ("ul", "ol", "p", "div", "h1", "h2", "h3", "h4"):
                out.append("\n" + "\n".join(blocks(ch, ctx)) + "\n")
            else:
                out.append(inline(ch, ctx))
    return "".join(out)


def clean_lines(text):
    lines = [re.sub(r"[ \t ]+", " ", l).strip() for l in text.split("\n")]
    out = []
    for l in lines:
        if not l and (not out or not out[-1]):
            continue
        out.append(l)
    while out and not out[-1]:
        out.pop()
    return out


def table_text(t, ctx):
    rows = []
    for tr in t.find_all("tr"):
        cells = [norm(re.sub(r"<[^>]+>", "", inline(td, ctx))) for td in tr.find_all(["td", "th"], recursive=False)]
        if any(cells):
            rows.append(" | ".join(cells))
    return "\n".join(rows)


def blocks(el, ctx, letters=False):
    """Lines of text for the children of `el`. letters=True labels top-level bullet items (a), (b), ... because WAEC's lettered
    lists lose their letters in the page markup; it is only used when the question has no explicit (a) of its own."""
    letters = letters or ctx.letters      # lists nested inside paragraphs/cells are walked by inline(), which has no flag of its own
    lines = []
    n_item = 0
    for ch in el.children:
        if isinstance(ch, NavigableString):
            t = str(ch).strip()
            if t and ch.__class__.__name__ not in ("Comment", "Doctype"):
                lines.append(htmllib.escape(t, quote=False))
            continue
        if not isinstance(ch, Tag):
            continue
        n = ch.name.lower()
        if n in ("ul", "ol"):
            for li in ch.find_all("li", recursive=False):
                txt = "\n".join(clean_lines(inline(li, ctx)))
                if not txt.strip():
                    continue
                if n == "ol" and not letters:
                    n_item += 1
                    lines.append(f"{n_item}. {txt}")
                elif letters:
                    lines.append(f"({chr(96 + min(n_item + 1, 26))}) {txt}"); n_item += 1
                else:
                    lines.append("• " + txt)
        elif n == "table":
            lines.append(table_text(ch, ctx))
        elif n in ("p", "h1", "h2", "h3", "h4", "h5", "div", "li", "center", "blockquote"):
            if n == "div":
                lines.extend(blocks(ch, ctx, letters))
            else:
                lines.append("\n".join(clean_lines(inline(ch, ctx))))
            lines.append("")
        elif n in ("script", "style"):
            continue
        else:
            lines.append("\n".join(clean_lines(inline(ch, ctx))))
    return lines


def to_text(el, ctx, letters=False):
    ctx.letters = letters
    return "\n".join(clean_lines("\n".join(blocks(el, ctx, letters))))


def fix_tags(text):
    """Drops closing tags that have no opening tag and closes any tag left open, so each line renders cleanly."""
    out, stack = [], []
    for part in re.split(r"(</?(?:b|i|u|sub|sup)>)", text):
        m = re.match(r"<(/?)(b|i|u|sub|sup)>$", part)
        if not m:
            out.append(part); continue
        if not m.group(1):
            stack.append(m.group(2)); out.append(part)
        elif m.group(2) in stack:
            while stack:
                t = stack.pop(); out.append(f"</{t}>")
                if t == m.group(2):
                    break
    out.extend(f"</{t}>" for reversed_t in [stack[::-1]] for t in reversed_t)
    return "".join(out)


def plain(s):
    return norm(htmllib.unescape(re.sub(r"<[^>]+>", " ", s)))


# ---------- pages ----------
def parse_index(htm):
    s = BeautifulSoup(htm, "html.parser")
    out = {}
    for a in s.find_all("a", href=True):
        m = re.match(r"^([A-Za-z0-9]+)/([A-Za-z0-9]+main)\.html$", a["href"].strip(), re.I)
        if m and m.group(1) not in out:
            out[m.group(1)] = (norm(a.get_text()), a["href"].strip())
    return out


def parse_main(htm):
    """[(session heading, year, [(paper number, href)])]"""
    s = BeautifulSoup(htm, "html.parser")
    out = []
    for panel in s.select("div.panel"):
        head = panel.select_one(".panel-heading")
        if not head:
            continue
        title = norm(head.get_text(" ")).lstrip("+ ").strip()
        ym = re.findall(r"(?:19|20)\d{2}", title)
        year = ym[-1] if ym else ""
        papers = []
        for a in panel.select("a.list-group-item"):
            pm = re.search(r"paper\s*(\d)", a.get_text(), re.I)
            if pm and a.get("href"):
                papers.append((int(pm.group(1)), a["href"].strip()))
        if papers:
            out.append((title, year, papers))
    return out


def exam_type_of(title):
    return "wassce"


def candidates_of(title):
    t = title.lower()
    if "private" in t or "nov/dec" in t:
        return "private"
    return "school"


def parse_paper_home(htm):
    """question page names from the ul.pagenum menu: [(label, href)] (Subject Home excluded)."""
    s = BeautifulSoup(htm, "html.parser")
    out = []
    for a in s.select("ul.pagenum a"):
        lab = norm(a.get_text())
        if lab and lab.lower() != "subject home" and a.get("href"):
            out.append((lab, a["href"].strip()))
    if not out:     # 2008-2014 layout: a "Questions:" row of numbered links to ...mq<N>.html
        for a in s.find_all("a", href=True):
            lab = norm(a.get_text())
            if re.fullmatch(r"\d{1,2}[A-Za-z]?", lab) and re.search(r"mq\w*\.html$", a["href"].strip(), re.I):
                out.append((lab, a["href"].strip()))
    return out


SPEC_RE = re.compile(r"list\s+of\s+specimens?", re.I)
Q_RE = re.compile(r"^\s*question\s*\d+[A-Za-z]?\b", re.I)
# where the specimen list ends and the question itself starts: "QUESTION 1", "1. Study specimens ...", "Study ...", "You are provided ..."
END_RE = re.compile(r"^\s*(\d+\s*[.)]|question\b|study\b|you are\b|use\b)", re.I)


def parse_question(htm, url):
    s = BeautifulSoup(htm, "html.parser")
    title = norm((s.select_one(".TopMenu") or s.find("h3") or s.title or Tag(name="x")).get_text(" "))
    if htm.find('class="topcontent"') < 0:
        return parse_question_old(s, title, url)
    # The pages' markup is not well nested (a stray </div> ends bottomcontent early), so the question and the answer are cut out
    # of the raw text between their marker divs rather than taken from the parsed tree.
    ti = htm.find('class="topcontent"')
    bi = htm.find('class="bottomcontent"')
    fi = htm.find('class="footer"')
    if ti < 0:
        return None
    top_end = bi if bi > ti else (fi if fi > ti else len(htm))
    top = BeautifulSoup("<div>" + htm[htm.find(">", ti) + 1:top_end].rsplit("<div", 1)[0] + "</div>", "html.parser").div
    bottoms = []
    if bi > 0:
        end = fi if fi > bi else len(htm)
        chunk = htm[htm.find(">", bi) + 1:end]
        chunk = re.sub(r'<div[^>]*padding:5px[^>]*>.*$', "", chunk, flags=re.S)   # the "Next" button row
        bottoms = [BeautifulSoup("<div>" + chunk + "</div>", "html.parser").div]
    return _finish(title, top, bottoms, url)


def parse_question_old(s, title, url):
    """The 2008-2014 pages are table based: one table whose first row reads "Question N", then the question, then (after an
    OBSERVATION / EXPECTED ANSWERS heading row) the examiner's comments and expected answers."""
    best = None
    for t in s.find_all("table"):
        trs = t.find_all("tr", recursive=False) or [tr for tb in t.find_all("tbody", recursive=False) for tr in tb.find_all("tr", recursive=False)]
        if len(trs) >= 3 and Q_RE.match(norm(trs[0].get_text(" "))) and len(norm(trs[0].get_text(" "))) < 40:
            best = trs
    if not best:
        return None
    def box(rows):
        return BeautifulSoup("<div>" + "".join(str(c) for r in rows for c in r.contents) + "</div>", "html.parser").div
    top = box(best[1:2])
    rest = [r for r in best[2:] if norm(r.get_text(" ")).strip("_ ")]
    bottoms = [box(rest)] if rest else []
    return _finish(title, top, bottoms, url)


def _finish(title, top, bottoms, url):
    qctx, actx = Ctx(url), Ctx(url)
    # specimen list: everything from "LIST OF SPECIMENS" up to where the question itself starts
    specimens = ""
    inner = top
    while True:     # the markup nests topcontent inside topcontent: step down to the level that holds the paragraphs
        kids = [k for k in inner.children if isinstance(k, Tag) or (isinstance(k, NavigableString) and str(k).strip() and k.__class__.__name__ not in ("Comment",))]
        if len(kids) == 1 and isinstance(kids[0], Tag) and kids[0].name == "div":
            inner = kids[0]
        else:
            break
    spec_lines, in_spec = [], False
    for k in list(inner.find_all(["p", "ul", "ol", "table", "h3", "h4"], recursive=False)):
        txt = norm(k.get_text(" "))
        if SPEC_RE.search(txt):
            in_spec = True
        elif in_spec and END_RE.match(txt):
            in_spec = False
        if in_spec:
            spec_lines.extend(clean_lines("\n".join(blocks(_wrap(k), Ctx(url)))))
            k.extract()
    if spec_lines:
        specimens = "\n".join(l for l in spec_lines if l and not SPEC_RE.search(plain(l)))   # the app adds its own heading
        specimens = re.sub(r"Specimen\s*\n+\s*([A-Z])\s*\n+\s*[-–]\s*", r"Specimen \1 – ", specimens)
    # the question text; letters (a)(b)... are added to bullet items only when the text has no explicit "(a)" of its own
    qtext = to_text(inner, Ctx(url), False)
    if not re.search(r"^\s*(<[^>]+>)*\(?\s*a\s*[).]", qtext, re.I | re.M):   # no explicit (a): the lettered list lost its letters
        qtext = to_text(inner, qctx, True)
    else:
        qtext = to_text(inner, qctx, False)
    lines = qtext.split("\n")
    head = [i for i, l in enumerate(lines[:4]) if Q_RE.match(plain(l))]    # drop the "QUESTION 1" heading (the number is its own field)
    for i in reversed(head):
        lines.pop(i)
    while lines and not lines[0].strip():
        lines.pop(0)
    qtext = fix_tags("\n".join(lines))
    if not specimens and SPEC_RE.search(plain(qtext)):
        # some papers put the list in the same block as the question: take it from the heading up to the question's own start
        ql = qtext.split("\n")
        a = next(i for i, l in enumerate(ql) if SPEC_RE.search(plain(l)))
        b = next((i for i in range(a + 1, len(ql)) if END_RE.match(plain(ql[i]))), None)
        if b:
            block = "\n".join(ql[a + 1:b])
            block = re.sub(r"Specimen\s*\n+\s*([A-Z])\s*\n+\s*[-–]\s*", r"Specimen \1 – ", block)    # "Specimen / A / - rain gauge" on three lines
            specimens = "\n".join(l for l in (x.strip() for x in block.split("\n")) if l)
            qtext = "\n".join(ql[:a] + ql[b:]).strip()
    answer, comment = "", ""
    if bottoms:
        atext = "\n".join(to_text(b, actx) for b in bottoms)
        m = re.search(r"expected\s+(?:answers?|responses?|solutions?)\b|marking\s+scheme|^\s*(<[^>]+>)*answers?\s*:?\s*(<[^>]+>)*\s*$", atext, re.I | re.M)
        if m:
            cut = m.start()
            while True:                                      # step back over tags opened just before the phrase, so none is left half-open
                t = re.search(r"<[^>]+>$", atext[:cut])
                if not t:
                    break
                cut = t.start()
            answer, comment = atext[cut:].strip(), atext[:cut].strip()
        else:
            answer = atext.strip()
        answer, comment = fix_tags(answer), fix_tags(comment)
    return {"title": title, "question": qtext.strip(), "specimens": specimens, "answer": answer, "comment": comment,
            "image": qctx.images, "answer_image": actx.images}


def _wrap(tag):
    """A throwaway container holding a copy of `tag`, so blocks() can walk it like a parent element."""
    box = BeautifulSoup("<div></div>", "html.parser").div
    box.append(BeautifulSoup(str(tag), "html.parser"))
    return box


# ---------- main ----------
def known_pages():
    seen = set()
    if KNOWN_DIR:
        for f in glob.glob(os.path.join(KNOWN_DIR, "*.jsonl")):
            for line in open(f, encoding="utf-8"):
                try:
                    seen.add(json.loads(line).get("source_url", ""))
                except ValueError:
                    pass
    return seen


def main():
    os.makedirs("out", exist_ok=True)
    seen = known_pages()
    outf = open("out/waec.jsonl", "a", encoding="utf-8")
    idx = parse_index(get(SITE + "index.htm") or "")
    if not idx:
        sys.exit("Could not read the subject index.")
    if WANT == ["list"]:       # SUBJECTS=list: print every subject folder on the site and stop
        for f, (n, h) in sorted(idx.items()):
            print(f"FOLDER {f} = {n}")
        return
    folders = [f for f in idx if (not WANT and f in DEFAULT_FOLDERS) or (WANT and (f.lower() in WANT or idx[f][0].lower() in WANT))]
    print(f"{len(folders)} subject(s): {', '.join(folders)}", flush=True)
    for folder in folders:
        if out_of_time():
            print("Out of time."); break
        name, href = idx[folder]
        subject = NAME_MAP.get(name.lower(), name)
        has_practical = name.lower() in PRACTICAL or subject.lower() in PRACTICAL
        main_url = urllib.parse.urljoin(SITE, href)
        sessions = parse_main(get(main_url) or "")
        print(f"== {subject}: {len(sessions)} sessions", flush=True)
        for title, year, papers in sessions:
            if YEARS and year not in YEARS:
                continue
            for pnum, phref in papers:
                if out_of_time():
                    break
                # Paper 3 is the practical (or alternative to practical). Until about 2013 the practical was filed as Paper 1 in the
                # sciences (checked: Biology 2012 Paper 1 is a specimen practical). WAEC's e-learning site has no objective papers.
                old_practical = pnum == 1 and has_practical and year.isdigit() and int(year) <= 2013
                if (pnum == 1 and not old_practical) or (pnum == 3 and not has_practical) or pnum > 3:
                    continue
                kind = "practical" if (pnum == 3 or old_practical) else "theory"
                purl = urllib.parse.urljoin(main_url, phref)
                home = get(purl)
                if not home:
                    continue
                qpages = parse_paper_home(home) or [("1", phref)]
                rows, spec = [], ""
                for label, qhref in qpages:
                    qurl = urllib.parse.urljoin(purl, qhref)
                    if qurl in seen:
                        stats["skipped"] += 1; continue
                    htm = get(qurl)
                    if not htm:
                        continue
                    q = parse_question(htm, qurl)
                    if not q or not q["question"]:
                        continue
                    spec = spec or q["specimens"]
                    rows.append((label, qurl, q))
                for label, qurl, q in rows:
                    row = {"subject": subject, "exam_type": exam_type_of(title), "year": year, "kind": kind, "number": label,
                           "question": q["question"], "answer": q["answer"], "answer_status": "confirmed" if q["answer"] else "",
                           "image": "\n".join(q["image"]), "answer_image": "\n".join(q["answer_image"]),
                           "specimens": q["specimens"] or (spec if kind == "practical" else ""),
                           "candidates": candidates_of(title), "session": title,
                           "source": "WAEC e-learning (waeconline.org.ng), Chief Examiner's expected answers", "source_url": qurl}
                    outf.write(json.dumps(row, ensure_ascii=False) + "\n"); outf.flush()
                    stats["questions"] += 1
                print(f"  {title} Paper {pnum}: {len(rows)} question page(s)  [{stats['requests']} requests, {stats['questions']} questions]", flush=True)
    print(json.dumps(stats))


if __name__ == "__main__":
    main()
