"""Download Wikipedia biographies of every linked coach (second source for validation).

Writes data/raw/bios/<sanitized title>.wiki, using Special:Export in batches.
"""
import re
import sys
import time
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).parent))
from fetch_wiki import export  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "bios"


def fname(title):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", title) + ".wiki"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(ROOT / "data/processed/staff_roles_ids.csv", keep_default_na=False)
    ids = sorted({c for c in df.coach_id if c and not c.startswith(("name:", "redlink:"))})
    todo = [t for t in ids if not (OUT / fname(t)).exists()]
    print(len(ids), "linked coaches;", len(todo), "to fetch", flush=True)
    s = requests.Session()
    for i in range(0, len(todo), 50):
        batch = todo[i : i + 50]
        pages = export(s, batch)
        for t in batch:
            p = pages.get(t)
            (OUT / fname(t)).write_text(p["text"] if p else "")
        print(f"{min(i + 50, len(todo))}/{len(todo)}", flush=True)
        time.sleep(8)


if __name__ == "__main__":
    main()
