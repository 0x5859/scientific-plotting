import numpy as np
import pytest
from matplotlib.ticker import AutoMinorLocator, LogLocator, NullFormatter, NullLocator

import paperpalette as pp

T = pp.TOKENS
L, R, B, TOP = (T["margins"][k] for k in ("left", "right", "bottom", "top"))


def box_in_mm(ax):
    fig = ax.figure
    w_mm, h_mm = fig.get_size_inches() * 25.4
    x0, y0, w, h = ax.get_position().bounds
    return x0 * w_mm, y0 * h_mm, w * w_mm, h * h_mm


def canvas_mm(fig):
    return tuple(fig.get_size_inches() * 25.4)


def test_single_figure_canvas_and_box_mm():
    fig, ax = pp.figure("single")
    bw = 85.0 - L - R
    bh = round(T["box_aspect"] * bw, 1)
    assert pp.box_mm(ax) == pytest.approx((bw, bh))
    assert canvas_mm(fig) == pytest.approx((85.0, B + bh + TOP))
    x, y, w, h = box_in_mm(ax)
    assert (x, y, w, h) == pytest.approx((L, B, bw, bh), abs=0.01)


def test_box_identical_despite_tick_labels():
    f1, a1 = pp.figure("single")
    a1.plot([0, 1], [0, 1])
    f2, a2 = pp.figure("single")
    a2.plot([0, 1], [-120.5, -0.25])
    pp.finalize(f1), pp.finalize(f2)
    assert a1.get_position().bounds == a2.get_position().bounds


def test_width_accepts_mm_and_columns():
    assert canvas_mm(pp.figure(100.0)[0])[0] == pytest.approx(100.0)
    assert canvas_mm(pp.figure("double")[0])[0] == pytest.approx(178.0)
    assert canvas_mm(pp.figure("onehalf")[0])[0] == pytest.approx(120.0)
    with pytest.raises(ValueError, match="single"):
        pp.figure("triple")


def test_explicit_box_height():
    fig, ax = pp.figure("single", box_h=30.0)
    assert pp.box_mm(ax)[1] == 30.0
    assert canvas_mm(fig)[1] == pytest.approx(B + 30.0 + TOP)


def test_paper_columns_used(tmp_path):
    (tmp_path / "paperpalette.toml").write_text("[paper]\ncolumns = { single = 88 }\n")
    pp.use(tmp_path)
    assert canvas_mm(pp.figure("single")[0])[0] == pytest.approx(88.0)


def test_grid_equal_boxes_and_gutters():
    fig, axes = pp.grid(2, 3, "double")
    assert axes.shape == (2, 3)
    sizes = {pp.box_mm(a) for a in axes.flat}
    assert len(sizes) == 1
    gw, gh = T["gutter"]["w"], T["gutter"]["h"]
    x0, y0, w, h = box_in_mm(axes[0, 0])
    x1 = box_in_mm(axes[0, 1])[0]
    y1, h1 = box_in_mm(axes[1, 0])[1], box_in_mm(axes[1, 0])[3]
    assert x1 - (x0 + w) == pytest.approx(gw, abs=0.01)
    assert y0 - (y1 + h1) == pytest.approx(gh, abs=0.01)
    assert canvas_mm(fig)[0] == pytest.approx(178.0)
    right_edge = box_in_mm(axes[0, 2])[0] + box_in_mm(axes[0, 2])[2]
    assert right_edge == pytest.approx(178.0 - R, abs=0.01)


def test_grid_top_override():
    fig, axes = pp.grid(1, 2, "double", top=40.0)
    x, y, w, h = box_in_mm(axes[0, 0])
    assert canvas_mm(fig)[1] - (y + h) == pytest.approx(40.0, abs=0.01)


def test_grid_panel_labels_row_major():
    fig, axes = pp.grid(2, 3, "double")
    texts = [t for t in fig.texts]
    assert [t.get_text() for t in texts] == list("abcdef")
    assert all(t.get_fontweight() == "bold" and t.get_fontsize() == 10 for t in texts)


def test_grid_without_labels():
    fig, _ = pp.grid(1, 2, labels=False)
    assert fig.texts == []


def test_panel_label_position():
    fig, ax = pp.figure("single")
    t = pp.panel_label(ax, "b")
    W, H = canvas_mm(fig)
    x, y = t.get_position()
    dx, dy = T["panel_label_offset"]
    assert x * W == pytest.approx(L + dx, abs=0.01)
    assert y * H == pytest.approx(B + pp.box_mm(ax)[1] + dy, abs=0.01)
    assert t.get_va() == "top" and t.get_ha() == "left"


def test_grid_sharex_hides_inner_labels():
    fig, axes = pp.grid(2, 2, sharex=True, sharey=True)
    assert axes[0, 0].xaxis.get_tick_params()["labelbottom"] is False
    assert axes[1, 0].xaxis.get_tick_params().get("labelbottom", True) is True
    assert axes[0, 1].yaxis.get_tick_params()["labelleft"] is False
    assert axes[0, 0].get_shared_x_axes().joined(axes[0, 0], axes[1, 1])


def test_colorbar_allowance_keeps_box_consistent():
    _, plain = pp.figure("single")
    _, a = pp.figure("single", colorbar=True)
    _, b = pp.figure("single", colorbar=True)
    assert pp.box_mm(a)[0] == pytest.approx(pp.box_mm(plain)[0] - T["colorbar"]["allowance"])
    assert pp.box_mm(a) == pp.box_mm(b)


def test_box_mm_none_for_foreign_axes():
    import matplotlib.pyplot as plt

    _, ax = plt.subplots()
    assert pp.box_mm(ax) is None


def test_finalize_styles_linear_axis():
    fig, ax = pp.figure()
    ax.plot([0, 1], [0, 1])
    pp.finalize(fig)
    assert isinstance(ax.xaxis.get_minor_locator(), AutoMinorLocator)
    major = ax.xaxis.get_tick_params(which="major")
    assert major["direction"] == "out" and major["length"] == 3.0 and major["width"] == 0.5
    assert major["top"] is False
    assert ax.yaxis.get_tick_params(which="major")["right"] is False
    assert ax.xaxis.get_tick_params(which="minor")["length"] == 1.5
    for spine in ax.spines.values():
        assert spine.get_visible() and spine.get_linewidth() == 0.5
        assert spine.get_edgecolor()[:3] == (0.0, 0.0, 0.0)


def test_finalize_styles_log_axis_set_late():
    fig, ax = pp.figure()
    ax.plot([10, 1e5], [-20, -130])
    ax.set_xscale("log")
    pp.finalize(fig)
    loc = ax.xaxis.get_minor_locator()
    assert isinstance(loc, LogLocator)
    assert np.array_equal(loc._subs, np.arange(2, 10))
    assert isinstance(ax.xaxis.get_minor_formatter(), NullFormatter)
    assert ax.xaxis.get_tick_params(which="minor")["direction"] == "out"


def test_finalize_no_minor_ticks_on_categorical_axis():
    fig, ax = pp.figure()
    ax.bar(["a", "b", "c"], [1, 2, 3])
    pp.finalize(fig)
    assert isinstance(ax.xaxis.get_minor_locator(), NullLocator)
    assert isinstance(ax.yaxis.get_minor_locator(), AutoMinorLocator)


def test_finalize_minor_ticks_token_off(tmp_path):
    (tmp_path / "paperpalette.toml").write_text("[style]\nminor_ticks = false\n")
    pp.use(tmp_path)
    fig, ax = pp.figure()
    ax.plot([0, 1], [0, 1])
    pp.finalize(fig)
    assert isinstance(ax.xaxis.get_minor_locator(), NullLocator)


def test_finalize_grid_token_restores_v1_grid(tmp_path):
    (tmp_path / "paperpalette.toml").write_text("[style]\ngrid = true\n")
    pp.use(tmp_path)
    fig, ax = pp.figure()
    ax.plot([10, 1000], [1, 2])
    ax.set_xscale("log")
    pp.finalize(fig)
    major = ax.get_xgridlines()[0]
    assert major.get_visible() and major.get_linestyle() == "--" and major.get_linewidth() == 0.25
    assert ax.xaxis.get_tick_params(which="minor")["gridOn"] is True


def test_finalize_twinx_keeps_right_ticks():
    fig, ax = pp.figure()
    ax2 = ax.twinx()
    pp.finalize(fig)
    assert ax2.yaxis.get_tick_params(which="major")["right"] is True


def test_finalize_idempotent():
    fig, ax = pp.figure()
    ax.plot([0, 1], [0, 1])
    pp.finalize(fig)
    first = ax.xaxis.get_tick_params(which="major")
    pp.finalize(fig)
    assert ax.xaxis.get_tick_params(which="major") == first


def test_finalize_wide_log_axis_ticks_every_decade():
    fig, ax = pp.figure()
    ax.plot([0, 1], [1e-13, 1.0])
    ax.set_yscale("log")
    ax.set_ylim(1e-13, 1.0)
    pp.finalize(fig)
    fig.draw_without_rendering()
    major = ax.yaxis.get_majorticklocs()
    minor = ax.yaxis.get_minorticklocs()
    shown = {round(np.log10(v)) for v in np.concatenate([major, minor]) if 1e-13 <= v <= 1.0}
    assert set(range(-13, 1)) <= shown  # every decade has a tick, labelled or not


def _labelled_ticks(axis):
    lo, hi = sorted(axis.get_view_interval())
    out = []
    for locs, fmt in ((axis.get_majorticklocs(), axis.get_major_formatter()),
                      (axis.get_minorticklocs(), axis.get_minor_formatter())):
        locs = [v for v in locs if lo <= v <= hi]
        fmt.set_locs(locs)
        out += [fmt(v, i) for i, v in enumerate(locs) if fmt(v, i)]
    return out


def test_finalize_narrow_log_axis_keeps_labels():
    for lo, hi in ((2, 8), (1500, 1600)):
        fig, ax = pp.figure()
        ax.plot([lo, hi], [0, 1])
        ax.set_xscale("log")
        ax.set_xlim(lo, hi)
        pp.finalize(fig)
        fig.draw_without_rendering()
        assert len(_labelled_ticks(ax.xaxis)) >= 2, (lo, hi)


def test_finalize_keeps_minor_ticks_with_explicit_numeric_ticks():
    fig, ax = pp.figure()
    ax.plot([0, 1], [0, 100])
    ax.set_yticks([0, 50, 100])
    pp.finalize(fig)
    assert isinstance(ax.yaxis.get_minor_locator(), AutoMinorLocator)


def test_finalize_no_minor_ticks_between_labelled_categories():
    fig, ax = pp.figure()
    pp.bars(ax, ["M1", "M2", "M3"], {"Ours": [1, 2, 3]})
    pp.finalize(fig)
    assert isinstance(ax.xaxis.get_minor_locator(), NullLocator)
    fig, ax = pp.figure()
    ax.plot([0, 1, 2], [1, 2, 3], color=pp.color("blue"))
    ax.set_xticks([0, 1, 2], ["low", "mid", "high"])
    pp.finalize(fig)
    assert isinstance(ax.xaxis.get_minor_locator(), NullLocator)
