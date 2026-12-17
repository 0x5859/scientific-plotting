#!/usr/bin/env python3
"""paperpalette — one figure design system for a whole paper.

Part of the ``scientific-plotting`` skill (v2). This single file is meant to be
copied into a paper's figures folder (``python paperpalette.py init <dir>``) so
the figures rebuild from the paper alone.

Typical use::

    import paperpalette as pp
    pp.use()                                   # finds paperpalette.toml
    fig, ax = pp.figure("single")              # fixed plot-box size
    ax.plot(x, y, **pp.style("w/ packaging"))  # colour fixed for the paper
    pp.legend(ax)
    pp.save(fig, "output/fig2_phase_noise")    # checks, then PDF + PNG

Runtime dependencies: matplotlib, numpy (pandas only for the ``xy`` and
``transmission`` CLI commands).
"""

from __future__ import annotations

from typing import Literal, Sequence

import matplotlib
import matplotlib.colors as mcolors
import numpy as np

__version__ = "2.0.0"


# ---------------------------------------------------------------------------
# Palette: hue families with three tones each
# ---------------------------------------------------------------------------
# ink  - lines, marker edges, error bars, text that names a series
# tint - large areas: bars, filled regions, marker faces
# pale - uncertainty bands, highlighted spans, backgrounds
#
# Anchors: red/blue inks from v1's README curves; tints from the colour-block
# references; green tones and blue pale from the diagram reference; slate ink
# from v1's palette; indigo ink from the curve reference. Other tones derived
# in OKLCH (family hue held, lightness/chroma matched to measured siblings).
FAMILIES: dict[str, dict[str, str]] = {
    "red": {"ink": "#9B2629", "tint": "#F69696", "pale": "#FDDEDC"},
    "blue": {"ink": "#2166AC", "tint": "#96BADE", "pale": "#D8E4F0"},
    "amber": {"ink": "#B68C00", "tint": "#F0C08A", "pale": "#F6E4D2"},
    "green": {"ink": "#547E30", "tint": "#C0DEB4", "pale": "#DEF0D8"},
    "slate": {"ink": "#4E5969", "tint": "#C0C8D3", "pale": "#E5E8ED"},
    "indigo": {"ink": "#3C2A90", "tint": "#B8B8EA", "pale": "#E3E4F9"},
}
WHITE = "#FFFFFF"  # fill-only token ("other" categories in bars)
RESERVED = frozenset({"slate"})  # neutral role: fits, guides, callouts
CURVE_CYCLE = ("red", "blue", "amber", "green", "indigo")
FILL_CYCLE = ("blue", "red", "amber", "white", "green", "indigo")
TONES = ("ink", "tint", "pale")


# ---------------------------------------------------------------------------
# Colour maths (OKLab, colour-vision simulation)
# ---------------------------------------------------------------------------
_M1 = np.array([  # linear sRGB -> LMS (Ottosson)
    [0.4122214708, 0.5363325363, 0.0514459929],
    [0.2119034982, 0.6806995451, 0.1073969566],
    [0.0883024619, 0.2817188376, 0.6299787005],
])
_M2 = np.array([  # LMS' -> OKLab
    [0.2104542553, 0.7936177850, -0.0040720468],
    [1.9779984951, -2.4285922050, 0.4505937099],
    [0.0259040371, 0.7827717662, -0.8086757660],
])
_M1_INV = np.linalg.inv(_M1)
_M2_INV = np.linalg.inv(_M2)

# Machado, Oliveira & Fernandes (2009), severity 1.0, applied in linear RGB.
_CVD = {
    "protan": np.array([[0.152286, 1.052583, -0.204868],
                        [0.114503, 0.786281, 0.099216],
                        [-0.003882, -0.048116, 1.051998]]),
    "deutan": np.array([[0.367322, 0.860646, -0.227968],
                        [0.280085, 0.672501, 0.047413],
                        [-0.011820, 0.042940, 0.968881]]),
    "tritan": np.array([[1.255528, -0.076749, -0.178779],
                        [-0.078411, 0.930809, 0.147602],
                        [0.004733, 0.691367, 0.303900]]),
}


def _to_linear(c: np.ndarray) -> np.ndarray:
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _to_srgb(c: np.ndarray) -> np.ndarray:
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055)


def _rgb(color) -> np.ndarray:
    return np.array(mcolors.to_rgb(color), dtype=float)


def _hex(rgb) -> str:
    return mcolors.to_hex(np.clip(rgb, 0.0, 1.0)).upper()


def to_oklab(color) -> tuple[float, float, float]:
    """OKLab (L, a, b) of a hex string or an RGB(A) tuple of floats."""
    lms = _M1 @ _to_linear(_rgb(color))
    lab = _M2 @ np.cbrt(lms)
    return float(lab[0]), float(lab[1]), float(lab[2])


def _oklab_to_rgb(lab) -> np.ndarray:
    lms = (_M2_INV @ np.asarray(lab, dtype=float)) ** 3
    return _to_srgb(_M1_INV @ lms)


def from_oklab(lab) -> str:
    """Uppercase ``#RRGGBB`` for an OKLab triple (clipped to sRGB)."""
    return _hex(_oklab_to_rgb(lab))


def simulate(color, kind: Literal["deutan", "protan", "tritan", "grey"]) -> str:
    """How ``color`` looks under a colour-vision deficiency, or in greyscale."""
    if kind == "grey":
        L = to_oklab(color)[0]
        return _hex(_to_srgb(np.full(3, L ** 3)))
    if kind not in _CVD:
        raise ValueError(f"kind must be deutan, protan, tritan or grey, not {kind!r}")
    lin = _CVD[kind] @ _to_linear(_rgb(color))
    return _hex(_to_srgb(lin))


# ---------------------------------------------------------------------------
# Colormaps built from the palette
# ---------------------------------------------------------------------------
_CMAP_N = 256


def _oklab_ramp(stops: Sequence[tuple[float, str]], n: int = _CMAP_N) -> np.ndarray:
    """``n`` RGB colours interpolated in OKLab through (position, hex) stops."""
    pos = np.array([p for p, _ in stops])
    labs = np.array([to_oklab(h) for _, h in stops])
    t = np.linspace(0.0, 1.0, n)
    out = np.empty((n, 3))
    for i in range(3):
        out[:, i] = np.interp(t, pos, labs[:, i])
    rgb = np.array([_oklab_to_rgb(lab) for lab in out])
    rgb[0], rgb[-1] = _rgb(stops[0][1]), _rgb(stops[-1][1])  # exact ends
    return rgb


def _sequential(family: str) -> mcolors.Colormap:
    f = FAMILIES[family]
    Lp, Lt, Li = (to_oklab(f[k])[0] for k in ("pale", "tint", "ink"))
    t_tint = (Lp - Lt) / (Lp - Li)  # place the tint so lightness falls evenly
    rgb = _oklab_ramp([(0.0, f["pale"]), (t_tint, f["tint"]), (1.0, f["ink"])])
    return mcolors.ListedColormap(rgb, name=f"pp.{family}")


def _diverging() -> mcolors.Colormap:
    b, r = FAMILIES["blue"], FAMILIES["red"]
    tb = 0.5 * (to_oklab(b["tint"])[0] - to_oklab(b["ink"])[0]) / (1 - to_oklab(b["ink"])[0])
    tr = 0.5 * (to_oklab(r["tint"])[0] - to_oklab(r["ink"])[0]) / (1 - to_oklab(r["ink"])[0])
    rgb = _oklab_ramp([(0.0, b["ink"]), (tb, b["tint"]), (0.5, WHITE),
                       (1.0 - tr, r["tint"]), (1.0, r["ink"])])
    return mcolors.ListedColormap(rgb, name="pp.div")


def _build_cmaps() -> dict[str, mcolors.Colormap]:
    maps = {f"pp.{name}": _sequential(name) for name in FAMILIES}
    maps["pp.div"] = _diverging()
    return maps


_CMAPS = _build_cmaps()


def cmap(name: str) -> mcolors.Colormap:
    """``pp.<family>`` (pale -> ink, sequential) or ``pp.div`` (blue-white-red)."""
    try:
        return _CMAPS[name]
    except KeyError:
        raise KeyError(f"unknown colormap {name!r}; choose from {sorted(_CMAPS)}") from None


def register_colormaps() -> None:
    """Make the palette colormaps usable by name in matplotlib (idempotent)."""
    for name, cm in _CMAPS.items():
        if name not in matplotlib.colormaps:
            matplotlib.colormaps.register(cm, name=name)


def ramp(family: str, n: int, *, lo: float = 0.35, hi: float = 1.0) -> list[str]:
    """``n`` colours from one family's sequential map, light to dark (for sweeps)."""
    if n < 1:
        raise ValueError("n must be at least 1")
    cm = cmap(f"pp.{family}")
    ts = [hi] if n == 1 else np.linspace(lo, hi, n)
    return [_hex(cm(t)[:3]) for t in ts]


def use(path=None, *, search=True, **overrides):
    return None
