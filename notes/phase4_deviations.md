# Phase 4 deviations

Changes made **after** the real-label run (`python3 src/event_study.py`, run once). Changes
made before it, from the blind dry run, are in the revision history of
`phase4_preregistration.md` (v1 → v2).

## Specification and estimates

None. No change to the specification or the estimation code, and no reported number changed.

## Presentation only (`src/figures_phase4.py`)

Made after viewing the real figures. The figures were redrawn from the saved
`results/phase4/estimates.csv`, so no estimate was recomputed.

1. The event-study headline states the result when every primary Holm-adjusted p ≥ 0.05.
   The pulled/pushed title does the same when R1–R3 all have p ≥ 0.05. Otherwise the neutral
   titles are used.
2. Each panel note now gives the 95% CI next to the point estimate.
3. A negative zero ("−0.00") is printed as "0.00".

The blind figures in the repository were redrawn with the same code from the unchanged
`results/phase4_blind/estimates.csv`.

## Not done (would be new analyses, not deviations)

* A pooled model without the prior-level control, to size plain mean reversion.
  Not pre-registered and not run; listed for phase 5.
