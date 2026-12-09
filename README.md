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
* **Phase 4:** pre-registered event study of isolated position-coach and coordinator changes.
  **Result: no detectable effect on any primary metric** (details below)
* **Phase 5:** pre-registered robustness checks (within-team comparisons, survivor bounds,
  alternative specifications and metrics). **The phase 4 null holds**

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
   change is driven by the old coach's own success, not the unit's failure, and baseline balance holds. These
   are the isolated events available: QB 39, DB 30, LB 23, WR 19, TE 13, DL 10, OL 10, RB 6;
   OC 39, DC 35. Too few per position for a standalone test, so pool position groups
   (about 150 events) and run it as the key robustness check.
3. **Primary horizon is years 1–2.** With median tenures of 2 seasons, later post-periods
   condition on the coach surviving. Report those as intent-to-treat by hire cohort (keep the
   player in the cohort even if the coach leaves).
4. **Expect the "pushed" events to show some bounce-back on their own.** A gap that appears only
   for pushed events and not for pulled ones is mean reversion, not coaching.

## Phase 4: pre-registered event study

**Bottom line:** when a team replaces a position coach or coordinator and keeps its head coach
(and, for position coaches, its coordinator), returning players and units do not change
measurably over the next two seasons compared with players and units who kept their coach.
None of the six primary tests is significant, before or after correcting for multiple tests.
All six pass the pre-trend check. The confidence intervals rule out effects larger than about
0.15–0.25 SD for position coaches. They also rule out a coordinator change improving unit
efficiency by more than about 0.02–0.08 SD.

![Event study](figures/p4_event_study.png)

### Process

1. **Pre-registration** (`notes/phase4_preregistration.md`) was written before any
   treatment-effect estimate.
   * v1: commit `8dd2c2d`.
   * v2: commit `21247cf`. Changed after the blind dry run only (see its revision history).
2. **Blind dry run** (`results/phase4_blind/`): the full code was run with treatment labels
   permuted across team-seasons within season. It confirmed the code runs, that sample sizes
   match phase 2, and that the figures render. It also showed the standard clustered (CR1)
   test rejects too often here: 6.6% of permutations at a nominal 5% for the primaries, up to
   10% for the small placebo arms. So v2 moved primary inference to a **randomization-t test**:
   the CR1 t-statistic compared against 2,000 within-season permutations of team-season labels.
3. **One real run** produced `results/phase4/estimates.csv` (every coefficient),
   `retention.csv` and `samples.csv`. Changes after it are logged in
   `notes/phase4_deviations.md`: presentation only, no estimate changed.

### Design

* **Treated:** returning players whose position coach is entirely new while the head coach and
  the coordinator on that side of the ball stayed. For coordinators: a new OC or DC with the
  same head coach.
* **Control:** players (units) with the same position coach, coordinator and head coach as the
  season before.
* **Outcome:** change from the season before the hire (t−1) to the 1st or 2nd season with the
  new coach. It is intent-to-treat on coaching status: the player stays in the sample even if
  the new coach leaves.
* **Adjustments:** prior level, age, age², prior win %, the incumbent's tenure, and season
  fixed effects.
* **Primary test:** the pooled years 1–2 coefficient, Holm-corrected across six tests. The
  e = −2 coefficient is the pre-trend check.

### Primary results

| Test | Outcome | Years 1–2 effect (metric units) [95% CI] | In SD of metric [95% CI] | p (perm.) | Holm p | Pre-trend p (e = −2) | Events |
|---|---|---|---|---|---|---|---|
| P1 QB coach | QB EPA/dropback | −0.004 [−0.027, +0.020] | −0.03 [−0.25, +0.18] | 0.76 | 1.00 | 0.46 | 61 |
| P2 WR coach | WR EPA/target | +0.006 [−0.038, +0.051] | +0.03 [−0.19, +0.26] | 0.77 | 1.00 | 0.31 | 75 |
| P3 DL coach | DL (sacks + QB hits)/100 snaps | −0.01 [−0.24, +0.22] | 0.00 [−0.16, +0.15] | 0.95 | 1.00 | 0.68 | 43 |
| P4 DB coach | DB (PD + INT)/100 snaps | 0.00 [−0.08, +0.08] | +0.01 [−0.13, +0.14] | 0.94 | 1.00 | 0.94 | 66 |
| P5 Offensive coordinator | Offense EPA/play | −0.010 [−0.022, +0.002] | −0.13 [−0.29, +0.02] | 0.09 | 0.52 | 0.86 | 129 |
| P6 Defensive coordinator | −(Defense EPA/play allowed) | −0.005 [−0.015, +0.005] | −0.09 [−0.25, +0.08] | 0.29 | 1.00 | 0.12 | 132 |

* With the standard CR1 p-values instead, the conclusion is the same: the smallest
  Holm-adjusted p is 0.42.
* The coordinator point estimates are negative. A new OC goes with offense EPA/play 0.010 lower
  over years 1–2, and 0.014 lower in year 1 alone (p = 0.03 uncorrected). Year 1 alone was not a
  pre-registered test, so read it as a hint of a transition cost, not a finding.
* **The placebo** (position coach kept, head coach replaced; gray in the figure) is also null
  for every primary family.

### Pulled vs. pushed (pooled position coaches)

Pooled across QB, WR, TE, RB, DL, LB and DB, using each position's key metric z-scored within
position and season.

![Pulled vs pushed](figures/p4_pulled_pushed.png)

| Analysis | e = −2 (pre) [95% CI] | p | Years 1–2 [95% CI] | p | Events |
|---|---|---|---|---|---|
| R1 all isolated changes | +0.13 [+0.01, +0.24] | 0.03 | +0.03 [−0.06, +0.11] | 0.51 | 238 |
| R2 old coach promoted away (pulled) | +0.08 [−0.14, +0.29] | 0.48 | +0.04 [−0.11, +0.19] | 0.56 | 80 |
| R3 old coach pushed out | +0.15 [0.00, +0.30] | 0.05 | 0.00 [−0.10, +0.09] | 0.93 | 168 |
| PL placebo: coach kept, new head coach | −0.02 [−0.19, +0.14] | 0.77 | −0.06 [−0.18, +0.06] | 0.32 | 89 |

* **No effect in either group.** The pre-registered mean-reversion rule (R3 positive with R2
  near zero) does not apply, because R3 is not positive.
* **There is a pre-hire dip.** The positive e = −2 coefficient means treated players had
  declined relative to controls in the season before the change. The dip is concentrated
  where the old coach was pushed out. This matches phase 3: coaches are pushed out after bad
  seasons.
* **The dip comes with no extra rebound once prior level is controlled.** The model conditions
  on the t−1 level, which absorbs the ordinary bounce-back from a bad year. A version without
  that control was not pre-registered in phase 4; phase 5 ran it, and there is no rebound
  either way.
* R1 is not a primary test, but it would fail the pre-trend rule.

### Secondary outcomes (exploratory, uncorrected)

| Outcome | Years 1–2 [95% CI] | p (perm.) | Pre-trend p | Events |
|---|---|---|---|---|
| QB CPOE (pts) | −0.66 [−1.58, +0.26] | 0.15 | 0.55 | 41 |
| QB sack rate, negated | −0.002 [−0.006, +0.003] | 0.44 | 0.07 | 61 |
| WR catch rate over exp. | +0.003 [−0.011, +0.016] | 0.68 | 0.78 | 66 |
| TE EPA/target | −0.008 [−0.082, +0.065] | 0.81 | 0.05 | 29 |
| TE catch rate over exp. | −0.006 [−0.026, +0.014] | 0.53 | 0.15 | 28 |
| RB EPA/carry | −0.019 [−0.036, −0.001] | 0.03 | 0.32 | 38 |
| RB rush success rate | −0.009 [−0.023, +0.005] | 0.20 | 0.36 | 38 |
| OLB/DE (sacks + hits)/100 snaps | +0.16 [−0.21, +0.53] | 0.38 | 0.21 | 46 |
| ILB TFL/100 snaps | +0.06 [−0.09, +0.21] | 0.43 | 0.15 | 28 |
| DB yds/target allowed, negated (2019+) | +0.10 [−0.31, +0.51] | 0.61 | 0.52 | 42 |
| DL PFR pressures/100 snaps (2019+) | −0.05 [−0.28, +0.17] | 0.61 | 0.73 | 27 |
| K FG% over exp. | +0.005 [−0.013, +0.022] | 0.58 | 0.98 | 64 |
| OL coach: team sack rate, negated | −0.001 [−0.006, +0.003] | 0.59 | 0.34 | 52 |
| OL coach: team EPA/designed run | +0.011 [−0.000, +0.022] | 0.06 | 0.63 | 52 |
| OC: pass rate over exp. (pts, style) | −0.81 [−1.74, +0.12] | 0.09 | 0.50 | 120 |
| ST coord.: team FG% over exp. | +0.004 [−0.010, +0.018] | 0.54 | 0.16 | 89 |

* Of 16 tests, one has p < 0.05 (RB EPA/carry, slightly *worse*). Chance alone would produce
  about one at this level.
* The outcomes I expected to respond most did not move: kicker accuracy, QB CPOE and OL
  pass protection.

### Who is still there a year later (`retention.csv`)

Share of players observed at e = 0 who are still on the team and above the volume threshold
at e = +1:

| | QB | WR | DL | DB | TE | RB | K |
|---|---|---|---|---|---|---|---|
| New position coach | 63% | 58% | 56% | 52% | 62% | 53% | 70% |
| Kept coach | 82% | 59% | 63% | 59% | 64% | 60% | 78% |

* **QBs whose position coach was replaced are 19 points less likely to still be the team's
  starter the next year.** The head coach and OC were unchanged in both groups. This is
  descriptive: teams that change QB coaches may already be planning to change quarterbacks.
* **The second-season estimates are therefore for survivors.** If teams keep the treated players
  who are doing well, the year-2 estimate is biased upward. Year 1 is also null, so this
  doesn't rescue a positive effect. It does mean phase 5 should bound the survivor gap.

### Caveats

* **Narrow comparison.** The isolated-change design gives up sample for a clean comparison:
  43–132 events per test. The results say nothing about coaches hired as part of a wholesale
  staff change.
* **Box-score and EPA metrics.** Charting metrics (PFR pressures, coverage) only start in
  2018–19. DVOA is proprietary and was not used; nflverse EPA is the efficiency measure
  throughout.
* **Average effects only.** A null average can hide a few coaches with large effects. That is
  the question for coach value-added (phase 6).

## Phase 5: robustness (pre-registered)

**Bottom line:** the phase 4 null holds.

* **Within-team comparison:** comparing a position group that got a new coach with the other
  groups **on the same team in the same season** gives the same answer (+0.03 SD). So does
  comparing offense with defense when only one coordinator changed (−0.05 SD).
* **Sensitivity checks:** none of 45 reaches p < 0.05 (about 2 would by chance).
* **Survivor bounds:** every Lee-bound CI includes zero.
* **New OC's first season:** the phase 4 hint of a transition cost points the same way
  (−0.16 SD) but is not significant. It is not confirmed, but not ruled out either.
* **The one real gap is QB attrition:** it leaves the QB second-season effect essentially
  unidentified.

![Robustness](figures/p5_robustness.png)

### Process

1. `notes/phase5_preregistration.md` was written **after** the phase 4 null was known. It fixed
   the analyses and reading rules before any of them was run (commit `3a8b518`, together with
   the code and a blind dry run on permuted labels).
2. **One real run:** `results/phase5/estimates.csv` and `lee_bounds.csv`. As a sanity check, the
   baseline rows reproduce the phase 4 coefficients to machine precision (max difference 1e−16).
3. **Changes after the run** are presentation only, logged in `notes/phase5_deviations.md`.

Inference is the same as phase 4: randomization-t p-values from 2,000 within-season
permutations of team-season labels; CIs use the permutation critical value.

### Key tests (Holm across K1–K3)

| Test | Design | Estimand | Effect (SD) [95% CI] | p | Holm p | Pre-trend p (e = −2) | Events |
|---|---|---|---|---|---|---|---|
| K1 position coaches, within team | Fixed effects: team × season, plus position × season. Compares a group with a new coach with the same team's other groups | Years 1–2 | +0.03 [−0.06, +0.12] | 0.52 | 1.00 | **0.03** | 229 |
| K2 coordinators, within team | Offense vs. defense of the same team-season, one coordinator new | Years 1–2 | −0.05 [−0.22, +0.13] | 0.59 | 1.00 | 0.72 | 208 |
| K3 new OC, first season | As K2, offense side, including seasons with a new head coach | Year 1 | −0.16 [−0.41, +0.10] | 0.23 | 0.68 | 0.68 | 128 |

* **K1 shows the same pre-hire dip as phase 4.** The group whose coach is replaced had slipped
  relative to its teammates' groups the season before (+0.16 SD at e = −2). The dip is not
  followed by a rebound. This holds with the prior-level control (K1, R1) and without it (C1:
  pooled 0.00, pushed +0.02, pulled 0.00).
* **So, by the pre-registered rule, the pushed changes show no bounce-back to explain away.**
  Teams appear to replace the coach of a group that is declining, and the decline does not
  reverse under the new coach.
* **K3 is close to the phase 4 first-season estimate for OCs** (−0.18 SD) but has much less
  within-team variation, so its CI spans −0.41 to +0.10.

### Specification checks (years 1–2, SD)

Range of the estimate across the pre-registered checks, including the phase 4 estimate:

| Test | Checks | Range of estimates | Smallest p |
|---|---|---|---|
| QB coach | 6 | −0.13 to 0.00 | 0.35 |
| WR coach | 7 | −0.03 to +0.19 | 0.19 |
| DL coach | 6 | −0.03 to +0.05 | 0.57 |
| DB coach | 6 | −0.07 to +0.07 | 0.31 |
| Pooled position coaches | 8 (+ C5, K1) | 0.00 to +0.08 | 0.10 |
| Offensive coordinator | 3 | −0.13 to −0.04 | 0.09 |
| Defensive coordinator | 3 | −0.09 to +0.01 | 0.29 |

The checks were:

* **C1:** no prior-level control
* **C2:** volume threshold halved or doubled
* **C3:** same starting QB (for WR and pooled offense)
* **C4:** seasons 2006+
* **S3:** following players who change teams
* **C5:** every position-coach change vs. every retained coach, within side of ball (445
  events, +0.03 SD, p = 0.46)

### Alternative metrics (years 1–2)

| Metric | Effect (SD) [95% CI] | p | Pre-trend p | Events |
|---|---|---|---|---|
| QB dropback success rate | −0.05 [−0.22, +0.12] | 0.57 | 0.56 | 61 |
| QB INT rate (neg.) | +0.11 [−0.15, +0.36] | 0.40 | 0.81 | 61 |
| WR yards/target | +0.05 [−0.14, +0.23] | 0.63 | 0.87 | 75 |
| WR YAC over expected | +0.03 [−0.16, +0.22] | 0.75 | 0.34 | 66 |
| WR NGS separation (2017+) | −0.18 [−0.42, +0.06] | 0.14 | 0.70 | 39 |
| TE NGS separation (2017+) | +0.17 [−0.13, +0.46] | 0.26 | 0.30 | 13 |
| RB rush yds over expected/att (2017+) | +0.08 [−0.48, +0.64] | 0.77 | 0.01 | 10 |
| DL sacks/100 snaps | −0.01 [−0.19, +0.17] | 0.91 | 0.79 | 43 |
| LB missed-tackle % (neg., 2019+) | −0.03 [−0.25, +0.19] | 0.79 | 0.83 | 34 |
| DB missed-tackle % (neg., 2019+) | −0.03 [−0.25, +0.18] | 0.77 | 0.37 | 43 |
| DB completion % allowed (neg., 2019+) | −0.03 [−0.30, +0.25] | 0.86 | 0.18 | 42 |

* **The tracking metrics have too few events to say much.** TE separation and RB rush yards
  over expected each rest on 10–13 events, since NGS only starts in 2016. The RB pre-trend
  "failure" rests on 4 events.
* **Separation does not improve after a new WR coach.** This metric measures the player's own
  route-running most directly, and its point estimate is negative.

### Survivorship

![Survivors](figures/p5_survivors.png)

| | Season | Share observed (new coach / kept coach) | Adjusted gap, pp [95% CI] | p | Lee bounds (SD) | Lee 95% CI |
|---|---|---|---|---|---|---|
| QB | 1st | 89% / 88% | +1.9 [−8.2, +12.0] | 0.73 | [−0.08, −0.08] | [−0.39, +0.28] |
| QB | 2nd | 56% / 74% | **−15.0** [−30.4, +0.4] | 0.06 | [−0.25, +0.40] | [−0.62, +0.75] |
| WR | 1st | 86% / 78% | +5.7 [−0.2, +11.6] | 0.06 | [−0.12, +0.26] | [−0.32, +0.52] |
| WR | 2nd | 51% / 48% | −0.9 [−10.0, +8.2] | 0.83 | [−0.10, +0.07] | [−0.46, +0.45] |
| DL | 1st | 85% / 83% | +0.1 [−6.5, +6.7] | 0.99 | [−0.08, 0.00] | [−0.22, +0.16] |
| DL | 2nd | 52% / 58% | −5.5 [−15.2, +4.2] | 0.28 | [−0.07, +0.19] | [−0.36, +0.58] |
| DB | 1st | 85% / 84% | +0.9 [−3.6, +5.3] | 0.69 | [0.00, +0.02] | [−0.17, +0.20] |
| DB | 2nd | 49% / 53% | −3.3 [−12.3, +5.7] | 0.46 | [−0.12, +0.16] | [−0.41, +0.48] |
| Pooled | 1st | 84% / 81% | +1.4 [−1.6, +4.4] | 0.34 | [−0.04, +0.08] | [−0.13, +0.17] |
| Pooled | 2nd | 50% / 55% | −3.9 [−8.8, +1.0] | 0.11 | [−0.10, +0.18] | [−0.25, +0.32] |

* **The first season is clean.** Both arms keep about the same share of players, so the Lee
  bounds are tight around zero.
* **The second season is not, for QBs.** A QB whose position coach is replaced is about 15
  points less likely to still be the team's 200-dropback passer (p = 0.06 adjusted). The Lee
  bounds for the QB second-season effect run from −0.25 to +0.40 SD, with a CI of −0.62 to
  +0.75.
* **The pre-registered rule is met.** Every Lee CI includes zero, so the null counts as robust.
  For QBs in year 2, though, the honest reading is that the data cannot tell. Following QBs to
  their new teams (S3) gives −0.10 SD, p = 0.44.

### What phases 4–5 establish

* **Position coaches:** there is no detectable average change in the players a new position
  coach inherits.
  * It holds for each of the four primary position groups (QB, WR, DL, DB), for seven groups
    pooled, for eleven alternative metrics, and within the same team-season.
  * Effects above about ±0.15–0.25 SD of a player's season-level metric are ruled out for QB,
    WR, DL and DB.
* **Coordinators:**
  * A new coordinator (same head coach) does not improve unit efficiency.
  * The OC point estimates are negative in every specification (−0.04 to −0.16 SD).
  * A first-season transition cost for OCs is plausible but unproven.
* **Average only:** a zero average does not mean all coaches are the same. Phase 6 tests whether
  individual coaches have effects that follow them from team to team.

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
| `src/event_study.py` | Phase 4 estimation (`--blind` for the permuted-label dry run) |
| `src/figures_phase4.py` | Phase 4 figures |
| `src/robustness.py` | Phase 5 robustness checks (`--blind` for the permuted-label dry run) |
| `src/figures_phase5.py` | Phase 5 figures |

## Next (phase 6: coach value-added)

From the original plan: does *who* the coach is matter, even though a coaching change does not
matter on average?

* **Estimate coach effects** in a teacher value-added style model: player-season outcomes with
  player effects and coach effects. Effects are identified by players who switch coaches and
  coaches who switch teams.
* **Shrink** the coach effects with empirical Bayes.
* **Test persistence out of sample:** does a coach's estimated effect from earlier stints
  predict how their players do at the next team?
* **Measure the spread:** the variance of true coach effects (signal) relative to noise, by
  position.
