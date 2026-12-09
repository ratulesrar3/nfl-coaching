"""Phase 3 figures (static PNGs for the README). Data tables behind each figure are
the p3_*.csv files in data/processed/."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
FIG = ROOT / "figures"
INK, INK2, GRID, SURF = "#191919", "#666666", "#e6e6e6", "#ffffff"
BLUE, ORANGE, AQUA, GRAY = "#257de0", "#f47230", "#00b894", "#9c9c9c"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "text.color": INK, "axes.labelcolor": INK2,
    "axes.edgecolor": GRID, "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False,
    "axes.spines.right": False, "figure.facecolor": SURF, "axes.facecolor": SURF,
})


def title(fig, main, sub):
    h = fig.get_figheight()
    fig.text(0.02, 1 - 0.15 / h, main, fontsize=13, fontweight="bold", va="top", color=INK)
    fig.text(0.02, 1 - 0.45 / h, sub, fontsize=9.5, va="top", color=INK2)


def source(fig, text):
    fig.text(0.02, 0.015, text, fontsize=8, color=INK2, va="bottom")


def fig_turnover():
    t = pd.read_csv(PROC / "p3_transitions.csv")
    t = t[t.season.between(2000, 2025)]
    fl = pd.read_csv(PROC / "change_events.csv")
    hc = fl[(fl.family == "HC") & fl.season.between(2000, 2025)]
    hc = hc[hc.change.isin(["new", "same", "partial"])].assign(new=lambda d: (d.change != "same").astype(int))
    series = {
        "Position coaches": t[t.family.isin(["QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB"])].groupby("season").new.mean(),
        "Coordinators (OC, DC)": t[t.family.isin(["OC", "DC"])].groupby("season").new.mean(),
        "Head coaches": hc.groupby("season").new.mean(),
    }
    fig, ax = plt.subplots(figsize=(9, 5))
    fig.subplots_adjust(left=0.08, right=0.78, top=0.80, bottom=0.14)
    for (name, s), col in zip(series.items(), [BLUE, ORANGE, AQUA]):
        s3 = s.rolling(3, center=True, min_periods=2).mean()
        ax.plot(s.index, s.values * 100, color=col, lw=1, alpha=0.35)
        ax.plot(s3.index, s3.values * 100, color=col, lw=2)
        ax.text(s3.index[-1] + 0.4, s3.values[-1] * 100, f"{name}\n{s3.values[-1]*100:.0f}%", color=INK,
                fontsize=9, va="center")
    ax.set_ylim(0, 60)
    ax.set_xlim(1999.5, 2025.5)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_ylabel("Share of jobs with a new coach")
    title(fig, "Position-coach turnover has risen to more than a third of jobs a year",
          "Share of team-seasons where the lead coach is new vs. the prior season. "
          "Thick line: 3-season average; thin: each season.")
    source(fig, "Head coaches counted as changed when any new head coach was listed (incl. interims). "
               "Source: Wikipedia staff listings, 2000-2025.")
    fig.savefig(FIG / "p3_turnover.png", dpi=200)
    plt.close(fig)


def fig_selection():
    s = pd.read_csv(PROC / "p3_selection.csv")
    s = s[s.measure == "unit performance, t-1"]
    order = ["no change", "promoted, other team", "promoted, same team", "reassigned, same team",
             "lateral, other team", "out of NFL staffs"]
    labels = {"no change": "Coach stayed", "promoted, other team": "Promoted, other team",
              "promoted, same team": "Promoted, same team", "reassigned, same team": "Reassigned, same team",
              "lateral, other team": "Same-level job, other team", "out of NFL staffs": "Out of NFL staffs"}
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.8), sharey=True)
    fig.subplots_adjust(left=0.22, right=0.97, top=0.78, bottom=0.17, wspace=0.12)
    for ax, grp in zip(axes, ["position coaches", "coordinators"]):
        d = s[s.group == grp].set_index("exit_type").loc[order]
        y = range(len(order))[::-1]
        ax.axvline(0, color=GRAY, lw=1)
        for yi, (k, r) in zip(y, d.iterrows()):
            col = BLUE if k.startswith("promoted") else ORANGE if k in ("lateral, other team", "out of NFL staffs", "reassigned, same team") else GRAY
            ax.plot([r.lo, r.hi], [yi, yi], color=col, lw=2, solid_capstyle="round")
            ax.plot(r["mean"], yi, "o", ms=8, color=col, mec=SURF, mew=2)
            ax.text(r.hi + 0.04, yi, f"{r['mean']:+.2f}  (n={int(r.n)})", va="center", fontsize=8.5, color=INK2)
        ax.set_yticks(list(y))
        ax.set_yticklabels([labels[k] for k in order])
        ax.set_xlim(-0.9, 1.5)
        ax.set_title({"position coaches": "Position coaches (QB ... DB)", "coordinators": "Coordinators (OC, DC)"}[grp],
                     fontsize=10.5, color=INK, loc="left")
        ax.set_xlabel("Unit performance the season before (SD vs. league)")
        ax.grid(axis="x", color=GRID, lw=0.8)
    title(fig, "Coaches who are pushed out leave behind bad units; coaches who are promoted away don't",
          "Prior-season performance of the unit the coach led, by how the coach left. Dots: mean; lines: 95% CI.")
    source(fig, "Unit metric per group, z-scored within season (e.g. QB: team EPA/dropback; DB: pass defense EPA). "
               "2000-2025.")
    fig.savefig(FIG / "p3_selection.png", dpi=200)
    plt.close(fig)


def fig_balance():
    b = pd.read_csv(PROC / "p3_player_balance.csv")
    b = b[b.family == "all positions"].set_index("exit_group")
    order = ["control (same coach)", "predecessor promoted", "predecessor lateral/reassigned", "predecessor out of NFL"]
    labels = {"control (same coach)": "Same coach (control)", "predecessor promoted": "New coach: old one promoted away",
              "predecessor lateral/reassigned": "New coach: old one moved sideways",
              "predecessor out of NFL": "New coach: old one out of NFL"}
    fig, ax = plt.subplots(figsize=(9, 3.6))
    fig.subplots_adjust(left=0.33, right=0.95, top=0.72, bottom=0.2)
    y = range(len(order))[::-1]
    ctrl = b.loc["control (same coach)", "mean"]
    ax.axvline(ctrl, color=GRAY, lw=1, ls=(0, (3, 3)))
    for yi, k in zip(y, order):
        r = b.loc[k]
        col = GRAY if k.startswith("control") else BLUE if "promoted" in k else ORANGE
        ax.plot([r.lo, r.hi], [yi, yi], color=col, lw=2, solid_capstyle="round")
        ax.plot(r["mean"], yi, "o", ms=8, color=col, mec=SURF, mew=2)
        ax.text(r.hi + 0.02, yi, f"{r['mean']:+.2f}  (n={int(r.n)})", va="center", fontsize=8.5, color=INK2)
    ax.set_yticks(list(y))
    ax.set_yticklabels([labels[k] for k in order])
    ax.set_xlim(-0.15, 0.6)
    ax.set_xlabel("Player's own performance the season before (SD vs. position, same season)")
    ax.grid(axis="x", color=GRID, lw=0.8)
    title(fig, "Players whose coach was promoted away look like the control group beforehand",
          "Returning players with an isolated new position coach vs. players who kept theirs. Dots: mean; lines: 95% CI.")
    source(fig, "Pooled over QB, RB, WR, TE, DL, LB, DB key metrics. Prior season only; no post-hire outcomes used.")
    fig.savefig(FIG / "p3_player_balance.png", dpi=200)
    plt.close(fig)


def fig_careers():
    c = pd.read_csv(PROC / "p3_career_paths.csv").set_index("family").sort_values("to_coordinator_3y")
    names = {"QB": "Quarterbacks", "RB": "Running backs", "WR": "Wide receivers", "TE": "Tight ends",
             "OL": "Offensive line", "DL": "Defensive line", "LB": "Linebackers", "DB": "Defensive backs"}
    fig, ax = plt.subplots(figsize=(8, 4.4))
    fig.subplots_adjust(left=0.2, right=0.93, top=0.78, bottom=0.14)
    y = range(len(c))
    ax.barh(list(y), c.to_coordinator_3y * 100, color=BLUE, height=0.62)
    for yi, (k, r) in zip(y, c.iterrows()):
        ax.text(r.to_coordinator_3y * 100 + 0.6, yi, f"{r.to_coordinator_3y*100:.0f}%  (of {int(r.n_coaches)})",
                va="center", fontsize=8.5, color=INK2)
    ax.set_yticks(list(y))
    ax.set_yticklabels([names[k] for k in c.index])
    ax.set_xlim(0, 40)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    title(fig, "Quarterback coaches are the coordinator pipeline",
          "Share of first-time NFL position-coach leads (2000-2022) who become an OC/DC or head coach within 3 seasons.")
    source(fig, "Source: Wikipedia staff listings. Head-coach promotions within 3 seasons are 1-3% for every group.")
    fig.savefig(FIG / "p3_career_paths.png", dpi=200)
    plt.close(fig)


def main():
    FIG.mkdir(exist_ok=True)
    fig_turnover()
    fig_selection()
    fig_balance()
    fig_careers()
    print("wrote", sorted(p.name for p in FIG.glob("p3_*.png")))


if __name__ == "__main__":
    main()
