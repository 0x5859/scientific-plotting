#!/usr/bin/env python3
"""Fig. 1 - phase noise of both lasers, single column."""
from pathlib import Path

import paperpalette as pp
from lasers import LASERS, load

OUT = Path(__file__).resolve().parent / "output"


def main() -> None:
    pp.use()
    fig, ax = pp.figure("single")
    for label in LASERS:
        ax.plot(*load(label), **pp.style(label))
    ax.set_xscale("log")
    ax.set_xlim(1e1, 1e8)
    ax.set_ylim(-140, 0)
    ax.set_xlabel("Offset frequency (Hz)")
    ax.set_ylabel("Phase noise (dBc/Hz)")
    pp.legend(ax, loc="upper right")
    pp.save(fig, OUT / "fig1_phase_noise")


if __name__ == "__main__":
    main()
