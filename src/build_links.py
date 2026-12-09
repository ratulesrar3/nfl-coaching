"""Attach each player-season to the position coach responsible for him, and classify
returning players ("stayers") by whether that coach changed.

Inputs:  data/processed/player_season.parquet, staff_roles_ids.csv,
         dropped_bio_contradictions.csv, family_leads.csv, team_season.parquet
Outputs: data/processed/player_coach_panel.parquet  (player x season, primary team only)
         data/processed/team_coach_panel.parquet    (team x season, unit metrics + coordinator changes)

Coach for a player = lead coach(es) of the first role in the player's preference list
that the team staffed that season (e.g. an OLB -> OLB coach, else LB coach, else ILB coach).
QBs on teams that list no QB coach fall back to the offensive coordinator (flagged).

Treatment classes for a stayer in season t (same primary team in t-1 and t):
  isolated_new   coach is new (no overlap with t-1), same head coach, same coordinator
  confounded_new coach is new, but head coach or coordinator also changed
  clean_control  same coach, same head coach, same coordinator
  other_control  same coach, but head coach or coordinator changed
  partial        some overlap between t-1 and t coaches (co-coaches)
  unknown        coach not identified in t or t-1
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"

GENERIC = {"DL", "LB", "DB"}
PREF = {
    "QB": ["QB"], "RB": ["RB"], "HB": ["RB"], "FB": ["RB"], "WR": ["WR"], "TE": ["TE"],
    "T": ["OL"], "OT": ["OL"], "G": ["OL"], "OG": ["OL"], "C": ["OL"], "OL": ["OL"],
    "DE": ["DE", "DL", "DT"], "DT": ["DT", "DL", "DE"], "NT": ["DT", "DL", "DE"], "DL": ["DL", "DE", "DT"],
    "OLB": ["OLB", "LB", "ILB"], "ILB": ["ILB", "LB", "OLB"], "MLB": ["ILB", "LB", "OLB"],
    "LB": ["LB", "ILB", "OLB"],
    "CB": ["CB", "DB", "S"], "FS": ["S", "DB", "CB"], "SS": ["S", "DB", "CB"], "S": ["S", "DB", "CB"],
    "SAF": ["S", "DB", "CB"], "DB": ["DB", "CB", "S"],
    "K": ["STC"], "P": ["STC"],
}
COORD = {"QB": "OC", "RB": "OC", "WR": "OC", "TE": "OC", "OL": "OC",
         "DL": "DC", "LB": "DC", "DB": "DC", "K": None, "P": None}
# Metrics carried into the panel (current and prior season), by family
METRICS = {
    "QB": ["qb_dropbacks", "qb_epa_db", "qb_cpoe", "qb_success", "qb_sack_rate", "qb_int_rate"],
    "WR": ["rec_targets", "rec_epa_tgt", "rec_cr_oe", "rec_yac_oe", "rec_yds_tgt", "rec_catch_rate"],
    "TE": ["rec_targets", "rec_epa_tgt", "rec_cr_oe", "rec_yac_oe", "rec_yds_tgt", "rec_catch_rate"],
    "RB": ["rush_att", "rush_epa", "rush_success", "rush_ypc", "ngs_ryoe_att", "rec_targets", "rec_epa_tgt"],
    "DL": ["def_snaps", "def_pressure_per100", "def_sacks_per100", "def_tfl_per100", "pfr_pressures_per100"],
    "LB": ["def_snaps", "def_pressure_per100", "def_tfl_per100", "def_ballhawk_per100", "pfr_pressures_per100",
           "pfr_tgt_allowed", "pfr_yds_per_tgt_allowed"],
    "DB": ["def_snaps", "def_ballhawk_per100", "pfr_tgt_allowed", "pfr_cmp_pct_allowed", "pfr_yds_per_tgt_allowed"],
    "OL": ["off_snaps"],
    "K": ["k_fga", "k_fg_oe", "k_fg_pct"],
}


def role_leads():
    st = pd.read_csv(PROC / "staff_roles_ids.csv", keep_default_na=False)
    st = st[st.level.isin(["lead", "asst_generic"])]
    drop = pd.read_csv(PROC / "dropped_bio_contradictions.csv", keep_default_na=False)
    if len(drop):
        bad = set(zip(drop.coach_id, drop.team, drop.season.astype(int)))
        st = st[[(c, t, int(y)) not in bad for c, t, y in zip(st.coach_id, st.team, st.season)]]
    st["season"] = st.season.astype(int)
    out = {}
    for (team, season, role), g in st.groupby(["team", "season", "role"]):
        lead = g[g.level == "lead"]
        use = lead if len(lead) else g
        out[(team, season, role)] = frozenset(use.coach_id)
    return out


def main():
    ps = pd.read_parquet(PROC / "player_season.parquet")
    ps = ps[ps.primary_team & ps.family.isin(list(COORD))].copy()
    ps["sub_pos"] = np.where(ps.position.isin(GENERIC) & ps.depth_pos.isin(PREF) & ~ps.depth_pos.isin(GENERIC),
                             ps.depth_pos, ps.position)
    ps["sub_pos"] = np.where(ps.sub_pos.isin(PREF), ps.sub_pos, ps.position)
    leads = role_leads()
    staffed = {(t, y) for t, y, _ in leads}

    def coach_for(team, season, sub, fam):
        if (team, season) not in staffed:
            return frozenset(), "no_staff_listing"
        for role in PREF.get(sub, []):
            c = leads.get((team, season, role))
            if c:
                return c, role
        if fam == "QB" and leads.get((team, season, "OC")):
            return leads[(team, season, "OC")], "fallback_OC"
        return frozenset(), "role_not_listed"

    res = [coach_for(t, y, s, f) for t, y, s, f in zip(ps.team, ps.season, ps.sub_pos, ps.family)]
    ps["coach_ids"] = [c for c, _ in res]
    ps["coach_role"] = [r for _, r in res]
    prev = [coach_for(t, y - 1, s, f) for t, y, s, f in zip(ps.team, ps.season, ps.sub_pos, ps.family)]
    ps["prev_coach_ids"] = [c for c, _ in prev]
    ps["prev_coach_role"] = [r for _, r in prev]

    # prior season for the same player
    ps = ps.sort_values(["pid", "season"])
    lagcols = sorted({m for ms in METRICS.values() for m in ms} | {"team", "off_snaps", "def_snaps", "n_teams"})
    lag = ps[["pid", "season"] + lagcols].copy()
    lag["season"] += 1
    ps = ps.merge(lag, on=["pid", "season"], how="left", suffixes=("", "_prev"))
    ps["stayer"] = ps.team == ps.team_prev

    # team-level head coach / coordinator changes
    fl = pd.read_csv(PROC / "family_leads.csv", keep_default_na=False)
    fl = fl[fl.lead_ids != ""]
    fam_ids = {(t, int(y), f): frozenset(i.split("|")) for t, y, f, i in zip(fl.team, fl.season, fl.family, fl.lead_ids)}

    def changed(team, season, fam):
        a, b = fam_ids.get((team, season, fam)), fam_ids.get((team, season - 1, fam))
        if a is None or b is None:
            return np.nan
        return float(not (a & b))

    ps["hc_change"] = [changed(t, y, "HC") for t, y in zip(ps.team, ps.season)]
    ps["coordinator"] = ps.family.map(COORD)
    ps["coord_change"] = [changed(t, y, c) if isinstance(c, str) else 0.0
                          for t, y, c in zip(ps.team, ps.season, ps.coordinator)]

    def classify(r):
        if not r.stayer:
            return "not_stayer"
        if not r.coach_ids or not r.prev_coach_ids:
            return "unknown"
        # one season matched only through the OC fallback: not comparable
        if r.coach_role != r.prev_coach_role and "fallback_OC" in (r.coach_role, r.prev_coach_role):
            return "unknown"
        if np.isnan(r.hc_change) or np.isnan(r.coord_change):
            return "unknown"
        same_ctx = r.hc_change == 0 and r.coord_change == 0
        if r.coach_ids == r.prev_coach_ids:
            return "clean_control" if same_ctx else "other_control"
        if r.coach_ids & r.prev_coach_ids:
            return "partial"
        return "isolated_new" if same_ctx else "confounded_new"

    ps["treat_class"] = ps.apply(classify, axis=1)
    ps["event_id"] = np.where(ps.treat_class.isin(["isolated_new", "confounded_new"]),
                              ps.team + "_" + ps.season.astype(str) + "_" + ps.coach_role, "")
    ps["coach_ids"] = ps.coach_ids.map(lambda s: "|".join(sorted(s)))
    ps["prev_coach_ids"] = ps.prev_coach_ids.map(lambda s: "|".join(sorted(s)))
    keep = ["pid", "name", "season", "team", "family", "position", "sub_pos", "age", "exp",
            "coach_ids", "coach_role", "prev_coach_ids", "prev_coach_role", "team_prev", "stayer", "n_teams", "n_teams_prev",
            "hc_change", "coordinator", "coord_change", "treat_class", "event_id"]
    mcols = [c for c in lagcols if c not in ("team", "n_teams")]
    ps = ps[keep + mcols + [m + "_prev" for m in mcols]]
    ps.to_parquet(PROC / "player_coach_panel.parquet", index=False)

    # ---------------- team-level unit panel ----------------
    ts = pd.read_parquet(PROC / "team_season.parquet")
    for fam in ["HC", "OC", "DC", "STC", "OL", "QB"]:
        ts[f"{fam.lower()}_change"] = [changed(t, y, fam) for t, y in zip(ts.team, ts.season)]
    lagc = [c for c in ts.columns if c not in ("team", "season") and not c.endswith("_change")]
    tl = ts[["team", "season"] + lagc].copy()
    tl["season"] += 1
    ts = ts.merge(tl, on=["team", "season"], how="left", suffixes=("", "_prev"))
    ts.to_parquet(PROC / "team_coach_panel.parquet", index=False)

    # ---------------- summary ----------------
    print("player-seasons linked:", len(ps))
    print("coach source:", ps.coach_role.value_counts().to_dict())
    print("stayer share:", round(ps.stayer.mean(), 3))
    print(pd.crosstab(ps.family, ps.treat_class).to_string())


if __name__ == "__main__":
    sys.exit(main())
