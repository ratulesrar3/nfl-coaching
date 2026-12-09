# Do NFL position coaches make their players better?

A research pipeline to test whether newly hired NFL position coaches and coordinators change
player and team performance. It follows the design of an NBA shooting-coach study: compare the
season-over-season change of returning players whose position coach was replaced with returning
players whose coach stayed.

* **Phase 1:** coaching-staff panel, 1999–2026 (who coached each position group, each team-season)
* **Phase 2:** player- and team-season outcomes from nflverse, players linked to their position
  coach, and a blind power check
* **Phase 3:** who gets replaced, after what kind of season, and where coaches come from and go
  (selection only; no post-hire outcomes are used)

Rebuild everything with `./run_pipeline.sh`. Downloads (~750 MB) are cached in `data/raw/`
and not committed; the pipeline refetches them.

---

## Phase 1: coaching panel

### Sources

| Source | Used for |
|---|---|
| Wikipedia team-season pages (`{{NFL final staff}}` boxes and older staff tables), 893 pages | Primary staff listings |
| Wikipedia `Template:<Team> staff` | 2026 (season in progress; reflects staff as of Dec 2026) |
| Wikipedia coach biographies, 1,674 articles | Independent check of tenures (second source) |
| nflverse `games.csv` | Head-coach check against game-level records |

Pro Football Reference refuses automated requests, so it isn't used.
`data/raw/wiki/manifest.csv` records the revision ID of every page used.

### Outputs (`data/processed/`)

| File | Grain | What's in it |
|---|---|---|
| `staff_raw.csv` | listing | Every parsed staff line: team, season, section, raw title, name, wiki link |
| `staff_roles_ids.csv` | listing × role | Titles split into standard roles, with `level` (lead / asst) and a stable `coach_id` |
| `coach_team_season.csv` | coach × team × season | All roles a coach held, the lead roles among them, and the raw titles |
| `family_leads.csv` | team × season × family | Lead coach(es) for HC, OC, DC, STC, QB, RB, WR, TE, OL, DL, LB, DB |
| `change_events.csv` | team × season × family | Change vs. prior season (`new` / `partial` / `same` / `unknown`), whether the HC and relevant coordinator also changed, an `isolated` flag, where the new lead came from, where the old one went |
| `coverage.csv` | season × family | Share of team-seasons with an identified lead |
| `validation_*.csv`, `rejected_links.csv`, `dropped_bio_contradictions.csv` | | Audit trail |

**Role taxonomy.** Each title is split on `/` and each part is mapped separately, e.g.
`Assistant head coach/offensive line` → `AHC:lead; OL:lead`, and
`Defensive assistant/linebackers` → `DEF_ASST:asst; LB:asst`. Families group related codes.
If a team has a dedicated LB coach, that coach is the LB lead; otherwise the ILB and OLB coaches
are co-leads. DB works the same way with CB/S, and DL with DT/DE. Pass-rush specialists and
kicking consultants count as assistants. A *senior* generic title such as
`Senior assistant/quarterbacks` counts as the lead only when the team lists no other coach for
that group (28 team-season-families; flagged in `lead_from_generic_title`).
The full title-to-role mapping is in `title_map.csv`.

**Coach IDs.** The ID is the canonical Wikipedia article for the coach, after following redirects.
Unlinked names reuse the ID of a linked article with the same display name when that match is
unique; otherwise the ID is `name:<Name>`. Links whose article doesn't match the displayed name are
rejected. This caught 13 bad links, e.g. "Wade Wilson" → *Deadpool* and "Nate Carroll" → *Pete Carroll*.

### Validation

* **Head coach vs. nflverse:** of 858 team-seasons, 821 match exactly. The other 37 are all
  midseason changes, interims, or nicknames (Herm/Herman Edwards). There are no outright mismatches.
* **Coach biographies:** for 10,513 checkable coach × team × season rows, the biography places the
  coach with that team that season **98.6%** of the time. 0.2% (21 listings) put them on a different
  NFL team; those rows are dropped.
* **Copy-forward check:** 55 team-seasons list a staff ≥90% identical to the prior year's. Their
  biography agreement (0.98) matches everyone else's (0.99), so they look like genuinely stable
  staffs, not stale pages copied from the previous year.

### Gaps

* **Missing staff boxes:** 35 of 893 team-seasons have none, concentrated in 1999–2008
  (e.g. DAL in most of those years, NYG 2003–05, IND 2003–05). `staff_missing.csv` lists them.
  Coverage is complete from 2011 on.
* **No QB coach listed:** about 7% of team-seasons on average, up to 23% in 2000–02. Usually the OC
  handled the quarterbacks. Phase 2 uses the OC as the QB's coach in that case, but any
  season-over-season comparison that relies on that fallback in only one of the two seasons is
  marked `unknown`.
* **End-of-season staff only:** midseason position-coach changes are mostly invisible.
* **Roles checked against one source:** biographies confirm team and years, not the specific role.

### Coaching-change events

An *isolated* event is a new position coach (no overlap with last year's lead) with the same head
coach and the same coordinator on that side of the ball.

| Family | New lead | Isolated | Isolated, 2003–2023 |
|---|---|---|---|
| QB | 301 | 82 | 65 |
| RB | 206 | 48 | 42 |
| WR | 290 | 96 | 82 |
| TE | 249 | 56 | 45 |
| OL | 254 | 62 | 49 |
| DL | 260 | 70 | 58 |
| LB | 268 | 68 | 52 |
| DB | 273 | 87 | 69 |
| ST coordinator | 210 | 104 | 79 |
| OC | 301 | 158 | 119 |
| DC | 295 | 154 | 111 |

---

## Phase 2: outcomes, player-coach links, power check

### Outcome tables

`player_season.parquet` has one row per player × season × team: 45.6k rows, 10.5k players,
regular season only. `team_season.parquet` has one row per team-season.

| Group | Metrics | Seasons |
|---|---|---|
| QB | EPA/dropback, success, sack rate, INT rate; CPOE | 1999+; CPOE 2006+ |
| WR / TE / RB receiving | EPA/target, yards/target, catch rate; catch rate over expected, YAC over expected | 1999–2002 and 2009+ (incomplete-pass receiver IDs are missing 2003–08); over-expected metrics 2009+ |
| RB rushing | EPA/carry, success, yards/carry; NGS rush yards over expected | 1999+; NGS 2016+ |
| DL / LB pass rush | (sacks + QB hits), sacks, TFL per 100 defensive snaps; PFR pressures | 2012+ (snap counts); PFR 2018+ |
| DB / LB coverage | (passes defensed + INTs) per 100 snaps; PFR targets, completion %, yards/target allowed | 2012+; PFR 2018+ |
| K | FG% over expected (logit on distance, distance², dome, era) | 1999+ |
| Team | Offense and defense EPA/play, success, dropback EPA, pass rate over expected; OL sack rate, QB-hit rate, EPA on designed runs; team FG over expected | 1999+ (PROE 2001+) |

Leaderboard spot checks for 2023 match public numbers: Purdy leads EPA/dropback; Aiyuk leads
EPA/target; Madubuike, Watt, Allen, Hendrickson and Bosa lead sacks + hits per snap; Elliott leads
FG over expected; SF has the best offense and CLE the best defense.

### Player-coach links (`player_coach_panel.parquet`)

Each player-season (primary team) is attached to the lead coach(es) of the most specific role his
team staffed. An OLB gets the OLB coach, else the LB coach, else the ILB coach. A CB gets the CB
coach, else the DB coach. A kicker gets the special teams coordinator. Generic modern roster
positions (`DL`, `LB`, `DB`) are refined with the depth-chart position (DE/DT/NT, ILB/OLB, CB/FS/SS).

Returning players ("stayers": same primary team in t−1 and t) are classified as:

| Class | Definition |
|---|---|
| `isolated_new` | New position coach; same head coach and same coordinator |
| `confounded_new` | New position coach, but the head coach or coordinator also changed |
| `clean_control` | Same position coach, head coach and coordinator |
| `other_control` | Same position coach, but the head coach or coordinator changed |
| `partial` | Some overlap between the two seasons' coaches (co-coaches) |
| `unknown` | Coach not identified in one of the seasons |

`team_coach_panel.parquet` carries team metrics, prior-season values and HC/OC/DC/STC/OL/QB
change flags.

### Power check (`power_player.csv`, `power_team.csv`)

The power check compares the season-over-season change for `isolated_new` vs. `clean_control`
stayers who meet a volume threshold in both seasons. Standard errors are clustered by team-season
(by team for team-level units). Only standard errors were computed: **no treatment estimate was
produced or looked at**, so the phase 4 test stays honest.

The MDE is the smallest true effect the design would detect 80% of the time at the 5% level
(2.8 × SE). The table uses the adjusted specification: change ~ treated + prior level + age + age² + season FE.

| Unit | Metric | Treated | Control | MDE | MDE (SD of metric) | Prior-year gap (SD) |
|---|---|---|---|---|---|---|
| QB | EPA/dropback | 62 | 241 | 0.040 | 0.36 | **−0.31** |
| QB | CPOE (pts) | 42 | 179 | 1.5 | 0.45 | **−0.31** |
| WR | EPA/target | 149 | 413 | 0.072 | 0.36 | **−0.25** |
| WR | Catch rate over exp. | 129 | 352 | 2.3 pts | 0.36 | −0.24 |
| TE | EPA/target | 31 | 207 | 0.113 | 0.53 | −0.05 |
| RB | EPA/carry | 38 | 325 | 0.035 | 0.42 | **−0.27** |
| RB | NGS RYOE/att | 9 | 68 | 0.41 yd | 0.82 | (too few) |
| DL | Sacks+hits /100 snaps | 130 | 495 | 0.26 | **0.18** | 0.08 |
| LB (OLB) | Sacks+hits /100 snaps | 73 | 200 | 0.48 | 0.35 | 0.19 |
| LB (ILB) | TFL /100 snaps | 35 | 185 | 0.21 | 0.42 | −0.07 |
| DB | PD+INT /100 snaps | 182 | 541 | 0.13 | **0.21** | −0.02 |
| DB | Yds/target allowed (PFR) | 114 | 280 | 0.54 | 0.31 | −0.01 |
| K | FG% over expected | 62 | 310 | 3.3 pts | 0.45 | −0.05 |
| OC (team) | Offense EPA/play | 147 | 419 | 0.018 | **0.23** | **−0.23** |
| OC (team) | Pass rate over exp. | 137 | 389 | 1.3 pts | 0.29 | 0.03 |
| DC (team) | Defense EPA/play allowed | 146 | 444 | 0.014 | **0.24** | +0.17 (worse) |
| OL (team) | Sack rate allowed | 61 | 348 | 0.6 pts | 0.30 | +0.15 (worse) |
| OL (team) | EPA/designed run | 61 | 348 | 0.020 | 0.33 | −0.22 |
| ST (team) | FG% over expected | 101 | 509 | 2.2 pts | 0.31 | −0.09 |

**What the power check shows**

1. **Detectable effects range from about 0.2 SD to over 0.5 SD.** Pass rushers, DBs and the
   coordinator team-level tests can detect effects of about 0.2–0.25 SD of the metric. QB EPA,
   WR, OL and OLB tests need about 0.3–0.36 SD. QB CPOE, RB, TE, ILB and K need 0.4–0.55 SD,
   which is only plausible for large coaching effects. NGS rush yards over expected has too
   few events to use.
2. **Coaches get replaced after down years.** In the prior season, QBs, WRs and RBs whose coach was
   replaced were 0.25–0.3 SD below the control group. Offenses that changed OC were 0.23 SD worse,
   and defenses that changed DC 0.17 SD worse. Plain mean reversion would therefore look like a
   coaching effect. The prior-level control and pre-trend checks in phase 4 are essential, not optional.
   DL, DB, K and TE changes are balanced at baseline.
3. **The full event-study window is thin.** Only about a third of isolated player-seasons have the
   same player on the same team from t−2 through t+1 (`power_event_window.csv`): QB 41, RB 45, TE 32,
   OL 56, WR 99, DL 117, LB 120, DB 181. Pre-trend tests will be informative for DL/LB/DB/WR and weak
   for QB/RB/TE.

**Recommended primary tests for phase 4**

* DL pass rush per snap (2013+)
* DB ball production per snap (2013+) and yards/target allowed (2019+)
* WR EPA/target and catch rate over expected
* QB EPA/dropback
* Team-level OC and DC effects

Treat RB, TE, ILB and K as exploratory, or pool them (e.g. "skill-position coach") to gain power.

---

## Phase 3: who gets replaced, and after what kind of season

This phase uses only performance up to the season *before* a change, so the phase 4 effect
estimates stay blind. Tables are `data/processed/p3_*.csv`; the figures are in `figures/`.

### 1. Turnover is high and rising

![Turnover](figures/p3_turnover.png)

* **About a third of position-coach jobs turn over each year** (33.5%, 2000–25). The rate rose
  from 30% in 2000–07 to 37.5% in 2016–25. Coordinator turnover is higher still: about 47% a
  year recently, on a 3-season average.
* **Most changes ride along with a head-coach change.** When the head coach changes, 75% of
  position jobs get a new coach; when he stays, 23% do. Only 23–34% of position-coach changes are
  *isolated* (same head coach and coordinator), against about half of coordinator changes.
* **Tenures are short.** The median uncensored spell is **2 seasons** for every position group
  (mean 2.1 for QB coaches to 3.0 for RB coaches), versus 3 for head coaches. So the 3rd and 4th
  seasons "with the new coach" in an event study only include coaches who survived, a selected
  group. Phase 4 should treat years 1–2 as primary.

### 2. How coaches arrive and leave

| | Share of position-coach changes |
|---|---|
| **Previous coach…** | |
| left the NFL staff listings (fired, retired, college) | 38% |
| took a same-level job with another team | 34% |
| was promoted by another team | 12% |
| was promoted in-house | 9% |
| was reassigned in-house | 8% |
| **New coach…** | |
| came from another NFL team | 49% |
| came from outside NFL staffs (mostly college) | 32% |
| moved within the same staff | 14% |
| was promoted from an assistant role | 6% |

Promotions make up a much bigger share of exits for QB (34%), LB (28%) and DB (26%) coaches than
for RB, OL and DL coaches (12–15%). The career data show why: within 3 seasons, **31% of
first-time QB coaches become a coordinator (or head coach)**, and 23% of LB coaches, against
7–11% for every other group. Head-coach promotions within 3 years are 1–3% everywhere.

![Career paths](figures/p3_career_paths.png)

### 3. Selection: coaches who are pushed out leave behind bad units

![Selection](figures/p3_selection.png)

Exits fall into two kinds that look very different the season before:

* **Pushed:** the coach leaves the NFL or takes a same-level job elsewhere. These exits follow
  units performing **0.35–0.37 SD below average** (coordinators: −0.48 SD).
* **Pulled:** the coach is promoted, in-house or by another team. These exits follow average or
  above-average units (+0.09 to +0.17 SD). Coordinators hired away as head coaches leave behind
  units +0.75 SD above average.

**Within isolated changes the pattern is weaker.** Holding head coach and coordinator fixed, a logit
of "new position coach next season" (`p3_selection_logit.csv`) finds that the unit's own stats
barely predict a change once team record is known; OC changes are the exception, at −7 points of
probability per SD of offensive EPA (p = .01). Team record matters more: a 4-win-worse season
raises the chance of a new OL or TE coach by about 8 points (p < .02), with similar but marginal
effects for QB, RB and DL (p ≈ .06–.08). QB coaches, OCs and DCs are more likely to be replaced
the longer they've been in place (p ≤ .001), which partly reflects established coaches being
hired away.

Most of the "replaced after a bad year" pattern runs through head-coach firings, which take whole
staffs with them. Those changes are excluded from the isolated design anyway.

### 4. Player-level balance: "pulled" changes look like the control group

![Player balance](figures/p3_player_balance.png)

Pooled across positions, returning players whose new coach replaced one who was **promoted away**
were +0.16 SD the season before. The control group (same coach) was +0.15. Players whose old coach
was **pushed out** were lower: +0.04 SD for out-of-NFL exits and +0.09 for sideways moves. The
pushed groups' confidence intervals overlap the control's, but the direction matches phase 2's
negative baseline gaps.

### Implications for phase 4

1. **Primary design stays the same:** isolated changes vs. clean controls, adjusting for prior
   level, prior team record (win %) and coach tenure, with t−2/t−1 pre-trend checks.
2. **Add the "pulled" subsample as the cleaner test.** When the old coach is promoted away, the
   change is driven by *his* success, not the unit's failure, and baseline balance holds. These
   are the isolated events available: QB 39, DB 30, LB 23, WR 19, TE 13, DL 10, OL 10, RB 6;
   OC 39, DC 35. Too few per position for a standalone test, so pool position groups
   (about 150 events) and run it as the key robustness check.
3. **Primary horizon is years 1–2.** With median tenures of 2 seasons, later post-periods
   condition on the coach surviving. Report those as intent-to-treat by hire cohort (keep the
   player in the cohort even if the coach leaves).
4. **Expect the "pushed" events to show some bounce-back on their own.** A gap that appears only
   for pushed events and not for pulled ones is mean reversion, not coaching.

## Code

| Script | Does |
|---|---|
| `src/fetch_wiki.py`, `src/fetch_bios.py` | Wikipedia downloads (Special:Export) |
| `src/parse_staff.py`, `src/normalize_roles.py`, `src/resolve_ids.py` | Staff parsing, role mapping, coach IDs |
| `src/build_panel.py`, `src/parse_bios.py` | Panel, validation, change events |
| `src/fetch_nflverse.py` | Play-by-play, rosters, snaps, NGS, PFR advanced stats |
| `src/build_outcomes.py` | Player- and team-season outcomes |
| `src/build_links.py` | Player → coach links, stayer classification |
| `src/power_check.py` | Blind power check |
| `src/descriptives.py` | Phase 3 selection descriptives (`p3_*.csv`) |
| `src/figures_phase3.py` | Phase 3 figures (`figures/`) |

## Next (phase 4)

Stacked event study (t−2 … t+2) on the primary tests from phase 2, in two samples: all isolated
changes and the pooled "pulled" subsample. Adjust for prior level, win % and tenure; use
head-coach changes with retained position coaches as a placebo. Pre-register the specification
in `notes/` before running, run it once, and report everything.
