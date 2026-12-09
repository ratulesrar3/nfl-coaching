"""Phase 5 robustness checks, implementing notes/phase5_preregistration.md.

    python3 src/robustness.py --blind   # dry run: treated labels permuted within season
    python3 src/robustness.py           # the real run (once)

Outputs: results/phase5[_blind]/estimates.csv, lee_bounds.csv and
figures/p5_robustness[_blind].png, figures/p5_survivors[_blind].png
"""
import argparse
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import patsy
import statsmodels.api as sm

sys.path.insert(0, str(Path(__file__).parent))
import event_study as es4  # noqa: E402
from event_study import LAST, PULLED, PUSHED, SEED, full_rank, holm, perm_t  # noqa: E402

warnings.filterwarnings("ignore")
ROOT, PROC = es4.ROOT, es4.PROC
DRAWS, BOOT = 2000, 1000
SIDE = {"QB": "OFF", "WR": "OFF", "TE": "OFF", "RB": "OFF", "DL": "DEF", "LB": "DEF", "DB": "DEF"}
OFF_SKILL = {"WR", "TE", "RB"}
NARROW = {"isolated_new": "treated", "clean_control": "control"}
BROAD = {"isolated_new": "treated", "confounded_new": "treated", "clean_control": "control",
         "other_control": "control"}
PCOV = ["prior", "win_prev", "age", "tenure"]          # phase 4 player covariates
TCOV = ["prior", "win_prev", "tenure"]                 # phase 4 team covariates
# name: (family, metric, volume, threshold, sign, first t, label)
PRIM = {k: (v[0], v[1], v[2], v[3], v[4], v[6], v[7]) for k, v in es4.PRIMARY_PLAYER.items()}
ALT = {
    "D_QB_succ": ("QB", "qb_success", "qb_dropbacks", 200, 1, 2000, "QB dropback success rate"),
    "D_QB_int": ("QB", "qb_int_rate", "qb_dropbacks", 200, -1, 2000, "QB INT rate (neg.)"),
    "D_WR_ypt": ("WR", "rec_yds_tgt", "rec_targets", 40, 1, 2000, "WR yards/target"),
    "D_WR_yacoe": ("WR", "rec_yac_oe", "rec_targets", 40, 1, 2007, "WR YAC over expected"),
    "D_WR_sep": ("WR", "ngs_sep", "rec_targets", 40, 1, 2017, "WR NGS separation"),
    "D_TE_sep": ("TE", "ngs_sep", "rec_targets", 30, 1, 2017, "TE NGS separation"),
    "D_RB_ryoe": ("RB", "ngs_ryoe_att", "rush_att", 80, 1, 2017, "RB rush yds over exp./att"),
    "D_DL_sacks": ("DL", "def_sacks_per100", "def_snaps", 300, 1, 2013, "DL sacks/100 snaps"),
    "D_LB_mtkl": ("LB", "pfr_missed_tkl_pct", "def_snaps", 300, -1, 2019, "LB missed-tackle % (neg.)"),
    "D_DB_mtkl": ("DB", "pfr_missed_tkl_pct", "def_snaps", 300, -1, 2019, "DB missed-tackle % (neg.)"),
    "D_DB_cmp": ("DB", "pfr_cmp_pct_allowed", "pfr_tgt_allowed", 25, -1, 2019, "DB completion % allowed (neg.)"),
}


# --------------------------------------------------------------------------- data
class Ctx:
    def __init__(self, blind):
        ps, pan, win, tenure, exit_type = es4.load()
        ngs = pd.read_csv(ROOT / "data/raw/nflverse/ngs_receiving.csv.gz")
        ngs = ngs[(ngs.week == 0) & (ngs.season_type == "REG")].drop_duplicates(["player_gsis_id", "season"])
        ngs = ngs.rename(columns={"player_gsis_id": "pid", "avg_separation": "ngs_sep"})[["pid", "season", "ngs_sep"]]
        self.ps = ps.merge(ngs, on=["pid", "season"], how="left")
        self.pan, self.win, self.tenure, self.exit_type = pan, win, tenure, exit_type
        qb = ps[ps.family == "QB"].dropna(subset=["qb_dropbacks"]).sort_values(["qb_dropbacks", "pid"])
        qb = qb.groupby(["team", "season"]).tail(1)
        self.qb1 = {(t, s): p for t, s, p in zip(qb.team, qb.season, qb.pid)}
        self.fl = pd.read_csv(PROC / "family_leads.csv")
        self.ts = pd.read_parquet(PROC / "team_season.parquet")
        self.blind = blind
        self.rng = np.random.default_rng(SEED + 5)
        self.maps = {}
        pp, pt = pd.read_csv(PROC / "power_player.csv"), pd.read_csv(PROC / "power_team.csv")
        self.sd = {"P1": pp[(pp.family == "QB") & (pp.metric == "EPA/dropback")].sd_level.iat[0],
                   "P2": pp[(pp.family == "WR") & (pp.metric == "EPA/target")].sd_level.iat[0],
                   "P3": pp[(pp.family == "DL") & pp.metric.str.startswith("Sacks")].sd_level.iat[0],
                   "P4": pp[(pp.family == "DB") & pp.metric.str.startswith("PD")].sd_level.iat[0],
                   "P5": pt[pt.metric == "Offense EPA/play"].sd_level.iat[0],
                   "P6": pt[pt.metric == "Defense EPA/play allowed"].sd_level.iat[0]}

    def exit_of(self, team, t, fam):
        ex = self.exit_type.get((team, t, "STC" if fam == "K" else fam), "")
        return "pulled" if ex in PULLED else "pushed" if ex in PUSHED else ""

    def labels(self, fam, scheme):
        """(team, t, true group, true exit) -> (group, exit). Identity unless blind; in blind mode the
        (team, season, arm) units of a family are shuffled within season, once per family and scheme,
        so every analysis of that family sees the same permuted labels."""
        if (fam, scheme) in self.maps:
            return self.maps[(fam, scheme)]
        cls = NARROW if scheme == "narrow" else BROAD
        b = self.pan[(self.pan.family == fam) & self.pan.treat_class.isin(cls)]
        u = pd.DataFrame({"team": b.team.values, "season": b.season.values, "group": b.treat_class.map(cls).values})
        u["exit"] = [self.exit_of(t, s, fam) if g == "treated" and scheme == "narrow" else ""
                     for t, s, g in zip(u.team, u.season, u.group)]
        u = u.drop_duplicates().sort_values(["season", "team", "group", "exit"])
        m = {}
        for _, g in u.groupby("season"):
            lab = list(zip(g.group, g.exit))
            idx = self.rng.permutation(len(lab)) if self.blind else np.arange(len(lab))
            for key, j in zip(zip(g.team, g.season, g.group, g.exit), idx):
                m[key] = lab[j]
        self.maps[(fam, scheme)] = m
        return m


def build(ctx, fam, metric, vol, thr, sign=1, first_t=2000, zscore=False, scheme="narrow"):
    """Event rows (pid, t, e) and one unit row per (pid, t) with observation flags.
    Event rows at e = +1 include seasons on another team (same_team = False) for the follow check."""
    q = ctx.ps[(ctx.ps.family == fam) & (ctx.ps[vol] >= thr) & ctx.ps[metric].notna()][["pid", "season", "team", metric]].copy()
    if zscore:
        q[metric] = q.groupby("season")[metric].transform(lambda s: (s - s.mean()) / s.std())
    val = {(p, s): (t, v) for p, s, t, v in zip(q.pid, q.season, q.team, q[metric])}
    cls = NARROW if scheme == "narrow" else BROAD
    base = ctx.pan[(ctx.pan.family == fam) & ctx.pan.season.between(first_t, LAST) & ctx.pan.treat_class.isin(cls)]
    lab = ctx.labels(fam, scheme)
    tfam = "STC" if fam == "K" else fam
    ev, units = [], []
    for r in base.itertuples():
        t = r.season
        prev = val.get((r.pid, t - 1))
        if prev is None or prev[0] != r.team:
            continue
        g0 = cls[r.treat_class]
        ex0 = ctx.exit_of(r.team, t, fam) if g0 == "treated" and scheme == "narrow" else ""
        g, ex = lab[(r.team, t, g0, ex0)]
        com = dict(pid=r.pid, team=r.team, season=t, family=fam, side=SIDE.get(fam, "ST"), group=g, exit_group=ex,
                   prior=sign * prev[1], age=r.age, win_prev=ctx.win.get((r.team, t - 1), np.nan),
                   tenure=ctx.tenure.get((r.team, t, tfam), np.nan))
        flags = {}
        for e in (-2, 0, 1):
            s = t + e
            cur = val.get((r.pid, s)) if s <= LAST else None
            flags[e] = np.nan if s > LAST else float(cur is not None and cur[0] == r.team)
            if s > LAST or cur is None or (cur[0] != r.team and e != 1):
                continue
            ev.append(dict(com, e=e, delta=sign * (cur[1] - prev[1]), same_team=cur[0] == r.team,
                           same_qb=ctx.qb1.get((r.team, t - 1)) == ctx.qb1.get((r.team, s))))
        units.append(dict(com, obs0=flags[0], obs1=flags[1]))
    return pd.DataFrame(ev), pd.DataFrame(units)


def coord_frame(ctx, include_new_hc):
    """Offense and defense rows per team-season (z-scored EPA/play within side-season)."""
    fl = ctx.fl
    leads = {(t, int(y), f): set(i.split("|")) for t, y, f, i in zip(fl.team, fl.season, fl.family, fl.lead_ids)
             if isinstance(i, str) and i}

    def status(team, t, f):
        a, b = leads.get((team, t, f)), leads.get((team, t - 1, f))
        if a is None or b is None:
            return None
        return "same" if a == b else "new" if not (a & b) else "partial"

    z = {}
    for side, col, sign in (("OFF", "off_epa", 1), ("DEF", "def_epa", -1)):
        v = ctx.ts[["team", "season", col]].dropna()
        zz = sign * v.groupby("season")[col].transform(lambda s: (s - s.mean()) / s.std())
        z.update({(side, t, int(y)): x for t, y, x in zip(v.team, v.season, zz)})
    if "coord" not in ctx.maps:   # labels: (side, team, t, group) shuffled within (side, season) when blind
        u = []
        for team, t in sorted({(a, b) for a, b, _ in leads}):
            if status(team, t, "HC") is None:
                continue
            for side, f in (("OFF", "OC"), ("DEF", "DC")):
                st = status(team, t, f)
                if st in ("new", "same"):
                    u.append((side, team, t, "treated" if st == "new" else "control"))
        u = pd.DataFrame(u, columns=["side", "team", "season", "group"])
        m = {}
        for _, g in u.groupby(["side", "season"]):
            idx = ctx.rng.permutation(len(g)) if ctx.blind else np.arange(len(g))
            for key, j in zip(zip(g.side, g.team, g.season, g.group), idx):
                m[key] = g.group.values[j]
        ctx.maps["coord"] = m
    lab = ctx.maps["coord"]
    rows = []
    for team, t in sorted({(a, b) for a, b, _ in leads}):
        if not (2000 <= t <= LAST):
            continue
        hc = status(team, t, "HC")
        if hc is None or (hc != "same" and not include_new_hc):
            continue
        for side, f in (("OFF", "OC"), ("DEF", "DC")):
            st = status(team, t, f)
            prev = z.get((side, team, t - 1))
            if st not in ("new", "same") or prev is None:
                continue
            g = lab[(side, team, t, "treated" if st == "new" else "control")]
            for e in (-2, 0, 1):
                if t + e > LAST or (side, team, t + e) not in z:
                    continue
                rows.append(dict(team=team, season=t, e=e, family=side, group=g, exit_group="",
                                 delta=z[(side, team, t + e)] - prev, prior=prev, age=np.nan,
                                 win_prev=ctx.win.get((team, t - 1), np.nan),
                                 tenure=ctx.tenure.get((team, t, f), np.nan), hc_new=hc != "same"))
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- model
def design(d, covs, fe_terms, es, cell=None):
    """Estimation sample and full-rank design. fe_terms are crossed with e when several e are pooled."""
    d = d[d.e.isin(es)].dropna(subset=["delta"] + (["prior"] if "prior" in covs else [])).copy()
    d["treated"] = (d.group == "treated").astype(int)
    if cell:
        d = d[d.groupby(cell).delta.transform("size") >= 2]
    if d.treated.sum() < 3 or (1 - d.treated).sum() < 3:
        return None
    terms = ["treated"] + (["prior"] if "prior" in covs else [])
    for c in ("win_prev", "age"):
        if c in covs and d[c].notna().any():
            miss = d[c].isna()
            d[c] = d[c].fillna(d[c].mean())
            terms += [c] + (["I(age**2)"] if c == "age" else [])
            if miss.any():
                d[f"{c}_missing"] = miss.astype(int)
                terms.append(f"{c}_missing")
    if "tenure" in covs and d.tenure.notna().any():
        lt = np.log(d.tenure)
        miss = lt.isna()
        d["log_tenure"] = lt.fillna(lt.mean())
        terms.append("log_tenure")
        if miss.any():
            d["tenure_missing"] = miss.astype(int)
            terms.append("tenure_missing")
    fe = [f + ":C(e)" for f in fe_terms] if len(es) > 1 else fe_terms
    d = d.reset_index(drop=True)
    y, X = patsy.dmatrices(f"delta ~ {' + '.join(terms + fe)}", d, return_type="dataframe")
    assert len(y) == len(d), "rows dropped by patsy"
    return d, y.delta.values, full_rank(X)


def fit(d, covs, fe_terms, es, key, cell=None):
    prep = design(d, covs, fe_terms, es, cell)
    if prep is None:
        return None
    d, y, X = prep
    m = sm.OLS(y, X).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(d.team)[0]})
    t_obs, t_perm, G = perm_t(d, y, X, DRAWS, key)
    assert np.isclose(t_obs, m.tvalues["treated"], rtol=1e-6, atol=1e-9), key
    a = np.abs(t_perm)
    tr = d[d.treated == 1]
    c = np.quantile(a, 0.95)
    b, se = m.params["treated"], m.bse["treated"]
    return dict(beta=b, se=se, p_ri=(1 + (a >= abs(t_obs)).sum()) / (DRAWS + 1), p_cr1=m.pvalues["treated"],
                t_crit_ri=c, ci_lo=b - c * se, ci_hi=b + c * se, n_treated_obs=len(tr),
                n_control_obs=int((d.treated == 0).sum()),
                n_treated_events=tr[["team", "season"]].drop_duplicates().shape[0], n_clusters=d.team.nunique())


def lee(d_e, units, flag, covs, fe_terms, e, key):
    """Lee (2009) bounds on the treated coefficient at one event time, from partial residuals of the
    phase 4 model; 95% CI from a team-cluster bootstrap (percentiles of the lower and upper bound)."""
    prep = design(d_e, covs, fe_terms, [e])
    b = units[units[flag].notna()]
    if prep is None:
        return None
    d, y, X = prep
    Xv = X.values
    j = list(X.columns).index("treated")
    tr = Xv[:, j] == 1
    bt = (b.group == "treated").values
    teams = np.array(sorted(set(d.team) | set(b.team)))
    rows_by = {t: np.flatnonzero(d.team.values == t) for t in teams}
    cnt = {t: (int(((b.team == t).values & bt).sum()), int(((b.team == t).values & ~bt).sum())) for t in teams}

    def bounds(idx, nT, nC):
        Xb, yb = Xv[idx], y[idx]
        coef = np.linalg.lstsq(Xb, yb, rcond=None)[0]
        r = yb - np.delete(Xb, j, axis=1) @ np.delete(coef, j)
        rT, rC = np.sort(r[tr[idx]]), np.sort(r[~tr[idx]])
        pT, pC = len(rT) / nT, len(rC) / nC
        if pC >= pT:
            q = (pC - pT) / pC
            k = int(round(q * len(rC)))
            return rT.mean() - rC[k:].mean(), rT.mean() - rC[:len(rC) - k].mean(), pT, pC, q
        q = (pT - pC) / pT
        k = int(round(q * len(rT)))
        return rT[:len(rT) - k].mean() - rC.mean(), rT[k:].mean() - rC.mean(), pT, pC, q

    lo, hi, pT, pC, q = bounds(np.arange(len(d)), int(bt.sum()), int((~bt).sum()))
    rng = np.random.default_rng([SEED, 7, len(key)] + [ord(c) for c in key])
    draws = []
    for _ in range(BOOT):
        pick = rng.choice(teams, len(teams), replace=True)
        idx = np.concatenate([rows_by[t] for t in pick])
        nT, nC = sum(cnt[t][0] for t in pick), sum(cnt[t][1] for t in pick)
        if nT == 0 or nC == 0 or tr[idx].sum() < 3 or (~tr[idx]).sum() < 3:
            continue
        draws.append(bounds(idx, nT, nC)[:2])
    draws = np.array(draws)
    return dict(lower=lo, upper=hi, ci_lo=np.quantile(draws[:, 0], 0.025), ci_hi=np.quantile(draws[:, 1], 0.975),
                share_obs_treated=pT, share_obs_control=pC, trim=q, n_base_treated=int(bt.sum()),
                n_base_control=int((~bt).sum()), boot_draws=len(draws))


# --------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blind", action="store_true")
    args = ap.parse_args()
    tag = "_blind" if args.blind else ""
    out = ROOT / "results" / f"phase5{tag}"
    out.mkdir(parents=True, exist_ok=True)
    ctx = Ctx(args.blind)
    res, lees = [], []

    def rec(analysis, name, spec, d, covs, fe, es_list=(("post", [0, 1]),), cell=None, sd=1.0, label=""):
        for ename, es in es_list:
            r = fit(d, covs, fe, es, f"{analysis}|{name}|{spec}|{ename}", cell)
            if r:
                res.append(dict(analysis=analysis, name=name, spec=spec, outcome=label, e=ename, sd_level=sd, **r))

    POST, PRE_POST = (("post", [0, 1]),), (("-2", [-2]), ("post", [0, 1]))
    ALL_E = (("-2", [-2]), ("0", [0]), ("+1", [1]), ("post", [0, 1]))

    # ---- P1-P4: baseline, C1-C4, S1-S3
    for name, (fam, metric, vol, thr, sign, first_t, label) in PRIM.items():
        sd = ctx.sd[name]
        ev, un = build(ctx, fam, metric, vol, thr, sign, first_t)
        same = ev[ev.same_team]
        fe = ["C(season)"]
        rec("spec", name, "baseline", same, PCOV, fe, sd=sd, label=label)
        rec("spec", name, "C1_no_prior", same, [c for c in PCOV if c != "prior"], fe, sd=sd, label=label)
        for spec, mult in (("C2a_half_threshold", 0.5), ("C2b_double_threshold", 2.0)):
            ev2, _ = build(ctx, fam, metric, vol, thr * mult, sign, first_t)
            rec("spec", name, spec, ev2[ev2.same_team], PCOV, fe, sd=sd, label=label)
        if fam in OFF_SKILL:
            rec("spec", name, "C3_same_qb", same[same.same_qb], PCOV, fe, sd=sd, label=label)
        rec("spec", name, "C4_2006on", same[same.season >= 2006], PCOV, fe, sd=sd, label=label)
        fol = ev[(ev.e == 1) | ev.same_team]
        rec("survivor", name, "S3_follow", fol, PCOV, fe, sd=sd, label=label)
        for e, flag in ((0, "obs0"), (1, "obs1")):
            rec("survivor", name, f"S1_retention_e{e:+d}".replace("+0", "0"),
                un.assign(delta=un[flag], e=0), PCOV, fe, (("e" + ("0" if e == 0 else "+1"), [0]),), label="share observed")
            r = lee(same[same.e == e], un, flag, PCOV, fe, e, f"{name}|{e}")
            if r:
                lees.append(dict(name=name, e=e, sd_level=sd, **r))

    # ---- pooled position coaches
    frames = [build(ctx, f, m, v, t, 1, ft, zscore=True) for f, (m, v, t, ft) in es4.POOLED.items()]
    ev = pd.concat([f[0] for f in frames], ignore_index=True)
    un = pd.concat([f[1] for f in frames], ignore_index=True)
    same = ev[ev.same_team]
    fe = ["C(family):C(season)"]
    pulled = same[(same.group == "control") | (same.exit_group == "pulled")]
    pushed = same[(same.group == "control") | (same.exit_group == "pushed")]
    for nm, d in (("R1", same), ("R2", pulled), ("R3", pushed)):
        rec("spec", nm, "baseline", d, PCOV, fe, label="pooled z")
        rec("spec", nm, "C1_no_prior", d, [c for c in PCOV if c != "prior"], fe, label="pooled z")
    for spec, mult in (("C2a_half_threshold", 0.5), ("C2b_double_threshold", 2.0)):
        e2 = pd.concat([build(ctx, f, m, v, t * mult, 1, ft, zscore=True)[0] for f, (m, v, t, ft) in es4.POOLED.items()])
        rec("spec", "R1", spec, e2[e2.same_team], PCOV, fe, label="pooled z")
    rec("spec", "R1", "C3_same_qb", same[~same.family.isin(OFF_SKILL) | same.same_qb], PCOV, fe, label="pooled z")
    rec("spec", "R1", "C4_2006on", same[same.season >= 2006], PCOV, fe, label="pooled z")
    rec("survivor", "R1", "S3_follow", ev[(ev.e == 1) | ev.same_team], PCOV, fe, label="pooled z")
    for e, flag in ((0, "obs0"), (1, "obs1")):
        rec("survivor", "R1", f"S1_retention_e{'0' if e == 0 else '+1'}", un.assign(delta=un[flag], e=0), PCOV, fe,
            (("e" + ("0" if e == 0 else "+1"), [0]),), label="share observed")
        r = lee(same[same.e == e], un, flag, PCOV, fe, e, f"R1|{e}")
        if r:
            lees.append(dict(name="R1", e=e, sd_level=1.0, **r))
    # K1: within team-season
    kcov = ["prior", "age", "tenure"]
    rec("key", "K1", "within_team", same, kcov, ["C(family):C(season)", "C(team):C(season)"], ALL_E,
        cell=["team", "season", "e"], label="pooled z")
    # C5: all position-coach changes, within side of ball
    bro = pd.concat([build(ctx, f, m, v, t, 1, ft, zscore=True, scheme="broad")[0]
                     for f, (m, v, t, ft) in es4.POOLED.items()], ignore_index=True)
    bro = bro[bro.same_team]
    rec("spec", "R1", "C5_all_changes_within_side", bro, kcov, ["C(family):C(season)", "C(side):C(team):C(season)"],
        cell=["side", "team", "season", "e"], label="pooled z")

    # ---- P5/P6 team level: baseline, C1, C4
    rng = np.random.default_rng(SEED + 6)
    for name, (fam, outcome, sign, also, label, _) in ((k, es4.TEAM[k]) for k in ("P5", "P6")):
        d = es4.team_events(ctx.fl, ctx.ts, ctx.win, ctx.tenure, fam, outcome, sign, also)
        if args.blind:
            d = es4.permute(d, rng)
        sd = ctx.sd[name]
        rec("spec", name, "baseline", d, TCOV, ["C(season)"], sd=sd, label=label)
        rec("spec", name, "C1_no_prior", d, ["win_prev", "tenure"], ["C(season)"], sd=sd, label=label)
        rec("spec", name, "C4_2006on", d[d.season >= 2006], TCOV, ["C(season)"], sd=sd, label=label)

    # ---- K2, K3: coordinators within team (offense vs defense)
    cf = coord_frame(ctx, include_new_hc=False)
    rec("key", "K2", "within_team", cf, ["prior", "tenure"], ["C(family):C(season)", "C(team):C(season)"], ALL_E,
        cell=["team", "season", "e"], label="side EPA/play z")
    cf3 = coord_frame(ctx, include_new_hc=True)
    cf3 = cf3[~((cf3.family == "DEF") & (cf3.group == "treated"))]
    rec("key", "K3", "within_team_oc", cf3, ["prior", "tenure"], ["C(family):C(season)", "C(team):C(season)"], ALL_E,
        cell=["team", "season", "e"], label="side EPA/play z")

    # ---- alternative metrics
    for name, (fam, metric, vol, thr, sign, first_t, label) in ALT.items():
        ev, _ = build(ctx, fam, metric, vol, thr, sign, first_t)
        q = ctx.ps[(ctx.ps.family == fam) & (ctx.ps[vol] >= thr) & (ctx.ps.season >= first_t - 1)][metric].dropna()
        rec("altmetric", name, "baseline", ev[ev.same_team], PCOV, ["C(season)"], PRE_POST, sd=q.std(), label=label)

    res = pd.DataFrame(res)
    res["p_holm"] = np.nan
    key = ((res.name == "K1") & (res.e == "post")) | ((res.name == "K2") & (res.e == "post")) | \
          ((res.name == "K3") & (res.e == "0"))
    res.loc[key, "p_holm"] = holm(res.loc[key, "p_ri"].values)
    for c in ("beta", "ci_lo", "ci_hi"):
        res[c + "_sd"] = res[c] / res.sd_level
    res.loc[res.spec.str.startswith("S1"), ["beta_sd", "ci_lo_sd", "ci_hi_sd"]] = np.nan
    res.to_csv(out / "estimates.csv", index=False)
    lees = pd.DataFrame(lees)
    for c in ("lower", "upper", "ci_lo", "ci_hi"):
        lees[c + "_sd"] = lees[c] / lees.sd_level
    lees.to_csv(out / "lee_bounds.csv", index=False)

    if not args.blind:   # sanity check: baseline rows reproduce the phase 4 coefficients
        p4 = pd.read_csv(ROOT / "results/phase4/estimates.csv")
        p4 = p4[(p4.e == "post") & p4.analysis.isin(["primary", "R1_all_isolated", "R2_pulled", "R3_pushed"])]
        p4["name"] = np.where(p4.analysis == "primary", p4.name, p4.analysis.str[:2])
        cmp = res[(res.spec == "baseline") & (res.analysis == "spec")].merge(p4[["name", "beta", "se"]], on="name",
                                                                            suffixes=("", "_p4"))
        print("baseline vs phase 4, max |diff| beta %.2e se %.2e over %d" % (
            (cmp.beta - cmp.beta_p4).abs().max(), (cmp.se - cmp.se_p4).abs().max(), len(cmp)))

    pd.set_option("display.width", 250)
    print(("BLIND DRY RUN (permuted labels) -- not interpretable\n" if args.blind else "") +
          res[["analysis", "name", "spec", "e", "beta", "beta_sd", "ci_lo_sd", "ci_hi_sd", "p_ri", "p_cr1", "p_holm",
               "n_treated_events", "n_treated_obs", "n_control_obs"]].round(3).to_string(index=False))
    print(lees[["name", "e", "share_obs_treated", "share_obs_control", "trim", "lower_sd", "upper_sd", "ci_lo_sd",
                "ci_hi_sd", "boot_draws"]].round(3).to_string(index=False))
    import figures_phase5
    figures_phase5.make(res, lees, tag)


if __name__ == "__main__":
    sys.exit(main())
