#!/usr/bin/env bash
# Rebuild the coaching panel end to end. Downloads are cached; delete data/raw/wiki
# or data/raw/bios to force a refresh.
set -euo pipefail
cd "$(dirname "$0")"
[ -f data/raw/nflverse/games.csv ] || curl -sL -o data/raw/nflverse/games.csv \
  https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv
[ -f data/raw/wiki/manifest.csv ] || python3 src/fetch_wiki.py
python3 src/parse_staff.py
python3 src/normalize_roles.py > /dev/null
python3 src/resolve_ids.py
python3 src/fetch_bios.py
python3 src/build_panel.py      # pass 1 (no bio filter yet on a fresh run)
python3 src/parse_bios.py
python3 src/build_panel.py      # pass 2 drops bio-contradicted listings
