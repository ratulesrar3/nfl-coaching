"""Map raw Wikipedia staff titles to a standard role taxonomy.

Input:  data/processed/staff_raw.csv
Output: data/processed/staff_roles.csv  (one row per person x team-season x role)
        data/processed/title_map.csv    (every distinct raw title -> roles, for audit)

Each title is split on '/', ',' and ' and ' (and parenthetical asides), and each
component is mapped to a role code and a level:
    lead  - the coach in charge of that group/unit
    asst  - an assistant/quality-control/intern attached to it
A title that combines a generic assistant component with a position
("Defensive assistant/linebackers") makes the position role assistant-level.
"""
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"

# Role code -> (unit, family). Family groups related codes for analysis
# (e.g. a cornerback's position coach is the CB coach, else the DB coach).
ROLES = {
    "HC": ("team", "HC"), "AHC": ("team", "AHC"),
    "OC": ("offense", "OC"), "DC": ("defense", "DC"), "STC": ("special_teams", "STC"),
    "PGC_O": ("offense", "PGC"), "RGC_O": ("offense", "RGC"),
    "PGC_D": ("defense", "PGC"), "RGC_D": ("defense", "RGC"),
    "QB": ("offense", "QB"), "RB": ("offense", "RB"), "WR": ("offense", "WR"),
    "TE": ("offense", "TE"), "OL": ("offense", "OL"),
    "DL": ("defense", "DL"), "DT": ("defense", "DL"), "DE": ("defense", "DL"),
    "PASS_RUSH": ("defense", "DL"),
    "LB": ("defense", "LB"), "ILB": ("defense", "LB"), "OLB": ("defense", "LB"),
    "DB": ("defense", "DB"), "CB": ("defense", "DB"), "S": ("defense", "DB"), "NICKEL": ("defense", "DB"),
    "K": ("special_teams", "STC"),
    "OFF_ASST": ("offense", "support"), "DEF_ASST": ("defense", "support"),
    "ST_ASST": ("special_teams", "support"), "SUPPORT": ("team", "support"),
}

POSITION_PATTERNS = [
    ("QB", r"quarterbacks?"),
    ("RB", r"running ?backs?|backfield"),
    ("WR", r"wide receivers?|receivers?"),
    ("TE", r"tight ends?"),
    ("OL", r"offensive line(?:men)?|o-line"),
    ("DT", r"defensive tackles?|interior (?:defensive )?line"),
    ("DE", r"defensive ends?"),
    ("DL", r"defensive line(?:men)?|defensive front|d-line"),
    ("ILB", r"inside linebackers?"),
    ("OLB", r"outside linebackers?|edges?(?: rushers?)?"),
    ("LB", r"linebackers?"),
    ("CB", r"cornerbacks?|corners?"),
    ("S", r"safet(?:y|ies)"),
    ("NICKEL", r"nickel(?: package| ?backs?)?"),
    ("DB", r"defensive backs?|secondary"),
    ("PASS_RUSH", r"pass rush(?:ing)?(?: specialist| coordinator)?"),
    ("K", r"kick(?:ing|ers)?(?: consultant)?|specialists?"),
]

GENERIC_ASSISTANT = re.compile(
    r"^(?:(?:senior|special|coaching|football|offensive|defensive|special teams)\s+)*"
    r"(?:assistant|quality control|qc|intern|fellow|consultant|analyst|advisor|"
    r"coaching assistant|assistant to (?:the )?head coach|research|statistical analysis coordinator)$"
)


def components(title: str):
    t = title.lower()
    t = re.sub(r"\bcoach(?:es)?\b", "", t)
    t = t.replace("(", "/").replace(")", "/")
    parts = re.split(r"/|,|\band\b|&|;", t)
    return [re.sub(r"\s+", " ", p).strip(" -.") for p in parts if p.strip(" -.")]


def map_component(c: str, section: str):
    """Return list of (role, level) for one title component."""
    asst = bool(re.search(r"\b(assistant|asst\.?|quality control|qc|intern|fellow)\b", c))
    side_def = "defens" in c or (section == "defense" and "offens" not in c)
    out = []
    if re.fullmatch(r"(?:interim |acting )?head", c):
        return [("HC", "lead")]
    if re.search(r"\bhead\b", c) and not re.search(r"assistant head|associate head", c):
        return [("SUPPORT", "asst")]  # e.g. 'head coach administration', "head coach's associate"
    if re.search(r"(?:assistant|associate) head", c):
        return [("AHC", "lead")]
    if re.search(r"assistant to (?:the )?head|to the head", c):
        return [("SUPPORT", "asst")]
    if re.search(r"offensive coordinator", c):
        return [("OC", "asst" if asst else "lead")]
    if re.search(r"defensive coordinator", c):
        return [("DC", "asst" if asst else "lead")]
    if re.search(r"special teams", c) and not re.search(r"quality control|assistant", c):
        return [("STC", "lead")]
    if re.search(r"special teams", c):
        return [("ST_ASST", "asst")]
    if re.search(r"pass(?:ing)? defense", c):
        return [("PGC_D", "asst" if asst else "lead")]
    if re.search(r"pass(?:ing)? game|pass(?:ing)? coordinator", c):
        return [("PGC_D" if side_def else "PGC_O", "asst" if asst else "lead")]
    if re.search(r"run(?:ning)? game|run coordinator|rushing", c):
        return [("RGC_D" if side_def else "RGC_O", "asst" if asst else "lead")]
    for code, pat in POSITION_PATTERNS:
        if re.search(rf"\b(?:{pat})\b", c):
            # specialists/consultants support a group rather than lead it
            lvl = "asst" if asst or code in ("PASS_RUSH", "K") else "lead"
            out.append((code, lvl))
            # 'offensive line' also matches nothing else; stop at first match except DL/DT/DE overlaps
            break
    if out:
        return out
    if GENERIC_ASSISTANT.match(c) or re.search(
            r"assistant|quality control|intern|analyst|analytics|consultant|fellow|chief of staff|"
            r"game management|research|coaching operations|special projects|squad development|associate", c):
        if "offens" in c or (section == "offense" and "defens" not in c):
            return [("OFF_ASST", "asst")]
        if "defens" in c or section == "defense":
            return [("DEF_ASST", "asst")]
        if section == "special_teams":
            return [("ST_ASST", "asst")]
        return [("SUPPORT", "asst")]
    return []


def map_title(title: str, section: str):
    if not isinstance(title, str) or not title.strip():
        return []
    comps = components(title)
    roles = []
    for c in comps:
        roles.extend(map_component(c, section))
    generic = any(r in ("OFF_ASST", "DEF_ASST", "ST_ASST") for r, _ in roles)
    pos_codes = {k for k, (_, fam) in ROLES.items() if fam not in ("HC", "AHC", "OC", "DC", "STC", "PGC", "RGC", "support")}
    if generic:
        # "Defensive assistant/linebackers": position work is assistant-level. A *senior*
        # generic title ('Senior assistant/quarterbacks') is marked 'asst_generic' so the
        # panel can promote it when the team lists no other lead for that group.
        senior = "senior" in title.lower()
        roles = [(r, "asst_generic" if r in pos_codes and lvl == "lead" and senior else
                  "asst" if r in pos_codes else lvl) for r, lvl in roles]
    # A bare "special teams" component in the special teams section is the coordinator.
    seen, out = set(), []
    for r in roles:
        if r not in seen:
            seen.add(r)
            out.append(r)
    return out


def main():
    raw = pd.read_csv(PROC / "staff_raw.csv")
    raw["title"] = raw["title"].fillna("")
    coaching = raw[raw.section.isin(["head", "offense", "defense", "special_teams"])
                   | raw.title.str.contains("head coach", case=False)].copy()
    coaching = coaching[coaching.note != "UNPARSED"]

    tm = (coaching.groupby(["title", "section"]).size().rename("n").reset_index())
    tm["roles"] = [map_title(t, s) for t, s in zip(tm.title, tm.section)]
    tm["roles_str"] = tm.roles.map(lambda rs: "; ".join(f"{r}:{l}" for r, l in rs))
    tm.sort_values("n", ascending=False)[["title", "section", "n", "roles_str"]].to_csv(PROC / "title_map.csv", index=False)

    role_lookup = {(t, s): rs for t, s, rs in zip(tm.title, tm.section, tm.roles)}
    rows = []
    for rec in coaching.itertuples(index=False):
        rs = role_lookup.get((rec.title, rec.section), [])
        if not rs:
            rs = [("UNMAPPED", "")]
        for role, level in rs:
            unit, family = ROLES.get(role, ("", ""))
            rows.append(dict(team=rec.team, season=rec.season, name=rec.name,
                             wiki_target=rec.wiki_target if isinstance(rec.wiki_target, str) else "",
                             section=rec.section, title=rec.title, role=role, level=level,
                             unit=unit, family=family,
                             interim=bool(re.search(r"interim|acting", rec.title, re.I)),
                             struck=rec.struck, note=rec.note if isinstance(rec.note, str) else "",
                             source=rec.template))
    out = pd.DataFrame(rows)
    out.to_csv(PROC / "staff_roles.csv", index=False)
    un = tm[tm.roles.map(len) == 0].sort_values("n", ascending=False)
    print(f"{len(out)} role rows from {len(coaching)} coaching listings")
    print(f"unmapped titles: {len(un)} distinct, {un.n.sum()} listings")
    print(un.head(40).to_string())


if __name__ == "__main__":
    main()
