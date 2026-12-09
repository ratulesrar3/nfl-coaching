#!/usr/bin/env bash
# Rebuild the coaching panel end to end. Downloads are cached; delete data/raw/wiki
# or data/raw/bios to force a refresh.
set -euo pipefail
cd "$(dirname "$0")"
[ -f data/raw/nflverse/games.csv ] || curl -sL -o data/raw/nflverse/games.csv \
  https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv
ls data/raw/wiki/*.wiki >/dev/null 2>&1 || python3 src/fetch_wiki.py
python3 src/parse_staff.py
python3 src/normalize_roles.py > /dev/null
python3 src/resolve_ids.py
python3 src/fetch_bios.py
python3 src/build_panel.py      # pass 1 (no bio filter yet on a fresh run)
python3 src/parse_bios.py
python3 src/build_panel.py      # pass 2 drops bio-contradicted listings

# ---- phase 2: outcomes, player-coach links, power check ----
[ -f data/raw/nflverse/pbp.parquet ] || python3 src/fetch_nflverse.py
python3 src/build_outcomes.py
python3 src/build_links.py
python3 src/power_check.py

# ---- phase 3: selection descriptives + figures ----
python3 src/descriptives.py
python3 src/figures_phase3.py

# ---- phase 4: pre-registered event study (notes/phase4_preregistration.md) ----
python3 src/event_study.py --blind   # permuted-label dry run
python3 src/event_study.py           # real labels (deterministic: fixed seeds)

# ---- phase 5: pre-registered robustness checks (notes/phase5_preregistration.md) ----
python3 src/robustness.py --blind    # permuted-label dry run
python3 src/robustness.py            # real labels (deterministic: fixed seeds)
