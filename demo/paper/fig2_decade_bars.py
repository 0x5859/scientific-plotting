#!/usr/bin/env python3
"""Fig. 2 - where each laser's phase variance sits, per decade (grouped bars, single column).

Bars need a true zero on a linear axis, so this plots each decade's share (%) of the
laser's total phase variance rather than phase noise in dBc/Hz.
"""
from pathlib import Path

import paperpalette as pp
from lasers import LASERS, decade_names, variance_share_per_decade

OUT = Path(__file__).resolve().parent / "output"


def main() -> None:
    pp.use()
    fig, ax = pp.figure("single")
    pp.bars(ax, decade_names(), {label: variance_share_per_decade(label) for label in LASERS})
    ax.set_ylim(0, 100)
    ax.set_xlabel("Decade starting at offset (Hz)")
    ax.set_ylabel("Share of phase variance (%)")
    pp.legend(ax, loc="upper right")
    pp.save(fig, OUT / "fig2_decade_bars")


if __name__ == "__main__":
    main()
