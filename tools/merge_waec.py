#!/usr/bin/env python3
"""Merge collected WAEC e-learning questions (tools/collect_waec.py output) into public.pastq_theory.

  python3 tools/merge_waec.py FILE.jsonl [FILE2.jsonl ...]           # dry run: matches and prints a summary, writes nothing
  SUPABASE_SERVICE_KEY=... python3 tools/merge_waec.py FILE... --apply

Nothing is ever deleted. For every WAEC question:
  * if the library already has the same question (same subject, year and kind, and similar text, e.g. the MySchool copy) the
    existing row is UPDATED: WAEC's expected answer replaces an empty answer or an AI draft (an answer a person already confirmed
    is kept), the specimen list and the figures are added, and WAEC is added to the credit;
  * otherwise it is inserted as a new row (stable id, so re-running does not duplicate it).
Reading the library needs no secret (the public key is used); only --apply needs the service key.
"""
import difflib, glob, json, os, re, sys, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import import_theory as it

READ_KEY = os.environ.get("SUPABASE_READ_KEY", "sb_publishable_E21JIx3tbNTX9K3bhR6Ieg_fZRL1xqj")
THRESHOLD = float(os.environ.get("MATCH_THRESHOLD", "0.80"))
NEAR = 0.5
WAEC_CREDIT = "WAEC e-learning (waeconline.org.ng)"


def get_json(url, key):
    req = urllib.request.Request(url, headers=it.auth_headers(key, {}))
    return json.loads(urllib.request.urlopen(req, timeout=90).read().decode("utf-8"))


def existing_rows(subject):
    out, off = [], 0
    sel = "id,subject,exam_type,year,kind,number,question,parts,answer,answer_status,image,answer_image,specimens,source,source_url"
    while True:
        q = f"{it.PROJECT_URL}/rest/v1/pastq_theory?select={sel}&subject=eq.{urllib.parse.quote(subject)}&order=id.asc&limit=1000&offset={off}"
        rows = get_json(q, READ_KEY)
        out += rows
        if len(rows) < 1000:
            return out
        off += 1000


def words(text):
    t = re.sub(r"<[^>]+>", " ", str(text or ""))
    t = re.sub(r"\[Figure \d+\]", " ", t)
    t = re.sub(r"[^a-z0-9]+", " ", t.lower())
    return t.split()


def full_text(row):
    parts = row.get("parts") or []
    extra = " ".join(str(p.get("text", "")) for p in parts if isinstance(p, dict))
    return (row.get("question") or "") + " " + extra


def similarity(a, b):
    """How much of the two texts is shared, counting both lengths (2*matched / (len a + len b)). Counting only the shorter text
    matched a short stem inside a long question that merely shared its opening, e.g. two Literature questions on one novel."""
    wa, wb = words(a)[:150], words(b)[:150]
    if not wa or not wb:
        return 0.0
    sm = difflib.SequenceMatcher(None, wa, wb, autojunk=False)
    matched = sum(m.size for m in sm.get_matching_blocks())
    return 2 * matched / (len(wa) + len(wb))


def has_answer(r):
    return bool(str(r.get("answer") or "").strip())


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    apply = "--apply" in sys.argv
    files = [f for a in args for f in sorted(glob.glob(a))]
    problems, waec, seen = [], [], set()
    for f in files:
        for n, raw in enumerate(it.load(f), start=1):
            raw["source"] = raw.get("source") or WAEC_CREDIT
            # tidy rows from older collector runs: the app draws its own "List of specimens" heading, and the number is its own field
            raw["specimens"] = "\n".join(l for l in str(raw.get("specimens") or "").split("\n")
                                         if not re.search(r"list\s+of\s+specimens?", re.sub(r"<[^>]+>", "", l), re.I))
            raw["question"] = re.sub(r"^(\s*(<[^>]+>)*\s*question\s*\d+[A-Za-z]?\s*(<[^>]+>)*\s*\n)+", "", str(raw.get("question") or ""), flags=re.I)
            row = it.build(raw, n, problems)
            if row and row["id"] not in seen:
                seen.add(row["id"])
                row["_candidates"] = raw.get("candidates", "")
                waec.append(row)
    print(f"{len(waec)} WAEC question(s) read; {len(problems)} problem(s).")
    by_subject = {}
    for r in waec:
        by_subject.setdefault(r["subject"], []).append(r)

    updates, inserts, near, kept_confirmed = [], [], [], 0
    report = []   # (score, subject, year, WAEC text, library text) of every match, so the weakest can be read in a dry run
    stats = {"matched": 0, "answer_added": 0, "draft_replaced": 0, "specimens_added": 0, "figures_added": 0}
    for subject, rows in sorted(by_subject.items()):
        ex = existing_rows(subject)
        ex_ids = {e["id"] for e in ex}
        taken = set()
        pairs = []
        for r in rows:
            for e in ex:
                if e["year"] != r["year"] or e["kind"] != r["kind"] or str(e["id"]).startswith("waec-"):
                    continue
                s = similarity(r["question"], full_text(e))
                if s >= NEAR:
                    pairs.append((s, r["id"], e["id"]))
        rows_kind = {r["id"]: r["kind"] for r in rows}
        pairs.sort(reverse=True)
        match, used_w = {}, set()
        for s, rid, eid in pairs:
            if rid in used_w or eid in taken:
                continue
            # Practical questions open with the same boilerplate ("All your burette readings ... must be recorded"), so a
            # practical needs a near-identical match; a weaker pair is inserted as a new row rather than risk crossed answers.
            if s >= (0.9 if rows_kind[rid] == "practical" else THRESHOLD):
                match[rid] = (eid, s); used_w.add(rid); taken.add(eid)
            else:
                near.append((subject, rid, eid, round(s, 2)))
        by_id = {e["id"]: e for e in ex}
        for r in rows:
            if r["id"] in match:
                e = by_id[match[r["id"]][0]]
                stats["matched"] += 1
                report.append((match[r["id"]][1], subject, r["year"], r["question"], full_text(e)))
                patch = {"id": e["id"], "subject": e["subject"], "question": e["question"]}
                if r["answer"] and (not has_answer(e) or e.get("answer_status") == "ai_draft"):
                    patch["answer"] = r["answer"]; patch["answer_status"] = "confirmed"
                    stats["draft_replaced" if has_answer(e) else "answer_added"] += 1
                elif r["answer"] and e.get("answer_status") == "confirmed":
                    kept_confirmed += 1
                if r["specimens"] and not (e.get("specimens") or "").strip():
                    patch["specimens"] = r["specimens"]; stats["specimens_added"] += 1
                if r["answer_image"] and not (e.get("answer_image") or "").strip():
                    patch["answer_image"] = r["answer_image"]
                if r["image"] and not (e.get("image") or "").strip():
                    patch["image"] = r["image"]; stats["figures_added"] += 1
                src = e.get("source") or ""
                if "waec" not in src.lower():
                    patch["source"] = (src + "; " if src else "") + "answers: " + WAEC_CREDIT
                if len(patch) > 3:
                    updates.append(patch)
            elif r["id"] not in ex_ids:
                inserts.append({k: v for k, v in r.items() if not k.startswith("_")})
    print(f"matched with existing rows: {stats['matched']}  (updates: {len(updates)})")
    print(f"  answers added: {stats['answer_added']}, AI drafts replaced by WAEC's answer: {stats['draft_replaced']}, "
          f"already-confirmed answers kept: {kept_confirmed}")
    print(f"  specimen lists added: {stats['specimens_added']}, figures added: {stats['figures_added']}")
    print(f"new questions to insert: {len(inserts)}")
    for subj in sorted({i['subject'] for i in inserts}):
        n = sum(1 for i in inserts if i["subject"] == subj)
        print(f"  {subj}: {n}")
    report.sort(key=lambda x: x[0])
    print("weakest matches (score | subject year | WAEC text || library text):")
    for sc, subj, yr, a, b in report[:int(os.environ.get("REPORT_N", "30"))]:
        print(f"  {sc:.2f} | {subj} {yr} | {' '.join(a.split())[:90]} || {' '.join(b.split())[:90]}")
    if near:
        print(f"near matches left alone (similarity {NEAR}-{THRESHOLD}; inserted as new rows): {len(near)}")
        for x in near[:10]:
            print("  ", x)
    for p in problems[:15]:
        print("  -", p)
    if not apply:
        print("Dry run only. Add --apply (with SUPABASE_SERVICE_KEY set) to write.")
        return
    key = os.environ.get("SUPABASE_SERVICE_KEY", "")
    if not key:
        sys.exit("Set SUPABASE_SERVICE_KEY first. Do not commit it.")
    # Updates carry id, subject and question as well as the changed columns: the upsert needs the NOT NULL columns, and only the
    # columns sent are changed on an existing row. Rows are grouped by their column set so one request never blanks another's column.
    groups = {}
    for u in updates:
        groups.setdefault(tuple(sorted(u)), []).append(u)
    done = 0
    for cols, grp in groups.items():
        for i in range(0, len(grp), it.BATCH):
            it.post(grp[i:i + it.BATCH], key, "waec updates")
            done += len(grp[i:i + it.BATCH])
            print(f"  updated {done}/{len(updates)}", flush=True)
    it.upload(inserts, key) if inserts else None
    print("Done.")


if __name__ == "__main__":
    main()
