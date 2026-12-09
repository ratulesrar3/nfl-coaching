"""Second source: coaching tenures from coach biography infoboxes.

Parses the infobox coaching-career fields (past_coaching, coach_teamN/coach_yearsN,
coaching_teamN/coaching_yearsN) of every linked coach into (coach_id, team, season)
spells, then measures agreement with the season-page panel.

Outputs (data/processed/):
  bio_spells.csv            coach_id, team, season from biographies
  validation_bio.csv        per panel row: was the coach with that team that season per bio?
  validation_bio_teamseason.csv  per team-season agreement rate (flags copy-forward pages)
"""
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from fetch_bios import fname  # noqa: E402
from parse_staff import find_template, split_params  # noqa: E402
from teams import ALL_TEAMS, team_name  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BIOS = ROOT / "data" / "raw" / "bios"
PROC = ROOT / "data" / "processed"
LAST = 2026

NAME_TO_ABBR = {}
for abbr in ALL_TEAMS:
    for yr in range(1999, LAST + 1):
        n = team_name(abbr, yr)
        if n:
            NAME_TO_ABBR[n] = abbr
NAME_TO_ABBR.update({"Washington": "WAS", "Washington Football Team": "WAS"})
TEAM_RE = re.compile("|".join(sorted(map(re.escape, NAME_TO_ABBR), key=len, reverse=True)))
YEAR_TMPL = re.compile(r"{{\s*(?:NFL ?Year|nfly|NFLY|nfl year|NFL season)\s*\|\s*(\d{4})(?:\s*\|\s*(\d{4}))?[^{}]*}}", re.I)


def expand_years(s):
    s = YEAR_TMPL.sub(lambda m: f"{m.group(1)}–{m.group(2)}" if m.group(2) else m.group(1), s)
    return s


def years_in(s):
    s = expand_years(s)
    out = set()
    for m in re.finditer(r"(\d{4})\s*(?:–|—|-|to|&ndash;)\s*(\d{4}|\d{2}\b|present|current)", s, re.I):
        a = int(m.group(1))
        b = m.group(2)
        b = LAST if b.lower() in ("present", "current") else int(b) if len(b) == 4 else int(str(a)[:2] + b)
        if 1950 <= a <= b <= LAST:
            out.update(range(a, b + 1))
    s2 = re.sub(r"(\d{4})\s*(?:–|—|-|to|&ndash;)\s*(\d{4}|\d{2}\b|present|current)", " ", s, flags=re.I)
    out.update(int(y) for y in re.findall(r"\b(19[5-9]\d|20[0-2]\d)\b", s2))
    return out


def spells_from_bio(text):
    m = re.search(r"{{\s*Infobox", text, re.I)
    if not m:
        return set()
    params = dict((k.lower(), v) for k, v in split_params(find_template(text, m.start())))
    spells = set()
    # 1. bullet list fields
    for key in ("past_coaching", "past_coaching_teams", "coaching_teams", "past_coach"):
        val = params.get(key)
        if not val:
            continue
        cur = None
        for line in val.split("\n"):
            plain = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\1 \2", line)
            t = TEAM_RE.search(plain)
            if t:
                cur = NAME_TO_ABBR[t.group(0)]
            elif not line.lstrip().startswith("**"):
                cur = None if line.strip().startswith("*") else cur
            if cur:
                for y in years_in(line):
                    spells.add((cur, y))
    # 2. numbered field pairs
    for k, v in params.items():
        mm = re.fullmatch(r"(coach|coaching)_?teams?(\d+)", k)
        if not mm:
            continue
        yrs = params.get(f"{mm.group(1)}_years{mm.group(2)}") or params.get(f"{mm.group(1)}years{mm.group(2)}") or ""
        plain = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\1 \2", v)
        t = TEAM_RE.search(plain)
        if t:
            for y in years_in(yrs):
                spells.add((NAME_TO_ABBR[t.group(0)], y))
    return spells


def main():
    # Use the full (pre-drop) staff listings, not coach_team_season.csv: that file already
    # excludes bio-contradicted rows, which would make this step depend on its own output.
    st = pd.read_csv(PROC / "staff_roles_ids.csv", keep_default_na=False)
    st = st[st.role != "UNMAPPED"]
    lead = st[st.level.isin(["lead", "asst_generic"])].groupby(["coach_id", "team", "season"]).role.agg(
        lambda s: ";".join(sorted(set(s))))
    panel = (st.groupby(["coach_id", "team", "season"]).size().rename("n").reset_index())
    panel["lead_roles"] = [lead.get((c, t, y), "") for c, t, y in zip(panel.coach_id, panel.team, panel.season)]
    linked = sorted({c for c in panel.coach_id if c and not c.startswith(("name:", "redlink:"))})
    rows, parsed = [], 0
    for c in linked:
        f = BIOS / fname(c)
        if not f.exists():
            continue
        sp = spells_from_bio(f.read_text())
        if sp:
            parsed += 1
        rows.extend(dict(coach_id=c, team=t, season=y) for t, y in sp)
    bio = pd.DataFrame(rows).drop_duplicates().sort_values(["coach_id", "season", "team"])
    bio.to_csv(PROC / "bio_spells.csv", index=False)
    has_bio = set(bio.coach_id)
    print(f"{len(linked)} linked coaches, {parsed} with parseable NFL coaching history, {len(bio)} spells")

    p = panel[panel.coach_id.isin(has_bio) & (panel.season.astype(int) <= 2025)].copy()
    p["season"] = p.season.astype(int)
    bset = set(zip(bio.coach_id, bio.team, bio.season))
    bcoach_years = bio.groupby("coach_id").season.agg(lambda s: (s.min(), s.max()))
    p["bio_same_team"] = [(c, t, y) in bset for c, t, y in zip(p.coach_id, p.team, p.season)]
    # Bio says coach was on another NFL team that season (strong contradiction)
    other = bio.groupby(["coach_id", "season"]).team.agg(set)
    p["bio_other_team"] = [
        (not s) and bool(other.get((c, y), set()) - {t})
        for c, t, y, s in zip(p.coach_id, p.team, p.season, p.bio_same_team)]
    p["lead"] = p.lead_roles != ""
    p.to_csv(PROC / "validation_bio.csv", index=False)
    print("panel rows checkable:", len(p))
    print("  agree (bio has coach with team that season): %.1f%%" % (100 * p.bio_same_team.mean()))
    print("  contradiction (bio has coach on a different NFL team): %.1f%%" % (100 * p.bio_other_team.mean()))
    lp = p[p.lead]
    print("  lead-role rows: agree %.1f%%, contradiction %.1f%% (n=%d)" % (
        100 * lp.bio_same_team.mean(), 100 * lp.bio_other_team.mean(), len(lp)))

    ts = (p.groupby(["team", "season"])
            .agg(n_checkable=("coach_id", "size"), agree=("bio_same_team", "mean"),
                 contradict=("bio_other_team", "mean"))
            .reset_index())
    cf = pd.read_csv(PROC / "validation_copyforward.csv")
    ts = ts.merge(cf, on=["team", "season"], how="left")
    ts.to_csv(PROC / "validation_bio_teamseason.csv", index=False)
    sus = ts[ts.jaccard >= 0.9]
    print("copy-forward suspects (jaccard>=0.9): mean bio agreement %.2f vs %.2f elsewhere" % (
        sus.agree.mean(), ts[ts.jaccard < 0.9].agree.mean()))
    print(sus.sort_values("agree").head(15).round(2).to_string())


if __name__ == "__main__":
    main()
