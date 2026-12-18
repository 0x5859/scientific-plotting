#!/usr/bin/env python3
"""Raw phase noise of the RIO and TOPTICA lasers (v1's demo, rebuilt on v2).

Run from anywhere:  python demo/scripts/plot_raw_phase_noise.py
The paper file beside this script pins RIO = red and TOPTICA = blue.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

import paperpalette as pp

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
FILES = {
    "RIO laser": DATA / "riolaser_phasenoise.csv",
    "TOPTICA laser": DATA / "topticalaser_phasenoise.csv",
}


def main() -> None:
    pp.use()
    fig, ax = pp.figure("onehalf")
    for label, path in FILES.items():
        df = pd.read_csv(path, comment="#")
        ax.plot(df["offset_Hz"], df["phase_noise_raw_dBc_per_Hz"], **pp.style(label))
    ax.set_xscale("log")
    ax.set_xlim(1e1, 1e8)
    ax.set_xlabel("Offset frequency (Hz)")
    ax.set_ylabel("Phase noise (dBc/Hz)")
    pp.legend(ax, loc="upper right")
    pp.save(fig, HERE.parent / "output" / "raw_phase_noise")


if __name__ == "__main__":
    main()
