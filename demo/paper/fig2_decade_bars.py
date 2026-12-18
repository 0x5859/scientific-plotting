#!/usr/bin/env python3
"""Fig. 2 - integrated rms phase per decade, single column (grouped bars)."""
from pathlib import Path

import paperpalette as pp
from lasers import LASERS, decade_names, rms_phase_per_decade

OUT = Path(__file__).resolve().parent / "output"


def main() -> None:
    pp.use()
    fig, ax = pp.figure("single")
    pp.bars(ax, decade_names(), {label: rms_phase_per_decade(label) for label in LASERS})
    ax.set_yscale("log")
    ax.set_ylim(5e-3, 2e1)
    ax.set_xlabel("Decade starting at offset (Hz)")
    ax.set_ylabel("Integrated phase (rad rms)")
    pp.legend(ax, loc="upper right")
    pp.save(fig, OUT / "fig2_decade_bars")


if __name__ == "__main__":
    main()
