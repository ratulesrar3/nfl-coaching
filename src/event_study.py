"""Phase 4 estimation, implementing notes/phase4_preregistration.md.

    python3 src/event_study.py --blind   # dry run: labels permuted within season
    python3 src/event_study.py           # the real run (once)

Outputs: results/phase4[_blind]/estimates.csv, retention.csv, samples.csv and
figures/p4_event_study[_blind].png, figures/p4_pulled_pushed[_blind].png
"""
import argparse
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
SEED = 20261209
LAST = 2025
FIX = {"OAK": "LV", "SD": "LAC", "STL": "LA"}

# name: (family, metric, volume col, threshold, sign, sub-positions or None, first t, label)
PRIMARY_PLAYER = {
    "P1": ("QB", "qb_epa_db", "qb_dropbacks", 200, 1, None, 2000, "QB EPA/dropback"),
    "P2": ("WR", "rec_epa_tgt", "rec_targets", 40, 1, None, 2000, "WR EPA/target"),
    "P3": ("DL", "def_pressure_per100", "def_snaps", 300, 1, None, 2013, "DL sacks+QB hits /100 snaps"),
    "P4": ("DB", "def_ballhawk_per100", "def_snaps", 300, 1, None, 2013, "DB PD+INT /100 snaps"),
}
SECONDARY_PLAYER = {
    "S_QB_cpoe": ("QB", "qb_cpoe", "qb_dropbacks", 200, 1, None, 2007, "QB CPOE"),
    "S_QB_sack": ("QB", "qb_sack_rate", "qb_dropbacks", 200, -1, None, 2000, "QB sack rate (neg.)"),
    "S_WR_croe": ("WR", "rec_cr_oe", "rec_targets", 40, 1, None, 2010, "WR catch rate over exp."),
    "S_TE_epa": ("TE", "rec_epa_tgt", "rec_targets", 30, 1, None, 2000, "TE EPA/target"),
    "S_TE_croe": ("TE", "rec_cr_oe", "rec_targets", 30, 1, None, 2010, "TE catch rate over exp."),
    "S_RB_epa": ("RB", "rush_epa", "rush_att", 80, 1, None, 2000, "RB EPA/carry"),
    "S_RB_succ": ("RB", "rush_success", "rush_att", 80, 1, None, 2000, "RB rush success"),
    "S_OLB_press": ("LB", "def_pressure_per100", "def_snaps", 300, 1, ["OLB", "DE"], 2013, "OLB sacks+hits /100"),
    "S_ILB_tfl": ("LB", "def_tfl_per100", "def_snaps", 300, 1, ["ILB", "MLB", "LB"], 2013, "ILB TFL /100"),
    "S_DB_ypt": ("DB", "pfr_yds_per_tgt_allowed", "pfr_tgt_allowed", 25, -1, None, 2019, "DB yds/target allowed (neg.)"),
    "S_DL_pfr": ("DL", "pfr_pressures_per100", "def_snaps", 300, 1, None, 2019, "DL PFR pressures /100"),
    "S_K_fgoe": ("K", "k_fg_oe", "k_fga", 15, 1, None, 2000, "K FG% over exp."),
}
POOLED = {  # family: (metric, volume, threshold, first t)
    "QB": ("qb_epa_db", "qb_dropbacks", 200, 2000), "WR": ("rec_epa_tgt", "rec_targets", 40, 2000),
    "TE": ("rec_epa_tgt", "rec_targets", 30, 2000), "RB": ("rush_epa", "rush_att", 80, 2000),
    "DL": ("def_pressure_per100", "def_snaps", 300, 2013), "LB": ("def_tfl_per100", "def_snaps", 300, 2013),
    "DB": ("def_ballhawk_per100", "def_snaps", 300, 2013),
}
# name: (family whose change is the treatment, outcome, sign, also-require-same, label, primary?)
TEAM = {
    "P5": ("OC", "off_epa", 1, [], "Offense EPA/play", True),
    "P6": ("DC", "def_epa", -1, [], "Defense EPA/play allowed (neg.)", True),
    "S_OL_sack": ("OL", "ol_sack_rate", -1, ["OC"], "Team sack rate allowed (neg.)", False),
    "S_OL_rush": ("OL", "ol_rush_epa", 1, ["OC"], "Team EPA/designed run", False),
    "S_OC_proe": ("OC", "off_proe", 1, [], "Pass rate over exp. (style)", False),
    "S_STC_fgoe": ("STC", "st_fg_oe", 1, [], "Team FG% over exp.", False),
}
PULLED = {"promoted, other team", "promoted, same team"}
PUSHED = {"lateral, other team", "out of NFL staffs", "reassigned, same team"}


# --------------------------------------------------------------------------- data
def load():
    ps = pd.read_parquet(PROC / "player_season.parquet")
    ps = ps[ps.primary_team].copy()
    pan = pd.read_parquet(PROC / "player_coach_panel.parquet")
    p3 = pd.read_csv(PROC / "p3_transitions.csv")
    g = pd.read_csv(ROOT / "data/raw/nflverse/games.csv")
    g = g[(g.game_type == "REG") & g.result.notna()]
    home = pd.DataFrame({"team": g.home_team.replace(FIX), "season": g.season, "w": (g.result > 0) + 0.5 * (g.result == 0)})
    away = pd.DataFrame({"team": g.away_team.replace(FIX), "season": g.season, "w": (g.result < 0) + 0.5 * (g.result == 0)})
    win = pd.concat([home, away]).groupby(["team", "season"]).w.mean().to_dict()
    tenure = {(t, int(y), f): v for t, y, f, v in zip(p3.team, p3.season, p3.family, p3.tenure_prev)}
    exit_type = {(t, int(y), f): v for t, y, f, v in zip(p3.team, p3.season, p3.family, p3.exit_type)}
    return ps, pan, win, tenure, exit_type


def player_events(ps, pan, win, tenure, exit_type, fam, metric, vol, thr, sign, subs, first_t, zscore=False):
    """One row per (player, event season t, event time e) for treated/control/placebo players."""
    q = ps[(ps.family == fam) & (ps[vol] >= thr) & ps[metric].notna()][["pid", "season", "team", metric]].copy()
    if zscore:
        q[metric] = q.groupby("season")[metric].transform(lambda s: (s - s.mean()) / s.std())
    val = {(p, s): (t, v) for p, s, t, v in zip(q.pid, q.season, q.team, q[metric])}
    base = pan[(pan.family == fam) & pan.season.between(first_t, LAST)].copy()
    if subs:
        base = base[base.sub_pos.isin(subs)]
    base["group"] = np.select(
        [base.treat_class == "isolated_new", base.treat_class == "clean_control",
         (base.treat_class == "other_control") & (base.hc_change == 1)],
        ["treated", "control", "placebo"], "")
    base = base[base.group != ""]
    tfam = "STC" if fam == "K" else fam
    rows = []
    for r in base.itertuples():
        t = r.season
        prev = val.get((r.pid, t - 1))
        if prev is None or prev[0] != r.team:
            continue
        ex = exit_type.get((r.team, t, tfam), "") if r.group == "treated" else ""
        exit_group = "pulled" if ex in PULLED else "pushed" if ex in PUSHED else ""
        ten = tenure.get((r.team, t, tfam), np.nan)
        for e in (-2, 0, 1):
            s = t + e
            if s > LAST:
                continue
            cur = val.get((r.pid, s))
            if cur is None or cur[0] != r.team:
                continue
            rows.append(dict(pid=r.pid, team=r.team, season=t, e=e, family=fam, group=r.group,
                             exit_group=exit_group, delta=sign * (cur[1] - prev[1]), prior=sign * prev[1],
                             age=r.age, win_prev=win.get((r.team, t - 1), np.nan), tenure=ten))
    return pd.DataFrame(rows)


def team_events(fl, ts, win, tenure, fam, outcome, sign, also_same):
    leads = {(t, int(y), f): set(i.split("|")) for t, y, f, i in zip(fl.team, fl.season, fl.family, fl.lead_ids)
             if isinstance(i, str) and i}

    def status(team, t, f):
        a, b = leads.get((team, t, f)), leads.get((team, t - 1, f))
        if a is None or b is None:
            return None
        return "same" if a == b else "new" if not (a & b) else "partial"

    val = {(t, int(y)): v for t, y, v in zip(ts.team, ts.season, ts[outcome]) if pd.notna(v)}
    rows = []
    for team, t in sorted({(t, y) for t, y, _ in leads}):
        if not (2000 <= t <= LAST):
            continue
        st, hc = status(team, t, fam), status(team, t, "HC")
        if st not in ("new", "same") or hc != "same":
            continue
        if any(status(team, t, f) != "same" for f in also_same):
            continue
        prev = val.get((team, t - 1))
        if prev is None:
            continue
        for e in (-2, 0, 1):
            s = t + e
            if s > LAST or (team, s) not in val:
                continue
            rows.append(dict(team=team, season=t, e=e, family=fam, group="treated" if st == "new" else "control",
                             exit_group="", delta=sign * (val[(team, s)] - prev), prior=sign * prev,
                             age=np.nan, win_prev=win.get((team, t - 1), np.nan),
                             tenure=tenure.get((team, t, fam), np.nan)))
    return pd.DataFrame(rows)


def permute(df, rng, unit_cols):
    """Blind mode: shuffle (group, exit_group) labels across units within season."""
    if df.empty:
        return df
    units = df[unit_cols + ["group", "exit_group"]].drop_duplicates(unit_cols)
    out = []
    for _, u in units.groupby("season"):
        idx = rng.permutation(len(u))
        u = u.copy()
        u[["group", "exit_group"]] = u[["group", "exit_group"]].values[idx]
        out.append(u)
    lab = pd.concat(out).set_index(unit_cols)[["group", "exit_group"]]
    return df.drop(columns=["group", "exit_group"]).join(lab, on=unit_cols)


# --------------------------------------------------------------------------- model
def estimate(df, treat_group, es, pooled_families=False, team_level=False, exit_filter=None):
    d = df[df.e.isin(es) & df.group.isin([treat_group, "control"])].copy()
    if exit_filter:
        d = d[(d.group == "control") | (d.exit_group == exit_filter)]
    d = d.dropna(subset=["delta", "prior"])
    d["treated"] = (d.group == treat_group).astype(int)
    if d.treated.sum() < 3 or (1 - d.treated).sum() < 3:
        return None
    terms = ["treated", "prior"]
    for c in ["win_prev"] + ([] if team_level else ["age"]):
        miss = d[c].isna()
        d[c] = d[c].fillna(d[c].mean())
        terms.append(c)
        if c == "age":
            terms.append("I(age**2)")
        if miss.any():
            d[f"{c}_missing"] = miss.astype(int)
            terms.append(f"{c}_missing")
    d["log_tenure"] = np.log(d.tenure)
    miss = d.log_tenure.isna()
    d["log_tenure"] = d.log_tenure.fillna(d.log_tenure.mean())
    terms.append("log_tenure")
    if miss.any() and miss.mean() < 1:
        d["tenure_missing"] = miss.astype(int)
        terms.append("tenure_missing")
    fe = "C(season)" if len(es) == 1 else "C(season):C(e)"
    if pooled_families:
        fe = fe.replace("C(season)", "C(family):C(season)")
    m = smf.ols(f"delta ~ {' + '.join(terms)} + {fe}", data=d).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(d.team)[0]})
    tr = d[d.treated == 1]
    return dict(beta=m.params["treated"], se=m.bse["treated"], p=m.pvalues["treated"],
                n_treated_obs=int(len(tr)), n_control_obs=int((d.treated == 0).sum()),
                n_treated_events=int(tr[["team", "season"]].drop_duplicates().shape[0]),
                n_clusters=int(d.team.nunique()))


def holm(pvals):
    order = np.argsort(pvals)
    adj = np.empty(len(pvals))
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (len(pvals) - rank) * pvals[i])
        adj[i] = min(1.0, running)
    return adj


# --------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blind", action="store_true")
    args = ap.parse_args()
    tag = "_blind" if args.blind else ""
    out = ROOT / "results" / f"phase4{tag}"
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)

    ps, pan, win, tenure, exit_type = load()
    fl = pd.read_csv(PROC / "family_leads.csv")
    ts = pd.read_parquet(PROC / "team_season.parquet")
    pp = pd.read_csv(PROC / "power_player.csv")
    pt = pd.read_csv(PROC / "power_team.csv")
    sd_level = {"QB EPA/dropback": pp[(pp.family == "QB") & (pp.metric == "EPA/dropback")].sd_level.iat[0],
                "WR EPA/target": pp[(pp.family == "WR") & (pp.metric == "EPA/target")].sd_level.iat[0],
                "DL sacks+QB hits /100 snaps": pp[(pp.family == "DL") & (pp.metric.str.startswith("Sacks"))].sd_level.iat[0],
                "DB PD+INT /100 snaps": pp[(pp.family == "DB") & (pp.metric.str.startswith("PD"))].sd_level.iat[0],
                "Offense EPA/play": pt[pt.metric == "Offense EPA/play"].sd_level.iat[0],
                "Defense EPA/play allowed (neg.)": pt[pt.metric == "Defense EPA/play allowed"].sd_level.iat[0]}

    results, samples, retention = [], [], []

    def record(analysis, name, label, df, treat_group="treated", pooled=False, team_level=False, exit_filter=None,
               primary=False):
        for es, ename in [([-2], "-2"), ([0], "0"), ([1], "+1"), ([0, 1], "post")]:
            r = estimate(df, treat_group, es, pooled, team_level, exit_filter)
            if r:
                results.append(dict(analysis=analysis, name=name, outcome=label, e=ename, primary=primary
                                    and ename == "post", sd_level=sd_level.get(label, np.nan), **r))

    def with_retention(name, df, unit_cols):
        base = df[df.e == 0].drop_duplicates(unit_cols)
        nxt = set(map(tuple, df[df.e == 1][unit_cols].values))
        for g in ["treated", "control", "placebo"]:
            b = base[(base.group == g) & (base.season < LAST)]
            if len(b):
                kept = np.mean([tuple(x) in nxt for x in b[unit_cols].values])
                retention.append(dict(name=name, group=g, n_e0=len(b), share_observed_e1=kept))

    # player-level primary and secondary
    for name, spec in {**PRIMARY_PLAYER, **SECONDARY_PLAYER}.items():
        fam, metric, vol, thr, sign, subs, first_t, label = spec
        df = player_events(ps, pan, win, tenure, exit_type, fam, metric, vol, thr, sign, subs, first_t)
        if args.blind:
            df = permute(df, rng, ["pid", "season"])
        samples.append(df.assign(name=name))
        with_retention(name, df, ["pid", "season"])
        prim = name in PRIMARY_PLAYER
        record("primary" if prim else "secondary", name, label, df, primary=prim)
        if prim:
            record("placebo_hc_change", name, label, df, treat_group="placebo")

    # team-level
    for name, (fam, outcome, sign, also_same, label, prim) in TEAM.items():
        df = team_events(fl, ts, win, tenure, fam, outcome, sign, also_same)
        if args.blind:
            df = permute(df, rng, ["team", "season"])
        samples.append(df.assign(name=name))
        with_retention(name, df, ["team", "season"])
        record("primary" if prim else "secondary", name, label, df, team_level=True, primary=prim)

    # pooled R1-R3 + pooled placebo
    pooled = []
    for fam, (metric, vol, thr, first_t) in POOLED.items():
        pooled.append(player_events(ps, pan, win, tenure, exit_type, fam, metric, vol, thr, 1, None, first_t, zscore=True))
    pooled = pd.concat(pooled, ignore_index=True)
    if args.blind:
        pooled = permute(pooled, rng, ["pid", "season"])
    samples.append(pooled.assign(name="pooled"))
    record("R1_all_isolated", "pooled", "pooled z", pooled, pooled=True)
    record("R2_pulled", "pooled", "pooled z", pooled, pooled=True, exit_filter="pulled")
    record("R3_pushed", "pooled", "pooled z", pooled, pooled=True, exit_filter="pushed")
    record("PL_hc_change", "pooled", "pooled z", pooled, treat_group="placebo", pooled=True)

    res = pd.DataFrame(results)
    prim = res.primary
    res["p_holm"] = np.nan
    res.loc[prim, "p_holm"] = holm(res.loc[prim, "p"].values)
    res["beta_in_sd"] = res.beta / res.sd_level
    res.to_csv(out / "estimates.csv", index=False)
    pd.DataFrame(retention).to_csv(out / "retention.csv", index=False)
    smp = pd.concat(samples, ignore_index=True)
    smp.groupby(["name", "e", "group"]).size().unstack("group").fillna(0).astype(int).to_csv(out / "samples.csv")

    pd.set_option("display.width", 250)
    show = res[res.e.isin(["post", "-2"])][["analysis", "name", "outcome", "e", "beta", "se", "p", "p_holm",
                                            "n_treated_obs", "n_treated_events", "n_control_obs"]]
    print(("BLIND DRY RUN (permuted labels) -- not interpretable\n" if args.blind else "") + show.round(4).to_string(index=False))
    print(pd.DataFrame(retention).round(3).to_string(index=False))

    import figures_phase4
    figures_phase4.make(res, tag)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    sys.exit(main())
