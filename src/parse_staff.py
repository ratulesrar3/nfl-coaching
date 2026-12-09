"""Parse staff listings from cached Wikipedia team-season wikitext.

Output: data/processed/staff_raw.csv, one row per (team, season, listed person, title)

Handles the {{NFL final staff}} / {{NFL staff}}-style templates whose parameters
(Head Coaches=, Offensive Coaches=, ...) hold bulleted "Title – [[Name]]" lines.
Team-seasons where no staff block is found are written to
data/processed/staff_missing.csv with a note on what the page contains instead.
"""
import csv
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "wiki"
OUT = ROOT / "data" / "processed"

SECTION_KEYS = {
    "head coaches": "head",
    "offensive coaches": "offense",
    "defensive coaches": "defense",
    "special teams coaches": "special_teams",
    "strength and conditioning": "strength",
    "front office": "front_office",
    # older pages use snake_case parameter names
    "head coach": "head",
    "offensive": "offense",
    "defensive": "defense",
    "special teams": "special_teams",
    "strength": "strength",
    "offense": "offense",
    "defense": "defense",
}
DASH = re.compile(r"\s+(?:–|—|−|-|&ndash;|&mdash;|{{snd}}|{{ndash}}|{{mdash}})\s+|(?:–|—|−|&ndash;|&mdash;)|(?<=\w)-\s+|:\s+(?=\[\[|[A-Z])")


def find_template(text: str, start: int) -> str:
    """Return the full {{...}} template starting at index `start` (balanced braces)."""
    depth, i = 0, start
    while i < len(text) - 1:
        two = text[i : i + 2]
        if two == "{{":
            depth += 1
            i += 2
            continue
        if two == "}}":
            depth -= 1
            i += 2
            if depth == 0:
                return text[start:i]
            continue
        i += 1
    return text[start:]


def split_params(tmpl: str) -> list[tuple[str, str]]:
    """Split a template body into (name, value) pairs on top-level pipes."""
    body = tmpl[2:-2]
    parts, depth, cur, i = [], 0, [], 0
    while i < len(body):
        two = body[i : i + 2]
        if two in ("{{", "[["):
            depth += 1
            cur.append(two)
            i += 2
            continue
        if two in ("}}", "]]"):
            depth -= 1
            cur.append(two)
            i += 2
            continue
        if body[i] == "|" and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(body[i])
        i += 1
    parts.append("".join(cur))
    out = []
    for p in parts[1:]:
        if "=" in p:
            k, v = p.split("=", 1)
            out.append((k.strip(), v))
    return out


def clean(s: str) -> str:
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"<ref[^>]*/>", "", s)
    s = re.sub(r"<ref[^>]*>.*?</ref>", "", s, flags=re.S)
    s = re.sub(r"{{\s*(?:small|nowrap|abbr)\s*\|([^{}|]*)(?:\|[^{}]*)?}}", r"\1", s, flags=re.I)
    s = re.sub(r"{{\s*(?:efn|sfn|cn|citation needed|refn)[^{}]*}}", "", s, flags=re.I)
    s = html.unescape(s)
    s = re.sub(r"</?(?:small|span|div|br|b|i)[^>]*>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


LINK = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")


def strip_links(s: str) -> str:
    return LINK.sub(lambda m: m.group(2) or m.group(1), s)


def split_people(name_part: str):
    """Return list of (display_name, wiki_target or '') for a name field.

    Handles 'A and B', 'A, B', and '[[A]]/[[B]]' style co-listings.
    """
    links = list(LINK.finditer(name_part))
    plain = strip_links(name_part)
    pieces = [p.strip() for p in re.split(r",| and | & |/", plain) if p.strip()]
    people = []
    for p in pieces:
        p_clean = re.sub(r"\(.*?\)", "", p.split(";")[0])
        p_clean = re.sub(r"''.*", "", p_clean)  # italic annotations like ''fired on ...''
        p_clean = re.sub(r"[†‡*#^]", "", p_clean).strip(" '\"")
        if not p_clean:
            continue
        target = ""
        for m in links:
            disp = (m.group(2) or m.group(1)).strip()
            if disp == p_clean or disp in p:
                target = m.group(1).strip()
                break
        people.append((p_clean, target))
    return people


def parse_line(line: str):
    """'Offensive coordinator – [[Matt Nagy]] (note)' -> (title, people, note, struck)."""
    struck = bool(re.search(r"<s>|<del>|{{\s*strike", line, re.I))
    line = re.sub(r"</?(?:s|del)>", "", line)
    line = re.sub(r"{{\s*strike\s*\|([^{}]*)}}", r"\1", line, flags=re.I)
    line = clean(line)
    line = re.sub(r"^(Co)\s*[–—−-]\s*", r"\1-", line)  # 'Co–defensive coordinator'
    parts = DASH.split(line, maxsplit=1)
    if len(parts) != 2:
        return None
    title, rest = parts[0].strip(), parts[1].strip()
    notes = re.findall(r"\(([^()]*)\)", strip_links(rest))
    # Drop trailing parenthetical notes before splitting names.
    rest_no_notes = re.sub(r"\([^()]*\)", "", rest)
    people = split_people(rest_no_notes)
    return strip_links(title), people, "; ".join(notes), struck


def parse_page(text: str):
    m = re.search(r"{{\s*NFL (?:final )?staff\b", text, re.I)
    if not m:
        return None, None
    tmpl = find_template(text, m.start())
    tmpl_name = re.match(r"{{\s*([^|\n}]+)", tmpl).group(1).strip()
    rows = []
    for key, val in split_params(tmpl):
        section = SECTION_KEYS.get(key.lower().replace("_", " ").strip())
        if section is None:
            continue
        for raw in val.split("\n"):
            rows.extend(bullet_rows(section, raw))
    return tmpl_name, rows


SUBHEADING = re.compile(r"^'''[^']*'''$")


def bullet_rows(section, raw):
    raw = raw.strip()
    if not raw.startswith("*"):
        return []
    raw = raw.lstrip("*:# ").strip()
    if not raw or SUBHEADING.match(raw):  # e.g. *'''Business office'''
        return []
    parsed = parse_line(raw)
    if parsed is None:
        return [dict(section=section, raw_line=clean(raw), title="", name="",
                     wiki_target="", note="UNPARSED", struck=False)]
    title, people, note, struck = parsed
    return [dict(section=section, raw_line=clean(raw), title=title, name=name,
                 wiki_target=target, note=note, struck=struck) for name, target in people]


HEADER = re.compile(r"^;\s*([^\n]+?)\s*$|'''\s*([^'\n]+?)\s*''", re.M)


def staff_regions(text: str):
    """All sections whose heading mentions 'staff' (box may sit under any of them)."""
    out = []
    for m in re.finditer(r"^(==+)\s*[^=\n]*Staff[^=\n]*=+\s*$", text, re.I | re.M):
        lvl = len(m.group(1))
        rest = text[m.end():]
        n = re.search(r"^={2,%d}[^=]" % lvl, rest, re.M)
        out.append(rest[: n.start()] if n else rest)
    return out


def parse_table(region: str):
    """Fallback for wikitable/navbox staff boxes with '''Header''' or ;Header lines."""
    rows, section = [], None
    for line in region.split("\n"):
        for h in HEADER.finditer(line):
            key = (h.group(1) or h.group(2) or "").strip().lower().rstrip(":")
            if key in SECTION_KEYS:
                section = SECTION_KEYS[key]
        if re.search(r"{{\s*(?:player|tl)\s*\|", line, re.I) or re.search(r"roster", line, re.I) and "|" in line:
            if rows:
                break  # staff box ended; a roster table follows
            continue
        if section and line.strip().startswith("*"):
            rows.extend(bullet_rows(section, line))
    return rows


def describe_missing(text: str) -> str:
    if re.search(r"^==+\s*(?:Coaching\s+)?Staff", text, re.I | re.M):
        return "staff header without template"
    if re.search(r"{{[^{}|]*staff", text, re.I):
        return "other staff template: " + re.search(r"{{([^{}|\n]*staff[^{}|\n]*)", text, re.I).group(1)
    return "no staff section"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows, missing = [], []
    files = sorted(f for f in RAW.glob("*.wiki") if f.stem[:4].isdigit())
    for f in files:
        season, team = f.stem.split("_")
        text = f.read_text()
        tmpl_name, recs = parse_page(text)
        if not recs:
            current = RAW / f"current_staff_{team}.wiki"
            if re.search(r"{{\s*[^{}|]*\bstaff\s*}}", text) and current.exists():
                tmpl_name, recs = "current team staff template", parse_table(current.read_text())
            else:
                for region in staff_regions(text):
                    recs = parse_table(region)
                    if recs:
                        tmpl_name = "staff table"
                        break
        if not recs:
            missing.append(dict(team=team, season=season, reason=describe_missing(text)))
            continue
        for r in recs:
            rows.append(dict(team=team, season=int(season), template=tmpl_name, **r))
    fields = ["team", "season", "template", "section", "title", "name", "wiki_target",
              "note", "struck", "raw_line"]
    with open(OUT / "staff_raw.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    with open(OUT / "staff_missing.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["team", "season", "reason"])
        w.writeheader()
        w.writerows(missing)
    n_ts = len(files) - len(missing)
    print(f"{len(files)} pages, {n_ts} with staff, {len(missing)} without; {len(rows)} staff rows")
    unparsed = sum(1 for r in rows if r["note"] == "UNPARSED")
    print(f"unparsed lines: {unparsed}")


if __name__ == "__main__":
    sys.exit(main())
