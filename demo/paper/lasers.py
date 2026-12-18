"""Shared data loading for the demo paper's figures."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "data"
LASERS = {
    "RIO laser": DATA / "riolaser_phasenoise.csv",
    "TOPTICA laser": DATA / "topticalaser_phasenoise.csv",
}
DECADES = [10.0 ** k for k in range(1, 8)]  # 10 Hz ... 10 MHz (each to 10x)


def load(label: str) -> tuple[np.ndarray, np.ndarray]:
    """Offset frequency (Hz) and raw SSB phase noise (dBc/Hz)."""
    df = pd.read_csv(LASERS[label], comment="#")
    keep = df["offset_Hz"] >= 10.0
    return df["offset_Hz"][keep].to_numpy(), df["phase_noise_raw_dBc_per_Hz"][keep].to_numpy()


def rms_phase_per_decade(label: str) -> np.ndarray:
    """Integrated rms phase (rad) in each decade: sqrt(2 * integral of 10^(L/10) df)."""
    f, L = load(label)
    out = []
    for lo in DECADES:
        m = (f >= lo) & (f <= 10 * lo)
        out.append(np.sqrt(2 * np.trapezoid(10 ** (L[m] / 10), f[m])))
    return np.array(out)


def variance_share_per_decade(label: str) -> np.ndarray:
    """Each decade's share (%) of the laser's total phase variance from 10 Hz to 100 MHz."""
    var = rms_phase_per_decade(label) ** 2
    return 100 * var / var.sum()


def decade_stats(label: str) -> tuple[np.ndarray, np.ndarray]:
    """Mean and standard deviation of L(f) (dBc/Hz) within each decade."""
    f, L = load(label)
    masks = [(f >= lo) & (f < 10 * lo) for lo in DECADES]
    return np.array([L[m].mean() for m in masks]), np.array([L[m].std() for m in masks])


def decade_names() -> list[str]:
    return [f"$10^{k}$" for k in range(1, 8)]
