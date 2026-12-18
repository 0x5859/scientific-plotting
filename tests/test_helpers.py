import matplotlib.colors as mc
import numpy as np
import pytest

import paperpalette as pp

F = pp.FAMILIES


def hexof(rgba):
    return mc.to_hex(rgba).upper()


@pytest.fixture
def paper(tmp_path):
    (tmp_path / "paperpalette.toml").write_text(
        '[items]\n"A" = "blue"\n"B" = { family = "red", marker = "s" }\n', encoding="utf-8")
    return pp.use(tmp_path)


def test_band_uses_pale_and_sits_below_lines(paper):
    fig, ax = pp.figure()
    poly = pp.band(ax, [0, 1, 2], [0, 0, 0], [1, 2, 1], "A")
    assert hexof(poly.get_facecolor()[0]) == F["blue"]["pale"]
    assert poly.get_zorder() < 2
    assert len(poly.get_edgecolor()) == 0 or poly.get_linewidth()[0] == 0


def test_band_accepts_tone_and_family(paper):
    fig, ax = pp.figure()
    poly = pp.band(ax, [0, 1], [0, 0], [1, 1], "slate", tone="tint")
    assert hexof(poly.get_facecolor()[0]) == F["slate"]["tint"]


def test_errorbar_tones(paper):
    fig, ax = pp.figure()
    c = pp.errorbar(ax, [1, 2], [1, 2], "A", yerr=[0.1, 0.2])
    line, caps, bars = c.lines
    assert hexof(line.get_markerfacecolor()) == F["blue"]["tint"]
    assert hexof(line.get_markeredgecolor()) == F["blue"]["ink"]
    assert line.get_linestyle() == "None"
    assert caps[0].get_markersize() == 2 * pp.TOKENS["capsize"]
    assert hexof(bars[0].get_color()[0]) == F["blue"]["ink"]
    assert c.get_label() == "A"


def test_errorbar_uses_item_marker(paper):
    fig, ax = pp.figure()
    c = pp.errorbar(ax, [1], [1], "B", yerr=[0.1])
    assert c.lines[0].get_marker() == "s"


def test_errorbar_family_has_no_label(paper):
    fig, ax = pp.figure()
    c = pp.errorbar(ax, [1], [1], "green", yerr=[0.1])
    assert c.get_label().startswith("_")


def test_scatter_tones(paper):
    fig, ax = pp.figure()
    coll = pp.scatter(ax, [1, 2], [3, 4], "A")
    assert hexof(coll.get_facecolors()[0]) == F["blue"]["tint"]
    assert hexof(coll.get_edgecolors()[0]) == F["blue"]["ink"]
    assert coll.get_linewidths()[0] == 0.5
    assert coll.get_label() == "A"


def test_bars_plain_by_default(paper):
    fig, ax = pp.figure()
    conts = pp.bars(ax, ["m1", "m2"], {"A": [1, 2], "X": [2, 1]})
    a, x = conts
    assert hexof(a.patches[0].get_facecolor()) == F["blue"]["tint"]
    assert hexof(x.patches[0].get_facecolor()) == F["amber"]["tint"]  # FILL_CYCLE minus blue and red (items)
    for p in a.patches + x.patches:
        assert not p.get_hatch()
        assert hexof(p.get_edgecolor()) == "#000000" and p.get_linewidth() == 0.5
    assert [t.get_text() for t in ax.get_xticklabels()] == ["m1", "m2"]
    assert a.get_label() == "A"


def test_bars_grouped_offsets(paper):
    fig, ax = pp.figure()
    a, x = pp.bars(ax, ["m1", "m2"], {"A": [1, 2], "X": [2, 1]}, width=0.8)
    assert a.patches[0].get_width() == pytest.approx(0.4)
    assert a.patches[0].get_x() + 0.4 == pytest.approx(x.patches[0].get_x())
    centre = (a.patches[0].get_x() + x.patches[0].get_x() + 0.4) / 2
    assert centre == pytest.approx(0.0)


def test_bars_hatch_token(tmp_path):
    (tmp_path / "paperpalette.toml").write_text('[style]\nhatch = true\n[items]\n"A" = "blue"\n')
    pp.use(tmp_path)
    fig, ax = pp.figure()
    (a,) = pp.bars(ax, ["m1"], {"A": [1]})
    assert a.patches[0].get_hatch() == pp.HATCHES["blue"]


def test_bars_white_fill_in_cycle():
    fig, ax = pp.figure()
    conts = pp.bars(ax, ["m"], {"p": [1], "q": [1], "r": [1], "s": [1]}, stacked=True)
    assert hexof(conts[3].patches[0].get_facecolor()) == pp.WHITE


def test_stacked_bars_bottoms(paper):
    fig, ax = pp.figure()
    a, x = pp.bars(ax, ["m1", "m2"], {"A": [1, 2], "X": [2, 1]}, stacked=True)
    assert [p.get_y() for p in x.patches] == [1, 2]
    assert a.patches[0].get_x() == x.patches[0].get_x()


def test_hist_tint_with_black_outline(paper):
    fig, ax = pp.figure()
    _, _, patches = pp.hist(ax, np.random.default_rng(0).normal(size=200), "A")
    p = patches[0]
    assert hexof(p.get_facecolor()) == F["blue"]["tint"]
    assert hexof(p.get_edgecolor()) == "#000000" and p.get_linewidth() == 0.5


def test_boxplot_and_violin_faces(paper):
    rng = np.random.default_rng(1)
    groups = {"A": rng.normal(size=50), "X": rng.normal(size=50)}
    fig, ax = pp.figure()
    parts = pp.boxplot(ax, groups)
    assert hexof(parts["boxes"][0].get_facecolor()) == F["blue"]["tint"]
    assert hexof(parts["medians"][0].get_color()) == "#000000"
    fig, ax = pp.figure()
    parts = pp.violin(ax, groups)
    assert hexof(parts["bodies"][0].get_facecolor()[0]) == F["blue"]["tint"]
    assert [t.get_text() for t in ax.get_xticklabels()] == ["A", "X"]


def test_heatmap_requires_colorbar_figure():
    fig, ax = pp.figure()
    with pytest.raises(ValueError, match="colorbar=True"):
        pp.heatmap(ax, np.zeros((3, 3)))


def test_heatmap_colorbar_inside_canvas():
    fig, ax = pp.figure(colorbar=True)
    before = pp.box_mm(ax)
    im, cbar = pp.heatmap(ax, np.arange(12).reshape(3, 4), label="Power (dB)")
    W, H = fig.get_size_inches() * 25.4
    x0, y0, w, h = cbar.ax.get_position().bounds
    box = ax.get_position().bounds
    T = pp.TOKENS["colorbar"]
    assert (x0 - (box[0] + box[2])) * W == pytest.approx(T["pad"], abs=0.01)
    assert w * W == pytest.approx(T["width"], abs=0.01)
    assert h == pytest.approx(box[3]) and y0 == pytest.approx(box[1])
    assert pp.box_mm(ax) == before
    assert im.get_cmap().name == "pp.blue"
    assert cbar.ax.get_ylabel() == "Power (dB)"


def test_inset_has_no_box_spec_and_is_finalized():
    fig, ax = pp.figure()
    ins = pp.inset(ax, (0.6, 0.6, 0.35, 0.35))
    ins.plot([0, 1], [0, 1])
    assert pp.box_mm(ins) is None
    pp.finalize(fig)
    assert ins.xaxis.get_tick_params(which="major")["direction"] == "out"


def test_callout_hollow_marker(paper):
    fig, ax = pp.figure()
    pp.callout(ax, (1, 1), (2, 0.5), "A", text="Packaged")
    marker = [l for l in ax.lines if l.get_marker() == "o"][0]
    assert hexof(marker.get_markerfacecolor()) == "#FFFFFF"
    assert hexof(marker.get_markeredgecolor()) == F["blue"]["ink"]
    assert any(t.get_text() == "Packaged" for t in ax.texts)


def test_legend_framed(paper):
    fig, ax = pp.figure()
    ax.plot([0, 1], [0, 1], **pp.style("A"))
    leg = pp.legend(ax)
    assert leg.get_frame().get_linewidth() == 0.5
    assert hexof(leg.get_frame().get_edgecolor()) == "#000000"
    assert leg.get_frame_on()


def test_hatch_only_item_cue_drawn_without_token(tmp_path):
    (tmp_path / "paperpalette.toml").write_text(
        '[items]\n"A" = "red"\n"B" = { family = "red", hatch = "//" }\n')
    pp.use(tmp_path)
    fig, ax = pp.figure()
    a, b = pp.bars(ax, ["m"], {"A": [1], "B": [2]})
    assert not a.patches[0].get_hatch()
    assert b.patches[0].get_hatch() == "//"


def test_bars_one_offs_when_items_own_every_family(tmp_path):
    items = "".join(f'"{f}-item" = "{f}"\n' for f in pp.CURVE_CYCLE)
    (tmp_path / "paperpalette.toml").write_text("[items]\n" + items)
    pp.use(tmp_path)
    fig, ax = pp.figure()
    p, q = pp.bars(ax, ["m"], {"p": [1], "q": [2]})
    assert p.patches[0].get_facecolor() != q.patches[0].get_facecolor()
    fig, ax = pp.figure()
    parts = pp.boxplot(ax, {"g1": [1, 2, 3], "g2": [2, 3, 4]})
    assert len(parts["boxes"]) == 2
