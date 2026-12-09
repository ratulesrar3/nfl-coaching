"""Blind power check: how large an effect of an isolated position-coach (or coordinator)
hire could this design detect?

For each family x metric, among returning players who meet a volume threshold in both
seasons, compare the season-over-season change for 'isolated_new' (new position coach,
same head coach and coordinator) vs 'clean_control' (same coach, head coach, coordinator).

Only the standard error is computed -- the treatment coefficient is never stored or
printed, so phase 4 remains an honest test. Two specifications:
  raw:      delta ~ treated                         (cluster-robust by team-season)
  adjusted: delta ~ treated + prior level + age + age^2 + season FE
MDE (80% power, 5% two-sided) = 2.80 x SE. Also reported in units of the
between-player SD of the metric (level), plus baseline balance (standardized
difference in prior-season level, a check on 'teams change coaches after bad years').

Outputs: data/processed/power_player.csv, power_team.csv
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
Z = 2.80  # 1.96 + 0.84

# family, metric, volume column, threshold, first season, label, sub-position filter
SPECS = [
    ("QB", "qb_cpoe", "qb_dropbacks", 200, 2007, "CPOE (pts)", None),
    ("QB", "qb_epa_db", "qb_dropbacks", 200, 2000, "EPA/dropback", None),
    ("QB", "qb_sack_rate", "qb_dropbacks", 200, 2000, "Sack rate", None),
    ("WR", "rec_cr_oe", "rec_targets", 40, 2010, "Catch rate over exp.", None),
    ("WR", "rec_epa_tgt", "rec_targets", 40, 2000, "EPA/target", None),
    ("TE", "rec_cr_oe", "rec_targets", 30, 2010, "Catch rate over exp.", None),
    ("TE", "rec_epa_tgt", "rec_targets", 30, 2000, "EPA/target", None),
    ("RB", "rush_epa", "rush_att", 80, 2000, "EPA/carry", None),
    ("RB", "rush_success", "rush_att", 80, 2000, "Rush success rate", None),
    ("RB", "ngs_ryoe_att", "rush_att", 80, 2017, "Rush yds over exp./att (NGS)", None),
    ("DL", "def_pressure_per100", "def_snaps", 300, 2013, "Sacks+QB hits /100 snaps", None),
    ("DL", "pfr_pressures_per100", "def_snaps", 300, 2019, "Pressures /100 snaps (PFR)", None),
    ("LB", "def_pressure_per100", "def_snaps", 300, 2013, "Sacks+QB hits /100 snaps (OLB)", ["OLB", "DE"]),
    ("LB", "def_tfl_per100", "def_snaps", 300, 2013, "TFL /100 snaps (ILB)", ["ILB", "MLB", "LB"]),
    ("DB", "def_ballhawk_per100", "def_snaps", 300, 2013, "PD+INT /100 snaps", None),
    ("DB", "pfr_yds_per_tgt_allowed", "pfr_tgt_allowed", 25, 2019, "Yds/target allowed (PFR)", None),
    ("K", "k_fg_oe", "k_fga", 15, 2000, "FG% over expected", None),
]

TEAM_SPECS = [
    ("OC", "oc_change", "off_epa", "Offense EPA/play", 2000),
    ("OC", "oc_change", "off_proe", "Pass rate over exp.", 2002),
    ("DC", "dc_change", "def_epa", "Defense EPA/play allowed", 2000),
    ("OL", "ol_change", "ol_sack_rate", "Sack rate allowed", 2000),
    ("OL", "ol_change", "ol_rush_epa", "EPA/designed run", 2000),
    ("STC", "stc_change", "st_fg_oe", "Team FG% over exp.", 2000),
]


def se_only(df, formula, cluster):
    m = smf.ols(formula, data=df).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(df[cluster])[0]})
    return float(m.bse["treated"]), float(np.sqrt(m.scale))


def player_power():
    pan = pd.read_parquet(PROC / "player_coach_panel.parquet")
    pan = pan[pan.treat_class.isin(["isolated_new", "clean_control"])]
    rows = []
    for fam, metric, vol, thr, first, label, subs in SPECS:
        d = pan[(pan.family == fam) & (pan.season >= first)].copy()
        if subs:
            d = d[d.sub_pos.isin(subs)]
        d = d[(d[vol] >= thr) & (d[f"{vol}_prev"] >= thr)]
        d = d.dropna(subset=[metric, f"{metric}_prev", "age"])
        d["delta"] = d[metric] - d[f"{metric}_prev"]
        d["treated"] = (d.treat_class == "isolated_new").astype(int)
        d["prior"] = d[f"{metric}_prev"]
        d["cluster"] = d.team + "_" + d.season.astype(str)
        nt, nc = int(d.treated.sum()), int((1 - d.treated).sum())
        if nt < 5:
            rows.append(dict(family=fam, metric=label, n_treated=nt, n_control=nc))
            continue
        se_raw, _ = se_only(d, "delta ~ treated", "cluster")
        se_adj, _ = se_only(d, "delta ~ treated + prior + age + I(age**2) + C(season)", "cluster")
        # between-player SD of the level, among all qualifying player-seasons in this family
        lvl = pan[(pan.family == fam) & (pan[vol] >= thr) & (pan.season >= first)][metric]
        sd_level = lvl.std()
        t, c = d[d.treated == 1].prior, d[d.treated == 0].prior
        smd = (t.mean() - c.mean()) / np.sqrt((t.var() + c.var()) / 2)
        rows.append(dict(
            family=fam, metric=label, seasons=f"{first}-2025", threshold=f"{vol}>={thr}",
            n_treated=nt, n_events=d[d.treated == 1].cluster.nunique(), n_control=nc,
            sd_level=sd_level, sd_delta_control=d[d.treated == 0].delta.std(),
            mde_raw=Z * se_raw, mde_adj=Z * se_adj, mde_adj_in_sd=Z * se_adj / sd_level,
            baseline_smd=smd))
    return pd.DataFrame(rows)


def team_power():
    tp = pd.read_parquet(PROC / "team_coach_panel.parquet")
    rows = []
    for unit, flag, metric, label, first in TEAM_SPECS:
        d = tp[(tp.season >= first) & (tp.hc_change == 0) & tp[flag].notna()].dropna(subset=[metric, f"{metric}_prev"]).copy()
        if unit == "OL":  # isolate OL coach: same OC too
            d = d[d.oc_change == 0]
        d["treated"] = d[flag].astype(int)
        d["delta"] = d[metric] - d[f"{metric}_prev"]
        d["prior"] = d[f"{metric}_prev"]
        se_raw, _ = se_only(d, "delta ~ treated", "team")
        se_adj, _ = se_only(d, "delta ~ treated + prior + C(season)", "team")
        sd_level = tp[tp.season >= first][metric].std()
        t, c = d[d.treated == 1].prior, d[d.treated == 0].prior
        rows.append(dict(unit=unit, metric=label, n_treated=int(d.treated.sum()), n_control=int((1 - d.treated).sum()),
                         sd_level=sd_level, mde_raw=Z * se_raw, mde_adj=Z * se_adj,
                         mde_adj_in_sd=Z * se_adj / sd_level,
                         baseline_smd=(t.mean() - c.mean()) / np.sqrt((t.var() + c.var()) / 2)))
    return pd.DataFrame(rows)


def event_study_support():
    """How many isolated events have the full window (t-2 .. t+1) for the same player?"""
    pan = pd.read_parquet(PROC / "player_coach_panel.parquet")
    ps = pd.read_parquet(PROC / "player_season.parquet")
    ps = ps[ps.primary_team][["pid", "season", "team"]]
    on = set(zip(ps.pid, ps.season, ps.team))
    iso = pan[pan.treat_class == "isolated_new"]
    full = [(p, y - 2, t) in on and (p, y + 1, t) in on for p, y, t in zip(iso.pid, iso.season, iso.team)]
    return iso.assign(full_window=full).groupby("family").full_window.agg(["size", "sum"]).rename(
        columns={"size": "isolated_player_seasons", "sum": "with_t-2_and_t+1_same_team"})


def main():
    pp = player_power()
    pp.to_csv(PROC / "power_player.csv", index=False)
    tp = team_power()
    tp.to_csv(PROC / "power_team.csv", index=False)
    es = event_study_support()
    es.to_csv(PROC / "power_event_window.csv")
    pd.set_option("display.width", 250)
    print(pp.round(3).to_string(index=False))
    print(tp.round(4).to_string(index=False))
    print(es.to_string())


if __name__ == "__main__":
    sys.exit(main())
