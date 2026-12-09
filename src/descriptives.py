"""Phase 3 descriptives: who gets replaced, after what kind of season, and where
coaches come from and go. Uses only performance up to the season BEFORE a change
(pre-treatment), so the phase 4 effect estimates stay blind.

Outputs (data/processed/):
  p3_transitions.csv     team x season x family transitions with exit/origin classes,
                         prior-season unit performance, win%, incumbent tenure
  p3_turnover.csv        turnover rate by family x season
  p3_tenure.csv          lead-coach spell lengths by family
  p3_exit_types.csv      exit-type shares by family
  p3_selection.csv       prior-season unit performance (z) by exit type, with 95% CIs
  p3_selection_logit.csv logit of P(new lead) on prior performance, by family
  p3_player_balance.csv  prior-season player level (z) for treated players by predecessor exit type
  p3_career_paths.csv    share of position-coach leads promoted to coordinator/HC within 3 seasons
"""
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
POSITION = ["QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB"]
COORDS = ["OC", "DC", "STC"]
RANK = {"HC": 4, "OC": 3, "DC": 3, "AHC": 2, "STC": 2, "PGC_O": 2, "RGC_O": 2, "PGC_D": 2, "RGC_D": 2}
POS_CODES = {"QB", "RB", "WR", "TE", "OL", "DL", "DT", "DE", "LB", "ILB", "OLB", "DB", "CB", "S", "NICKEL", "PASS_RUSH", "K"}

# Team-unit performance the position group is responsible for (higher = better).
UNIT_METRIC = {
    "QB": ("off_db_epa", 1), "WR": ("wr_epa_tgt", 1), "TE": ("te_epa_tgt", 1), "RB": ("ol_rush_epa", 1),
    "OL": ("ol_sack_rate", -1), "DL": ("def_sack_rate", 1), "LB": ("def_rush_epa", -1),
    "DB": ("def_db_epa", -1), "OC": ("off_epa", 1), "DC": ("def_epa", -1), "STC": ("st_fg_oe", 1),
}


def role_rank(roles: str) -> int:
    rs = set(roles.replace(";", " ").split())
    r = max([RANK.get(x, 0) for x in rs] + [1 if rs & POS_CODES else 0])
    return r


def classify_exit(fate: str, family: str) -> str:
    """Exit type of the first predecessor listed."""
    if not isinstance(fate, str) or not fate:
        return ""
    f = fate.split("|")[0]
    own = 1 if family in POSITION else RANK.get(family, 2)
    if f == "off_nfl_listings":
        return "out of NFL staffs"
    kind, *rest = f.split(":")
    roles = rest[-1] if rest else ""
    new = role_rank(roles)
    if kind == "left_to":
        return "promoted, other team" if new > own else "lateral, other team"
    if kind == "reassigned":
        return "promoted, same team" if new > own else "reassigned, same team"
    return ""


def classify_origin(origin: str, prev_roles: str, family: str) -> str:
    if not isinstance(origin, str) or not origin:
        return ""
    o = origin.split("|")[0]
    own = 1 if family in POSITION else RANK.get(family, 2)
    if o == "internal":
        return "promoted from own staff" if role_rank(prev_roles or "") < own else "moved within own staff"
    if o.startswith("other_nfl"):
        return "from other NFL team"
    return "from outside NFL staffs"


def team_unit_table():
    ts = pd.read_parquet(PROC / "team_season.parquet")
    ps = pd.read_parquet(PROC / "player_season.parquet")
    ps = ps[ps.rec_targets.notna() & ps.family.isin(["WR", "TE"])]
    agg = (ps.assign(w=ps.rec_targets, x=ps.rec_epa_tgt * ps.rec_targets)
             .groupby(["team", "season", "family"])[["w", "x"]].sum())
    agg = (agg.x / agg.w).unstack("family").rename(columns={"WR": "wr_epa_tgt", "TE": "te_epa_tgt"}).reset_index()
    ts = ts.merge(agg, on=["team", "season"], how="left")
    g = pd.read_csv(ROOT / "data/raw/nflverse/games.csv")
    g = g[(g.game_type == "REG") & g.result.notna()]
    fix = {"OAK": "LV", "SD": "LAC", "STL": "LA"}
    home = pd.DataFrame({"team": g.home_team.replace(fix), "season": g.season, "w": (g.result > 0) + 0.5 * (g.result == 0)})
    away = pd.DataFrame({"team": g.away_team.replace(fix), "season": g.season, "w": (g.result < 0) + 0.5 * (g.result == 0)})
    wins = pd.concat([home, away]).groupby(["team", "season"]).w.mean().rename("win_pct").reset_index()
    ts = ts.merge(wins, on=["team", "season"], how="left")
    # z-score within season (sign so that higher = better)
    for fam, (col, sign) in UNIT_METRIC.items():
        ts[f"z_{fam}"] = sign * ts.groupby("season")[col].transform(lambda s: (s - s.mean()) / s.std())
    return ts


def tenure_table(fl):
    """Consecutive seasons the same lead set has held a family at a team."""
    fl = fl[fl.lead_ids != ""].sort_values(["team", "family", "season"])
    rows, spells = [], []
    for (team, fam), g in fl.groupby(["team", "family"]):
        prev_ids, prev_season, run, start = None, None, 0, None
        for r in g.itertuples():
            ids = set(r.lead_ids.split("|"))
            if prev_ids is not None and prev_season == r.season - 1 and ids & prev_ids:
                run += 1
            else:
                if prev_ids is not None:
                    spells.append(dict(team=team, family=fam, start=start, end=prev_season, length=run))
                run, start = 1, r.season
            rows.append(dict(team=team, family=fam, season=r.season, tenure_through=run))
            prev_ids, prev_season = ids, r.season
        spells.append(dict(team=team, family=fam, start=start, end=prev_season, length=run))
    return pd.DataFrame(rows), pd.DataFrame(spells)


def mean_ci(s):
    s = s.dropna()
    m, se = s.mean(), s.std() / np.sqrt(len(s)) if len(s) > 1 else np.nan
    return pd.Series({"mean": m, "lo": m - 1.96 * se, "hi": m + 1.96 * se, "n": len(s)})


def main():
    ev = pd.read_csv(PROC / "change_events.csv", keep_default_na=False)
    ev["season"] = ev.season.astype(int)
    for c in ["hc_change", "coordinator_change", "isolated"]:
        ev[c] = ev[c].astype(str)  # pandas may parse these as bool; normalize to "True"/"False"/""
    fl = pd.read_csv(PROC / "family_leads.csv", keep_default_na=False)
    fl["season"] = fl.season.astype(int)
    cts = pd.read_csv(PROC / "coach_team_season.csv", keep_default_na=False)
    cts["season"] = cts.season.astype(int)
    ts = team_unit_table()

    ev = ev[ev.family.isin(POSITION + COORDS) & ev.change.isin(["new", "same", "partial"])].copy()
    ev["new"] = (ev.change == "new").astype(int)
    ev["hc_changed"] = ev.hc_change.map({"True": 1, "False": 0})
    ev["coord_changed"] = ev.coordinator_change.map({"True": 1, "False": 0})
    ev["exit_type"] = [classify_exit(f, fam) if n else "no change" for f, fam, n in zip(ev.prev_lead_fate, ev.family, ev.new)]
    # origin needs the new coach's role at the same team in t-1
    roles_prev = cts.set_index(["coach_id", "team", "season"]).roles.to_dict()
    lead_ids = fl.set_index(["team", "season", "family"]).lead_ids.to_dict()

    def origin_roles(team, season, fam):
        ids = (lead_ids.get((team, season, fam)) or "").split("|")
        return ";".join(roles_prev.get((c, team, season - 1), "") for c in ids)
    ev["origin_type"] = [classify_origin(o, origin_roles(t, y, f), f) if n else ""
                         for o, t, y, f, n in zip(ev.new_lead_origin, ev.team, ev.season, ev.family, ev.new)]

    ten, spells = tenure_table(fl)
    ev = ev.merge(ten.rename(columns={"tenure_through": "tenure_prev"}).assign(season=lambda d: d.season + 1),
                  on=["team", "season", "family"], how="left")
    # prior-season (t-1) and t-2 unit performance + win% (pre-treatment only)
    zcols = [c for c in ts.columns if c.startswith("z_")] + ["win_pct"]
    for lag in (1, 2):
        sub = ts[["team", "season"] + zcols].copy()
        sub["season"] += lag
        ev = ev.merge(sub.rename(columns={c: f"{c}_l{lag}" for c in zcols}), on=["team", "season"], how="left")
    ev["unit_z_prev"] = [r[f"z_{r.family}_l1"] for _, r in ev.iterrows()]
    ev["unit_z_prev2"] = [r[f"z_{r.family}_l2"] for _, r in ev.iterrows()]
    ev["unit_trend"] = ev.unit_z_prev - ev.unit_z_prev2
    keep = ["team", "season", "family", "change", "new", "isolated", "hc_changed", "coord_changed",
            "prev_leads", "new_leads", "exit_type", "origin_type", "prev_lead_fate", "new_lead_origin",
            "tenure_prev", "unit_z_prev", "unit_z_prev2", "unit_trend", "win_pct_l1"]
    ev[keep].to_csv(PROC / "p3_transitions.csv", index=False)
    e = ev[ev.season <= 2025]

    # ---- turnover ----
    turn = e.groupby(["family", "season"]).new.mean().unstack("family")
    turn.to_csv(PROC / "p3_turnover.csv")
    summ = pd.DataFrame({
        "turnover_rate": e.groupby("family").new.mean(),
        "rate_if_hc_same": e[e.hc_changed == 0].groupby("family").new.mean(),
        "rate_if_hc_new": e[e.hc_changed == 1].groupby("family").new.mean(),
        "share_of_changes_isolated": e[e.new == 1].groupby("family").isolated.apply(lambda s: (s == "True").mean()),
    }).loc[POSITION + COORDS]
    era = e.assign(era=pd.cut(e.season, [1999, 2007, 2015, 2025], labels=["2000-07", "2008-15", "2016-25"]))
    era_rates = era.assign(group=np.where(era.family.isin(POSITION), "position", "coordinator")).pivot_table(
        index="era", columns="group", values="new", aggfunc="mean")

    # ---- tenure ----
    sp = spells[(spells.start > 1999) & (spells.end < 2026)]  # uncensored spells only
    tenure = sp.groupby("family").length.describe()[["count", "mean", "50%"]].loc[POSITION + ["HC"] + COORDS]
    tenure.to_csv(PROC / "p3_tenure.csv")

    # ---- exit & origin types ----
    ch = e[e.new == 1]
    exits = pd.crosstab(ch.family, ch.exit_type, normalize="index").loc[POSITION + COORDS]
    exits.to_csv(PROC / "p3_exit_types.csv")
    origins = pd.crosstab(ch.family, ch.origin_type, normalize="index").loc[POSITION + COORDS]
    origins.to_csv(PROC / "p3_origin_types.csv")

    # ---- selection: prior performance by exit type ----
    ex_order = ["no change", "promoted, other team", "promoted, same team", "lateral, other team",
                "reassigned, same team", "out of NFL staffs"]
    sel = []
    for grp, fams in [("position coaches", POSITION), ("coordinators", ["OC", "DC"])]:
        d = e[e.family.isin(fams) & e.exit_type.isin(ex_order)]
        for col, lab in [("unit_z_prev", "unit performance, t-1"), ("unit_trend", "unit trend, t-2 to t-1"),
                         ("win_pct_l1", "team win %, t-1")]:
            for x in ex_order:
                r = mean_ci(d[d.exit_type == x][col])
                sel.append(dict(group=grp, measure=lab, exit_type=x, **r))
    sel = pd.DataFrame(sel)
    sel.to_csv(PROC / "p3_selection.csv", index=False)

    # ---- selection logit: P(new lead) among isolated-eligible (HC same) ----
    lg = []
    for fam in POSITION + ["OC", "DC"]:
        d = e[(e.family == fam) & (e.hc_changed == 0)].dropna(subset=["unit_z_prev", "unit_trend", "win_pct_l1", "tenure_prev"])
        if fam in POSITION:
            d = d[d.coord_changed == 0]
        m = smf.logit("new ~ unit_z_prev + unit_trend + win_pct_l1 + np.log(tenure_prev)", data=d).fit(disp=0)
        me = m.get_margeff().summary_frame()
        for v in ["unit_z_prev", "unit_trend", "win_pct_l1", "np.log(tenure_prev)"]:
            lg.append(dict(family=fam, variable=v, dydx=me.loc[v, "dy/dx"], se=me.loc[v, "Std. Err."],
                           p=me.loc[v, "Pr(>|z|)"], n=int(m.nobs), base_rate=d.new.mean()))
    lg = pd.DataFrame(lg)
    lg.to_csv(PROC / "p3_selection_logit.csv", index=False)

    # ---- player-level balance by predecessor exit type (prior season only) ----
    pan = pd.read_parquet(PROC / "player_coach_panel.parquet")
    key = {"QB": ("qb_epa_db", "qb_dropbacks", 200), "WR": ("rec_epa_tgt", "rec_targets", 40),
           "TE": ("rec_epa_tgt", "rec_targets", 30), "RB": ("rush_epa", "rush_att", 80),
           "DL": ("def_pressure_per100", "def_snaps", 300), "LB": ("def_tfl_per100", "def_snaps", 300),
           "DB": ("def_ballhawk_per100", "def_snaps", 300)}
    exit_by = ev.set_index(["team", "season", "family"]).exit_type.to_dict()
    bal, allz = [], []
    for fam, (m, vol, thr) in key.items():
        d = pan[(pan.family == fam) & (pan[f"{vol}_prev"] >= thr)].dropna(subset=[f"{m}_prev"]).copy()
        d["z_prev"] = d.groupby("season")[f"{m}_prev"].transform(lambda s: (s - s.mean()) / s.std())
        d = d[d.treat_class.isin(["isolated_new", "clean_control"])]
        d["exit_type"] = [exit_by.get((t, y, fam), "") if c == "isolated_new" else "control (same coach)"
                          for t, y, c in zip(d.team, d.season, d.treat_class)]
        d["exit_group"] = d.exit_type.replace({"promoted, other team": "predecessor promoted",
                                               "promoted, same team": "predecessor promoted",
                                               "lateral, other team": "predecessor lateral/reassigned",
                                               "reassigned, same team": "predecessor lateral/reassigned",
                                               "out of NFL staffs": "predecessor out of NFL"})
        d["exit_group"] = d.exit_group.replace({"no change": "sub-role coach change only"})
        allz.append(d[d.exit_group != ""][["exit_group", "z_prev"]].assign(family=fam))
        for x, g in d[d.exit_group != ""].groupby("exit_group"):
            bal.append(dict(family=fam, exit_group=x, **mean_ci(g.z_prev)))
    allz = pd.concat(allz)
    for x, g in allz.groupby("exit_group"):
        bal.append(dict(family="all positions", exit_group=x, **mean_ci(g.z_prev)))
    bal = pd.DataFrame(bal)
    bal.to_csv(PROC / "p3_player_balance.csv", index=False)

    # ---- career paths: position-coach leads promoted within 3 seasons ----
    lead = cts[cts.lead_roles != ""].copy()
    lead["rank"] = lead.lead_roles.map(role_rank)
    best = lead.groupby(["coach_id", "season"])["rank"].max()
    fam_of = fl[fl.family.isin(POSITION)].assign(ids=lambda d: d.lead_ids.str.split("|")).explode("ids")
    first_pos = fam_of.groupby(["ids", "family"]).season.min().reset_index().rename(columns={"ids": "coach_id"})
    first_pos = first_pos[first_pos.season.between(2000, 2022)]
    def promoted(c, y, k):
        return any(best.get((c, s), 0) >= k for s in range(y + 1, y + 4))
    first_pos["to_coordinator_3y"] = [promoted(c, y, 3) for c, y in zip(first_pos.coach_id, first_pos.season)]
    first_pos["to_head_coach_3y"] = [promoted(c, y, 4) for c, y in zip(first_pos.coach_id, first_pos.season)]
    cp = first_pos.groupby("family")[["to_coordinator_3y", "to_head_coach_3y"]].mean().join(
        first_pos.groupby("family").size().rename("n_coaches")).loc[POSITION]
    cp.to_csv(PROC / "p3_career_paths.csv")

    pd.set_option("display.width", 220)
    print("== turnover by family ==\n", summ.round(3).to_string())
    print("== turnover by era ==\n", era_rates.round(3).to_string())
    print("== uncensored spell length ==\n", tenure.round(2).to_string())
    print("== exit types (share of changes) ==\n", exits.round(2).to_string())
    print("== origin types ==\n", origins.round(2).to_string())
    print("== selection: prior unit z by exit type ==\n",
          sel.pivot_table(index=["group", "exit_type"], columns="measure", values="mean").round(2).to_string())
    print(sel[sel.measure == "unit performance, t-1"][["group", "exit_type", "n", "lo", "hi"]].round(2).to_string())
    print("== logit marginal effects ==\n", lg.pivot_table(index="family", columns="variable", values="dydx").round(3).to_string())
    print(lg[lg.variable == "unit_z_prev"][["family", "dydx", "se", "p", "n", "base_rate"]].round(3).to_string())
    print("== player prior-season z by predecessor exit (pooled) ==\n",
          bal[bal.family == "all positions"].round(2).to_string())
    print("== career paths ==\n", cp.round(3).to_string())


if __name__ == "__main__":
    sys.exit(main())
