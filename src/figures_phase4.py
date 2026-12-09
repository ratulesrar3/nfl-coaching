"""Phase 4 figures: event-study panels for the six primary tests, and the pooled
pulled/pushed/placebo comparison. Called from event_study.py."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "figures"
INK, INK2, GRID, SURF, SHADE = "#191919", "#666666", "#e6e6e6", "#ffffff", "#f2f2f2"
BLUE, ORANGE, GRAY = "#257de0", "#f47230", "#9c9c9c"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "text.color": INK, "axes.labelcolor": INK2,
    "axes.edgecolor": GRID, "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False,
    "axes.spines.right": False, "figure.facecolor": SURF, "axes.facecolor": SURF,
})
PANELS = [("P1", "QB coach", "QB EPA/dropback"), ("P2", "WR coach", "WR EPA/target"),
          ("P3", "DL coach", "DL sacks + QB hits per snap"), ("P4", "DB coach", "DB passes defensed + INTs per snap"),
          ("P5", "Offensive coordinator", "Team offense EPA/play"),
          ("P6", "Defensive coordinator", "Team defense EPA/play (lower allowed = better)")]
XLAB = ["2 seasons\nbefore", "Season\nbefore", "1st season,\nnew coach", "2nd season,\nnew coach"]
EPOS = {"-2": 0, "0": 2, "+1": 3}


def _sd(x):
    """Signed 2-decimal string without a negative zero."""
    return f"{x + 0.0:+.2f}".replace("-0.00", "0.00").replace("+0.00", "0.00")


def _series(res, analysis, name):
    d = res[(res.analysis == analysis) & (res.name == name) & res.e.isin(EPOS)].set_index("e")
    xs, ys, lo, hi = [1], [0.0], [0.0], [0.0]
    for e, x in EPOS.items():
        if e in d.index:
            r = d.loc[e]
            b, s = r.beta / r.sd_level, r.se / r.sd_level * r.t_crit_ri
            xs.append(x), ys.append(b), lo.append(b - s), hi.append(b + s)
    o = np.argsort(xs)
    return np.array(xs)[o], np.array(ys)[o], np.array(lo)[o], np.array(hi)[o]


def make(res, tag="", headline=None):
    FIG.mkdir(exist_ok=True)
    blind = tag == "_blind"
    fig, axes = plt.subplots(2, 3, figsize=(13, 8.6), sharey=True)
    fig.subplots_adjust(left=0.07, right=0.98, top=0.78, bottom=0.11, hspace=0.75, wspace=0.12)
    lim = 0.6
    for ax, (name, title, metric) in zip(axes.flat, PANELS):
        ax.axvspan(1.5, 3.5, color=SHADE, zorder=0)
        ax.axhline(0, color=GRAY, lw=1, zorder=1)
        analysis = "primary"
        if name in ("P1", "P2", "P3", "P4"):
            x, y, lo, hi = _series(res, "placebo_hc_change", name)
            lim = max(lim, np.abs(np.r_[lo, hi]).max())
            ax.vlines(x + 0.08, lo, hi, color=GRAY, lw=1.5, zorder=2)
            ax.plot(x + 0.08, y, "-o", color=GRAY, ms=5, lw=1.5, mec=SURF, mew=1.5, zorder=2)
        x, y, lo, hi = _series(res, analysis, name)
        lim = max(lim, np.abs(np.r_[lo, hi]).max())
        ax.vlines(x, lo, hi, color=BLUE, lw=2, zorder=3)
        ax.plot(x, y, "-o", color=BLUE, ms=8, lw=2.5, mec=SURF, mew=2, zorder=4)
        post = res[(res.analysis == analysis) & (res.name == name) & (res.e == "post")]
        if len(post):
            r = post.iloc[0]
            h = r.t_crit_ri * r.se / r.sd_level
            b = r.beta / r.sd_level
            note = (f"Years 1-2: {_sd(b)} SD [{_sd(b - h)}, {_sd(b + h)}]; Holm p = {r.p_holm:.2f}; "
                    f"{int(r.n_treated_events)} events")
            ax.text(0, 1.03, note, transform=ax.transAxes, fontsize=8.5, color=INK)
        ax.text(0, 1.25, title, transform=ax.transAxes, fontsize=11.5, color=INK, fontweight="bold")
        ax.text(0, 1.14, metric, transform=ax.transAxes, fontsize=9, color=INK2)
        ax.set_xticks(range(4))
        ax.set_xticklabels(XLAB, fontsize=8.5)
        ax.set_xlim(-0.4, 3.5)
        ax.grid(axis="y", color=GRID, lw=0.8)
    for ax in axes[:, 0]:
        ax.set_ylabel("Change vs. season before,\nminus control change (SD)")
    lim = np.ceil(lim / 0.2) * 0.2
    axes[0, 0].set_ylim(-lim, lim)
    prim = res[res.primary.astype(bool)]
    if headline is None:
        headline = ("No measurable change after an isolated new position coach or coordinator"
                    if len(prim) and (prim.p_holm >= 0.05).all()
                    else "Change in performance after an isolated new position coach or coordinator")
    head = headline
    if blind:
        head = "BLIND DRY RUN - treatment labels permuted; not results"
    fig.text(0.07, 0.975, head, fontsize=14, fontweight="bold", va="top")
    fig.text(0.07, 0.94,
             "Blue: players (or units) with a new coach, same head coach and coordinator, vs. those who kept their coach. "
             "Gray: coach kept but new head coach.\nDots: adjusted difference; lines: 95% CI (team-clustered SE, permutation critical value). "
             "Shaded: seasons with the new coach.", fontsize=9.5, color=INK2, va="top")
    fig.text(0.07, 0.02, "Adjusted for prior level, age, prior win %, coach tenure, season fixed effects. "
             "Source: nflverse play-by-play 1999-2025; Wikipedia staff listings.", fontsize=8, color=INK2)
    fig.savefig(FIG / f"p4_event_study{tag}.png", dpi=200)
    plt.close(fig)

    # pooled comparison
    rows = [("R1_all_isolated", "All isolated new coaches", BLUE),
            ("R2_pulled", "Old coach promoted away (pulled)", BLUE),
            ("R3_pushed", "Old coach pushed out (pushed)", ORANGE),
            ("PL_hc_change", "Placebo: coach kept, new head coach", GRAY)]
    fig, ax = plt.subplots(figsize=(9, 3.9))
    fig.subplots_adjust(left=0.33, right=0.95, top=0.74, bottom=0.18)
    ax.axvline(0, color=GRAY, lw=1)
    for yi, (an, lab, col) in zip(range(len(rows))[::-1], rows):
        d = res[(res.analysis == an) & (res.e == "post")]
        if not len(d):
            continue
        r = d.iloc[0]
        h = r.t_crit_ri * r.se
        ax.plot([r.beta - h, r.beta + h], [yi, yi], color=col, lw=2, solid_capstyle="round")
        ax.plot(r.beta, yi, "o", ms=8, color=col, mec=SURF, mew=2)
        ax.text(r.beta + h + 0.015, yi, f"{_sd(r.beta)} SD  (p = {r.p_ri:.2f}; {int(r.n_treated_events)} events)",
                va="center", fontsize=8.5, color=INK2)
    ax.set_yticks(range(len(rows))[::-1])
    ax.set_yticklabels([lab for _, lab, _ in rows])
    ax.set_xlim(-0.45, 0.6)
    ax.set_xlabel("Years 1-2 change vs. season before, minus control change (SD of position metric)")
    ax.grid(axis="x", color=GRID, lw=0.8)
    h = fig.get_figheight()
    post = res[res.analysis.isin(["R1_all_isolated", "R2_pulled", "R3_pushed"]) & (res.e == "post")]
    t1 = ("No difference whether the old position coach was promoted away or pushed out"
          if len(post) and (post.p_ri >= 0.05).all() else "Pooled position coaches, by how the old coach left")
    if blind:
        t1 = "BLIND DRY RUN - labels permuted; not results"
    fig.text(0.02, 1 - 0.15 / h, t1, fontsize=13, fontweight="bold", va="top")
    fig.text(0.02, 1 - 0.45 / h, "QB, WR, TE, RB, DL, LB, DB key metrics, z-scored within position and season. "
             "Dots: estimate; lines: 95% CI; p from permutation test.", fontsize=9.5, color=INK2, va="top")
    fig.savefig(FIG / f"p4_pulled_pushed{tag}.png", dpi=200)
    plt.close(fig)
