"""Download nflverse data used for player and team outcomes (cached in data/raw/nflverse).

play-by-play 1999-2025 (column subset, combined to pbp.parquet), seasonal rosters,
snap counts (2012+), Next Gen Stats, PFR advanced season stats (2018+), player IDs.
"""
import sys
import time
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "nflverse"
REL = "https://github.com/nflverse/nflverse-data/releases/download"
FIRST, LAST = 1999, 2025

PBP_COLS = [
    "game_id", "season", "season_type", "week", "posteam", "defteam", "play_type", "down",
    "ydstogo", "yardline_100", "qtr", "wp", "half_seconds_remaining", "score_differential",
    "epa", "success", "wpa", "qb_dropback", "qb_epa", "pass", "rush", "pass_attempt",
    "rush_attempt", "sack", "qb_hit", "interception", "complete_pass", "incomplete_pass",
    "cp", "cpoe", "air_yards", "yards_after_catch", "xyac_mean_yardage", "passing_yards",
    "receiving_yards", "rushing_yards", "yards_gained", "xpass", "pass_oe", "touchdown",
    "fumble_lost", "penalty", "two_point_attempt", "aborted_play", "qb_scramble", "roof",
    "field_goal_attempt", "field_goal_result", "kick_distance", "extra_point_attempt",
    "extra_point_result", "punt_attempt", "punt_blocked", "kick_distance",
    "passer_player_id", "passer_player_name", "receiver_player_id", "receiver_player_name",
    "rusher_player_id", "rusher_player_name", "kicker_player_id", "kicker_player_name",
    "punter_player_id", "sack_player_id", "half_sack_1_player_id", "half_sack_2_player_id",
    "qb_hit_1_player_id", "qb_hit_2_player_id", "tackle_for_loss_1_player_id",
    "tackle_for_loss_2_player_id", "interception_player_id", "pass_defense_1_player_id",
    "pass_defense_2_player_id", "solo_tackle_1_player_id", "assist_tackle_1_player_id",
]


def get(url, dest):
    if dest.exists() and dest.stat().st_size > 0:
        return True
    for attempt in range(5):
        r = requests.get(url, timeout=300)
        if r.status_code == 200:
            dest.write_bytes(r.content)
            return True
        if r.status_code == 404:
            print("  404", url)
            return False
        time.sleep(5 * 2 ** attempt)
    r.raise_for_status()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pbp").mkdir(exist_ok=True)
    (OUT / "rosters").mkdir(exist_ok=True)
    (OUT / "snaps").mkdir(exist_ok=True)
    for y in range(FIRST, LAST + 1):
        get(f"{REL}/pbp/play_by_play_{y}.parquet", OUT / "pbp" / f"pbp_{y}.parquet")
        get(f"{REL}/rosters/roster_{y}.csv", OUT / "rosters" / f"roster_{y}.csv")
        if y >= 2012:
            get(f"{REL}/snap_counts/snap_counts_{y}.csv", OUT / "snaps" / f"snap_counts_{y}.csv")
        print(y, flush=True)
    for name, url in {
        "players.csv": f"{REL}/players/players.csv",
        "ngs_passing.csv.gz": f"{REL}/nextgen_stats/ngs_passing.csv.gz",
        "ngs_receiving.csv.gz": f"{REL}/nextgen_stats/ngs_receiving.csv.gz",
        "ngs_rushing.csv.gz": f"{REL}/nextgen_stats/ngs_rushing.csv.gz",
        "advstats_season_def.csv": f"{REL}/pfr_advstats/advstats_season_def.csv",
        "advstats_season_pass.csv": f"{REL}/pfr_advstats/advstats_season_pass.csv",
        "advstats_season_rec.csv": f"{REL}/pfr_advstats/advstats_season_rec.csv",
        "advstats_season_rush.csv": f"{REL}/pfr_advstats/advstats_season_rush.csv",
    }.items():
        get(url, OUT / name)

    # combine pbp into one slim file
    frames = []
    cols = list(dict.fromkeys(PBP_COLS))
    for y in range(FIRST, LAST + 1):
        f = OUT / "pbp" / f"pbp_{y}.parquet"
        have = set(pq.read_schema(f).names)
        missing = [c for c in cols if c not in have]
        if missing:
            print(y, "missing columns:", missing)
        frames.append(pd.read_parquet(f, columns=[c for c in cols if c in have]))
    pbp = pd.concat(frames, ignore_index=True)
    pbp.to_parquet(OUT / "pbp.parquet", index=False)
    print("pbp rows:", len(pbp), "seasons:", pbp.season.min(), "-", pbp.season.max())


if __name__ == "__main__":
    sys.exit(main())
