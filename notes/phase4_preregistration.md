# Phase 4 pre-registration: effect of a new position coach or coordinator

Written and committed **before** any treatment-effect estimate was computed. Phase 2 computed
standard errors only. Phase 3 used only performance from seasons before each change.
The estimation code (`src/event_study.py`) is written against this document and first run on
**permuted treatment labels** (blind dry run, §9). It is then committed, and run once on the
real labels. Anything changed after the real run goes in `notes/phase4_deviations.md`, with the
reason.

**Revision history (both versions precede any real-label estimate):**

* **v1** (commit `8dd2c2d`): original plan; blind run permuted labels player by player.
* **v2** (this version), changed after the blind dry run only:
  1. The blind permutation moves whole (team, season, arm) units, as real treatment is
     assigned per team-season. The player-level shuffle spread "treated" over too many
     team-seasons (e.g. 93 DL events instead of 43), so it did not mimic the real clustering.
  2. **Inference:** primary p-values come from a **randomization-t** test (§6), not the CR1
     normal approximation. Reason: under within-season label permutation, the CR1 test
     rejected at a nominal 5% in 6.6% of draws on average for the primaries, 8.6% for the
     placebo arms (max 10.2%). The excess grows as treated samples shrink (§9).
  3. Empty or redundant fixed-effect columns are dropped from the design, so the CR1
     small-sample factor counts only identified parameters (statsmodels counted all columns).

## 1. Questions

* **H1 (position coaches):** in the seasons after an *isolated* new position coach (new lead
  coach for the player's role; same head coach; same coordinator on that side of the ball),
  returning players change differently from comparable returning players who kept their coach.
* **H2 (coordinators):** after an isolated new OC (or DC), with the same head coach, the unit's
  efficiency changes differently from units that kept their coordinator.

All tests are two-sided. Every outcome is oriented so that **positive = better**.

## 2. Event time

`t` is the first season with the new coach.

| Event time | Season | Meaning |
|---|---|---|
| e = −2 | t−2 | pre-period (pre-trend check) |
| e = −1 | t−1 | last season under the old coach: **reference** (all changes measured vs. this season) |
| e = 0 | t | 1st season with the new coach |
| e = +1 | t+1 | 2nd season with the new coach |

Seasons: `t` ∈ 2000–2025. The e = +1 estimate uses t ≤ 2024. The 2026 season (in progress) is excluded.

## 3. Samples (player level)

Built from `player_coach_panel.parquet` and `player_season.parquet` (primary-team rows only).

* **Treated:** player-seasons classified `isolated_new` at t: on the same primary team at t−1
  and t; the coach of the player's role is entirely new; the head coach and the relevant
  coordinator are unchanged.
* **Control:** player-seasons classified `clean_control` at t: same team, same position coach,
  head coach and coordinator as at t−1.
* **Intent-to-treat for later seasons:** the e = +1 (and e = −2) observations use the player's
  season t+1 (t−2) on the **same team**, whatever the coaching status in that season. Neither arm
  is conditioned on whether the coach is still there at t+1. Players who leave the team or fall
  below the volume threshold drop out of that event-time cell; retention rates by arm are reported.
* **Volume thresholds** apply in every season used (t−1 always, plus the season being compared):

| Family | Primary metric | Threshold | First usable t |
|---|---|---|---|
| QB | EPA per dropback (`qb_epa_db`) | 200 dropbacks | 2000 |
| WR | EPA per target (`rec_epa_tgt`) | 40 targets | 2000 (targets missing 2003–08, so t ∈ 2000–02, 2010+) |
| DL | (sacks + QB hits) per 100 defensive snaps (`def_pressure_per100`) | 300 def. snaps | 2013 |
| DB | (passes defensed + INTs) per 100 defensive snaps (`def_ballhawk_per100`) | 300 def. snaps | 2013 |

## 4. Samples (team level, coordinators)

From `family_leads.csv` and `team_season.parquet`.

* **Treated:** team-season t where the OC (DC) lead is entirely new vs. t−1 **and** the head coach
  is unchanged.
* **Control:** OC (DC) and head coach both unchanged at t.
* **Outcomes:** OC: offense EPA/play (`off_epa`). DC: defense EPA/play allowed, sign flipped
  (`−def_epa`).

## 5. Primary tests (6), corrected for multiple testing

| # | Unit | Outcome |
|---|---|---|
| P1 | QB coach | QB EPA/dropback |
| P2 | WR coach | WR EPA/target |
| P3 | DL coach | DL (sacks + QB hits) / 100 snaps |
| P4 | DB coach | DB (PD + INT) / 100 snaps |
| P5 | OC | offense EPA/play |
| P6 | DC | −(defense EPA/play allowed) |

**Primary estimand:** the pooled post-period coefficient, using e = 0 and e = +1 observations
together (§6). **Holm** correction across the six primary (permutation) p-values, family-wise
α = 0.05.

## 6. Model

For each family, and each event time e ∈ {−2, 0, +1} separately, plus a pooled post model
(e ∈ {0, +1}):

```
Δy_i = y_i,t+e − y_i,t−1
Δy_i = β·treated_i + γ1·y_i,t−1 + γ2·age_i + γ3·age_i² + γ4·winpct_team,t−1
       + γ5·log(coach tenure through t−1) + FE(season t [× e in the pooled model]) + ε_i
```

* Team-level models are the same, without the age terms. Tenure is the OC's (DC's) tenure.
* Coach tenure is the incumbent lead's consecutive seasons through t−1 (`p3_transitions.tenure_prev`).
  If tenure is missing, it is set to the sample mean and a missing-indicator is added.
* Unweighted OLS. Standard errors clustered by **team** (CR1). Empty or redundant
  fixed-effect columns are dropped first (k = number of identified parameters).
* **p-values (v2):** randomization-t. The test statistic is the CR1 t-statistic of `treated`.
  The reference distribution comes from 2,000 permutations of the treated label across
  (team, season, arm) units within (family, season) strata, one fixed seed per coefficient.
  The model and clustering are unchanged in every draw.
  p = (1 + #{|t_b| ≥ |t|}) / 2,001. The CR1 normal p-value is also reported (`p_cr1`).
* **Confidence intervals:** β ± c·SE, where c is the 95th percentile of |t_b| (the
  permutation critical value, about 1.9–2.4 here instead of 1.96).
* **Pre-trend check:** β at e = −2. A primary result is called *credible* only if the e = −2
  coefficient for that family has permutation p ≥ 0.05.
* Effect sizes are reported in metric units and in SDs of the metric's level (the `sd_level`
  values from `power_player.csv` / `power_team.csv`).

## 7. Secondary and robustness analyses (pre-specified, not multiplicity-corrected)

**S1. Secondary outcomes** (same model, pooled post coefficient, labeled exploratory):

| Unit | Outcome | Threshold |
|---|---|---|
| QB coach | CPOE | 200 dropbacks |
| QB coach | sack rate (negated) | 200 dropbacks |
| WR coach | catch rate over expected | 40 targets |
| TE coach | EPA/target | 30 targets |
| TE coach | catch rate over expected | 30 targets |
| RB coach | EPA/carry | 80 carries |
| RB coach | rush success rate | 80 carries |
| LB coach (OLB/DE sub-positions) | (sacks + QB hits) / 100 snaps | 300 snaps |
| LB coach (ILB/MLB/LB sub-positions) | TFL / 100 snaps | 300 snaps |
| DB coach | PFR yards/target allowed (negated) | 25 targets, 2018+ |
| DL coach | PFR pressures / 100 snaps | 300 snaps, 2018+ |
| K (ST coordinator) | FG% over expected | 15 FGA |
| OL coach (team) | sack rate allowed (negated); EPA/designed run | treated = new OL coach with same HC and OC |
| OC (team) | pass rate over expected | reported as a style change, not "better" |
| ST coordinator (team) | FG% over expected | treated = new STC with same HC |

**R1–R3. Pooled position-coach analyses** on a standardized outcome:

* Families and metrics: QB EPA/dropback; WR EPA/target; TE EPA/target; RB EPA/carry;
  DL (sacks + hits)/100; LB TFL/100; DB (PD + INT)/100. Thresholds as above.
* The metric is z-scored within (family, season) among qualified player-seasons.
* The model adds family fixed effects (crossed with season).

| Analysis | Treated events |
|---|---|
| R1 | all isolated events |
| R2 | **"pulled" events:** the previous lead was promoted (in-house or by another team), per `p3_transitions.exit_type` |
| R3 | **"pushed" events:** the previous lead left NFL staffs, took a same-level job elsewhere, or was reassigned in-house |

* Players whose sub-role coach changed while the family lead did not have no exit type. They are
  in R1 but excluded from R2 and R3.
* **Interpretation rule, fixed in advance:** if R3 is positive and R2 is near zero (R2's 95% CI
  includes 0 and its point estimate is less than half of R3's), the pattern is read as **mean
  reversion, not coaching**. A coaching effect should show in R2.

**PL. Organizational-change placebo** (the gray line in the figures):

* Players whose position coach was **retained**, but whose head coach changed at t
  (`other_control` with `hc_change = 1`), compared with clean controls.
* Same model, per primary family and pooled. A sizable PL effect means "new regime" effects that
  aren't specific to the position coach.

## 8. Outputs

* `results/phase4/estimates.csv`: every coefficient (analysis, family, outcome, e, β, SE,
  `p_ri` (permutation), `p_cr1`, Holm-adjusted p for primaries (`p_holm` on `p_ri`, and
  `p_holm_cr1`), permutation critical value, CR1 size under permutation, n treated / n control /
  n treated events / n clusters).
* `results/phase4/retention.csv`: share of each arm observed at e = +1.
* `figures/p4_event_study.png`: six panels (P1–P6), β by event time with 95% CI, and the placebo
  in gray.
* `figures/p4_pulled_pushed.png`: R1–R3 and PL, pooled post coefficient.

## 9. Blind dry run

Before the real run, the full code runs with treated/control labels **randomly permuted within
season** (fixed seed). From v2 on, labels move as whole (team, season, arm) units within
(family, season). The output goes to `results/phase4_blind/` and is committed. Its purpose is
only to confirm the code runs end to end, that sample sizes match phase 2, and that the figure
renders. Estimates from the blind run are expected to be near zero and are not interpreted.

**Blind checks (v2 run):**

* Real label counts at e = 0 match phase 2: QB 62 treated / 241 control, WR 149 / 413,
  DL 129 / 485, DB 182 / 541. OC 129 / 369 team-seasons, DC 132 / 411.
* Covariates: age and prior win % are complete. Coach tenure is missing for 4% of QB rows
  (handled by the missing-indicator) and complete elsewhere.
* **CR1 calibration.** These numbers depend only on the unit structure, not on which units are
  really treated, so they apply unchanged to the real run.

  | Set | Estimates | CR1 (normal) rejection at 5%: mean | max | with t(G−1): mean | permutation critical value |
  |---|---|---|---|---|---|
  | Primary (P1–P6, all e) | 24 | 6.6% | 8.4% | 5.6% | 1.93–2.27 |
  | Placebo (new HC) | 16 | 8.6% | 10.2% | 7.6% | 2.14–2.40 |
  | Secondary | 64 | 7.1% | 9.5% | 6.1% | 1.99–2.36 |
  | Pooled R1–R3, PL | 16 | 6.8% | 7.7% | 5.8% | 2.03–2.19 |

## 10. Deviations policy

Bugs found after the real run may be fixed. Each fix is logged in
`notes/phase4_deviations.md` with the reason and the before/after numbers, and the original
output is kept in git history. The specification above is not changed to chase significance.
