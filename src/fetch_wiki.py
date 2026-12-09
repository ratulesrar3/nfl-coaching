"""Download wikitext of every NFL team-season Wikipedia page (cached).

Uses Special:Export (one request per season, ~32 pages) because the action API
throttles content-heavy queries hard. Redirect pages are followed with a second
export pass. Writes data/raw/wiki/{season}_{team}.wiki and a manifest
data/raw/wiki/manifest.csv with the resolved title and revision id/timestamp.
"""
import csv
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
from teams import FIRST_SEASON, LAST_SEASON, team_seasons  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "wiki"
EXPORT = "https://en.wikipedia.org/wiki/Special:Export"
HEADERS = {"User-Agent": "nfl-coaching-research/0.1 (academic research script)"}
PAUSE = 8
REDIRECT = re.compile(r"^\s*#REDIRECT\s*\[\[([^\]|#]+)", re.I)


def export(session, titles):
    for attempt in range(8):
        r = session.post(EXPORT, data={"pages": "\n".join(titles), "curonly": "1", "action": "submit"},
                         headers=HEADERS, timeout=180)
        if r.status_code == 200:
            break
        wait = int(r.headers.get("Retry-After", 0) or 0) or min(10 * 2 ** attempt, 300)
        print(f"  HTTP {r.status_code}; waiting {wait}s", flush=True)
        time.sleep(wait)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    ns = {"m": root.tag.split("}")[0].strip("{")}
    pages = {}
    for p in root.findall("m:page", ns):
        title = p.find("m:title", ns).text
        rev = p.find("m:revision", ns)
        pages[title] = {
            "text": rev.find("m:text", ns).text or "",
            "revid": rev.find("m:id", ns).text,
            "timestamp": rev.find("m:timestamp", ns).text,
        }
    return pages


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    s = requests.Session()
    manifest = []
    for season in range(FIRST_SEASON, LAST_SEASON + 1):
        wanted = [(a, t) for a, yr, t in team_seasons(season, season)]
        pages = export(s, [t for _, t in wanted])
        # follow redirects
        redirects = {}
        for t, p in pages.items():
            m = REDIRECT.match(p["text"])
            if m:
                redirects[t] = m.group(1).strip().replace("_", " ")
        if redirects:
            time.sleep(PAUSE)
            pages.update(export(s, sorted(set(redirects.values()))))
        n_ok = 0
        for abbr, title in wanted:
            resolved = redirects.get(title, title)
            p = pages.get(resolved)
            status = "ok" if p and not REDIRECT.match(p["text"]) else "missing"
            if status == "ok":
                (OUT / f"{season}_{abbr}.wiki").write_text(p["text"])
                n_ok += 1
            manifest.append({
                "team": abbr, "season": season, "requested_title": title,
                "resolved_title": resolved, "status": status,
                "revid": p["revid"] if p else "", "rev_timestamp": p["timestamp"] if p else "",
            })
        print(f"{season}: {n_ok}/{len(wanted)} pages", flush=True)
        time.sleep(PAUSE)
    with open(OUT / "manifest.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(manifest[0].keys()))
        w.writeheader()
        w.writerows(manifest)
    print("done", sum(r["status"] == "ok" for r in manifest), "of", len(manifest))


if __name__ == "__main__":
    main()
