"""Build the coach panel, validate it, and derive coaching-change events.

Inputs:  data/processed/staff_roles_ids.csv, data/raw/nflverse/games.csv
Outputs (data/processed/):
  coach_team_season.csv   one row per coach x team x season with all roles held
  family_leads.csv        one row per team x season x family (HC, OC, ..., DB) with lead coach ids
  change_events.csv       one row per team x season x family with change flags vs. prior season
  validation_hc.csv       Wikipedia head coach vs nflverse game-level head coach
  validation_copyforward.csv  team-seasons whose coaching list is identical to the prior season
  coverage.csv            share of team-seasons with an identified lead, by family and season
"""
import re
import unicodedata
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
FAMILIES = ["HC", "OC", "DC", "STC", "QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB"]
OFFENSE = {"QB", "RB", "WR", "TE", "OL"}
DEFENSE = {"DL", "LB", "DB"}
# Codes that count as the family lead, in priority order (first non-empty tier wins).
FAMILY_TIERS = {
    "DL": [["DL"], ["DT", "DE"]],
    "LB": [["LB"], ["ILB", "OLB"]],
    "DB": [["DB"], ["CB", "S"]],
}


def norm(n):
    n = unicodedata.normalize("NFKD", str(n)).encode("ascii", "ignore").decode().lower()
    n = re.sub(r"\(.*?\)|\b(jr|sr|ii|iii)\b\.?|[^a-z ]", " ", n)
    return " ".join(n.split())


def main():
    df = pd.read_csv(PROC / "staff_roles_ids.csv", keep_default_na=False)
    df = df[df.role != "UNMAPPED"]
    df["season"] = df.season.astype(int)

    # Drop listings contradicted by the coach's own biography (bio places them on a
    # different NFL team that season and not on this one). See parse_bios.py.
    bio_path = PROC / "bio_spells.csv"
    if bio_path.exists():
        bio = pd.read_csv(bio_path)
        bset = set(zip(bio.coach_id, bio.team, bio.season))
        teams_by = bio.groupby(["coach_id", "season"]).team.agg(set).to_dict()
        contra = [(c, t, y) not in bset and bool(teams_by.get((c, y), set()) - {t})
                  for c, t, y in zip(df.coach_id, df.team, df.season)]
        df["bio_contradiction"] = contra
        df[df.bio_contradiction].to_csv(PROC / "dropped_bio_contradictions.csv", index=False)
        print("dropped listings contradicted by biographies:", int(df.bio_contradiction.sum()))
        df = df[~df.bio_contradiction]

    # ---- coach x team x season --------------------------------------------
    cts = (df.groupby(["coach_id", "team", "season"])
             .agg(name=("name", "first"),
                  roles=("role", lambda s: ";".join(sorted(set(s)))),
                  lead_roles=("role", lambda s: ""),
                  titles=("title", lambda s: " | ".join(sorted(set(s)))),
                  interim=("interim", lambda s: any(str(x) == "True" for x in s)))
             .reset_index())
    leads = df[df.level.isin(["lead", "asst_generic"])].groupby(["coach_id", "team", "season"]).role.agg(lambda s: ";".join(sorted(set(s))))
    cts["lead_roles"] = [leads.get((c, t, y), "") for c, t, y in zip(cts.coach_id, cts.team, cts.season)]
    cts.to_csv(PROC / "coach_team_season.csv", index=False)

    # ---- family leads ------------------------------------------------------
    team_seasons = df[["team", "season"]].drop_duplicates().sort_values(["team", "season"])
    lead = df[df.level.isin(["lead", "asst_generic"])]
    rows = []
    for (team, season), g in lead.groupby(["team", "season"]):
        for fam in FAMILIES:
            tiers = FAMILY_TIERS.get(fam, [[fam]])
            ids, codes, fallback = [], [], False
            # explicit leads first; generic-assistant holders only if no explicit lead
            for lvl in ("lead", "asst_generic"):
                for tier in tiers:
                    sub = g[g.role.isin(tier) & (g.level == lvl)]
                    if len(sub):
                        ids = sorted(set(sub.coach_id))
                        codes = sorted(set(sub.role))
                        fallback = lvl == "asst_generic"
                        break
                if ids:
                    break
            # interim HC: keep everyone, flag it
            rows.append(dict(team=team, season=season, family=fam,
                             lead_ids="|".join(ids), lead_names="|".join(
                                 sorted(set(g[g.coach_id.isin(ids)].name))),
                             n_leads=len(ids), lead_codes="|".join(codes), lead_from_generic_title=fallback,
                             interim=bool(fam == "HC" and g[(g.role == "HC") & (g.interim.astype(str) == "True")].shape[0])))
    fl = pd.DataFrame(rows)
    fl = team_seasons.merge(fl, on=["team", "season"], how="left")
    fl.to_csv(PROC / "family_leads.csv", index=False)

    cov = (fl.assign(has=fl.n_leads.fillna(0) > 0)
             .pivot_table(index="season", columns="family", values="has", aggfunc="mean")[FAMILIES])
    cov.insert(0, "team_seasons_with_staff", fl.groupby("season").team.nunique())
    cov.round(2).to_csv(PROC / "coverage.csv")

    # ---- validation 1: head coach vs nflverse -----------------------------
    g = pd.read_csv(ROOT / "data/raw/nflverse/games.csv")
    g = g[g.game_type == "REG"]
    remap = {"OAK": "LV", "SD": "LAC", "STL": "LA"}
    hc = pd.concat([
        g[["season", "home_team", "home_coach"]].rename(columns={"home_team": "team", "home_coach": "coach"}),
        g[["season", "away_team", "away_coach"]].rename(columns={"away_team": "team", "away_coach": "coach"}),
    ])
    hc["team"] = hc.team.replace(remap)
    nv = hc.groupby(["team", "season"]).coach.agg(lambda s: sorted(set(s))).rename("nflverse_hc").reset_index()
    wk = fl[fl.family == "HC"][["team", "season", "lead_names", "interim"]]
    v = nv.merge(wk, on=["team", "season"], how="outer")

    def status(r):
        if not isinstance(r.lead_names, str) or not r.lead_names:
            return "no_wiki_staff"
        if not isinstance(r.nflverse_hc, list):
            return "no_nflverse"
        w = {norm(x) for x in r.lead_names.split("|")}
        n = {norm(x) for x in r.nflverse_hc}
        last = lambda s: {x.split()[-1] for x in s if x}
        if w == n:
            return "match"
        if w & n or last(w) & last(n):
            return "partial (midseason change or extra listing)"
        return "MISMATCH"
    v["status"] = v.apply(status, axis=1)
    v["nflverse_hc"] = v.nflverse_hc.map(lambda x: "|".join(x) if isinstance(x, list) else "")
    v.sort_values(["season", "team"]).to_csv(PROC / "validation_hc.csv", index=False)

    # ---- validation 2: copy-forward detection -----------------------------
    coach_sets = (df[df.family.isin(FAMILIES + ["PGC", "RGC", "AHC", "support"])]
                  .groupby(["team", "season"]).coach_id.agg(lambda s: frozenset(s)))
    cf = []
    for (team, season), ids in coach_sets.items():
        prev = coach_sets.get((team, season - 1))
        if prev is None:
            continue
        j = len(ids & prev) / len(ids | prev)
        cf.append(dict(team=team, season=season, n_now=len(ids), n_prev=len(prev), jaccard=round(j, 3)))
    cf = pd.DataFrame(cf)
    cf.to_csv(PROC / "validation_copyforward.csv", index=False)

    # ---- change events -----------------------------------------------------
    key = fl.set_index(["team", "season", "family"])
    roster_any = cts.groupby(["team", "season"]).coach_id.agg(set)
    where = cts.groupby(["coach_id", "season"]).apply(
        lambda x: list(zip(x.team, x.lead_roles, x.roles)), include_groups=False)
    ev = []
    for (team, season, fam), r in key.iterrows():
        if (team, season - 1, fam) not in key.index:
            continue
        p = key.loc[(team, season - 1, fam)]
        now = set(r.lead_ids.split("|")) if isinstance(r.lead_ids, str) and r.lead_ids else set()
        prev = set(p.lead_ids.split("|")) if isinstance(p.lead_ids, str) and p.lead_ids else set()
        if not now or not prev:
            change = "unknown (lead missing)"
        elif now == prev:
            change = "same"
        elif now & prev:
            change = "partial"
        else:
            change = "new"

        def fam_change(f):
            a = key.loc[(team, season, f)].lead_ids if (team, season, f) in key.index else ""
            b = key.loc[(team, season - 1, f)].lead_ids if (team, season - 1, f) in key.index else ""
            if not isinstance(a, str) or not isinstance(b, str) or not a or not b:
                return None
            return not (set(a.split("|")) & set(b.split("|")))

        hc_change = fam_change("HC")
        coord = "OC" if fam in OFFENSE else "DC" if fam in DEFENSE else None
        coord_change = fam_change(coord) if coord else None

        # where did the new lead come from / where did the old lead go?
        origin, fate = [], []
        if change in ("new", "partial"):
            prev_staff = roster_any.get((team, season - 1), set())
            for c in sorted(now - prev):
                if c in prev_staff:
                    origin.append("internal")
                else:
                    elsewhere = [t for t, _, _ in where.get((c, season - 1), []) if t != team]
                    origin.append(f"other_nfl:{elsewhere[0]}" if elsewhere else "outside_nfl_listings")
            for c in sorted(prev - now):
                locs = where.get((c, season), [])
                same = [x for x in locs if x[0] == team]
                other = [x for x in locs if x[0] != team]
                if same:
                    fate.append(f"reassigned:{same[0][1] or same[0][2]}")
                elif other:
                    fate.append(f"left_to:{other[0][0]}:{other[0][1] or other[0][2]}")
                else:
                    fate.append("off_nfl_listings")
        ev.append(dict(team=team, season=season, family=fam, change=change,
                       prev_leads=p.lead_names, new_leads=r.lead_names,
                       hc_change=hc_change, coordinator=coord, coordinator_change=coord_change,
                       isolated=(change == "new" and hc_change is False and (coord is None or coord_change is False)),
                       new_lead_origin="|".join(origin), prev_lead_fate="|".join(fate)))
    ev = pd.DataFrame(ev)
    ev.to_csv(PROC / "change_events.csv", index=False)

    # ---- console summary ---------------------------------------------------
    print("HC validation:", v[v.season.between(1999, 2026)].status.value_counts().to_dict())
    print("copy-forward suspects (jaccard>=0.9):", (cf.jaccard >= 0.9).sum(), "of", len(cf))
    print(ev.groupby("family").change.value_counts().unstack().fillna(0).astype(int))
    print("isolated new-lead events by family:")
    print(ev[ev.isolated].groupby("family").size().to_string())


if __name__ == "__main__":
    main()
