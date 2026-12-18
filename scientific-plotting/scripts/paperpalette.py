#!/usr/bin/env python3
"""paperpalette — one figure design system for a whole paper.

Part of the ``scientific-plotting`` skill (v2). This single file is meant to be
copied into a paper's figures folder (``python paperpalette.py init <dir>``) so
the figures rebuild from the paper alone.

Typical use::

    from pathlib import Path
    import paperpalette as pp

    OUT = Path(__file__).resolve().parent / "output"
    pp.use()                                   # finds paperpalette.toml
    fig, ax = pp.figure("single")              # fixed plot-box size
    ax.plot(x, y, **pp.style("w/ packaging"))  # colour fixed for the paper
    pp.legend(ax)
    pp.save(fig, OUT / "fig2_phase_noise")     # checks, then PDF + PNG

Requires Python 3.11+, matplotlib 3.9+ and numpy (pandas only for the ``xy`` and
``transmission`` CLI commands).
"""

from __future__ import annotations

import copy
import shutil
import sys
import warnings

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python < 3.11
    raise SystemExit("paperpalette needs Python 3.11 or newer (and matplotlib 3.9 or newer)") from None
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Sequence

import matplotlib
import matplotlib.colors as mcolors
import numpy as np
from cycler import cycler
from matplotlib import font_manager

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


# ---------------------------------------------------------------------------
# Style tokens
# ---------------------------------------------------------------------------
# Sizes in pt unless the name says mm. Kept from v1: Arial/Helvetica 7 pt,
# 0.5 pt lines and spines, 450 ppi, TrueType embedding. From the curve
# reference: outward ticks on left + bottom, minor ticks, no grid, framed
# legend, bold lowercase panel letters.
TOKENS: dict = {
    "font_family": ["Arial", "Helvetica"],
    "font_size": 7.0,
    "panel_label_size": 10.0,
    "linewidth": 0.5,
    "axes_linewidth": 0.5,
    "tick_major": 3.0,
    "tick_minor": 1.5,
    "tick_width": 0.5,
    "ticks": "out",
    "minor_ticks": True,
    "grid": False,
    "legend_frame": True,
    "hatch": False,
    "hatch_linewidth": 0.35,
    "marker_size": 4.0,
    "marker_edgewidth": 0.5,
    "capsize": 2.0,
    "dpi": 450,
    "formats": ["pdf", "png"],
    "transparent": False,
    "box_aspect": 0.62,
    "margins": {"left": 12.5, "right": 3.0, "bottom": 9.0, "top": 2.0},  # mm
    "gutter": {"w": 14.0, "h": 10.5},  # mm between plot boxes
    "panel_label_offset": [-11.5, 1.5],  # mm from the box's top-left corner
    "colorbar": {"pad": 1.5, "width": 2.5, "allowance": 16.0},  # mm
    "columns": {"single": 85.0, "onehalf": 120.0, "double": 178.0},  # mm
}

# v1's grid, restored by ``grid = true``.
GRID_MAJOR = {"linestyle": "--", "linewidth": 0.25, "color": "gray", "alpha": 0.5}
GRID_MINOR = {"linestyle": ":", "linewidth": 0.2, "color": "gray", "alpha": 0.5}

_NESTED = {"margins", "gutter", "colorbar", "columns"}
_CHOICES = {"ticks": ("in", "out")}


class PaperFileError(ValueError):
    """``paperpalette.toml`` (or a token override) is invalid."""


class UnknownItemError(KeyError):
    """A label was used as an item but is not registered in ``[items]``."""

    def __str__(self) -> str:  # KeyError would show the repr
        return str(self.args[0]) if self.args else ""


# ---------------------------------------------------------------------------
# The paper: tokens + items, loaded from paperpalette.toml
# ---------------------------------------------------------------------------
PAPER_FILE = "paperpalette.toml"
_ITEM_KEYS = {"family", "linestyle", "marker", "hatch"}


@dataclass(frozen=True)
class Item:
    label: str
    family: str
    linestyle: str = "-"
    marker: str | None = None
    hatch: str | None = None


@dataclass
class Paper:
    name: str
    path: Path | None
    tokens: dict
    items: dict[str, Item] = field(default_factory=dict)


def _merge_tokens(base: dict, overrides: dict, where: str) -> dict:
    tokens = copy.deepcopy(base)
    for key, value in overrides.items():
        if key not in TOKENS or key == "columns":
            allowed = ", ".join(k for k in TOKENS if k != "columns")
            raise PaperFileError(f"{where}: unknown style key {key!r}; allowed keys: {allowed}")
        if key in _NESTED:
            if not isinstance(value, dict) or set(value) - set(TOKENS[key]):
                raise PaperFileError(f"{where}: {key} takes a table with keys {sorted(TOKENS[key])}")
            tokens[key].update({k: float(v) for k, v in value.items()})
        elif key in _CHOICES:
            if value not in _CHOICES[key]:
                raise PaperFileError(f"{where}: {key} must be one of {_CHOICES[key]}, not {value!r}")
            tokens[key] = value
        elif key in ("font_family", "formats"):
            value = [value] if isinstance(value, str) else value
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                raise PaperFileError(f"{where}: {key} takes a string or a list of strings")
            tokens[key] = list(value)
        elif isinstance(TOKENS[key], bool):
            if not isinstance(value, bool):
                raise PaperFileError(f"{where}: {key} must be true or false, not {value!r}")
            tokens[key] = value
        elif isinstance(TOKENS[key], (int, float)):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise PaperFileError(f"{where}: {key} must be a number, not {value!r}")
            tokens[key] = type(TOKENS[key])(value)
        elif isinstance(TOKENS[key], list):
            if not isinstance(value, list) or not all(isinstance(v, (int, float)) for v in value):
                raise PaperFileError(f"{where}: {key} takes a list of numbers")
            tokens[key] = [float(v) for v in value]
        else:
            tokens[key] = value
    return tokens


def _parse_item(label: str, spec, where: str) -> Item:
    if isinstance(spec, str):
        spec = {"family": spec}
    if not isinstance(spec, dict) or "family" not in spec:
        raise PaperFileError(f'{where}: item "{label}" needs a family, e.g. "{label}" = "red"')
    extra = set(spec) - _ITEM_KEYS
    if extra:
        raise PaperFileError(f'{where}: item "{label}" has unknown keys {sorted(extra)}; '
                             f"allowed: {sorted(_ITEM_KEYS)}")
    family = spec["family"]
    if family not in FAMILIES or family in RESERVED:
        usable = [f for f in FAMILIES if f not in RESERVED]
        why = " (slate is reserved for fits, guides and callouts)" if family in RESERVED else ""
        raise PaperFileError(f'{where}: item "{label}" uses family {family!r}{why}; '
                             f"choose from {usable}")
    return Item(label, family, spec.get("linestyle", "-"), spec.get("marker"), spec.get("hatch"))


def _search_paper_file() -> Path | None:
    starts = []
    main = sys.modules.get("__main__")
    main_file = getattr(main, "__file__", None)
    if main_file:
        starts.append(Path(main_file).resolve().parent)
    starts.append(Path.cwd().resolve())
    for start in starts:
        for folder in (start, *start.parents):
            candidate = folder / PAPER_FILE
            if candidate.is_file():
                return candidate
    return None


def load_paper(path: str | Path | None = None, *, search: bool = True) -> Paper:
    """Read a paper file; with no path, search beside the script, then the cwd."""
    if path is None:
        path = _search_paper_file() if search else None
        if path is None:
            return Paper("house", None, copy.deepcopy(TOKENS), {})
    path = Path(path)
    if path.is_dir():
        path = path / PAPER_FILE
    where = str(path)
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise PaperFileError(f"{where}: not valid TOML ({exc})") from exc
    unknown = set(data) - {"paper", "style", "items"}
    if unknown:
        raise PaperFileError(f"{where}: unknown tables {sorted(unknown)}; use [paper], [style], [items]")
    meta = data.get("paper", {})
    tokens = _merge_tokens(TOKENS, data.get("style", {}), where)
    if "columns" in meta:
        cols = meta["columns"]
        if not isinstance(cols, dict) or set(cols) - set(TOKENS["columns"]):
            raise PaperFileError(f"{where}: columns takes keys {sorted(TOKENS['columns'])}")
        tokens["columns"].update({k: float(v) for k, v in cols.items()})
    items: dict[str, Item] = {}
    cues: dict[tuple, str] = {}
    for label, spec in data.get("items", {}).items():
        item = _parse_item(label, spec, where)
        cue = (item.family, item.linestyle, item.marker, item.hatch)
        if cue in cues:
            raise PaperFileError(f'{where}: items "{cues[cue]}" and "{label}" have the same family and cue; '
                                 "give one a different linestyle, marker or hatch")
        cues[cue] = label
        items[label] = item
    name = meta.get("name") or path.resolve().parent.name
    return Paper(name, path, tokens, items)


# Module state: the active paper, plus colours handed out when there is no file.
_ACTIVE: Paper | None = None
_FALLBACK: dict[str, str] = {}
_WARNED_NO_FILE = False


def use(path: str | Path | None = None, *, search: bool = True, **overrides) -> Paper:
    """Activate a paper (or house defaults) and apply its style to matplotlib."""
    global _ACTIVE, _WARNED_NO_FILE
    paper = load_paper(path, search=search)
    if overrides:
        paper.tokens = _merge_tokens(paper.tokens, overrides, "use()")
    _ACTIVE = paper
    _FALLBACK.clear()
    _WARNED_NO_FILE = False
    register_colormaps()
    apply(paper.tokens)
    return paper


def current() -> Paper:
    """The active paper; activates one (searching for a paper file) if needed."""
    return _ACTIVE if _ACTIVE is not None else use()


def _font_available(names: Sequence[str]) -> bool:
    for name in names:
        try:
            font_manager.findfont(font_manager.FontProperties(family=name), fallback_to_default=False)
            return True
        except ValueError:
            continue
    return False


def apply(tokens: dict) -> None:
    """Set matplotlib rcParams from tokens."""
    fonts = list(tokens["font_family"])
    if not _font_available(fonts):
        warnings.warn(f"none of the fonts {fonts} is installed; text will fall back to "
                      "DejaVu Sans and check() will report it", UserWarning, stacklevel=3)
    size = tokens["font_size"]
    tick_dir = tokens["ticks"]
    rc = {
        "font.family": "sans-serif",
        "font.sans-serif": fonts + ["DejaVu Sans"],
        "font.size": size,
        "axes.labelsize": size,
        "axes.titlesize": size,
        "xtick.labelsize": size,
        "ytick.labelsize": size,
        "legend.fontsize": size,
        "figure.titlesize": size,
        "mathtext.fontset": "custom",
        "mathtext.rm": fonts[0],
        "mathtext.sf": fonts[0],
        "mathtext.it": f"{fonts[0]}:italic",
        "mathtext.bf": f"{fonts[0]}:bold",
        "mathtext.cal": fonts[0],
        "mathtext.default": "regular",
        "axes.unicode_minus": True,
        "axes.formatter.use_mathtext": True,
        "text.color": "k",
        "axes.labelcolor": "k",
        "axes.edgecolor": "k",
        "axes.linewidth": tokens["axes_linewidth"],
        "axes.facecolor": "white",
        "figure.facecolor": "white",
        "axes.prop_cycle": cycler(color=[FAMILIES[f]["ink"] for f in CURVE_CYCLE]),
        "axes.grid": bool(tokens["grid"]),
        "grid.linestyle": GRID_MAJOR["linestyle"],
        "grid.linewidth": GRID_MAJOR["linewidth"],
        "grid.color": GRID_MAJOR["color"],
        "grid.alpha": GRID_MAJOR["alpha"],
        "lines.linewidth": tokens["linewidth"],
        "lines.markersize": tokens["marker_size"],
        "lines.markeredgewidth": tokens["marker_edgewidth"],
        "patch.linewidth": tokens["axes_linewidth"],
        "hatch.linewidth": tokens["hatch_linewidth"],
        "hatch.color": "k",
        "errorbar.capsize": tokens["capsize"],
        "legend.frameon": bool(tokens["legend_frame"]),
        "legend.fancybox": False,
        "legend.edgecolor": "k",
        "legend.facecolor": "white",
        "legend.framealpha": 1.0,
        "legend.shadow": False,
        "legend.handlelength": 2.0,
        "image.cmap": "pp.blue",
        "savefig.dpi": tokens["dpi"],
        "savefig.transparent": bool(tokens["transparent"]),
        "savefig.bbox": None,
        "savefig.pad_inches": 0.0,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        "figure.constrained_layout.use": False,
        "figure.autolayout": False,
    }
    for axis in ("x", "y"):
        rc[f"{axis}tick.direction"] = tick_dir
        rc[f"{axis}tick.color"] = "k"
        rc[f"{axis}tick.major.size"] = tokens["tick_major"]
        rc[f"{axis}tick.minor.size"] = tokens["tick_minor"]
        rc[f"{axis}tick.major.width"] = tokens["tick_width"]
        rc[f"{axis}tick.minor.width"] = tokens["tick_width"]
        rc[f"{axis}tick.minor.visible"] = bool(tokens["minor_ticks"])
    rc["xtick.top"], rc["xtick.bottom"] = False, True
    rc["ytick.right"], rc["ytick.left"] = False, True
    matplotlib.rcParams.update(rc)


# ---------------------------------------------------------------------------
# Items: one colour per recurring thing, for the whole paper
# ---------------------------------------------------------------------------
def _item(label: str) -> Item:
    """The registered item, or (with no paper file) a fallback cycle colour."""
    global _WARNED_NO_FILE
    paper = current()
    if label in paper.items:
        return paper.items[label]
    if paper.path is not None:
        raise UnknownItemError(
            f'"{label}" is not an item of this paper. Register it in [items] of {paper.path} '
            f'(e.g. "{label}" = "green") if it recurs across figures, or treat it as a one-off: '
            "pp.cycle() for unordered series, pp.ramp() for sweeps, slate for fits and guides.")
    if label not in _FALLBACK:
        if not _WARNED_NO_FILE:
            warnings.warn("no paperpalette.toml found: colours are handed out in call order and "
                          "won't stay fixed across figures. Run `python paperpalette.py init <dir>`.",
                          UserWarning, stacklevel=3)
            _WARNED_NO_FILE = True
        _FALLBACK[label] = CURVE_CYCLE[len(_FALLBACK) % len(CURVE_CYCLE)]
    return Item(label, _FALLBACK[label])


def _check_tone(tone: str) -> None:
    if tone not in TONES:
        raise ValueError(f"tone must be one of {TONES}, not {tone!r}")


def style(label: str) -> dict:
    """Line keyword arguments for an item: ``ax.plot(x, y, **pp.style("A"))``."""
    item = _item(label)
    tokens = current().tokens
    fam = FAMILIES[item.family]
    kw = {"color": fam["ink"], "label": label, "linestyle": item.linestyle,
          "linewidth": tokens["linewidth"]}
    if item.marker:
        kw.update(marker=item.marker, markersize=tokens["marker_size"],
                  markerfacecolor=fam["tint"], markeredgecolor=fam["ink"],
                  markeredgewidth=tokens["marker_edgewidth"])
    return kw


def _family_of(key: str) -> str | None:
    """Family for an item label or a family name; ``None`` if neither."""
    paper = current()
    if key in paper.items:
        return paper.items[key].family
    if key in FAMILIES or key == "white":
        return key
    return None


def color(key: str, tone: str = "ink") -> str:
    """Hex colour for a registered item or a family name, in one tone."""
    _check_tone(tone)
    if key == "white":
        if tone == "ink":
            raise ValueError('"white" is a fill-only token; use tone="tint" or "pale"')
        return WHITE
    if key in FAMILIES and key not in current().items:
        return FAMILIES[key][tone]
    return FAMILIES[_item(key).family][tone]


def _avoid_families(avoid: Sequence[str] | None) -> set[str]:
    paper = current()
    if avoid is None:
        return {item.family for item in paper.items.values()}
    out = set()
    for key in avoid:
        fam = _family_of(key)
        if fam is None:
            raise UnknownItemError(f'avoid: "{key}" is neither an item nor a family')
        out.add(fam)
    return out


def _pick(pool: Sequence[str], n: int, avoid: Sequence[str] | None) -> list[str]:
    skip = _avoid_families(avoid)
    free = [f for f in pool if f not in skip]
    if n > len(free):
        raise ValueError(f"only {len(free)} families are free of registered items ({free}); "
                         "pass avoid=[items drawn in this figure], or use pp.ramp() for ordered series")
    return free[:n]


def cycle(n: int, *, tone: str = "ink", avoid: Sequence[str] | None = None) -> list[str]:
    """``n`` colours for one-off series, skipping families owned by items."""
    _check_tone(tone)
    return [FAMILIES[f][tone] for f in _pick(CURVE_CYCLE, n, avoid)]


def _fill_cycle(n: int, avoid: Sequence[str] | None = None) -> list[str]:
    """``n`` fill tints for one-off bars/areas (includes white), skipping item families."""
    return [WHITE if f == "white" else FAMILIES[f]["tint"] for f in _pick(FILL_CYCLE, n, avoid)]


# ---------------------------------------------------------------------------
# Layout: figures are sized from the plot box, in millimetres
# ---------------------------------------------------------------------------
MM = 1 / 25.4  # inches per mm


def _column_mm(width) -> float:
    cols = current().tokens["columns"]
    if isinstance(width, str):
        if width not in cols:
            raise ValueError(f"width must be one of {sorted(cols)} or a number of mm, not {width!r}")
        return float(cols[width])
    return float(width)


def _new_figure(w_mm: float, h_mm: float):
    import matplotlib.pyplot as plt

    fig = plt.figure(figsize=(w_mm * MM, h_mm * MM))
    fig._pp_canvas = (w_mm, h_mm)  # restored by finalize(): GUI backends round to pixels
    return fig


def _add_box(fig, left_mm, bottom_mm, w_mm, h_mm, canvas, *, colorbar=False, **kw):
    W, H = canvas
    ax = fig.add_axes((left_mm / W, bottom_mm / H, w_mm / W, h_mm / H), **kw)
    ax._pp_box = (round(w_mm, 4), round(h_mm, 4))
    ax._pp_colorbar = colorbar
    return ax


def figure(width: str | float = "single", *, box_h: float | None = None,
           colorbar: bool = False):
    """One fixed-box axes. ``width``: column name or mm; ``box_h`` in mm."""
    fig, axes = grid(1, 1, width, box_h=box_h, colorbar=colorbar, labels=False)
    return fig, axes[0, 0]


def grid(rows: int, cols: int, width: str | float = "double", *, box_h: float | None = None,
         colorbar: bool = False, sharex: bool = False, sharey: bool = False,
         labels: bool = True, top: float | None = None):
    """``rows`` x ``cols`` equal plot boxes with fixed gutters; returns (fig, axes[r, c])."""
    t = current().tokens
    m, g = t["margins"], t["gutter"]
    cb = t["colorbar"]["allowance"] if colorbar else 0.0
    W = _column_mm(width)
    bw = (W - m["left"] - m["right"] - (cols - 1) * g["w"] - cols * cb) / cols
    if bw <= 0:
        raise ValueError(f"{cols} columns don't fit in {W} mm with the current margins")
    bh = float(box_h) if box_h is not None else round(t["box_aspect"] * bw, 1)
    top_mm = t["margins"]["top"] if top is None else float(top)
    H = m["bottom"] + rows * bh + (rows - 1) * g["h"] + top_mm
    fig = _new_figure(W, H)
    axes = np.empty((rows, cols), dtype=object)
    first = None
    for r in range(rows):
        for c in range(cols):
            share = {}
            if first is not None:
                if sharex:
                    share["sharex"] = first
                if sharey:
                    share["sharey"] = first
            left = m["left"] + c * (bw + cb + g["w"])
            bottom = m["bottom"] + (rows - 1 - r) * (bh + g["h"])
            ax = _add_box(fig, left, bottom, bw, bh, (W, H), colorbar=colorbar, **share)
            if sharex and r < rows - 1:
                ax.tick_params(labelbottom=False)
            if sharey and c > 0:
                ax.tick_params(labelleft=False)
            axes[r, c] = ax
            first = first or ax
    if labels and rows * cols > 1:
        for i, ax in enumerate(axes.flat):
            panel_label(ax, "abcdefghijklmnopqrstuvwxyz"[i])
    return fig, axes


def box_mm(ax) -> tuple[float, float] | None:
    """The (width, height) in mm this axes was created with, or None."""
    return getattr(ax, "_pp_box", None)


def _box_rect_mm(ax) -> tuple[float, float, float, float]:
    W, H = ax.figure.get_size_inches() / MM
    x0, y0, w, h = ax.get_position().bounds
    return x0 * W, y0 * H, w * W, h * H


def panel_label(ax, letter: str):
    """Bold lowercase panel letter at a fixed mm offset from the box's top-left."""
    t = current().tokens
    fig = ax.figure
    W, H = fig.get_size_inches() / MM
    x, y, _, h = _box_rect_mm(ax)
    dx, dy = t["panel_label_offset"]
    return fig.text((x + dx) / W, (y + h + dy) / H, letter, ha="left", va="top",
                    fontsize=t["panel_label_size"], fontweight="bold")


def _is_category_axis(axis) -> bool:
    """Categories (strings, or fixed ticks with their own labels): no minor ticks between them."""
    from matplotlib.category import StrCategoryLocator
    from matplotlib.ticker import FixedLocator, LogFormatter, ScalarFormatter

    loc, fmt = axis.get_major_locator(), axis.get_major_formatter()
    labels_given = not isinstance(fmt, (ScalarFormatter, LogFormatter))  # set_ticks(..., labels)
    return isinstance(loc, StrCategoryLocator) or (isinstance(loc, FixedLocator) and labels_given)


def _finish_axis(ax, axis, name: str, t: dict) -> None:
    from matplotlib.ticker import (AutoMinorLocator, LogFormatterSciNotation, LogLocator,
                                   NullFormatter, NullLocator)

    scale = axis.get_scale()
    if scale == "log":
        lo, hi = sorted(axis.get_view_interval())
        major = [v for v in axis.get_majorticklocs() if lo <= v <= hi]
        skips_decades = any(b / a > 10.5 for a, b in zip(major, major[1:]) if a > 0)
        if skips_decades:  # wide range: an unlabelled tick on every decade instead of 2..9
            axis.set_minor_locator(LogLocator(base=10.0, subs=(1.0,), numticks=999))
        else:
            axis.set_minor_locator(LogLocator(base=10.0, subs=np.arange(2, 10)))
        if len(major) < 2:  # under ~one decade: label minor ticks or the axis has no numbers
            axis.set_minor_formatter(LogFormatterSciNotation(labelOnlyBase=False))
        else:
            axis.set_minor_formatter(NullFormatter())
    elif scale == "linear":
        if t["minor_ticks"] and not _is_category_axis(axis):
            axis.set_minor_locator(AutoMinorLocator(2))
        else:
            axis.set_minor_locator(NullLocator())
    if t["grid"]:
        ax.grid(True, axis=name, which="major", **GRID_MAJOR)
        if scale == "log":
            ax.grid(True, axis=name, which="minor", **GRID_MINOR)


def _all_axes(fig) -> list:
    """Figure axes plus inset (child) axes, depth-first."""
    out = []

    def walk(ax):
        out.append(ax)
        for child in getattr(ax, "child_axes", []):
            walk(child)

    for ax in fig.axes:
        walk(ax)
    return out


def _is_decor(ax) -> bool:
    """Axes drawn by the specimen as an illustration (swatches): no axis rules."""
    return bool(getattr(ax, "_pp_decor", False))


def finalize(fig) -> None:
    """Apply tick, spine, grid and legend rules to every axes (idempotent)."""
    t = current().tokens
    canvas = getattr(fig, "_pp_canvas", None)
    if canvas is not None:
        fig.set_size_inches(canvas[0] * MM, canvas[1] * MM, forward=False)
    for ax in _all_axes(fig):
        if _is_decor(ax):
            continue
        common = dict(direction=t["ticks"], width=t["tick_width"], colors="k")
        if hasattr(ax, "_colorbar"):  # colorbar axes: keep its tick side
            ax.tick_params(which="major", length=t["tick_major"], **common)
            ax.tick_params(which="minor", length=t["tick_minor"], **common)
            for spine in ax.spines.values():
                spine.set_linewidth(t["axes_linewidth"])
            ax._colorbar.outline.set_linewidth(t["axes_linewidth"])
            ax._colorbar.outline.set_edgecolor("k")
            continue
        y_right = ax.yaxis.get_label_position() == "right"
        x_top = ax.xaxis.get_label_position() == "top"
        sides = dict(left=not y_right, right=y_right, bottom=not x_top, top=x_top)
        ax.tick_params(which="major", length=t["tick_major"], **common, **sides)
        ax.tick_params(which="minor", length=t["tick_minor"], **common, **sides)
        for spine in ax.spines.values():
            spine.set_visible(True)
            spine.set_linewidth(t["axes_linewidth"])
            spine.set_edgecolor("k")
        _finish_axis(ax, ax.xaxis, "x", t)
        _finish_axis(ax, ax.yaxis, "y", t)
        leg = ax.get_legend()
        if leg is not None and leg.get_frame_on():
            leg.get_frame().set_linewidth(t["axes_linewidth"])
            leg.get_frame().set_edgecolor("k")


# ---------------------------------------------------------------------------
# Plot helpers: each applies the ink / tint / pale jobs
# ---------------------------------------------------------------------------
# Fixed hatch per family, used only when hatching is on (token or argument).
HATCHES = {"blue": "\\\\\\", "red": "///", "amber": "++", "white": "---",
           "green": "xx", "indigo": "...", "slate": "|||"}


def _is_item(key: str) -> bool:
    """True for a registered item, or (no paper file) any label that isn't a family."""
    paper = current()
    if key in paper.items:
        return True
    return paper.path is None and key not in FAMILIES and key != "white"


def _marker(key: str) -> str:
    paper = current()
    item = paper.items.get(key)
    return item.marker if item and item.marker else "o"


def legend(ax, **kw):
    """A compact legend, framed per the tokens (0.5 pt black, square corners)."""
    t = current().tokens
    kw.setdefault("handlelength", 2.0)
    kw.setdefault("frameon", bool(t["legend_frame"]))
    leg = ax.legend(**kw)
    frame = leg.get_frame()
    frame.set_linewidth(t["axes_linewidth"])
    frame.set_edgecolor("k")
    return leg


def band(ax, x, lo, hi, key: str, *, tone: str = "pale", **kw):
    """Shaded region (uncertainty, highlighted span) behind the lines."""
    kw.setdefault("zorder", 1.0)
    return ax.fill_between(x, lo, hi, facecolor=color(key, tone), edgecolor="none",
                           linewidth=0, **kw)


def errorbar(ax, x, y, key: str, *, yerr=None, xerr=None, label: str | None = None, **kw):
    """Points with error bars: ink bars and marker edge, tint marker face."""
    t = current().tokens
    ink, tint = color(key, "ink"), color(key, "tint")
    if label is None and _is_item(key):
        label = key
    kw.setdefault("linestyle", "none")
    return ax.errorbar(x, y, yerr=yerr, xerr=xerr, marker=kw.pop("marker", _marker(key)),
                       color=ink, ecolor=ink, elinewidth=t["linewidth"],
                       capsize=t["capsize"], capthick=t["linewidth"],
                       markersize=t["marker_size"], markerfacecolor=tint,
                       markeredgecolor=ink, markeredgewidth=t["marker_edgewidth"],
                       label=label, **kw)


def scatter(ax, x, y, key: str, *, label: str | None = None, size: float | None = None, **kw):
    """Scatter points: tint face, ink edge (the ring-and-centre look)."""
    t = current().tokens
    if label is None and _is_item(key):
        label = key
    s = (size or t["marker_size"]) ** 2
    kw.setdefault("zorder", 2.5)
    return ax.scatter(x, y, s=s, marker=kw.pop("marker", _marker(key)),
                      facecolors=color(key, "tint"), edgecolors=color(key, "ink"),
                      linewidths=t["marker_edgewidth"], label=label, **kw)


def _figure_item_families(fig) -> set[str]:
    """Families of registered items already drawn anywhere in ``fig``."""
    items = current().items
    out = set()
    for ax in _all_axes(fig):
        arts = [*ax.lines, *ax.collections, *ax.containers]
        out |= {items[a.get_label()].family for a in arts if a.get_label() in items}
    return out


def _fills(labels: Sequence[str], fig=None) -> list[tuple[str, str]]:
    """(hex, family) per label: items keep their tint, one-offs take the fill cycle.

    One-offs prefer families no item owns; when items own them all, they use families
    not drawn in this figure (the spec's rule), else raise.
    """
    paper = current()
    one_offs = [lb for lb in labels if lb not in paper.items]
    try:
        picked = _pick(FILL_CYCLE, len(one_offs), None)
    except ValueError:
        drawn = {paper.items[lb].family for lb in labels if lb in paper.items}
        if fig is not None:
            drawn |= _figure_item_families(fig)
        free_fams = [f for f in FILL_CYCLE if f not in drawn]
        if len(one_offs) > len(free_fams):
            raise ValueError(f"{len(one_offs)} one-off groups but only {len(free_fams)} colour "
                             "families are free in this figure; register some as items") from None
        picked = free_fams[:len(one_offs)]
    free = iter(picked)
    out = []
    for lb in labels:
        if lb in paper.items:
            fam = paper.items[lb].family
            out.append((FAMILIES[fam]["tint"], fam))
        else:
            fam = next(free)
            out.append((WHITE if fam == "white" else FAMILIES[fam]["tint"], fam))
    return out


def _hatch_for(label: str, family: str, hatch: bool | None) -> str | None:
    item = current().items.get(label)
    if item and item.hatch:  # an item's own hatch is its cue: always drawn
        return item.hatch
    on = current().tokens["hatch"] if hatch is None else hatch
    return HATCHES[family] if on else None


def bars(ax, categories: Sequence[str], series, *, stacked: bool = False,
         width: float = 0.7, hatch: bool | None = None) -> list:
    """Grouped (default) or stacked bars: tint fill, black 0.5 pt outline."""
    t = current().tokens
    labels = list(series)
    fills = _fills(labels, ax.figure)
    x = np.arange(len(categories), dtype=float)
    n = len(labels)
    w = width if stacked else width / n
    bottom = np.zeros(len(categories))
    containers = []
    for i, (lb, (fill, fam)) in enumerate(zip(labels, fills)):
        vals = np.asarray(series[lb], dtype=float)
        pos = x if stacked else x + (i - (n - 1) / 2) * w
        cont = ax.bar(pos, vals, w, bottom=bottom if stacked else None, color=fill,
                      edgecolor="k", linewidth=t["axes_linewidth"],
                      hatch=_hatch_for(lb, fam, hatch), label=lb)
        if stacked:
            bottom = bottom + np.nan_to_num(vals)
        containers.append(cont)
    ax.set_xticks(x, list(categories))
    return containers


def hist(ax, data, key: str, *, bins="auto", label: str | None = None, **kw):
    """Histogram: one tint shape with a black outline."""
    t = current().tokens
    if label is None and _is_item(key):
        label = key
    return ax.hist(data, bins=bins, histtype="stepfilled", facecolor=color(key, "tint"),
                   edgecolor="k", linewidth=t["axes_linewidth"], label=label, **kw)


def _group_fills(groups, fig=None) -> list[str]:
    return [fill for fill, _ in _fills(list(groups), fig)]


def boxplot(ax, groups, **kw):
    """Box plot per group: tint boxes, black lines."""
    t = current().tokens
    lw = t["axes_linewidth"]
    line = {"color": "k", "linewidth": lw}
    parts = ax.boxplot([np.asarray(v, dtype=float) for v in groups.values()],
                       tick_labels=list(groups), patch_artist=True,
                       widths=kw.pop("widths", 0.5),
                       boxprops={"edgecolor": "k", "linewidth": lw},
                       medianprops=line, whiskerprops=line, capprops=line,
                       flierprops={"marker": "o", "markersize": 2.5, "markerfacecolor": "none",
                                   "markeredgecolor": "k", "markeredgewidth": lw}, **kw)
    for box, fill in zip(parts["boxes"], _group_fills(groups, ax.figure)):
        box.set_facecolor(fill)
    return parts


def violin(ax, groups, **kw):
    """Violin per group: tint bodies with a black outline and median."""
    t = current().tokens
    lw = t["axes_linewidth"]
    parts = ax.violinplot([np.asarray(v, dtype=float) for v in groups.values()],
                          showmeans=False, showmedians=True, showextrema=False, **kw)
    for body, fill in zip(parts["bodies"], _group_fills(groups, ax.figure)):
        body.set_facecolor(fill)
        body.set_edgecolor("k")
        body.set_linewidth(lw)
        body.set_alpha(1.0)
    parts["cmedians"].set_color("k")
    parts["cmedians"].set_linewidth(lw)
    ax.set_xticks(np.arange(1, len(groups) + 1), list(groups))
    return parts


def heatmap(ax, Z, *, x=None, y=None, cmap: str = "pp.blue", vmin=None, vmax=None,
            label: str | None = None):
    """Image/mesh with a colorbar placed in the figure's reserved allowance."""
    if not getattr(ax, "_pp_colorbar", False):
        raise ValueError("heatmap needs room for its colorbar: create the figure with "
                         "colorbar=True (pp.figure(..., colorbar=True) or pp.grid(..., colorbar=True))")
    t = current().tokens
    if x is None and y is None:
        im = ax.imshow(Z, cmap=cmap, vmin=vmin, vmax=vmax, aspect="auto", origin="lower",
                       interpolation="nearest")
    else:
        im = ax.pcolormesh(x, y, Z, cmap=cmap, vmin=vmin, vmax=vmax, shading="auto")
    fig = ax.figure
    W, H = fig.get_size_inches() / MM
    bx, by, bw, bh = _box_rect_mm(ax)
    cb = t["colorbar"]
    cax = fig.add_axes(((bx + bw + cb["pad"]) / W, by / H, cb["width"] / W, bh / H))
    cbar = fig.colorbar(im, cax=cax)
    cbar.outline.set_linewidth(t["axes_linewidth"])
    cbar.ax.minorticks_off()
    if label is not None:
        cbar.set_label(label)
    return im, cbar


def inset(ax, bounds: tuple[float, float, float, float]):
    """Inset axes at ``bounds`` (fraction of the parent box); styled by finalize()."""
    ins = ax.inset_axes(bounds)
    ins.set_facecolor("white")
    return ins


def callout(ax, xy, xytext, key: str, *, text: str | None = None) -> None:
    """Hollow circle on a point and a dashed arrow from it to ``xytext``."""
    t = current().tokens
    ink = color(key, "ink")
    size = t["marker_size"]
    ax.plot([xy[0]], [xy[1]], linestyle="none", marker="o", markersize=size,
            markerfacecolor="white", markeredgecolor=ink, markeredgewidth=t["linewidth"],
            zorder=3)
    ax.annotate("", xy=xytext, xytext=xy,
                arrowprops={"arrowstyle": "-|>", "color": ink, "linewidth": t["linewidth"],
                            "linestyle": (0, (3, 2)), "shrinkA": size / 2 + 0.5, "shrinkB": 0,
                            "mutation_scale": 6})
    if text:
        ax.annotate(text, xy=xytext, xytext=(0, -2), textcoords="offset points",
                    ha="center", va="top")


# ---------------------------------------------------------------------------
# Checks: run before every save
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Issue:
    rule: str
    message: str

    def __str__(self) -> str:
        return f"[{self.rule}] {self.message}"


class FigureCheckError(Exception):
    def __init__(self, issues: list[Issue]):
        self.issues = issues
        super().__init__("figure check failed:\n" + "\n".join(f"  {i}" for i in issues))


_CLIP_TOL_PT = 0.5
_LINE_MIN_PT = 0.35
_FONT_RANGE = (5.0, 10.0)


def _palette_rgbs() -> set[tuple[int, int, int]]:
    """Palette tones plus every entry of the palette colormaps (so ramp() colours pass)."""
    hexes = [h for fam in FAMILIES.values() for h in fam.values()] + [WHITE, "#000000"]
    rgbs = {tuple(int(round(v * 255)) for v in mcolors.to_rgb(h)) for h in hexes}
    for cm in _CMAPS.values():
        rgbs.update(tuple(int(round(v * 255)) for v in rgba[:3]) for rgba in cm(np.arange(cm.N)))
    return rgbs


_PALETTE_RGB = _palette_rgbs()


def _allowed_rgb(rgba) -> bool:
    if rgba is None or len(rgba) == 4 and rgba[3] == 0:
        return True
    r, g, b = (int(round(v * 255)) for v in rgba[:3])
    return (r, g, b) in _PALETTE_RGB or (abs(r - g) <= 1 and abs(g - b) <= 1)


def _rgba_list(value) -> list:
    if value is None:
        return []
    if isinstance(value, str):
        return [] if value.lower() == "none" else [mcolors.to_rgba(value)]
    arr = np.asarray(value, dtype=float)
    if arr.ndim == 1:
        return [tuple(arr)] if arr.size in (3, 4) else []
    return [tuple(row) for row in arr]


def _label(artist) -> str:
    lb = artist.get_label() if hasattr(artist, "get_label") else ""
    return lb if lb and not lb.startswith("_") else type(artist).__name__


def _renderer(fig):
    fig.draw_without_rendering()
    if hasattr(fig, "_get_renderer"):
        return fig._get_renderer()
    return fig.canvas.get_renderer()


def _drawn_texts(fig) -> list:
    from matplotlib.text import Text

    return [t for t in fig.findobj(Text)
            if t.get_visible() and t.get_text().strip() and t.figure is fig]


def _ticks_drawn(axis) -> list:
    try:
        ticks = axis._update_ticks()
    except Exception:  # private API: degrade quietly
        return []
    return [t for t in ticks if t.label1.get_visible() and t.label1.get_text()]


def _plot_axes(fig) -> list:
    return [ax for ax in _all_axes(fig) if not _is_decor(ax)]


def _check_clip(fig, renderer, issues):
    fb = fig.bbox
    tol = _CLIP_TOL_PT * fig.dpi / 72
    def outside(bb):
        return (bb.x0 < fb.x0 - tol or bb.y0 < fb.y0 - tol or
                bb.x1 > fb.x1 + tol or bb.y1 > fb.y1 + tol)
    for ax in fig.axes:
        bb = ax.get_tightbbox(renderer)
        if bb is not None and outside(bb):
            sides = [s for s, bad in (("left", bb.x0 < fb.x0 - tol), ("bottom", bb.y0 < fb.y0 - tol),
                                      ("right", bb.x1 > fb.x1 + tol), ("top", bb.y1 > fb.y1 + tol)) if bad]
            mm = max(fb.x0 - bb.x0, fb.y0 - bb.y0, bb.x1 - fb.x1, bb.y1 - fb.y1) / fig.dpi * 25.4
            issues.append(Issue("clip", f"axes content crosses the canvas edge ({', '.join(sides)}) "
                                        f"by {mm:.1f} mm: shorten labels, change units or "
                                        "disable the offset text, or widen the margin"))
    for t in fig.texts:
        if t.get_visible() and t.get_text().strip() and outside(t.get_window_extent(renderer)):
            issues.append(Issue("clip", f"figure text {t.get_text()!r} crosses the canvas edge"))
    for leg in fig.legends:
        if leg.get_visible() and outside(leg.get_window_extent(renderer)):
            issues.append(Issue("clip", "a figure legend crosses the canvas edge: place it inside "
                                        "an axes with pp.legend(ax, ...)"))


def _axes_texts(ax) -> list:
    """Text an axes actually draws: drawn tick labels, axis labels, offset text, own texts."""
    out = []
    if not ax.axison:
        return [t for t in ax.texts if t.get_visible() and t.get_text().strip()]
    for axis in (ax.xaxis, ax.yaxis):
        if not axis.get_visible():
            continue
        for tick in _ticks_drawn(axis):
            out.append(tick.label1)
        for tick in axis._update_ticks() if hasattr(axis, "_update_ticks") else []:
            if tick.label2.get_visible() and tick.label2.get_text():
                out.append(tick.label2)
        out += [axis.label, axis.get_offset_text()]
    out += list(ax.texts) + [ax.title, ax._left_title, ax._right_title]
    return [t for t in out if t.get_visible() and t.get_text().strip()]


def _plain(text) -> str:
    """Readable text for messages ($\\mathdefault{0.5}$ -> 0.5)."""
    s = text.get_text().replace("$", "").replace("\\mathdefault", "").replace("{", "").replace("}", "")
    return s[:25]


def _check_overlap(fig, renderer, issues):
    # 1. neighbouring tick labels on one axis
    for ax in _plot_axes(fig):
        for name, axis in (("x", ax.xaxis), ("y", ax.yaxis)):
            if not (ax.axison and axis.get_visible()):
                continue
            boxes = [t.label1.get_window_extent(renderer) for t in _ticks_drawn(axis)]
            for a, b in zip(boxes, boxes[1:]):
                if a.overlaps(b):
                    issues.append(Issue("overlap", f"{name} tick labels overlap: use fewer ticks "
                                                   "or shorter numbers"))
                    break
    # 2. any two texts from different axes, or a figure text (panel letter) on axes text
    groups = [(ax, _axes_texts(ax)) for ax in _all_axes(fig) if not _is_decor(ax)]
    groups.append((None, [t for t in fig.texts if t.get_visible() and t.get_text().strip()]))
    boxes = [(owner, t, t.get_window_extent(renderer)) for owner, texts in groups for t in texts]
    reported = set()
    for i, (oa, ta, ba) in enumerate(boxes):
        for ob, tb, bb in boxes[i + 1:]:
            if oa is ob and oa is not None:
                continue  # same axes: covered above or by layout
            if ba.overlaps(bb):
                key = (ta.get_text(), tb.get_text())
                if key not in reported:
                    reported.add(key)
                    issues.append(Issue("overlap", f"{_plain(ta)!r} overlaps "
                                                   f"{_plain(tb)!r}: shorten a label, move "
                                                   "the inset, or widen the gutter/colorbar allowance"))


def _check_fonts(fig, issues):
    wanted = {f.lower() for f in current().tokens["font_family"]}
    seen_bad: set[str] = set()
    lo, hi = _FONT_RANGE
    for t in _drawn_texts(fig):
        path = font_manager.findfont(t.get_fontproperties())
        family = font_manager.get_font(path).family_name
        if family.lower() not in wanted and family not in seen_bad:
            seen_bad.add(family)
            issues.append(Issue("font", f"text renders in {family}, not {sorted(wanted)} "
                                        "(font missing, or a fontfamily override)"))
        size = t.get_fontsize()
        if not lo <= size <= hi:
            issues.append(Issue("font_size", f"{t.get_text()[:30]!r} is {size:g} pt; keep text "
                                             f"within {lo:g}-{hi:g} pt"))


def _check_colors(fig, issues):
    from matplotlib.cm import ScalarMappable
    from matplotlib.collections import Collection
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    from matplotlib.text import Text

    bad: dict[str, str] = {}
    for art in fig.findobj(lambda a: isinstance(a, (Line2D, Patch, Collection, Text, ScalarMappable))):
        if not art.get_visible() or (getattr(art, "axes", None) is not None and _is_decor(art.axes)):
            continue
        if isinstance(art, ScalarMappable) and art.get_array() is not None:
            name = art.get_cmap().name
            if not name.startswith("pp."):
                bad.setdefault(f"cmap:{name}", f"{_label(art)} uses colormap {name!r}; "
                                                "use a palette map (pp.<family>, pp.div)")
            if not isinstance(art, Line2D):
                continue
        if isinstance(art, Line2D):
            colors = [art.get_color(), art.get_markerfacecolor(), art.get_markeredgecolor()]
            rgbas = [mcolors.to_rgba(c) for c in colors
                     if not (isinstance(c, str) and c.lower() == "none")]
        elif isinstance(art, Patch):
            rgbas = [art.get_facecolor(), art.get_edgecolor()]
        elif isinstance(art, Collection):
            rgbas = _rgba_list(art.get_facecolor()) + _rgba_list(art.get_edgecolor())
        else:
            rgbas = [mcolors.to_rgba(art.get_color())]
        for rgba in rgbas:
            if not _allowed_rgb(rgba):
                hx = mcolors.to_hex(rgba).upper()
                bad.setdefault(hx, f"{_label(art)} uses {hx}, which isn't a palette tone; "
                                   "use pp.style()/pp.color()/pp.cycle()")
    issues.extend(Issue("color", msg) for msg in bad.values())


def _check_linewidths(fig, issues):
    from matplotlib.lines import Line2D

    for ax in _plot_axes(fig):
        for art in [*ax.lines, *ax.patches, *ax.collections]:
            if not isinstance(art, Line2D) and not any(c[3] > 0 for c in _rgba_list(art.get_edgecolor())):
                continue  # no visible outline
            if hasattr(art, "get_paths") and not isinstance(art, Line2D) and len(art.get_paths()) == 0:
                continue  # empty collection (e.g. a colorbar's unused dividers)
            thin = [lw for lw in np.atleast_1d(art.get_linewidth()) if 0 < lw < _LINE_MIN_PT]
            if thin:
                issues.append(Issue("linewidth", f"{_label(art)} is drawn at {min(thin):g} pt; "
                                                 f"keep lines at least {_LINE_MIN_PT} pt"))


def _check_box(fig, issues):
    for ax in fig.axes:
        spec = box_mm(ax)
        if spec is None:
            continue
        _, _, w, h = _box_rect_mm(ax)
        if abs(w - spec[0]) > 0.1 or abs(h - spec[1]) > 0.1:
            issues.append(Issue("box", f"plot box is {w:.1f} x {h:.1f} mm, created as "
                                       f"{spec[0]:.1f} x {spec[1]:.1f} mm (tight_layout, set_position "
                                       "or a resized canvas breaks the paper's shared box size)"))


def _dash(style) -> str:
    return {"solid": "-", "dashed": "--", "dotted": ":", "dashdot": "-."}.get(style, style)


def _same(c, hx) -> bool:
    return mcolors.to_hex(c).upper() == hx.upper()


def _check_items(fig, issues):
    from matplotlib.container import BarContainer, ErrorbarContainer

    items = current().items
    for ax in _plot_axes(fig):
        for line in ax.lines:
            item = items.get(line.get_label())
            if not item:
                continue
            if not _same(line.get_color(), FAMILIES[item.family]["ink"]):
                issues.append(Issue("item_color", f'"{item.label}" is a {item.family} item but its '
                                                  "line isn't the family ink"))
            elif _dash(line.get_linestyle()) != _dash(item.linestyle) or (
                    item.marker and line.get_marker() != item.marker):
                issues.append(Issue("item_color", f'"{item.label}" is drawn without its cue '
                                                  f"(linestyle {item.linestyle!r}, marker {item.marker!r}); "
                                                  "use **pp.style(label)"))
        for coll in ax.collections:
            item = items.get(coll.get_label())
            edges = _rgba_list(coll.get_edgecolor())
            if item and edges and not _same(edges[0], FAMILIES[item.family]["ink"]) and \
                    not _same(edges[0], "#000000"):
                issues.append(Issue("item_color", f'"{item.label}" markers should have the '
                                                  f"{item.family} ink edge"))
        for cont in ax.containers:
            item = items.get(cont.get_label())
            if not item:
                continue
            fam = FAMILIES[item.family]
            if isinstance(cont, BarContainer):
                if any(not _same(p.get_facecolor(), fam["tint"]) for p in cont.patches):
                    issues.append(Issue("item_color", f'"{item.label}" bars should be the '
                                                      f"{item.family} tint"))
            elif isinstance(cont, ErrorbarContainer) and cont.lines[0] is not None:
                if not _same(cont.lines[0].get_color(), fam["ink"]):
                    issues.append(Issue("item_color", f'"{item.label}" error bars should be the '
                                                      f"{item.family} ink"))


def _check_red_green(fig, issues):
    red, green = FAMILIES["red"]["ink"], FAMILIES["green"]["ink"]
    for ax in _plot_axes(fig):
        plain = [ln for ln in ax.lines
                 if ln.get_linestyle() in ("-", "solid") and ln.get_marker() in (None, "None", "", " ")]
        has_red = any(_same(ln.get_color(), red) for ln in plain)
        has_green = any(_same(ln.get_color(), green) for ln in plain)
        if has_red and has_green:
            issues.append(Issue("red_green", "red and green solid lines share an axes; colour-blind "
                                             "readers may confuse them: give one a dash or marker"))


def check(fig, *, strict: bool = False) -> list[Issue]:
    """Finish the figure, then report anything that breaks the paper's rules."""
    finalize(fig)
    renderer = _renderer(fig)
    issues: list[Issue] = []
    _check_clip(fig, renderer, issues)
    _check_overlap(fig, renderer, issues)
    _check_fonts(fig, issues)
    _check_colors(fig, issues)
    _check_linewidths(fig, issues)
    _check_box(fig, issues)
    _check_items(fig, issues)
    _check_red_green(fig, issues)
    if strict and issues:
        raise FigureCheckError(issues)
    return issues


_FORMAT_SUFFIXES = {".pdf", ".png", ".svg", ".eps", ".tif", ".tiff"}


def save(fig, stem: str | Path, *, formats: Sequence[str] | None = None,
         strict: bool = False) -> list[Path]:
    """Check, then write the fixed canvas in each format (default PDF + PNG at 450 ppi)."""
    t = current().tokens
    for issue in check(fig, strict=strict):
        print(issue, file=sys.stderr)
    stem = Path(stem)
    if stem.suffix.lower() in _FORMAT_SUFFIXES:
        stem = stem.with_suffix("")
    stem.parent.mkdir(parents=True, exist_ok=True)
    paths = []
    for fmt in formats or t["formats"]:
        fmt = fmt.lower().lstrip(".")
        path = stem.parent / f"{stem.name}.{fmt}"
        meta = {"CreationDate": None} if fmt == "pdf" else None
        fig.savefig(path, dpi=t["dpi"], bbox_inches=None, pad_inches=0.0,
                    transparent=bool(t["transparent"]), metadata=meta)
        paths.append(path)
    return paths


# ---------------------------------------------------------------------------
# init: set a paper folder up (or upgrade its copy of this file)
# ---------------------------------------------------------------------------
_TOML_TEMPLATE = '''# paperpalette.toml - one figure style for this paper.
# Figure scripts in or below this folder pick it up with pp.use().

[paper]
name = "{name}"
# Column widths of the target journal in mm (defaults: 85 / 120 / 178).
# columns = {{ single = 85, onehalf = 120, double = 178 }}

[style]
# Override house tokens only when the venue requires it, e.g.:
# font_size = 8
# ticks = "in"
# hatch = true        # greyscale print: hatch bars and areas

[items]
# Things that recur across figures, each pinned to one colour family:
# red, blue, amber, green, indigo (slate is reserved for fits and guides).
# "Device A" = "red"
# "Device B" = {{ family = "red", linestyle = "--" }}
'''


def init(directory: str | Path, *, name: str | None = None, force: bool = False) -> list[Path]:
    """Copy this library into ``directory`` and write a paperpalette.toml template.

    The toml is never overwritten. The library copy is replaced only with
    ``force=True`` (the upgrade path: it can change how existing figures look).
    """
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    lib, toml = target / "paperpalette.py", target / PAPER_FILE
    source = Path(__file__).resolve()
    written = []
    is_self = lib.exists() and lib.resolve() == source
    if lib.exists() and not is_self and not force:
        raise FileExistsError(f"{lib} exists; pass force=True (CLI: --force) to replace it with "
                              f"version {__version__}")
    if not is_self:
        shutil.copy2(source, lib)
        written.append(lib)
    if not toml.exists():
        toml.write_text(_TOML_TEMPLATE.format(name=name or target.resolve().name), encoding="utf-8")
        written.append(toml)
    return written


# ---------------------------------------------------------------------------
# Specimen: one page that shows the whole system
# ---------------------------------------------------------------------------
def _decor_axes(fig, left_mm, bottom_mm, w_mm, h_mm):
    W, H = fig.get_size_inches() / MM
    ax = fig.add_axes((left_mm / W, bottom_mm / H, w_mm / W, h_mm / H))
    ax.set_xlim(0, w_mm)
    ax.set_ylim(0, h_mm)
    ax.set_axis_off()
    ax._pp_decor = True
    return ax


def _swatches(ax, w_mm, h_mm) -> None:
    from matplotlib.patches import Rectangle

    rows = [("Normal", None), ("Deutan", "deutan"), ("Protan", "protan"),
            ("Tritan", "tritan"), ("Greyscale", "grey")]
    label_w, cell, gap, row_h = 15.0, 6.0, 3.0, 4.0
    top = h_mm - 4.0
    x = label_w
    for fam, tones in list(FAMILIES.items()) + [("white", {"tint": WHITE})]:
        hexes = [tones[k] for k in TONES if k in tones]
        ax.text(x, h_mm, fam, va="top", ha="left")
        for r, (_, kind) in enumerate(rows):
            y = top - (r + 1) * (row_h + 1.0)
            for i, hx in enumerate(hexes):
                shown = hx if kind is None else simulate(hx, kind)
                ax.add_patch(Rectangle((x + i * cell, y), cell, row_h, facecolor=shown,
                                       edgecolor="k", linewidth=0.5))
        x += len(hexes) * cell + gap
    for r, (name, _) in enumerate(rows):
        ax.text(0, top - (r + 1) * (row_h + 1.0) + row_h / 2, name, va="center", ha="left")
    ax.text(x + 1.0, top - row_h, "each family:\nink · tint · pale", va="top", ha="left",
            linespacing=1.3)


def _colormap_strips(ax, w_mm, h_mm) -> None:
    names = [f"pp.{f}" for f in FAMILIES] + ["pp.div"]
    gap = 3.0
    strip_w = (w_mm - gap * (len(names) - 1)) / len(names)
    grad = np.linspace(0, 1, 256)[None, :]
    for i, name in enumerate(names):
        x0 = i * (strip_w + gap)
        ax.imshow(grad, cmap=cmap(name), aspect="auto",
                  extent=(x0, x0 + strip_w, h_mm - 3.0, h_mm))
        ax.text(x0, h_mm - 3.6, name, va="top", ha="left")
    ax.set_xlim(0, w_mm)
    ax.set_ylim(0, h_mm)


def _phase_noise(rng):
    f = np.logspace(1, 5, 500)
    lf = np.log10(f)
    base = -28.0 - 25.0 * (lf - 1.0)
    smooth = lambda y: np.convolve(y, np.ones(5) / 5, mode="same")  # noqa: E731
    packed = base + smooth(rng.normal(0, 0.5, f.size))
    bumps = (17 * np.exp(-((lf - 1.55) / 0.35) ** 2) + 8 * np.exp(-((lf - 2.43) / 0.05) ** 2)
             + 6 * np.exp(-((lf - 3.85) / 0.04) ** 2) + 9 * np.exp(-((lf - 4.3) / 0.035) ** 2))
    bare = base + bumps + 4 * np.exp(-((lf - 3.2) / 0.6) ** 2) + smooth(rng.normal(0, 0.8, f.size))
    return f, bare, packed


def _specimen_panels(axes, rng) -> None:
    (a, b, c), (d, e, f_), (g, h, i), (j, k, l_) = axes
    # a: phase-noise style log-x curves (the curve reference's layout)
    fr, bare, packed = _phase_noise(rng)
    a.plot(fr, bare, color=color("red"), label="w/o packaging")
    a.plot(fr, packed, color=color("blue"), label="w/ packaging")
    a.set_xscale("log")
    a.set_xlim(10, 1e5)
    a.set_ylim(-140, 0)
    a.set_xlabel("Frequency offset (Hz)")
    a.set_ylabel("L(f) (dBc/Hz)")
    callout(a, (70, float(np.interp(70, fr, packed))), (70, -100), "blue", text="Packaged")
    legend(a, loc="upper right")
    # b: curves with an uncertainty band and a slate fit
    x = np.linspace(0, 10, 200)
    y = np.exp(-x / 4) * np.cos(2 * x)
    band(b, x, y - 0.12, y + 0.12, "red")
    b.plot(x, y + rng.normal(0, 0.02, x.size), color=color("red"), label="Measured")
    b.plot(x, y, color=color("slate"), linestyle="--", label="Fit")
    b.set_xlabel("Time (ns)")
    b.set_ylabel("Amplitude (a.u.)")
    legend(b, loc="upper right")
    # c: points with error bars
    xs = np.arange(1, 7)
    errorbar(c, xs, 0.8 * xs + rng.normal(0, 0.3, xs.size), "blue", yerr=0.4, label="Device A")
    errorbar(c, xs, 0.5 * xs + rng.normal(0, 0.3, xs.size), "amber", yerr=0.3, label="Device B")
    c.plot(xs, 0.8 * xs, color=color("slate"), linestyle="--")
    c.set_xlabel("Current (mA)")
    c.set_ylabel("Power (mW)")
    legend(c, loc="upper left")
    # d: grouped bars
    bars(d, ["M1", "M2", "M3"], {"Base": [3.1, 2.4, 2.0], "Ours": [4.2, 3.9, 3.3],
                                 "Oracle": [4.8, 4.5, 4.1]})
    d.set_ylim(0, 6.5)
    d.set_ylabel("Throughput (Gb/s)")
    legend(d, loc="upper right", ncols=3, handlelength=1.0, columnspacing=0.8)
    # e: stacked bars (the bar reference's layout)
    bars(e, ["Mixtral", "LLaMA", "Qwen"], {"TP": [62, 0, 0], "EP": [31, 86, 84],
                                           "PP": [1.5, 4, 2.5], "DP": [5.5, 10, 13.5]},
         stacked=True, width=0.45)
    e.set_ylim(0, 130)
    e.set_yticks([0, 50, 100])
    e.set_ylabel("Traffic volume (%)")
    legend(e, loc="upper center", ncols=4, handlelength=1.0, columnspacing=0.8)
    # f: histogram
    hist(f_, rng.normal(0, 1, 600), "blue", bins=24)
    f_.set_xlabel("Residual (pm)")
    f_.set_ylabel("Count")
    # g, h: box and violin
    groups = {"A": rng.normal(1.0, 0.3, 80), "B": rng.normal(1.4, 0.4, 80),
              "C": rng.normal(0.8, 0.2, 80)}
    boxplot(g, groups)
    g.set_ylabel("Linewidth (kHz)")
    violin(h, groups)
    h.set_ylabel("Linewidth (kHz)")
    # i: curve with an inset zoom
    xi = np.linspace(-20, 20, 2000)
    yi = 1 - 0.8 / (1 + (xi / 0.25) ** 2)
    i.plot(xi, yi, color=color("indigo"))
    i.set_xlabel("Detuning (GHz)")
    i.set_ylabel("Transmission")
    i.set_ylim(0, 1.15)
    ins = inset(i, (0.17, 0.2, 0.26, 0.4))
    ins.plot(xi, yi, color=color("indigo"))
    ins.set_xlim(-1, 1)
    ins.set_ylim(0.1, 1.05)
    ins.set_xticks([-1, 0, 1])
    ins.set_yticks([0.5, 1.0])
    # j, k: heatmaps with sequential and diverging maps
    gx, gy = np.meshgrid(np.linspace(-2, 2, 60), np.linspace(-2, 2, 60))
    heatmap(j, np.exp(-(gx ** 2 + gy ** 2)) * 30, x=gx[0], y=gy[:, 0], cmap="pp.blue",
            label="Power (dB)")
    j.set_xlabel("x (mm)")
    j.set_ylabel("y (mm)")
    heatmap(k, gx * np.exp(-(gx ** 2 + gy ** 2) / 2), x=gx[0], y=gy[:, 0], cmap="pp.div",
            vmin=-0.7, vmax=0.7, label="Detuning (GHz)")
    k.set_xlabel("x (mm)")
    k.set_ylabel("y (mm)")
    # l: an ordered sweep from one family's ramp
    xs = np.linspace(0, 1, 100)
    for n, col in enumerate(ramp("green", 5)):
        l_.plot(xs, xs ** (1 + n * 0.6), color=col)
    l_.text(0.05, 0.92, "T = 10…50 K", transform=l_.transAxes, va="top")
    l_.set_xlabel("Drive (a.u.)")
    l_.set_ylabel("Response (a.u.)")


def _specimen_figure():
    """Build the specimen with the active paper's tokens (its items are ignored)."""
    global _ACTIVE
    paper = current()
    saved = _ACTIVE
    _ACTIVE = Paper(paper.name, paper.path, paper.tokens, {})
    try:
        t = paper.tokens
        m, g = t["margins"], t["gutter"]
        cb = t["colorbar"]["allowance"]
        W = _column_mm("double")
        bw = (W - m["left"] - m["right"] - 2 * g["w"]) / 3
        bh = round(t["box_aspect"] * bw, 1)
        bw_cb = (W - m["left"] - m["right"] - 2 * g["w"] - 3 * cb) / 3
        swatch_h, strip_h, band_gap = 31.0, 8.0, 3.0
        head = m["top"] + swatch_h + band_gap + strip_h + 6.0
        H = m["bottom"] + 4 * bh + 3 * g["h"] + head
        fig = _new_figure(W, H)
        content_w = W - m["left"] - m["right"]
        sw = _decor_axes(fig, m["left"] - 10.0, H - m["top"] - swatch_h, content_w + 10.0, swatch_h)
        _swatches(sw, content_w + 10.0, swatch_h)
        st = _decor_axes(fig, m["left"] - 10.0, H - m["top"] - swatch_h - band_gap - strip_h,
                         content_w + 10.0, strip_h)
        _colormap_strips(st, content_w + 10.0, strip_h)
        axes = np.empty((4, 3), dtype=object)
        for r in range(4):
            colorbar_row = r == 3
            w = bw_cb if colorbar_row else bw
            for c in range(3):
                left = m["left"] + c * (w + (cb if colorbar_row else 0.0) + g["w"])
                bottom = m["bottom"] + (3 - r) * (bh + g["h"])
                axes[r, c] = _add_box(fig, left, bottom, w, bh, (W, H), colorbar=colorbar_row)
        for n, ax in enumerate(axes.flat):
            panel_label(ax, "abcdefghijkl"[n])
        _specimen_panels(axes, np.random.default_rng(7))
        finalize(fig)
        return fig
    finally:
        _ACTIVE = saved


def specimen(stem: str | Path = "specimen") -> list[Path]:
    """Write the specimen sheet (palette, colour-vision strips, every plot type)."""
    fig = _specimen_figure()
    global _ACTIVE
    paper = current()
    saved, _ACTIVE = _ACTIVE, Paper(paper.name, paper.path, paper.tokens, {})
    try:
        return save(fig, stem)
    finally:
        _ACTIVE = saved


# ---------------------------------------------------------------------------
# Command line (v1's xy and transmission commands are kept, same flags)
# ---------------------------------------------------------------------------
_V1_CONFIG_KEYS = {"font_name": "font_family", "font_size": "font_size", "linewidth": "linewidth",
                   "grid": "grid", "save_transparent": "transparent", "dpi": "dpi"}


def format_default_axis_label(raw: str) -> str:
    """v1 rule: underscores to spaces, first letter capitalised (sentence case)."""
    text = " ".join(raw.strip().replace("_", " ").split())
    for idx, char in enumerate(text):
        if char.isalpha():
            return f"{text[:idx]}{char.upper()}{text[idx + 1:]}"
    return text


def _v1_overrides(args) -> tuple[dict, bool]:
    import json

    overrides: dict = {}
    legend_on = bool(getattr(args, "legend", False))
    if getattr(args, "config", None):
        try:
            content = json.loads(Path(args.config).read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise SystemExit(f"Invalid JSON config file: {args.config}") from exc
        if not isinstance(content, dict):
            raise SystemExit("Config file must contain a JSON object at the top level.")
        for key, value in content.items():
            if key == "legend":
                legend_on = legend_on or bool(value)
            elif key in _V1_CONFIG_KEYS:
                overrides[_V1_CONFIG_KEYS[key]] = [value] if key == "font_name" else value
            else:
                print(f"note: config key {key!r} is not used by v2 (palette and sizes come from "
                      "paperpalette.toml); ignored", file=sys.stderr)
    if args.font_name:
        overrides["font_family"] = [args.font_name, *TOKENS["font_family"]]
    if args.font_size is not None:
        overrides["font_size"] = args.font_size
    if args.linewidth is not None:
        overrides["linewidth"] = args.linewidth
    if args.grid:
        overrides["grid"] = True
    if args.transparent:
        overrides["transparent"] = True
    return overrides, legend_on


def _parse_floats(raw: str | None, n: int, flag: str):
    if raw is None:
        return None
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    if len(parts) != n:
        raise SystemExit(f"{flag} must have exactly {n} comma-separated values.")
    try:
        return tuple(float(p) for p in parts)
    except ValueError as exc:
        raise SystemExit(f"{flag} must contain numeric values only.") from exc


def _cli_figure(args):
    size_cm = _parse_floats(args.size_cm, 2, "--size-cm")
    rect = _parse_floats(args.axes_rect, 4, "--axes-rect")
    t = current().tokens
    if rect is not None:  # explicit rectangle: no shared box size for this figure
        w_mm, h_mm = (size_cm[0] * 10, size_cm[1] * 10) if size_cm else (120.0, 60.0)
        fig = _new_figure(w_mm, h_mm)
        return fig, fig.add_axes(rect)
    if size_cm is not None:
        box_h = size_cm[1] * 10 - t["margins"]["bottom"] - t["margins"]["top"]
        return figure(size_cm[0] * 10, box_h=box_h)
    return figure("single")


def _load_table(path: str):
    import pandas as pd

    return pd.read_csv(path, sep=None, engine="python", comment="#")


def _cli_series_color(label: str | None) -> str:
    if label and label in current().items:
        return color(label)
    return FAMILIES[CURVE_CYCLE[0]]["ink"]


def _cmd_xy(args) -> int:
    overrides, legend_on = _v1_overrides(args)
    use(**overrides)
    data = _load_table(args.input)
    for col in (args.x_col, args.y_col):
        if col not in data.columns:
            raise SystemExit(f"Column not found: {col}")
    fig, ax = _cli_figure(args)
    x, y = data[args.x_col], data[args.y_col]
    ink = _cli_series_color(args.label)
    if args.kind == "line":
        ax.plot(x, y, color=ink, label=args.label)
    elif args.kind == "scatter":
        fam = next(f for f in FAMILIES if FAMILIES[f]["ink"] == ink)
        scatter(ax, x, y, fam, label=args.label)
    else:
        fam = next(f for f in FAMILIES if FAMILIES[f]["ink"] == ink)
        ax.bar(x, y, color=FAMILIES[fam]["tint"], edgecolor="k",
               linewidth=current().tokens["axes_linewidth"], label=args.label)
    ax.set_xscale(args.xscale)
    ax.set_yscale(args.yscale)
    ax.set_xlabel(args.xlabel if args.xlabel is not None else format_default_axis_label(args.x_col))
    ax.set_ylabel(args.ylabel if args.ylabel is not None else format_default_axis_label(args.y_col))
    if args.title:
        ax.set_title(args.title)
    if legend_on or args.label:
        legend(ax)
    for path in save(fig, args.output_stem, formats=_formats(args.formats)):
        print(path)
    return 0


def _cmd_transmission(args) -> int:
    overrides, legend_on = _v1_overrides(args)
    use(**overrides)
    data = _load_table(args.input)
    if "Wavelength" not in data.columns or "Voltage" not in data.columns:
        raise SystemExit("Transmission mode requires columns named 'Wavelength' and 'Voltage'.")
    fig, ax = _cli_figure(args)
    ax.plot(data["Wavelength"] * 1e9, data["Voltage"], color=_cli_series_color(None),
            label="Transmission")
    ax.set_xscale(args.xscale)
    ax.set_yscale(args.yscale)
    if args.xscale == "linear":
        ax.ticklabel_format(style="plain", axis="x", useOffset=False)
    ax.set_xlabel("Wavelength (nm)")
    ax.set_ylabel("Voltage (V)")
    if args.title:
        ax.set_title(args.title)
    if legend_on:
        legend(ax)
    for path in save(fig, args.output_stem, formats=_formats(args.formats)):
        print(path)
    return 0


def _formats(raw: str | None) -> list[str] | None:
    if raw is None:
        return None
    fmts = [f.strip().lower() for f in raw.split(",") if f.strip()]
    if not fmts:
        raise SystemExit("Pass at least one output format.")
    return fmts


def _build_parser():
    import argparse

    parser = argparse.ArgumentParser(prog="paperpalette.py",
                                     description="One figure design system for a whole paper.")
    parser.add_argument("--version", action="store_true", help="print the library version")
    sub = parser.add_subparsers(dest="command")

    p_init = sub.add_parser("init", help="copy this library into a figures folder + write paperpalette.toml")
    p_init.add_argument("directory")
    p_init.add_argument("--name", help="paper name for the toml (default: folder name)")
    p_init.add_argument("--force", action="store_true", help="replace an existing library copy (upgrade)")

    p_spec = sub.add_parser("specimen", help="write the specimen sheet (PDF + PNG)")
    p_spec.add_argument("--out", default="specimen", help="output path without extension")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", help="optional JSON file with v1-style config overrides")
    common.add_argument("--font-name", help="override font family")
    common.add_argument("--font-size", type=float, help="override font size")
    common.add_argument("--linewidth", type=float, help="override line width")
    common.add_argument("--grid", action="store_true", help="enable v1's grid")
    common.add_argument("--legend", action="store_true", help="draw a legend")
    common.add_argument("--transparent", action="store_true", help="save with a transparent background")
    common.add_argument("--size-cm", help="canvas size as width_cm,height_cm")
    common.add_argument("--axes-rect", help="axes rectangle as left,bottom,width,height (figure fractions)")
    common.add_argument("--formats", help="comma-separated output formats (default: pdf,png)")
    common.add_argument("--xscale", choices=("linear", "log"), default="linear")
    common.add_argument("--yscale", choices=("linear", "log"), default="linear")

    xy = sub.add_parser("xy", parents=[common], help="plot x/y columns from a CSV/TSV table")
    xy.add_argument("input")
    xy.add_argument("--x-col", required=True)
    xy.add_argument("--y-col", required=True)
    xy.add_argument("--kind", choices=("line", "scatter", "bar"), default="line")
    xy.add_argument("--xlabel")
    xy.add_argument("--ylabel")
    xy.add_argument("--title")
    xy.add_argument("--label")
    xy.add_argument("--output-stem", required=True)

    tr = sub.add_parser("transmission", parents=[common],
                        help="plot a transmission spectrum (Wavelength, Voltage columns)")
    tr.add_argument("input")
    tr.add_argument("--title")
    tr.add_argument("--output-stem", required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.version:
        print(__version__)
        return 0
    if args.command == "init":
        for path in init(args.directory, name=args.name, force=args.force):
            print(path)
        return 0
    if args.command == "specimen":
        current()
        for path in specimen(args.out):
            print(path)
        return 0
    if args.command == "xy":
        return _cmd_xy(args)
    if args.command == "transmission":
        return _cmd_transmission(args)
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
