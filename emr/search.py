"""Fuzzy search for the search boxes: Chinese, full pinyin, pinyin initials, homophones and typos.

score(q, texts) ranks one candidate: 0 = prefix match, 1 = substring match, 2 + n = n typos; None = no match.
Every text is compared three ways: 王芳 -> "王芳", "wangfang", "wf".
The query is also turned into pinyin, so 王方 (wrong character, same sound) still finds 王芳.
"""
import json
from functools import lru_cache

from pypinyin import lazy_pinyin

from .db import db

COMBO_DRUGS = "(SELECT group_concat(d.name, ' ') FROM combo_drug JOIN drug d ON d.id = drug_id WHERE combo_id = combo.id)"
# the places patients live in, and apart from them those they come from, the most common first; a place's name is its id too (area() leaves no quotes in it)
PLACES = {box: f"SELECT {column}, {column}, NULL FROM patient WHERE NOT deleted AND {column} IS NOT NULL GROUP BY {column} ORDER BY COUNT(*) DESC, {column}"
          for box, column in (("address", "area"), ("origin", "origin_area"))}
SOURCES = {  # what each search box searches: (id, text, text) rows
    "patients": "SELECT id, name, phone FROM patient WHERE NOT deleted",
    "names": "SELECT id, name, NULL FROM patient WHERE NOT deleted",  # for the nurse's phone
    **PLACES,
    "drugs": "SELECT id, name, maker FROM drug WHERE NOT deleted",
    "surgeries": "SELECT id, name, NULL FROM choice WHERE kind = 'surgery' AND NOT deleted",
    "disease": "SELECT c.id, c.name, k.name FROM choice c LEFT JOIN choice k ON k.id = c.class_id AND NOT k.deleted WHERE c.kind = 'disease' AND NOT c.deleted",
    "allergy": "SELECT id, name, NULL FROM choice WHERE kind = 'allergy' AND NOT deleted",
    "combos": f"SELECT id, name, {COMBO_DRUGS} FROM combo",
    "rx": f"SELECT id, name, maker FROM drug WHERE NOT deleted UNION ALL SELECT 'c' || id, name, {COMBO_DRUGS} FROM combo",  # combo ids: c<id>
}


def pinyin(text):
    return [p.lower() for p in lazy_pinyin(text.replace(" ", ""))]


@lru_cache(maxsize=10000)
def keys(text):  # "王芳" -> ("王芳", "wangfang", "wf")
    py = pinyin(text)
    return text.lower().replace(" ", ""), "".join(py), "".join(p[0] for p in py if p)


def lev(a, b):  # Levenshtein edit distance, one row at a time
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (ca != cb))
    return row[-1]


def score(q, *texts):
    q = q.lower().replace(" ", "")
    qpy = "".join(pinyin(q))
    ks = [k for t in texts if t for k in keys(t)]
    if any(k.startswith(q) or k.startswith(qpy) for k in ks):
        return 0
    if any(q in k or qpy in k for k in ks):
        return 1
    # typos: compare against the start of each key, allowing the lengths to differ by one
    d = min((lev(qpy, k[:n]) for k in ks for n in (len(qpy) - 1, len(qpy), len(qpy) + 1)), default=99)
    return 2 + d if d <= len(qpy) // 3 else None  # 1 typo per 3 letters typed


def match(q):  # GET /match?kind=drugs&q=... -> JSON list of ids, best first
    hits = []
    for n, (id_, *texts) in enumerate(db.execute(SOURCES[q["kind"]])):  # ponytail: scans every row per keystroke, fine for a clinic
        s = score(q.get("q", ""), *texts)
        if s is not None:
            hits.append((s, n, id_))
    return json.dumps([id_ for _, _, id_ in sorted(hits)]).encode(), "application/json"
