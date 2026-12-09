# Phase 5 deviations

Changes made **after** the real-label run (`python3 src/robustness.py`, run once).

## Specification and estimates

None. No change to the specification or the estimation code, and no reported number changed.

## Presentation only (`src/figures_phase5.py`)

Made after viewing the real figures. The figures were redrawn from the saved
`results/phase5/estimates.csv` and `lee_bounds.csv`, so no estimate was recomputed.

1. The Lee-bound bars now have end ticks. The QB first-season bounds coincide (trim share 0.3%),
   which made the zero-width bar invisible.
2. The robustness figure's headline states the result when no key test rejects after Holm and no
   sensitivity check has p < 0.05. Otherwise the neutral title is used.

The blind figures were redrawn with the same code from the unchanged blind outputs.
