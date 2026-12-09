"""Player-season and team-season outcome tables from nflverse (regular season only).

Outputs (data/processed/):
  player_season.parquet  one row per player x season x team, with position, snaps and
                         every metric group that applies (NaN otherwise)
  team_season.parquet    one row per team x season: offense/defense/OL/special teams units

Metric availability (from what the play-by-play actually records):
  QB:        EPA/dropback, success, sack and INT rates 1999+; CPOE 2006+
  Receiving: targets need incomplete-pass receiver IDs, missing 2003-2008 -> target metrics
             1999-2002 and 2009+; catch rate over expected 2009+ (needs cp); YAC over expected 2009+
  Rushing:   EPA/carry, success, yards/carry 1999+; NGS rush yards over expected 2016+
  Pass rush: sacks/QB hits/TFL per defensive snap 2012+ (snap counts start 2012);
             PFR pressures 2018+
  Coverage:  passes defensed + INTs per defensive snap 2012+; PFR targets/yards allowed 2018+
  Kicking:   FG% over expected (distance/roof/era model) 1999+
"""
import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

ROOT = Path(__file__).resolve().parents[1]
NV = ROOT / "data" / "raw" / "nflverse"
PROC = ROOT / "data" / "processed"
TEAM_FIX = {"ARZ": "ARI", "BLT": "BAL", "CLV": "CLE", "HST": "HOU", "SL": "LA", "STL": "LA",
            "OAK": "LV", "SD": "LAC"}
POS_FAMILY = {
    "QB": "QB", "RB": "RB", "HB": "RB", "FB": "RB", "WR": "WR", "TE": "TE",
    "T": "OL", "OT": "OL", "G": "OL", "OG": "OL", "C": "OL", "OL": "OL",
    "DE": "DL", "DT": "DL", "NT": "DL", "DL": "DL",
    "OLB": "LB", "ILB": "LB", "MLB": "LB", "LB": "LB",
    "CB": "DB", "S": "DB", "FS": "DB", "SS": "DB", "SAF": "DB", "DB": "DB",
    "K": "K", "P": "P", "LS": "LS",
}


def ids_count(df, cols, weight=1.0):
    s = pd.concat([df[[c, "season", "defteam"]].rename(columns={c: "pid"}) for c in cols])
    s = s.dropna(subset=["pid"])
    s = s[s.pid != ""]
    return s.groupby(["pid", "season", "defteam"]).size().mul(weight)


def main():
    pbp = pd.read_parquet(NV / "pbp.parquet")
    pbp = pbp[(pbp.season_type == "REG") & (pbp.two_point_attempt != 1)].copy()
    pbp = pbp[pbp.posteam.notna() & (pbp.posteam != "")]

    # ---------------- QB ----------------
    db = pbp[pbp.qb_dropback == 1].copy()
    db["pid"] = db.passer_player_id.fillna(db.rusher_player_id)
    db = db[db.pid.notna()]
    att = db[(db.pass_attempt == 1) & (db.sack == 0)]
    qb = db.groupby(["pid", "season", "posteam"]).agg(
        qb_dropbacks=("qb_epa", "size"), qb_epa_db=("qb_epa", "mean"),
        qb_success=("success", "mean"), qb_sack_rate=("sack", "mean"))
    qb = qb.join(att.groupby(["pid", "season", "posteam"]).agg(
        qb_att=("cpoe", "size"), qb_cpoe=("cpoe", "mean"), qb_int_rate=("interception", "mean"),
        qb_adot=("air_yards", "mean")))
    qb.loc[qb.index.get_level_values("season") < 2006, "qb_cpoe"] = np.nan

    # ------------- receiving -------------
    tg = pbp[(pbp.pass_attempt == 1) & (pbp.sack == 0) & pbp.receiver_player_id.notna()].copy()
    tg = tg[~tg.season.between(2003, 2008)]  # incomplete-pass receiver IDs missing
    tg["rec_yds"] = tg.receiving_yards.fillna(0)
    tg["cr_oe"] = tg.complete_pass - tg.cp
    comp = tg[tg.complete_pass == 1].copy()
    comp["yac_oe"] = comp.yards_after_catch - comp.xyac_mean_yardage
    rec = tg.groupby(["receiver_player_id", "season", "posteam"]).agg(
        rec_targets=("epa", "size"), rec_catch_rate=("complete_pass", "mean"),
        rec_cr_oe=("cr_oe", "mean"), rec_epa_tgt=("epa", "mean"), rec_yds_tgt=("rec_yds", "mean"))
    rec = rec.join(comp.groupby(["receiver_player_id", "season", "posteam"]).yac_oe.mean().rename("rec_yac_oe"))
    rec.index.names = ["pid", "season", "posteam"]

    # -------------- rushing --------------
    ru = pbp[(pbp.rush_attempt == 1) & (pbp.qb_scramble != 1) & pbp.rusher_player_id.notna()]
    rush = ru.groupby(["rusher_player_id", "season", "posteam"]).agg(
        rush_att=("epa", "size"), rush_epa=("epa", "mean"), rush_success=("success", "mean"),
        rush_ypc=("rushing_yards", "mean"))
    rush.index.names = ["pid", "season", "posteam"]

    # ------------- defense (counts) -------------
    d = pbp[pbp.defteam.notna()]
    sacks = ids_count(d, ["sack_player_id"]).add(ids_count(d, ["half_sack_1_player_id", "half_sack_2_player_id"], 0.5), fill_value=0)
    hits = ids_count(d, ["qb_hit_1_player_id", "qb_hit_2_player_id"])
    tfl = ids_count(d, ["tackle_for_loss_1_player_id", "tackle_for_loss_2_player_id"])
    pdef = ids_count(d, ["pass_defense_1_player_id", "pass_defense_2_player_id"])
    ints = ids_count(d, ["interception_player_id"])
    defn = pd.DataFrame({"def_sacks": sacks, "def_qb_hits": hits, "def_tfl": tfl,
                         "def_pd": pdef, "def_int": ints}).fillna(0)
    defn.index.names = ["pid", "season", "posteam"]
    defn.loc[defn.index.get_level_values("season").isin([2003, 2004, 2005]), "def_qb_hits"] = np.nan

    # --------------- kicking ---------------
    fg = pbp[(pbp.field_goal_attempt == 1) & pbp.kicker_player_id.notna() & pbp.kick_distance.notna()].copy()
    fg["make"] = (fg.field_goal_result == "made").astype(int)
    fg["dome"] = fg.roof.isin(["dome", "closed"]).astype(int)
    fg["dist"] = fg.kick_distance
    X = pd.DataFrame({"dist": fg.dist, "dist2": fg.dist ** 2, "dome": fg.dome, "era": (fg.season - 2010) / 10})
    X["dist_era"] = X.dist * X.era
    fit = sm.Logit(fg.make, sm.add_constant(X)).fit(disp=0)
    fg["p_make"] = fit.predict(sm.add_constant(X))
    fg["fg_oe"] = fg.make - fg.p_make
    kick = fg.groupby(["kicker_player_id", "season", "posteam"]).agg(
        k_fga=("make", "size"), k_fg_pct=("make", "mean"), k_fg_oe=("fg_oe", "mean"), k_avg_dist=("dist", "mean"))
    kick.index.names = ["pid", "season", "posteam"]

    # --------------- snaps (2012+) ---------------
    pl = pd.read_csv(NV / "players.csv", usecols=["gsis_id", "pfr_id", "display_name", "position", "birth_date"])
    pfr2gsis = pl.dropna(subset=["pfr_id", "gsis_id"]).drop_duplicates("pfr_id").set_index("pfr_id").gsis_id
    sn = pd.concat(pd.read_csv(f) for f in sorted(glob.glob(str(NV / "snaps" / "*.csv"))))
    sn = sn[sn.game_type == "REG"]
    sn["team"] = sn.team.replace(TEAM_FIX)
    sn["pid"] = sn.pfr_player_id.map(pfr2gsis)
    snaps = sn.dropna(subset=["pid"]).groupby(["pid", "season", "team"]).agg(
        off_snaps=("offense_snaps", "sum"), def_snaps=("defense_snaps", "sum"), st_snaps=("st_snaps", "sum"),
        games=("game_id", "nunique"))
    snaps.index.names = ["pid", "season", "posteam"]

    # --------------- PFR advanced (2018+) ---------------
    adv = pd.read_csv(NV / "advstats_season_def.csv")
    adv = adv[~adv.tm.isin(["2TM", "3TM"])].copy()
    adv["pid"] = adv.pfr_id.map(pfr2gsis)
    adv = adv.dropna(subset=["pid"]).rename(columns={"tm": "posteam"})
    adv = adv.groupby(["pid", "season", "posteam"]).agg(
        pfr_tgt_allowed=("tgt", "sum"), pfr_cmp_allowed=("cmp", "sum"), pfr_yds_allowed=("yds", "sum"),
        pfr_pressures=("prss", "sum"), pfr_missed_tkl_pct=("m_tkl_percent", "mean"))
    adv["pfr_cmp_pct_allowed"] = adv.pfr_cmp_allowed / adv.pfr_tgt_allowed
    adv["pfr_yds_per_tgt_allowed"] = adv.pfr_yds_allowed / adv.pfr_tgt_allowed

    ngs = pd.read_csv(NV / "ngs_rushing.csv.gz")
    ngs = ngs[(ngs.week == 0) & (ngs.season_type == "REG")]
    ngs = ngs.rename(columns={"player_gsis_id": "pid", "team_abbr": "posteam"})
    ngs = ngs.groupby(["pid", "season", "posteam"]).rush_yards_over_expected_per_att.mean().rename("ngs_ryoe_att").to_frame()

    # --------------- combine ---------------
    ps = pd.concat([qb, rec, rush, defn, kick, snaps, adv, ngs], axis=1).reset_index()
    ps = ps.rename(columns={"posteam": "team"})
    for c in ["def_sacks", "def_qb_hits", "def_tfl", "def_pd", "def_int"]:
        ps.loc[ps.def_snaps.notna() & ps[c].isna() & (ps.season >= 2012), c] = 0
    ds = ps.def_snaps.where(ps.def_snaps > 0)
    ps["def_pressure_per100"] = 100 * (ps.def_sacks + ps.def_qb_hits) / ds
    ps["def_sacks_per100"] = 100 * ps.def_sacks / ds
    ps["def_tfl_per100"] = 100 * ps.def_tfl / ds
    ps["def_ballhawk_per100"] = 100 * (ps.def_pd + ps.def_int) / ds
    ps["pfr_pressures_per100"] = 100 * ps.pfr_pressures / ds

    # positions from seasonal rosters (mode across rows), fallback to players.csv
    ro = pd.concat(pd.read_csv(f, usecols=["season", "team", "gsis_id", "position", "depth_chart_position",
                                           "birth_date", "full_name"])
                   for f in sorted(glob.glob(str(NV / "rosters" / "*.csv"))))
    ro["team"] = ro.team.replace(TEAM_FIX)
    pos = (ro.dropna(subset=["gsis_id"]).groupby(["gsis_id", "season"])
             .agg(position=("position", lambda s: s.mode().iat[0] if len(s.mode()) else None),
                  depth_pos=("depth_chart_position", lambda s: s.dropna().mode().iat[0] if len(s.dropna().mode()) else None),
                  name=("full_name", "first"), birth_date=("birth_date", "first")))
    ps = ps.merge(pos, left_on=["pid", "season"], right_index=True, how="left")
    plp = pl.drop_duplicates("gsis_id").set_index("gsis_id")
    ps["position"] = ps.position.fillna(ps.pid.map(plp.position))
    ps["name"] = ps.name.fillna(ps.pid.map(plp.display_name))
    ps["birth_date"] = ps.birth_date.fillna(ps.pid.map(plp.birth_date))
    ps["family"] = ps.position.map(POS_FAMILY)
    ps["age"] = ps.season - pd.to_datetime(ps.birth_date, errors="coerce").dt.year
    # experience: seasons since first appearance in these data (left-censored in 1999)
    first = ps.groupby("pid").season.min()
    ps["exp"] = ps.season - ps.pid.map(first)

    # primary team per player-season: most volume
    vol = (ps[["qb_dropbacks", "rec_targets", "rush_att", "k_fga"]].fillna(0).sum(axis=1)
           + ps[["off_snaps", "def_snaps"]].fillna(0).sum(axis=1) / 10)
    ps["volume"] = vol
    ps["n_teams"] = ps.groupby(["pid", "season"]).team.transform("size")
    ps["primary_team"] = ps.volume == ps.groupby(["pid", "season"]).volume.transform("max")
    ps = ps.sort_values(["pid", "season", "volume"], ascending=[True, True, False])
    ps.to_parquet(PROC / "player_season.parquet", index=False)

    # ---------------- team-season ----------------
    plays = pbp[(pbp["pass"] == 1) | (pbp.rush == 1)]
    off = plays.groupby(["posteam", "season"]).agg(
        off_plays=("epa", "size"), off_epa=("epa", "mean"), off_success=("success", "mean"),
        off_proe=("pass_oe", "mean"))
    dbk = pbp[pbp.qb_dropback == 1].groupby(["posteam", "season"]).agg(
        off_db_epa=("epa", "mean"), ol_sack_rate=("sack", "mean"), ol_qb_hit_rate=("qb_hit", "mean"))
    dbk.loc[dbk.index.get_level_values("season").isin([2003, 2004, 2005]), "ol_qb_hit_rate"] = np.nan
    rb_runs = pbp[(pbp.rush_attempt == 1) & (pbp.qb_scramble != 1)]
    run = rb_runs.groupby(["posteam", "season"]).agg(ol_rush_epa=("epa", "mean"), ol_rush_success=("success", "mean"),
                                                     ol_stuff_rate=("yards_gained", lambda s: (s <= 0).mean()))
    de = plays.groupby(["defteam", "season"]).agg(def_epa=("epa", "mean"), def_success=("success", "mean"))
    de.index.names = ["posteam", "season"]
    ded = pbp[pbp.qb_dropback == 1].groupby(["defteam", "season"]).agg(
        def_db_epa=("epa", "mean"), def_sack_rate=("sack", "mean"))
    ded.index.names = ["posteam", "season"]
    der = rb_runs.groupby(["defteam", "season"]).agg(def_rush_epa=("epa", "mean"))
    der.index.names = ["posteam", "season"]
    st = fg.groupby(["posteam", "season"]).agg(st_fga=("make", "size"), st_fg_oe=("fg_oe", "mean"))
    ts = pd.concat([off, dbk, run, de, ded, der, st], axis=1).reset_index().rename(columns={"posteam": "team"})
    ts.loc[ts.season < 2006, "off_proe"] = np.nan if ts.off_proe.isna().all() else ts.off_proe
    ts.to_parquet(PROC / "team_season.parquet", index=False)

    print("player-season rows:", len(ps), "| players:", ps.pid.nunique())
    print("family counts (primary rows):", ps[ps.primary_team].family.value_counts().to_dict())
    print("missing position:", ps.position.isna().mean().round(3))
    print("team-season rows:", len(ts))
    print("FG model:", fit.params.round(4).to_dict())


if __name__ == "__main__":
    sys.exit(main())
