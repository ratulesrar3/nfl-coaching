"""Assign a stable coach_id to every staff listing.

1. Linked names: resolve the wiki link target through Wikipedia redirects (cheap
   title-only API queries, cached in data/raw/wiki_redirects.csv); coach_id is the
   canonical article title.
2. Unlinked names: if the same display name is linked elsewhere to exactly one
   canonical article, reuse that id; otherwise coach_id = 'name:<display name>'.
   (Ambiguous display names are reported for manual review.)

Writes data/processed/staff_roles_ids.csv
"""
import csv
import time
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
CACHE = ROOT / "data" / "raw" / "wiki_redirects.csv"
API = "https://en.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": "nfl-coaching-research/0.1 (academic research script)"}


def resolve(titles):
    cache = {}
    if CACHE.exists():
        cache = dict(pd.read_csv(CACHE, keep_default_na=False).values)
    todo = sorted(set(titles) - set(cache))
    s = requests.Session()
    for i in range(0, len(todo), 50):
        batch = todo[i : i + 50]
        for attempt in range(6):
            r = s.get(API, params={"action": "query", "format": "json", "formatversion": "2",
                                   "redirects": "1", "titles": "|".join(batch)},
                      headers=HEADERS, timeout=60)
            if r.status_code == 200:
                break
            time.sleep(int(r.headers.get("Retry-After", 0) or 0) or 10 * 2 ** attempt)
        r.raise_for_status()
        q = r.json().get("query", {})
        norm = {n["from"]: n["to"] for n in q.get("normalized", [])}
        redir = {d["from"]: d["to"] for d in q.get("redirects", [])}
        missing = {p["title"] for p in q.get("pages", []) if p.get("missing")}
        for t in batch:
            n = norm.get(t, t)
            n = redir.get(n, n)
            cache[t] = n if n not in missing else f"redlink:{n}"
        time.sleep(1)
    with open(CACHE, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["target", "canonical"])
        w.writerows(sorted(cache.items()))
    return cache


NICK = {
    "bill": "william", "billy": "william", "will": "william", "bob": "robert", "bobby": "robert",
    "rob": "robert", "jim": "james", "jimmy": "james", "mike": "michael", "dick": "richard",
    "rick": "richard", "ricky": "richard", "rich": "richard", "tom": "thomas", "tommy": "thomas",
    "joe": "joseph", "joey": "joseph", "dan": "daniel", "danny": "daniel", "dave": "david",
    "chris": "christopher", "matt": "matthew", "steve": "stephen", "jeff": "jeffrey",
    "tony": "anthony", "ted": "edward", "ed": "edward", "eddie": "edward", "chuck": "charles",
    "charlie": "charles", "jack": "john", "johnny": "john", "pat": "patrick", "andy": "andrew",
    "drew": "andrew", "greg": "gregory", "ron": "ronald", "ronnie": "ronald", "don": "donald",
    "larry": "lawrence", "jerry": "gerald", "ken": "kenneth", "kenny": "kenneth", "nick": "nicholas",
    "sam": "samuel", "zach": "zachary", "zak": "zachary", "ben": "benjamin", "fred": "frederick",
    "al": "albert", "ray": "raymond", "gus": "augustus", "kris": "kristopher", "doug": "douglas",
}


def base(title: str) -> str:
    import re
    return re.sub(r"\s*\(.*?\)\s*", " ", title).strip()


def norm_name(n: str) -> str:
    import re, unicodedata
    n = unicodedata.normalize("NFKD", n).encode("ascii", "ignore").decode().lower()
    n = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", n)
    n = re.sub(r"\b[a-z]\.\s*", "", n)  # middle initials
    return re.sub(r"[^a-z ]", "", n).split() and " ".join(re.sub(r"[^a-z ]", "", n).split())


def names_consistent(display: str, canonical: str) -> bool:
    if canonical.startswith("redlink:"):
        canonical = canonical[8:]
    d, c = norm_name(display).split(), norm_name(base(canonical)).split()
    if not d or not c:
        return False
    if d[-1] != c[-1] and d[-1] not in c and c[-1] not in d:
        return False
    f1, f2 = d[0], c[0]
    return (f1[0] == f2[0]) or NICK.get(f1) == f2 or NICK.get(f2) == f1 or f1 in c or f2 in d


def main():
    df = pd.read_csv(PROC / "staff_roles.csv", keep_default_na=False)
    df["wiki_target"] = df.wiki_target.str.replace("_", " ").str.strip()
    df["wiki_target"] = df.wiki_target.map(lambda t: t[0].upper() + t[1:] if t else t)
    canon = resolve([t for t in df.wiki_target.unique() if t])
    df["coach_id"] = df.wiki_target.map(lambda t: canon.get(t, "") if t else "")

    # Reject links whose article name is inconsistent with the displayed name
    # (e.g. 'Nate Carroll' linked to 'Pete Carroll', 'Ollie Wilson' to a band).
    bad = df.apply(lambda r: r.coach_id != "" and not names_consistent(r["name"], r.coach_id), axis=1)
    rejected = df.loc[bad, ["name", "coach_id"]].drop_duplicates()
    rejected.to_csv(PROC / "rejected_links.csv", index=False)
    print(f"rejected inconsistent links: {len(rejected)} distinct ({bad.sum()} rows)")
    df.loc[bad, "coach_id"] = ""

    # Merge 'redlink:X' with a real article whose base name is X, when unique.
    real = [c for c in df.coach_id.unique() if c and not c.startswith("redlink:")]
    by_base = {}
    for c in real:
        by_base.setdefault(norm_name(base(c)), set()).add(c)
    def merge_red(c):
        if not c.startswith("redlink:"):
            return c
        cands = by_base.get(norm_name(base(c[8:])), set())
        return next(iter(cands)) if len(cands) == 1 else c
    df["coach_id"] = df.coach_id.map(merge_red)

    linked = df[df.coach_id != ""].groupby("name").coach_id.agg(lambda s: sorted(set(s)))
    unique_map = {n: ids[0] for n, ids in linked.items() if len(ids) == 1}
    ambiguous = {n: ids for n, ids in linked.items() if len(ids) > 1}
    unl = df.coach_id == ""
    df.loc[unl, "coach_id"] = df.loc[unl, "name"].map(lambda n: unique_map.get(n, f"name:{n}"))
    df["id_source"] = "link"
    df.loc[unl & ~df.coach_id.str.startswith("name:"), "id_source"] = "name_matched_to_link"
    df.loc[df.coach_id.str.startswith("name:"), "id_source"] = "name_only"
    df.to_csv(PROC / "staff_roles_ids.csv", index=False)
    print(df.id_source.value_counts().to_string())
    print("distinct coach ids:", df.coach_id.nunique())
    print("redlinks (article missing):", df.coach_id.str.startswith("redlink:").sum())
    print("display names linked to >1 article:", len(ambiguous))
    for n, ids in list(ambiguous.items())[:15]:
        print("  ", n, "->", ids)


if __name__ == "__main__":
    main()
