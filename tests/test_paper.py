import sys
import types
import warnings

import matplotlib as mpl
import pytest

import paperpalette as pp

INK = {f: pp.FAMILIES[f]["ink"] for f in pp.FAMILIES}
TINT = {f: pp.FAMILIES[f]["tint"] for f in pp.FAMILIES}


def write_paper(dirpath, body):
    dirpath.mkdir(parents=True, exist_ok=True)
    f = dirpath / "paperpalette.toml"
    f.write_text(body, encoding="utf-8")
    return f


def fake_main(monkeypatch, script_path):
    mod = types.ModuleType("__main__")
    mod.__file__ = str(script_path)
    monkeypatch.setitem(sys.modules, "__main__", mod)


def test_items_table_and_string_forms(tmp_path):
    f = write_paper(tmp_path, '[items]\n"a" = "red"\n"b" = { family = "red", linestyle = "--", marker = "o" }\n')
    paper = pp.load_paper(f)
    assert paper.items["a"] == pp.Item("a", "red")
    assert paper.items["b"] == pp.Item("b", "red", linestyle="--", marker="o")
    assert paper.path == f


@pytest.mark.parametrize("family", ["slate", "teal", "white"])
def test_reserved_and_unknown_family_rejected(tmp_path, family):
    f = write_paper(tmp_path, f'[items]\n"x" = "{family}"\n')
    with pytest.raises(pp.PaperFileError, match='"x"'):
        pp.load_paper(f)


def test_unknown_item_key_rejected(tmp_path):
    f = write_paper(tmp_path, '[items]\n"x" = { family = "red", colour = "blue" }\n')
    with pytest.raises(pp.PaperFileError, match="colour"):
        pp.load_paper(f)


def test_duplicate_family_and_cue_rejected(tmp_path):
    f = write_paper(tmp_path, '[items]\n"a" = "red"\n"b" = { family = "red", linestyle = "-" }\n')
    with pytest.raises(pp.PaperFileError, match="same family and cue"):
        pp.load_paper(f)


def test_unknown_style_key_rejected(tmp_path):
    f = write_paper(tmp_path, "[style]\ncolour = 1\n")
    with pytest.raises(pp.PaperFileError, match="font_size"):
        pp.load_paper(f)


def test_bad_ticks_value_rejected(tmp_path):
    f = write_paper(tmp_path, '[style]\nticks = "sideways"\n')
    with pytest.raises(pp.PaperFileError, match="ticks"):
        pp.load_paper(f)


def test_style_overrides_merge(tmp_path):
    f = write_paper(tmp_path, "[paper]\ncolumns = { single = 88 }\n[style]\nfont_size = 8\nmargins = { left = 12 }\n")
    t = pp.load_paper(f).tokens
    assert t["font_size"] == 8
    assert t["margins"]["left"] == 12
    assert t["margins"]["bottom"] == pp.TOKENS["margins"]["bottom"]
    assert t["columns"]["single"] == 88
    assert t["columns"]["double"] == pp.TOKENS["columns"]["double"]
    assert pp.TOKENS["font_size"] == 7.0  # defaults untouched


def test_paper_name_defaults_to_folder(tmp_path):
    f = write_paper(tmp_path / "my-paper", "")
    assert pp.load_paper(f).name == "my-paper"
    g = write_paper(tmp_path / "x", '[paper]\nname = "Packaged laser"\n')
    assert pp.load_paper(g).name == "Packaged laser"


def test_load_accepts_directory(tmp_path):
    write_paper(tmp_path, '[items]\n"a" = "blue"\n')
    assert pp.load_paper(tmp_path).items["a"].family == "blue"


def test_discovery_prefers_script_dir(tmp_path, monkeypatch):
    write_paper(tmp_path / "paper" / "figures", '[paper]\nname = "script"\n')
    write_paper(tmp_path / "elsewhere", '[paper]\nname = "cwd"\n')
    fake_main(monkeypatch, tmp_path / "paper" / "figures" / "fig1.py")
    monkeypatch.chdir(tmp_path / "elsewhere")
    assert pp.load_paper().name == "script"


def test_discovery_walks_up_from_script(tmp_path, monkeypatch):
    write_paper(tmp_path / "paper", '[paper]\nname = "parent"\n')
    (tmp_path / "paper" / "figures" / "fig2").mkdir(parents=True)
    fake_main(monkeypatch, tmp_path / "paper" / "figures" / "fig2" / "make.py")
    monkeypatch.chdir(tmp_path)
    assert pp.load_paper().name == "parent"


def test_discovery_falls_back_to_cwd(tmp_path, monkeypatch):
    (tmp_path / "scripts").mkdir()
    write_paper(tmp_path / "work", '[paper]\nname = "cwd"\n')
    fake_main(monkeypatch, tmp_path / "scripts" / "x.py")
    monkeypatch.chdir(tmp_path / "work")
    assert pp.load_paper().name == "cwd"


def test_no_file_falls_back_with_one_warning(tmp_path, monkeypatch):
    fake_main(monkeypatch, tmp_path / "x.py")
    monkeypatch.chdir(tmp_path)
    paper = pp.use()
    assert paper.path is None
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        a1, b, a2 = pp.style("A")["color"], pp.style("B")["color"], pp.style("A")["color"]
    assert (a1, b, a2) == (INK["red"], INK["blue"], INK["red"])
    assert len([w for w in caught if issubclass(w.category, UserWarning)]) == 1


def test_unregistered_label_raises_with_paper(tmp_path):
    pp.use(write_paper(tmp_path, '[items]\n"a" = "red"\n'))
    with pytest.raises(pp.UnknownItemError) as err:
        pp.style("nope")
    assert "[items]" in str(err.value) and "one-off" in str(err.value)


def test_style_returns_item_cues(tmp_path):
    pp.use(write_paper(tmp_path, '[items]\n"a" = { family = "green", linestyle = "--", marker = "o" }\n'))
    s = pp.style("a")
    assert s["color"] == INK["green"] and s["label"] == "a" and s["linestyle"] == "--"
    assert s["linewidth"] == 0.5
    assert s["marker"] == "o"
    assert s["markerfacecolor"] == TINT["green"] and s["markeredgecolor"] == INK["green"]


def test_style_without_marker_has_no_marker_keys(tmp_path):
    pp.use(write_paper(tmp_path, '[items]\n"a" = "red"\n'))
    assert "marker" not in pp.style("a")


def test_color_accepts_family_and_item(tmp_path):
    pp.use(write_paper(tmp_path, '[items]\n"w/ packaging" = "blue"\n'))
    assert pp.color("w/ packaging", "tint") == TINT["blue"]
    assert pp.color("w/ packaging") == INK["blue"]
    assert pp.color("slate") == INK["slate"]
    assert pp.color("white", "tint") == pp.WHITE
    with pytest.raises(ValueError):
        pp.color("red", "glow")
    with pytest.raises(pp.UnknownItemError):
        pp.color("nobody")


def test_cycle_skips_registered_families(tmp_path):
    pp.use(write_paper(tmp_path, '[items]\n"a" = "red"\n"b" = "blue"\n'))
    assert pp.cycle(2) == [INK["amber"], INK["green"]]
    assert pp.cycle(2, tone="tint") == [TINT["amber"], TINT["green"]]
    assert pp.cycle(3, avoid=["a"]) == [INK["blue"], INK["amber"], INK["green"]]
    with pytest.raises(ValueError, match="avoid"):
        pp.cycle(4)


def test_apply_sets_rcparams():
    rc = mpl.rcParams
    assert rc["font.sans-serif"][:2] == ["Arial", "Helvetica"]
    assert rc["font.size"] == 7
    assert rc["xtick.direction"] == "out" and rc["ytick.direction"] == "out"
    assert rc["xtick.top"] is False and rc["ytick.right"] is False
    assert rc["xtick.major.size"] == 3.0 and rc["xtick.minor.size"] == 1.5
    assert rc["axes.linewidth"] == 0.5 and rc["lines.linewidth"] == 0.5
    assert rc["pdf.fonttype"] == 42 and rc["ps.fonttype"] == 42 and rc["svg.fonttype"] == "none"
    assert rc["legend.fancybox"] is False and rc["legend.edgecolor"] == "k"
    assert rc["axes.grid"] is False
    assert rc["savefig.dpi"] == 450
    assert [mpl.colors.to_hex(c["color"]).upper() for c in rc["axes.prop_cycle"]][:2] == [INK["red"], INK["blue"]]


def test_apply_sets_mathtext_to_arial():
    assert mpl.rcParams["mathtext.fontset"] == "custom"
    assert "Arial" in mpl.rcParams["mathtext.rm"]


def test_ticks_in_token(tmp_path):
    pp.use(write_paper(tmp_path, '[style]\nticks = "in"\n'))
    assert mpl.rcParams["xtick.direction"] == "in"


def test_use_overrides(tmp_path):
    paper = pp.use(None, search=False, font_size=8)
    assert paper.tokens["font_size"] == 8 and mpl.rcParams["font.size"] == 8
    with pytest.raises(pp.PaperFileError):
        pp.use(None, search=False, colour=1)


def test_current_returns_active_paper(tmp_path):
    paper = pp.use(write_paper(tmp_path, '[items]\n"a" = "red"\n'))
    assert pp.current() is paper


def test_apply_sets_upright_math_text():
    assert mpl.rcParams["mathtext.default"] == "regular"


def test_token_types_validated(tmp_path):
    f = write_paper(tmp_path / "ok", '[style]\nformats = "pdf"\n')
    assert pp.load_paper(f).tokens["formats"] == ["pdf"]
    for body in ('hatch = "false"', 'font_size = "big"', "ticks = 3", "grid = 1"):
        g = write_paper(tmp_path / body.split()[0], f"[style]\n{body}\n")
        with pytest.raises(pp.PaperFileError):
            pp.load_paper(g)
