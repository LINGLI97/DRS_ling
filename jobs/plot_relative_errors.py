#!/usr/bin/env python
"""Generate grouped bar plots of the relative error of each method
w.r.t. the best (optimal) objective value per dataset.

relative_error = (best - value) / best,   best = max objective on that dataset.

Missing entries (algorithm did not finish, or Gurobi found no solution) are
skipped and drawn as a small hatched "x" marker at the axis so they are visibly
distinguished from a true zero error.
"""
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

DATASETS = ["CFD", "Patents", "Wikipedia", "XBlock", "DBLP"]
METHODS = [
    "altGurobi", "baseLine", "CGP", "dynSinglePath",
    "greedyPeeling", "greedySinglePaths", "SLP",
]

# None  -> did not finish / no feasible solution (missing).
# Objective values taken from results_tables.tex.
NDRS = {
    "altGurobi":         [0.6667, None,    None,    None,      None],
    "baseLine":          [0.4101, 0.6424,  997.8,   111.9,     100.6],
    "CGP":               [0.6667, 0.08963, 26627.5, 2.630e6,   None],
    "dynSinglePath":     [0.6667, 1.627,   59848.2, 2.630e6,   None],
    "greedyPeeling":     [0.6667, 0.08963, 26627.5, 2.630e6,   None],
    "greedySinglePaths": [0.6667, None,    None,    None,      None],
    "SLP":               [0.6667, None,    11250.2, 4952.2,    None],
}
PDRS = {
    "altGurobi":         [0.6667, None,    None,      None,      None],
    "baseLine":          [0.4101, 1.767,   3108.9,    290.2,     100.6],
    "CGP":               [0.6667, 1.408,   37727.9,   2.630e6,   None],
    "dynSinglePath":     [0.6667, 3.749,   1.072e6,   2.630e6,   38387.4],
    "greedyPeeling":     [0.6667, 1.408,   37727.9,   2.630e6,   None],
    "greedySinglePaths": [0.6667, None,    None,      None,      None],
    "SLP":               [0.6667, None,    157503.0,  18792.5,   None],
}

COLORS = plt.get_cmap("tab10").colors


def relative_errors(values):
    """Return dict method -> list of relative errors (nan where missing)."""
    n = len(DATASETS)
    best = []
    for j in range(n):
        col = [values[m][j] for m in METHODS if values[m][j] is not None]
        best.append(max(col) if col else None)
    errs = {}
    for m in METHODS:
        row = []
        for j in range(n):
            v, b = values[m][j], best[j]
            row.append(np.nan if (v is None or b is None or b == 0) else (b - v) / b)
        errs[m] = row
    return errs


def plot(values, title, outfile):
    errs = relative_errors(values)
    n_ds, n_m = len(DATASETS), len(METHODS)
    x = np.arange(n_ds)
    width = 0.8 / n_m

    fig, ax = plt.subplots(figsize=(11, 5.2))
    for i, m in enumerate(METHODS):
        offset = (i - (n_m - 1) / 2) * width
        vals = np.array(errs[m], dtype=float)
        pos = x + offset
        ax.bar(pos, np.nan_to_num(vals, nan=0.0), width,
               label=m, color=COLORS[i % len(COLORS)],
               edgecolor="black", linewidth=0.3)
        # mark missing entries with an "x" near the baseline
        for xp, v in zip(pos, vals):
            if np.isnan(v):
                ax.plot(xp, 0.01, marker="x", color="0.5", markersize=5,
                        markeredgewidth=1.0, clip_on=False)

    ax.set_xticks(x)
    ax.set_xticklabels(DATASETS)
    ax.set_ylabel("Relative error vs. best objective\n$(\\mathrm{best}-\\mathrm{value})/\\mathrm{best}$")
    ax.set_title(title)
    ax.set_ylim(0, 1.05)
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    ax.legend(ncol=4, fontsize=8, loc="upper center",
              bbox_to_anchor=(0.5, -0.10), frameon=False)
    missing_handle = plt.Line2D([], [], marker="x", color="0.5", linestyle="None",
                                markersize=6, label="no result (— / no sol)")
    ax.add_artist(ax.legend(handles=[missing_handle], loc="upper right",
                            fontsize=8, frameon=False))
    fig.tight_layout()
    fig.savefig(outfile, bbox_inches="tight")
    print("wrote", outfile)


if __name__ == "__main__":
    plot(NDRS, "NDRS: relative error of each method vs. best objective",
         "relative_error_ndrs.pdf")
    plot(PDRS, "PDRS: relative error of each method vs. best objective",
         "relative_error_pdrs.pdf")
