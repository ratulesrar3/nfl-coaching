"""Phase 5 figures: estimates across specifications, and survivorship (retention gaps, Lee bounds).
Called from robustness.py."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "figures"
INK, INK2, GRID, SURF = "#191919", "#666666", "#e6e6e6", "#ffffff"
BLUE, ORANGE, GRAY = "#257de0", "#f47230", "#9c9c9c"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9.5, "text.color": INK, "axes.labelcolor": INK2,
    "axes.edgecolor": GRID, "xtick.color": INK2, "ytick.color": INK, "axes.spines.top": False,
    "axes.spines.right": False, "axes.spines.left": False, "figure.facecolor": SURF, "axes.facecolor": SURF,
})
SPEC = {"baseline": "Phase 4 estimate", "C1_no_prior": "No prior-level control",
        "C2a_half_threshold": "Half volume threshold", "C2b_double_threshold": "Double volume threshold",
        "C3_same_qb": "Same starting QB", "C4_2006on": "Seasons 2006+", "S3_follow": "Follow players to new teams",
        "C5_all_changes_within_side": "All coach changes, within side"}
PLAYER_ROWS = [("spec", n) for n in ["baseline", "C1_no_prior", "C2a_half_threshold", "C2b_double_threshold",
                                     "C3_same_qb", "C4_2006on"]] + [("survivor", "S3_follow")]


def _fmt(x):
    return f"{x + 0.0:+.2f}".replace("-0.00", "0.00").replace("+0.00", "0.00")


def _rows_for(res, name):
    rows = []
    for an, spec in PLAYER_ROWS:
        d = res[(res.analysis == an) & (res.name == name) & (res.spec == spec) & (res.e == "post")]
        if len(d):
            rows.append((SPEC[spec], d.iloc[0], GRAY if spec == "baseline" else BLUE))
    return rows


def _panel(ax, rows, title, sub):
    n = len(rows)
    ax.axvline(0, color=GRAY, lw=1)
    for i, (lab, r, col) in enumerate(rows):
        y = n - 1 - i
        ax.plot([r.ci_lo_sd, r.ci_hi_sd], [y, y], color=col, lw=2, solid_capstyle="round")
        ax.plot(r.beta_sd, y, "o", ms=7, color=col, mec=SURF, mew=1.5)
        ax.text(1.0, y, f"{_fmt(r.beta_sd)}  p={r.p_ri:.2f}", transform=ax.get_yaxis_transform(),
                ha="left", va="center", fontsize=8, color=INK2)
    ax.set_yticks(range(n))
    ax.set_yticklabels([lab for lab, _, _ in rows][::-1], fontsize=8.5)
    ax.tick_params(axis="y", length=0)
    ax.set_ylim(-0.7, n - 0.3)
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.text(0, 1.10, title, transform=ax.transAxes, fontsize=11, fontweight="bold", ha="left")
    ax.text(0, 1.03, sub, transform=ax.transAxes, fontsize=8.5, color=INK2, ha="left")


def make(res, lees, tag=""):
    FIG.mkdir(exist_ok=True)
    blind = tag == "_blind"
    fig, axes = plt.subplots(3, 2, figsize=(15, 14.5))
    fig.subplots_adjust(left=0.17, right=0.91, top=0.89, bottom=0.05, hspace=0.38, wspace=1.15)
    for ax, (name, title, sub) in zip(axes.flat[:4], [("P1", "QB coach", "QB EPA/dropback"),
                                                      ("P2", "WR coach", "WR EPA/target"),
                                                      ("P3", "DL coach", "DL sacks + QB hits per snap"),
                                                      ("P4", "DB coach", "DB passes defensed + INTs per snap")]):
        _panel(ax, _rows_for(res, name), title, sub)

    pooled = _rows_for(res, "R1")
    for an, nm, spec, e, lab, col in [
            ("spec", "R1", "C5_all_changes_within_side", "post", "All coach changes, within side", BLUE),
            ("key", "K1", "within_team", "post", "K1: vs. other groups, same team", ORANGE),
            ("spec", "R2", "baseline", "post", "Pulled (phase 4)", GRAY),
            ("spec", "R2", "C1_no_prior", "post", "Pulled, no prior control", BLUE),
            ("spec", "R3", "baseline", "post", "Pushed (phase 4)", GRAY),
            ("spec", "R3", "C1_no_prior", "post", "Pushed, no prior control", BLUE)]:
        d = res[(res.analysis == an) & (res.name == nm) & (res.spec == spec) & (res.e == e)]
        if len(d):
            pooled.append((lab, d.iloc[0], col))
    _panel(axes.flat[4], pooled, "Pooled position coaches", "Key metric, z-scored within position and season")

    coord = []
    for an, nm, spec, e, lab, col in [
            ("spec", "P5", "baseline", "post", "OC: phase 4 estimate", GRAY),
            ("spec", "P5", "C1_no_prior", "post", "OC: no prior control", BLUE),
            ("spec", "P5", "C4_2006on", "post", "OC: seasons 2006+", BLUE),
            ("spec", "P6", "baseline", "post", "DC: phase 4 estimate", GRAY),
            ("spec", "P6", "C1_no_prior", "post", "DC: no prior control", BLUE),
            ("spec", "P6", "C4_2006on", "post", "DC: seasons 2006+", BLUE),
            ("key", "K2", "within_team", "post", "K2: offense vs. defense, same team", ORANGE),
            ("key", "K3", "within_team_oc", "0", "K3: new OC, 1st season only", ORANGE)]:
        d = res[(res.analysis == an) & (res.name == nm) & (res.spec == spec) & (res.e == e)]
        if len(d):
            coord.append((lab, d.iloc[0], col))
    _panel(axes.flat[5], coord, "Coordinators", "Unit EPA/play (defense: allowed, negated)")
    for ax in axes.flat:
        ax.set_xlabel("Effect, years 1-2 (SD); 95% CI", fontsize=8.5)
    key = res[res.p_holm.notna()]
    sens = res[(res.e == "post") & res.analysis.isin(["spec", "survivor", "altmetric"]) & ~res.spec.str.startswith("S1")
               & ~((res.analysis == "spec") & (res.spec == "baseline"))]
    held = len(key) and (key.p_holm >= 0.05).all() and (sens.p_ri >= 0.05).all()
    head = ("BLIND DRY RUN - treatment labels permuted; not results" if blind else
            "The phase 4 null holds under every robustness check" if held else "Robustness of the phase 4 estimates")
    fig.text(0.02, 0.985, head, fontsize=14, fontweight="bold", va="top")
    fig.text(0.02, 0.962, "Each row re-estimates the years 1-2 effect under one change to the design. Gray: phase 4 "
             "estimate. Blue: specification checks. Orange: pre-registered key tests (Holm-corrected).\n"
             "Dots: estimate in SD of the metric; lines: 95% CI (team-clustered SE, permutation critical value); "
             "p: permutation test, uncorrected.", fontsize=9.5, color=INK2, va="top")
    fig.savefig(FIG / f"p5_robustness{tag}.png", dpi=200)
    plt.close(fig)

    # ---- survivorship
    names = [("P1", "QB"), ("P2", "WR"), ("P3", "DL"), ("P4", "DB"), ("R1", "Pooled")]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 5.2))
    fig.subplots_adjust(left=0.07, right=0.97, top=0.74, bottom=0.14, wspace=0.3)
    for ax in (a1, a2):
        ax.axvline(0, color=GRAY, lw=1)
        ax.grid(axis="x", color=GRID, lw=0.8)
        ax.tick_params(axis="y", length=0)
    ylab = []
    for i, (nm, lab) in enumerate(names):
        for k, (e, col) in enumerate((("e0", GRAY), ("e+1", BLUE))):
            y = (len(names) - 1 - i) + (0.15 if k == 0 else -0.15)
            d = res[(res.name == nm) & (res.spec == f"S1_retention_{e}")]
            if len(d):
                r = d.iloc[0]
                a1.plot([100 * r.ci_lo, 100 * r.ci_hi], [y, y], color=col, lw=2)
                a1.plot(100 * r.beta, y, "o", ms=7, color=col, mec=SURF, mew=1.5)
            lb = lees[(lees.name == nm) & (lees.e == (0 if e == "e0" else 1))]
            if len(lb):
                r = lb.iloc[0]
                a2.plot([r.ci_lo_sd, r.ci_hi_sd], [y, y], color=col, lw=1.2)
                a2.plot([r.lower_sd, r.upper_sd], [y, y], color=col, lw=6, solid_capstyle="butt")
                a2.plot([r.lower_sd, r.upper_sd], [y, y], "|", color=col, ms=14, mew=2)  # visible when bounds coincide
        ylab.append(lab)
    for ax in (a1, a2):
        ax.set_yticks(range(len(names)))
        ax.set_yticklabels(ylab[::-1])
    a1.set_xlabel("Treated minus control, percentage points (95% CI)")
    a2.set_xlabel("Effect, SD of the metric: thick = Lee bounds, thin = 95% CI")
    a1.text(0, 1.04, "Still on the team and above the volume threshold", transform=a1.transAxes,
            fontsize=11, fontweight="bold")
    a2.text(0, 1.04, "Effect among players who would stay either way", transform=a2.transAxes,
            fontsize=11, fontweight="bold")
    a1.plot([], [], "o-", color=GRAY, label="1st season with new coach")
    a1.plot([], [], "o-", color=BLUE, label="2nd season")
    a1.legend(loc="lower left", frameon=False, fontsize=8.5)
    h = fig.get_figheight()
    head = ("BLIND DRY RUN - treatment labels permuted; not results" if blind else
            "Who stays after a new position coach, and what attrition could hide")
    fig.text(0.02, 1 - 0.15 / h, head, fontsize=14, fontweight="bold", va="top")
    fig.text(0.02, 1 - 0.5 / h, "Left: adjusted gap in the share of players still observed (linear probability model). "
             "Right: Lee (2009) bounds trim the arm that keeps more players,\nso both arms compare players who would "
             "have stayed either way; CI from 1,000 team-cluster bootstrap draws.", fontsize=9.5, color=INK2, va="top")
    fig.savefig(FIG / f"p5_survivors{tag}.png", dpi=200)
    plt.close(fig)
