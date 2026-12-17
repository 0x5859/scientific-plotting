from itertools import combinations

import matplotlib
import numpy as np
import pytest
from coloraide import Color

import paperpalette as pp

ALL_HEX = [hx for fam in pp.FAMILIES.values() for hx in fam.values()]


def oklch(hx):
    return Color(hx).convert("oklch")


def test_anchor_hex_exact():
    assert pp.FAMILIES["red"]["ink"] == "#9B2629"
    assert pp.FAMILIES["blue"]["ink"] == "#2166AC"
    assert pp.FAMILIES["blue"]["tint"] == "#96BADE"
    assert pp.FAMILIES["red"]["tint"] == "#F69696"
    assert pp.FAMILIES["amber"]["tint"] == "#F0C08A"
    assert pp.FAMILIES["green"]["pale"] == "#DEF0D8"
    assert pp.FAMILIES["amber"]["ink"] == "#B68C00"
    assert pp.FAMILIES["slate"]["ink"] == "#4E5969"
    assert pp.FAMILIES["indigo"]["ink"] == "#3C2A90"
    assert list(pp.FAMILIES) == ["red", "blue", "amber", "green", "slate", "indigo"]
    assert pp.WHITE == "#FFFFFF"
    assert pp.RESERVED == frozenset({"slate"})
    assert pp.CURVE_CYCLE == ("red", "blue", "amber", "green", "indigo")
    assert pp.FILL_CYCLE == ("blue", "red", "amber", "white", "green", "indigo")


def test_inks_readable_on_white():
    for name, fam in pp.FAMILIES.items():
        assert Color(fam["ink"]).contrast("white") >= 3.0, name


def test_first_four_inks_separate_under_cvd():
    inks = [pp.FAMILIES[f]["ink"] for f in pp.CURVE_CYCLE[:4]]
    for kind in (None, "deutan", "protan", "tritan"):
        for a, b in combinations(inks, 2):
            ca, cb = Color(a), Color(b)
            if kind:
                ca, cb = ca.filter(kind), cb.filter(kind)
            assert ca.delta_e(cb, method="ok") * 100 >= 7.5, (kind, a, b)


def test_tone_lightness_bands():
    for name, fam in pp.FAMILIES.items():
        assert 0.77 <= oklch(fam["tint"])["lightness"] <= 0.87, name
        assert 0.91 <= oklch(fam["pale"])["lightness"] <= 0.94, name


def test_oklab_roundtrip():
    for hx in ALL_HEX + [pp.WHITE, "#000000"]:
        assert pp.from_oklab(pp.to_oklab(hx)) == hx


def test_to_oklab_matches_reference():
    for hx in ALL_HEX:
        ref = Color(hx).convert("oklab")
        ours = pp.to_oklab(hx)
        assert np.allclose(ours, [ref["lightness"], ref["a"], ref["b"]], atol=1e-3)


def test_simulate_grey_is_neutral():
    for hx in ALL_HEX:
        g = pp.simulate(hx, "grey")
        assert g[1:3] == g[3:5] == g[5:7], (hx, g)


def test_simulate_deutan_collapses_red_green_hue():
    # Under deuteranopia red and green inks move much closer than they are.
    red, green = pp.FAMILIES["red"]["ink"], pp.FAMILIES["green"]["ink"]
    normal = Color(red).delta_e(green, method="ok")
    sim = Color(pp.simulate(red, "deutan")).delta_e(pp.simulate(green, "deutan"), method="ok")
    assert sim < 0.5 * normal


def test_simulate_rejects_unknown_kind():
    with pytest.raises(ValueError):
        pp.simulate("#9B2629", "tetartan")


def _lightness(cm, n=256):
    return np.array([pp.to_oklab(cm(t))[0] for t in np.linspace(0, 1, n)])


def test_sequential_cmap_monotonic_lightness():
    for name in pp.FAMILIES:
        L = _lightness(pp.cmap(f"pp.{name}"))
        assert np.all(np.diff(L) < 0), name


def test_sequential_cmap_ends_on_family_tones():
    for name, fam in pp.FAMILIES.items():
        cm = pp.cmap(f"pp.{name}")
        assert matplotlib.colors.to_hex(cm(0.0)).upper() == fam["pale"]
        assert matplotlib.colors.to_hex(cm(1.0)).upper() == fam["ink"]


def test_diverging_cmap_ends_and_middle():
    cm = pp.cmap("pp.div")
    lo, mid, hi = (matplotlib.colors.to_hex(cm(t)) for t in (0.0, 0.5, 1.0))
    assert Color(lo).delta_e(pp.FAMILIES["blue"]["ink"], method="ok") < 0.02
    assert Color(hi).delta_e(pp.FAMILIES["red"]["ink"], method="ok") < 0.02
    assert Color(mid).delta_e("#FFFFFF", method="ok") < 0.02


def test_cmap_unknown_name():
    with pytest.raises(KeyError):
        pp.cmap("pp.teal")


def test_ramp_lengths_and_order():
    r = pp.ramp("blue", 5)
    assert len(r) == 5
    L = [pp.to_oklab(h)[0] for h in r]
    assert all(a > b for a, b in zip(L, L[1:]))
    assert pp.ramp("blue", 1) == [pp.FAMILIES["blue"]["ink"]]
    assert r[-1] == pp.FAMILIES["blue"]["ink"]


def test_colormaps_registered():
    pp.register_colormaps()
    pp.register_colormaps()  # idempotent
    for name in [f"pp.{f}" for f in pp.FAMILIES] + ["pp.div"]:
        assert name in matplotlib.colormaps
