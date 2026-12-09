# Phase 5 pre-registration: is the phase 4 null robust?

**Context.** This plan is written **after** the phase 4 results were known. All six primary tests
were null. The coordinator point estimates were negative, and a new OC's first season was
−0.014 EPA/play (p = 0.03, not a pre-registered test). Treated QBs were 19 points less likely to
still be starting a year later.

Phase 5 asks whether the null survives designs that deal with the threats in the original plan:

* team-wide shocks (triple difference within team);
* survivorship (attrition bounds, retention as an outcome, following players across teams);
* specification choices and alternative metrics.

It also tests the OC first-year hint on independent variation. Because the phase 4 answer is
known, every analysis and every reading rule is fixed here **before** any of them is run. The
code (`src/robustness.py`) is first run on permuted labels (§7), then committed, then run once on
the real labels.

## 0. Common to everything

* Phase 4 definitions, thresholds, event times (e = −2, 0, +1; reference e = −1), outcome
  orientation (positive = better) and covariates, unless stated.
* **Inference:** randomization-t, as in phase 4 v2. The test statistic is the CR1 t of
  `treated`, clustered by team. Draws permute treated labels across (team, season, arm) units
  within (family, season) strata (for coordinators, side of ball replaces family). There are
  2,000 draws per coefficient with fixed seeds. The 95% CIs use the permutation critical value.
* **Effect sizes** are in SD of the metric's level (phase 2 `sd_level`). Pooled analyses are
  already in SD.
* **Sanity check:** the "baseline" rows re-estimate the phase 4 post coefficients and must
  reproduce them exactly.

## 1. Key tests (Holm across K1–K3, family-wise α = 0.05)

**K1. Within-team triple difference, position coaches.**

* *Sample:* the pooled phase 4 R1 sample. Families QB, WR, TE, RB, DL, LB, DB; each family's
  key metric is z-scored within (family, season).
* *Fixed effects:* team × season × e, plus family × season × e. The coefficient compares a
  position group that got an isolated new coach with groups **on the same team in the same
  season** that kept their coach. Anything that hits the whole team is absorbed: a new QB,
  injuries, scheme, schedule.
* *Covariates:* prior level, age, age², log tenure. Prior win % is absorbed by the team
  fixed effects.
* *Singletons:* team × season × e cells with a single player carry no within-team information
  and are dropped.
* *Estimand:* the pooled post coefficient (e = 0, +1). The e = −2, 0 and +1 coefficients are
  also reported.

**K2. Within-team triple difference, coordinators.**

* *Rows:* two per team-season, offense (`off_epa`) and defense (`−def_epa`). Each is z-scored
  within (side, season) across teams.
* *Sample:* team-seasons with the same head coach as t−1, where each side's coordinator is
  entirely new or unchanged (partial changes dropped).
* *Treated:* the side with the new coordinator.
* *Fixed effects:* team × season × e, plus side × season × e.
* *Covariates:* prior level and log tenure of that side's outgoing coordinator.
* *Estimand:* post.

**K3. OC first-season transition cost.**

* *Model:* as K2, with three changes.
  * Team-seasons with a **new head coach are included**: the HC change hits both sides and
    is absorbed by the team-season fixed effects. This is the larger sample promised at the
    end of phase 4.
  * Treated = offense with a new OC. Defense rows with a new DC are dropped.
  * Estimand = e = 0.
* *Reading:* a negative, Holm-significant K3 is reported as a phase 5 finding, with the caveat
  that phase 4 data suggested it.

## 2. Survivorship (not multiplicity-corrected; reading rule in §5)

* **S1. Retention as an outcome.**
  * *Base:* every unit that enters the phase 4 samples, meaning qualified at t−1 on the same
    team, on the team at t, and treated or control.
  * *Outcomes (linear probability model):* qualified on the same team at t (e = 0); at t+1
    (e = +1, t ≤ 2024).
  * *Covariates:* same as phase 4.
  * *Families:* P1–P4 and pooled.
* **S2. Lee bounds** on the e = 0 and e = +1 effects, P1–P4 and pooled.
  * *Inputs:* partial residuals from the phase 4 model (outcome minus the fitted covariate
    and fixed-effect part, keeping β·treated).
  * *Trimming:* the arm with the higher observation rate is trimmed by
    q = (p_high − p_low) / p_high, from the bottom for the lower bound and the top for the upper.
  * *Units:* SD of the metric.
  * *CI:* 2.5th percentile of the lower bound to the 97.5th of the upper, over 1,000
    team-cluster bootstrap draws.
* **S3. Follow players across teams.** The e = +1 outcome is measured on whichever team the
  player qualifies for at t+1, not only the original team. Post estimand, P1–P4 and pooled.

## 3. Specification checks (post estimand; uncorrected)

| Code | Change | Applies to |
|---|---|---|
| C1 | No prior-level control (shows plain mean reversion) | P1–P6, pooled R1, R2, R3 |
| C2a / C2b | Volume thresholds halved / doubled | P1–P4, pooled R1 |
| C3 | Same primary QB (most dropbacks) at t−1 and t+e | P2; pooled (WR/TE/RB rows only) |
| C4 | Event seasons t ≥ 2006 | P1–P6, pooled R1 |
| C5 | **All** position-coach changes vs. all retained coaches (any HC or coordinator status), within side of ball: fixed effects side × team × season × e + family × season × e | pooled |

## 4. Alternative metrics (post and e = −2; uncorrected)

| Code | Family | Metric | Threshold | First t |
|---|---|---|---|---|
| D_QB_succ | QB | dropback success rate | 200 dropbacks | 2000 |
| D_QB_int | QB | INT rate (negated) | 200 dropbacks | 2000 |
| D_WR_ypt | WR | yards/target | 40 targets | 2000 |
| D_WR_yacoe | WR | YAC over expected/reception | 40 targets | 2007 |
| D_WR_sep | WR | NGS average separation | 40 targets | 2017 |
| D_TE_sep | TE | NGS average separation | 30 targets | 2017 |
| D_RB_ryoe | RB | NGS rush yards over expected/att | 80 carries | 2017 |
| D_DL_sacks | DL | sacks/100 snaps | 300 snaps | 2013 |
| D_LB_mtkl | LB | PFR missed-tackle % (negated) | 300 snaps | 2019 |
| D_DB_mtkl | DB | PFR missed-tackle % (negated) | 300 snaps | 2019 |
| D_DB_cmp | DB | PFR completion % allowed (negated) | 25 targets | 2019 |

## 5. Reading rules (fixed now)

1. **The phase 4 null is called robust if** two conditions hold:
   * none of K1–K3 rejects after Holm, and
   * for every S2 Lee identified set (P1–P4 and pooled, e = 0 and +1), the bootstrap CI
     includes zero.

   If a Lee CI excludes zero, the phase 4 null at that event time is called fragile to
   attrition.
2. **§3–§4 are sensitivity analyses.** About 1 in 20 will have p < 0.05 by chance. A single
   check is flagged only if it has p < 0.05 **and** another check on the same family agrees in
   sign with p < 0.10. The share of checks with p < 0.05 is reported against the 5% expected
   by chance.
3. **C1 vs. baseline** is read as the size of plain mean reversion. If R3 (pushed) moves up
   much more than R2 (pulled) when the prior control is dropped, the "pushed" bounce-back is
   mean reversion, consistent with phase 3.
4. **S1** describes who stays. It is not a coaching effect on performance.

## 6. Outputs

* `results/phase5/estimates.csv`: every coefficient, with permutation and CR1 p-values, CIs,
  n and events.
* `results/phase5/lee_bounds.csv`
* `figures/p5_robustness.png`: post estimates (SD) by specification for P1–P6 and pooled.
* `figures/p5_survivors.png`: retention gaps and Lee bounds.

## 7. Blind dry run and deviations

The full code first runs with treated labels permuted across (team, season, arm) units within
(family or side, season), output to `results/phase5_blind/`. The blind run is committed before
the real run. Its purpose is only to check that the code runs, the baseline reproduces phase 4
mechanics, and the figures render. Changes after the real run go in
`notes/phase5_deviations.md`.
