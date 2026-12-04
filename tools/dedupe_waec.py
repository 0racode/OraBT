#!/usr/bin/env python3
"""Remove the unanswered twin of a question that now exists with WAEC's answer.

merge_waec.py inserts a WAEC question as a new row when it cannot be sure it is the same as an existing one, so a question can exist
twice: the older copy (MySchool) without an answer and the WAEC copy with one. This deletes the unanswered older copy, but only when it
is clearly the same question as an answered WAEC row:
  * same subject, year and kind; the older row has no answer, no AI draft and no part answers; the other row is from WAEC and answered;
  * the texts are near-identical (word-sequence similarity >= 0.60; >= 0.88 for practicals), or one contains the other (>= 0.95 of the shorter text, shorter text
    at least 8 words, e.g. the older copy only adds a section heading);
  * the numbers in both texts agree (two maths questions differing in their figures are never twins);
  * each is the other's best match.
If the older row has a picture and the WAEC row has none, the picture is copied to the WAEC row first. Anything doubtful stays.
  python3 tools/dedupe_waec.py            # dry run: counts and a sample of pairs
  SUPABASE_SERVICE_KEY=... python3 tools/dedupe_waec.py --apply
"""
import difflib, json, os, random, re, sys, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import import_theory as it
import merge_waec as mw


def numbers(text):
    return set(re.findall(r"\d+(?:\.\d+)?", re.sub(r"<[^>]+>|\[Figure \d+\]", " ", text))[:60])


def scores(a, b):
    wa, wb = mw.words(a)[:150], mw.words(b)[:150]
    if not wa or not wb:
        return 0.0, 0.0, 0
    sm = difflib.SequenceMatcher(None, wa, wb, autojunk=False)
    m = sum(x.size for x in sm.get_matching_blocks())
    return 2 * m / (len(wa) + len(wb)), m / min(len(wa), len(wb)), min(len(wa), len(wb))


def part_answers(r):
    return any(str(p.get("answer", "")).strip() for p in (r.get("parts") or []) if isinstance(p, dict))


def main():
    apply = "--apply" in sys.argv
    subjects = sorted({r["subject"] for r in mw.get_json(f"{it.PROJECT_URL}/rest/v1/pastq_theory?select=subject&limit=20000", mw.READ_KEY)})
    pairs, doubtful = [], 0
    for subject in subjects:
        rows = mw.existing_rows(subject)
        U = [r for r in rows if not (r.get("answer") or "").strip() and not (r.get("answer_status") or "") and "waec" not in (r.get("source") or "").lower() and not part_answers(r)]
        W = [r for r in rows if "waec" in (r.get("source") or "").lower() and (r.get("answer") or "").strip()]
        groups = {}
        for w in W:
            groups.setdefault((w["year"], w["kind"]), []).append(w)
        best_for_w = {}
        cand = {}
        for u in U:
            for w in groups.get((u["year"], u["kind"]), []):
                s, c, n = scores(mw.full_text(u), mw.full_text(w))
                nu, nw = numbers(mw.full_text(u)), numbers(mw.full_text(w))
                nums_ok = (not nu and not nw) or (nu and nw and len(nu & nw) / len(nu | nw) >= 0.7)
                # practicals share long boilerplate ("All your burette readings ..."), so they need a near-identical match
                ok = nums_ok and (s >= (0.88 if u["kind"] == "practical" else 0.60) or (c >= 0.95 and n >= 8 and u["kind"] != "practical"))
                score = max(s, c * 0.95 if n >= 8 else 0)
                # never drop an older copy that has clearly more text (e.g. an extra part) than the WAEC row
                if ok and len(mw.words(mw.full_text(u))) > 1.5 * len(mw.words(mw.full_text(w))):
                    ok = False
                if ok:
                    if score > cand.get(u["id"], (0,))[0]:
                        cand[u["id"]] = (score, w["id"], s, c)
                    if score > best_for_w.get(w["id"], (0,))[0]:
                        best_for_w[w["id"]] = (score, u["id"])
                elif s >= 0.45:
                    doubtful += 1
        by_id = {r["id"]: r for r in rows}
        for uid, (score, wid, s, c) in cand.items():
            if best_for_w.get(wid, (0, None))[1] == uid:
                pairs.append((subject, by_id[uid], by_id[wid], round(s, 2), round(c, 2)))
    print(f"{len(pairs)} unanswered duplicate(s) found; {doubtful} doubtful pair(s) left alone.")
    per = {}
    for p in pairs:
        per[p[0]] = per.get(p[0], 0) + 1
    for k, v in sorted(per.items()):
        print(f"  {k}: {v}")
    random.seed(7)
    print("sample (sym | containment | subject year | OLD unanswered || WAEC):")
    for subj, u, w, s, c in sorted(random.sample(pairs, min(len(pairs), int(os.environ.get("SAMPLE", "25")))), key=lambda x: x[3]):
        f = lambda r: " ".join(re.sub(r"<[^>]+>", "", mw.full_text(r)).split())[:80]
        print(f"  {s:.2f} | {c:.2f} | {subj} {u['year']} | {f(u)} || {f(w)}")
    lows = sorted(pairs, key=lambda x: x[3])[:int(os.environ.get("LOWEST", "15"))]
    print("lowest-scoring pairs that would be deleted:")
    for subj, u, w, s, c in lows:
        f = lambda r: " ".join(re.sub(r"<[^>]+>", "", mw.full_text(r)).split())[:80]
        print(f"  {s:.2f} | {c:.2f} | {subj} {u['year']} | {f(u)} || {f(w)}")
    if not apply:
        print("Dry run only.")
        return
    key = os.environ.get("SUPABASE_SERVICE_KEY", "")
    if not key:
        sys.exit("Set SUPABASE_SERVICE_KEY.")
    moves = [{"id": w["id"], "subject": w["subject"], "question": w["question"], "image": u["image"]}
             for _, u, w, _, _ in pairs if (u.get("image") or "").strip() and not (w.get("image") or "").strip()]
    if moves:
        it.post(moves, key, "pictures to the WAEC copy")
        print(f"copied {len(moves)} picture(s) to the WAEC copy")
    ids = [u["id"] for _, u, _, _, _ in pairs if str(u["id"]).startswith("theory-")]
    print("deleting ids:", json.dumps(ids))
    for i in range(0, len(ids), 40):
        chunk = ids[i:i + 40]
        url = f"{it.PROJECT_URL}/rest/v1/pastq_theory?id=in.({','.join(urllib.parse.quote(x) for x in chunk)})"
        req = urllib.request.Request(url, method="DELETE", headers=it.auth_headers(key, {"Prefer": "return=minimal"}))
        urllib.request.urlopen(req, timeout=90).read()
        print(f"  deleted {min(i + 40, len(ids))}/{len(ids)}", flush=True)
    print("Done.")


if __name__ == "__main__":
    main()
