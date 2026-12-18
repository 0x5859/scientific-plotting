#!/usr/bin/env python3
"""Fig. 3 - double column: (a) phase-noise map, (b) per-decade mean and spread."""
from pathlib import Path

import numpy as np

import paperpalette as pp
from lasers import DECADES, LASERS, decade_names, decade_stats, load

OUT = Path(__file__).resolve().parent / "output"


def main() -> None:
    pp.use()
    fig, axes = pp.grid(1, 2, "double", colorbar=True)
    a, b = axes[0]

    # a: both lasers as rows of a map over log-spaced frequency bins
    edges = np.logspace(1, 8, 36)
    rows = []
    for label in LASERS:
        f, L = load(label)
        idx = np.digitize(f, edges) - 1
        rows.append([L[idx == k].mean() for k in range(len(edges) - 1)])
    pp.heatmap(a, np.array(rows), x=edges, y=np.arange(len(LASERS) + 1) - 0.5,
               cmap="pp.slate", label="Phase noise (dBc/Hz)")
    a.set_xscale("log")
    a.set_yticks(range(len(LASERS)), [label.split()[0] for label in LASERS],
                 rotation=90, va="center")
    a.set_xlabel("Offset frequency (Hz)")

    # b: the same lasers keep their colours as points with error bars
    x = np.log10(DECADES) + 0.5
    for k, label in enumerate(LASERS):
        mean, std = decade_stats(label)
        pp.errorbar(b, x + (k - 0.5) * 0.15, mean, label, yerr=std)
    b.set_xticks(np.log10(DECADES), decade_names())
    b.set_xlim(0.8, 8.2)
    b.set_xlabel("Decade starting at offset (Hz)")
    b.set_ylabel("Phase noise (dBc/Hz)")
    pp.legend(b, loc="upper right")
    pp.save(fig, OUT / "fig3_map")


if __name__ == "__main__":
    main()
