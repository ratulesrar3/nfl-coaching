# NFL coaching panel (phase 1)

A team × season × role panel of NFL coaching staffs, 1999–2026, built to study
whether new position coaches and coordinators change player and team performance.

Rebuild everything with `./run_pipeline.sh` (downloads are cached in `data/raw/`).

## Sources

| Source | Used for |
|---|---|
| Wikipedia team-season pages (`{{NFL final staff}}` boxes and older staff tables), 893 pages | Primary staff listings |
| Wikipedia `Template:<Team> staff` | 2026 (season in progress; reflects staff as of Dec 2026) |
| Wikipedia coach biographies, 1,674 articles | Independent check of tenures (second source) |
| nflverse `games.csv` | Head-coach check against game-level records |

Pro Football Reference refuses automated requests, so it isn't used.

## Outputs (`data/processed/`)

| File | Grain | What's in it |
|---|---|---|
| `staff_raw.csv` | listing | Every parsed staff line: team, season, section, raw title, name, wiki link |
| `staff_roles_ids.csv` | listing × role | Titles split into standard roles (below), with `level` = lead/asst and a stable `coach_id` |
| `coach_team_season.csv` | coach × team × season | All roles a coach held, the lead roles among them, and the raw titles |
| `family_leads.csv` | team × season × family | Lead coach(es) for HC, OC, DC, STC, QB, RB, WR, TE, OL, DL, LB, DB |
| `change_events.csv` | team × season × family | Change vs. prior season (`new` / `partial` / `same` / `unknown`), whether the HC and relevant coordinator also changed, `isolated` flag, where the new lead came from, where the old one went |
| `coverage.csv` | season × family | Share of team-seasons with an identified lead |
| `validation_*.csv`, `rejected_links.csv`, `dropped_bio_contradictions.csv` | | Audit trail |

**Role taxonomy.** Each title is split on `/` and mapped per component, e.g.
`Assistant head coach/offensive line` → `AHC:lead; OL:lead`, and
`Defensive assistant/linebackers` → `DEF_ASST:asst; LB:asst`.
Families group related codes. If a team has a dedicated LB coach, that coach is the LB lead;
otherwise the ILB and OLB coaches are co-leads. DB works the same way with CB/S, and DL with
DT/DE. Pass-rush specialists and kicking consultants are assistant-level.
A title like `Senior assistant/quarterbacks` counts as the QB lead only when the team lists no other
QB coach. This applies to 59 team-season-families (`lead_from_generic_title`).
The full title-to-role mapping is in `title_map.csv`.

**Coach IDs.** The ID is the canonical Wikipedia article for the coach, after following redirects.
Unlinked names are matched to a linked article with the same display name when that match is unique.
Otherwise the ID is `name:<Name>`. Links whose article doesn't match the displayed name are
rejected, which caught 13 bad links (e.g. "Wade Wilson" → *Deadpool*, "Nate Carroll" → *Pete Carroll*).

## Validation results

* **Head coach vs. nflverse:** of 858 team-seasons, 821 match exactly. The other 37 are all midseason
  changes, interims, or nicknames (Herm/Herman Edwards). There are no outright mismatches.
* **Coach biographies:** for 10,513 checkable coach × team × season rows, the biography places the coach
  with that team that season **98.6%** of the time. 0.2% (21 listings) put them on a different NFL team;
  these are dropped from leads and events.
* **Copy-forward check:** 55 team-seasons have ≥90% the same staff as the prior year. Bio agreement for
  them (0.98) matches the rest of the panel (0.99), so they look like genuinely stable staffs, not
  pages copied forward from the previous year.

## Coverage and known gaps

* **Missing staff boxes:** 35 of 893 team-seasons have none, concentrated in 1999–2008
  (e.g. DAL 1999–2008 in most years, NYG 2003–05, IND 2003–05). `staff_missing.csv` lists them.
  From 2011 on, coverage is complete.
* **Unlisted QB coach in about 6% of team-seasons on average (up to 23% in 2000–02):** in these cases the OC or head coach usually
  handled the quarterbacks. These team-seasons are left as `unknown` in the events table rather
  than guessed.
* **Final staff only:** the boxes show the staff at the end of the season. Midseason position-coach
  changes are mostly invisible. Interim head coaches are flagged.
* **Roles are only checked against one source.** Biographies confirm tenure (team and years) but
  not the specific role.

## Event counts (power preview)

Isolated new-lead events: a new position coach (no overlap with last year's lead), with the same head
coach and the same coordinator on that side of the ball.

| Family | New lead | Isolated | Isolated, 2003–2023 |
|---|---|---|---|
| QB | 314 | 86 | 69 |
| RB | 208 | 48 | 42 |
| WR | 292 | 96 | 82 |
| TE | 260 | 61 | 49 |
| OL | 254 | 62 | 49 |
| DL | 262 | 71 | 59 |
| LB | 268 | 68 | 52 |
| DB | 275 | 89 | 71 |
| ST coordinator | 210 | 104 | 79 |
| OC | 301 | 158 | 119 |
| DC | 295 | 154 | 111 |

That works out to about 2–4 isolated position-coach events per position per season, so RB and TE will
be underpowered on their own. The new coach's origin (internal promotion / other NFL team / outside the
NFL) and the old coach's fate (left for another team / reassigned / gone from NFL staffs) are recorded
for the fired-vs-poached split.

## Next (phase 2)

Pull player-season outcomes from nflverse (play-by-play EPA/CPOE, snap counts, NGS),
attach each player to their team's family lead for that season, and run the power
check using the event counts above.
