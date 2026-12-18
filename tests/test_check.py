import numpy as np
import pytest
from PIL import Image
from pypdf import PdfReader

import paperpalette as pp

F = pp.FAMILIES


@pytest.fixture
def paper(tmp_path):
    (tmp_path / "paperpalette.toml").write_text('[items]\n"A" = "blue"\n"B" = "red"\n', encoding="utf-8")
    return pp.use(tmp_path)


def good_figure():
    fig, ax = pp.figure()
    x = np.linspace(0, 10, 50)
    ax.plot(x, np.sin(x), **pp.style("A"))
    ax.plot(x, np.cos(x), **pp.style("B"))
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Signal (a.u.)")
    pp.legend(ax, loc="upper right")
    return fig, ax


def rules(issues):
    return {i.rule for i in issues}


def test_good_figure_has_no_issues(paper):
    fig, _ = good_figure()
    assert pp.check(fig) == []


def test_check_flags_clipped_offset_text(paper):
    fig, ax = pp.figure()
    ax.plot([1, 2, 3], 1e6 + np.array([1.0, 3.0, 5.0]), **pp.style("A"))
    assert "clip" in rules(pp.check(fig))


def test_check_flags_clipped_long_label(paper):
    fig, ax = pp.figure()
    ax.plot([1, 2], [1, 2], **pp.style("A"))
    ax.set_xlabel("A very long axis label that cannot possibly fit inside one journal column (unit)")
    assert "clip" in rules(pp.check(fig))


def test_check_flags_overlapping_ticks(paper):
    fig, ax = pp.figure()
    ax.plot([0, 1], [0, 1], **pp.style("A"))
    ax.set_xticks(np.linspace(0, 1, 40))
    assert "overlap" in rules(pp.check(fig))


def test_check_flags_missing_font(tmp_path):
    (tmp_path / "paperpalette.toml").write_text('[style]\nfont_family = ["NoSuchFont"]\n')
    with pytest.warns(UserWarning, match="NoSuchFont"):
        pp.use(tmp_path)
    fig, ax = pp.figure()
    ax.set_xlabel("Time (s)")
    assert "font" in rules(pp.check(fig))


def test_check_flags_font_size(paper):
    fig, ax = good_figure()
    ax.set_xlabel("Time (s)", fontsize=4)
    assert "font_size" in rules(pp.check(fig))


def test_check_flags_off_palette_color(paper):
    fig, ax = pp.figure()
    ax.plot([0, 1], [0, 1], color="#FF00FF")
    assert "color" in rules(pp.check(fig))


def test_check_flags_foreign_colormap():
    fig, ax = pp.figure(colorbar=True)
    ax.imshow(np.zeros((2, 2)), cmap="viridis")
    assert "color" in rules(pp.check(fig))


def test_check_accepts_palette_colormap_and_greys():
    fig, ax = pp.figure(colorbar=True)
    pp.heatmap(ax, np.arange(6).reshape(2, 3), cmap="pp.div", label="Gain (dB)")
    ax.axhline(0.5, color="0.5", linewidth=0.5)
    ax.axvline(1.0, color=pp.color("slate"), linewidth=0.5)
    assert "color" not in rules(pp.check(fig))


def test_check_flags_thin_lines(paper):
    fig, ax = pp.figure()
    ax.plot([0, 1], [0, 1], color=F["blue"]["ink"], linewidth=0.2)
    assert "linewidth" in rules(pp.check(fig))


def test_check_flags_moved_box(paper):
    fig, ax = good_figure()
    ax.set_position([0.2, 0.2, 0.5, 0.5])
    assert "box" in rules(pp.check(fig))


def test_check_flags_item_color(paper):
    fig, ax = pp.figure()
    ax.plot([0, 1], [0, 1], color=F["green"]["ink"], label="A")
    assert "item_color" in rules(pp.check(fig))


def test_check_flags_item_bar_color(paper):
    fig, ax = pp.figure()
    ax.bar([0], [1], color=F["green"]["tint"], label="A")
    assert "item_color" in rules(pp.check(fig))


def test_check_flags_red_green_without_cue(paper):
    fig, ax = pp.figure()
    ax.plot([0, 1], [0, 1], color=F["red"]["ink"])
    ax.plot([0, 1], [1, 0], color=F["green"]["ink"])
    assert "red_green" in rules(pp.check(fig))
    fig, ax = pp.figure()
    ax.plot([0, 1], [0, 1], color=F["red"]["ink"])
    ax.plot([0, 1], [1, 0], color=F["green"]["ink"], linestyle="--")
    assert "red_green" not in rules(pp.check(fig))


def test_check_covers_panel_grid_and_helpers(paper):
    fig, axes = pp.grid(1, 2, "double")
    pp.bars(axes[0, 0], ["m1", "m2"], {"A": [1, 2], "X": [2, 1]})
    axes[0, 0].set_ylabel("Volume (%)")
    pp.errorbar(axes[0, 1], [1, 2], [1, 2], "B", yerr=[0.1, 0.2])
    pp.band(axes[0, 1], [1, 2], [0.5, 1.5], [1.5, 2.5], "B")
    assert pp.check(fig) == []


def test_strict_raises(paper):
    fig, ax = pp.figure()
    ax.plot([0, 1], [0, 1], color="#FF00FF")
    with pytest.raises(pp.FigureCheckError) as err:
        pp.check(fig, strict=True)
    assert err.value.issues and "color" in str(err.value)


def test_save_writes_pdf_png_at_size(paper, tmp_path):
    fig, _ = good_figure()
    paths = pp.save(fig, tmp_path / "out" / "fig1")
    assert [p.name for p in paths] == ["fig1.pdf", "fig1.png"]
    W, H = fig.get_size_inches() * 25.4
    with Image.open(tmp_path / "out" / "fig1.png") as im:
        assert abs(im.size[0] - W / 25.4 * 450) <= 1 and abs(im.size[1] - H / 25.4 * 450) <= 1
    box = PdfReader(tmp_path / "out" / "fig1.pdf").pages[0].mediabox
    assert float(box.width) == pytest.approx(W / 25.4 * 72, abs=0.5)
    assert float(box.height) == pytest.approx(H / 25.4 * 72, abs=0.5)


def test_save_strips_format_suffix(paper, tmp_path):
    fig, _ = good_figure()
    paths = pp.save(fig, tmp_path / "fig2.pdf", formats=["pdf"])
    assert [p.name for p in paths] == ["fig2.pdf"]


def test_save_reports_issues_to_stderr(paper, tmp_path, capsys):
    fig, ax = pp.figure()
    ax.plot([0, 1], [0, 1], color="#FF00FF")
    pp.save(fig, tmp_path / "bad", formats=["png"])
    assert "[color]" in capsys.readouterr().err


def test_pdf_embeds_truetype(paper, tmp_path):
    fig, _ = good_figure()
    pp.save(fig, tmp_path / "f", formats=["pdf"])
    fonts = PdfReader(tmp_path / "f.pdf").pages[0]["/Resources"]["/Font"]
    descs = [fonts[k].get_object() for k in fonts]
    arial = [d for d in descs if "Arial" in str(d["/BaseFont"])]
    assert arial

    def descriptor(font):  # Type0 (CID) fonts keep the descriptor on the descendant
        if "/DescendantFonts" in font:
            font = font["/DescendantFonts"][0].get_object()
        return font["/FontDescriptor"].get_object()

    assert all("/FontFile2" in descriptor(d) for d in arial)  # TrueType outlines embedded


def test_check_accepts_ramp_colors():
    fig, ax = pp.figure()
    for col in pp.ramp("green", 5):
        ax.plot([0, 1], [0, 1], color=col)
    assert "color" not in rules(pp.check(fig))


def test_check_ignores_empty_colorbar_dividers():
    fig, ax = pp.figure(colorbar=True)
    pp.heatmap(ax, [[0, 1], [2, 3]])
    assert "linewidth" not in rules(pp.check(fig))


def test_check_flags_panel_label_over_axis_label():
    fig, axes = pp.grid(1, 2, "double", box_h=20.0)
    axes[0, 0].set_ylabel("A very long label that runs past the box (unit)")
    assert "overlap" in rules(pp.check(fig))


def test_check_flags_colorbar_label_over_neighbour():
    fig, axes = pp.grid(1, 2, "double", colorbar=True, labels=False)
    pp.heatmap(axes[0, 0], [[0, 1], [2, 3]], label="A long colorbar label (unit)")
    axes[0, 1].set_ylabel("Neighbour label (unit)")
    pos = axes[0, 1].get_position()  # pull the neighbour left onto the colorbar label
    axes[0, 1].set_position([pos.x0 - 0.06, pos.y0, pos.width, pos.height])
    assert "overlap" in rules(pp.check(fig))


def test_check_flags_inset_ticks_over_parent_ticks():
    fig, ax = pp.figure()
    ax.plot([0, 1], [0, 1], color=pp.color("blue"))
    ins = pp.inset(ax, (0.0, 0.0, 0.4, 0.4))
    ins.plot([0, 1], [0, 1], color=pp.color("blue"))
    assert "overlap" in rules(pp.check(fig))


def test_check_quiet_on_clean_grid():
    fig, axes = pp.grid(2, 2, "double")
    for ax in axes.flat:
        ax.plot([0, 1], [0, 1], color=pp.color("blue"))
        ax.set_xlabel("Time (s)")
        ax.set_ylabel("Signal (a.u.)")
    assert pp.check(fig) == []


def test_save_restores_canvas_after_backend_rounding(paper, tmp_path):
    # Interactive backends (e.g. macOS) round the canvas to whole device pixels.
    fig, ax = good_figure()
    W, H = fig.get_size_inches()
    fig.set_size_inches(W - 0.004, H - 0.006, forward=False)
    assert "box" not in rules(pp.check(fig))
    pp.save(fig, tmp_path / "r", formats=["png"])
    with Image.open(tmp_path / "r.png") as im:
        assert abs(im.size[0] - W * 450) <= 1 and abs(im.size[1] - H * 450) <= 1


def test_twinx_has_no_phantom_overlap(paper):
    fig, ax = good_figure()
    twin = ax.twinx()
    twin.plot([0, 10], [0, 5], color=pp.color("slate"), linestyle="--")
    twin.set_ylabel("Other (a.u.)")
    assert "overlap" not in rules(pp.check(fig))


def test_check_flags_clipped_figure_legend(paper):
    fig, ax = pp.figure()
    ax.plot([0, 1], [0, 1], **pp.style("A"))
    fig.legend(loc=(0.95, 0.95))
    assert "clip" in rules(pp.check(fig))


def test_check_flags_item_drawn_without_its_cue(tmp_path):
    (tmp_path / "paperpalette.toml").write_text(
        '[items]\n"A" = "red"\n"B" = { family = "red", linestyle = "--" }\n')
    pp.use(tmp_path)
    fig, ax = pp.figure()
    ax.plot([0, 1], [0, 1], color=pp.color("B"), label="B")
    assert "item_color" in rules(pp.check(fig))
