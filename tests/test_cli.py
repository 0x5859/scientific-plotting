import subprocess
import sys
from pathlib import Path

import pytest

import paperpalette as pp

MODULE = Path(pp.__file__)


def write_csv(path, header, rows):
    path.write_text(header + "\n" + "\n".join(",".join(map(str, r)) for r in rows) + "\n")
    return path


def test_version_flag(capsys):
    assert pp.main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == "2.0.0"


def test_script_runs_as_cli(tmp_path):
    out = subprocess.run([sys.executable, str(MODULE), "--version"], capture_output=True, text=True,
                         cwd=tmp_path)
    assert out.returncode == 0 and out.stdout.strip() == "2.0.0"


def test_init_creates_files_and_refuses_overwrite(tmp_path):
    target = tmp_path / "figures"
    written = pp.init(target, name="Packaged laser")
    assert {p.name for p in written} == {"paperpalette.py", "paperpalette.toml"}
    assert (target / "paperpalette.py").read_text() == MODULE.read_text()
    with pytest.raises(FileExistsError, match="force"):
        pp.init(target)
    (target / "paperpalette.toml").write_text('[items]\n"A" = "red"\n')
    (target / "paperpalette.py").write_text("# old copy\n")
    written = pp.init(target, force=True)
    assert [p.name for p in written] == ["paperpalette.py"]
    assert (target / "paperpalette.py").read_text() == MODULE.read_text()
    assert (target / "paperpalette.toml").read_text() == '[items]\n"A" = "red"\n'


def test_init_toml_loads(tmp_path):
    pp.init(tmp_path, name="Packaged laser")
    paper = pp.load_paper(tmp_path / "paperpalette.toml")
    assert paper.name == "Packaged laser" and paper.items == {}


def test_init_cli(tmp_path):
    assert pp.main(["init", str(tmp_path / "f"), "--name", "X"]) == 0
    assert (tmp_path / "f" / "paperpalette.toml").exists()


def test_specimen_writes_and_is_clean(tmp_path):
    fig = pp._specimen_figure()
    assert pp.check(fig) == []
    assert len([a for a in fig.axes if pp.box_mm(a)]) == 12
    paths = pp.specimen(tmp_path / "spec")
    assert [p.name for p in paths] == ["spec.pdf", "spec.png"]
    assert all(p.stat().st_size > 10_000 for p in paths)


def test_specimen_keeps_active_paper(tmp_path, capsys):
    (tmp_path / "paperpalette.toml").write_text('[items]\n"w/o packaging" = "blue"\n')
    paper = pp.use(tmp_path)
    pp.specimen(tmp_path / "s")
    assert capsys.readouterr().err == ""  # specimen ignores the paper's items
    assert pp.current() is paper and paper.items


def test_xy_cli_v1_flags(tmp_path):
    csv = write_csv(tmp_path / "d.csv", "t,v", [(1, 2), (10, 3), (100, 5)])
    out = tmp_path / "out" / "sig"
    code = pp.main(["xy", str(csv), "--x-col", "t", "--y-col", "v", "--output-stem", str(out),
                    "--xscale", "log", "--grid", "--legend", "--label", "S", "--size-cm", "12,6"])
    assert code == 0
    assert (tmp_path / "out" / "sig.pdf").exists() and (tmp_path / "out" / "sig.png").exists()


def test_xy_cli_kinds_and_axes_rect(tmp_path):
    csv = write_csv(tmp_path / "d.csv", "time_s,signal", [(0, 1), (1, 2), (2, 1.5)])
    for kind in ("scatter", "bar"):
        assert pp.main(["xy", str(csv), "--x-col", "time_s", "--y-col", "signal", "--kind", kind,
                        "--axes-rect", "0.15,0.2,0.8,0.75", "--formats", "png",
                        "--output-stem", str(tmp_path / kind)]) == 0
        assert (tmp_path / f"{kind}.png").exists()


def test_xy_cli_config_json(tmp_path, capsys):
    csv = write_csv(tmp_path / "d.csv", "t,v", [(0, 1), (1, 2)])
    cfg = tmp_path / "cfg.json"
    cfg.write_text('{"font_size": 8, "palette": ["#000000"]}')
    assert pp.main(["xy", str(csv), "--x-col", "t", "--y-col", "v", "--config", str(cfg),
                    "--formats", "png", "--output-stem", str(tmp_path / "c")]) == 0
    assert "palette" in capsys.readouterr().err


def test_xy_cli_missing_column(tmp_path):
    csv = write_csv(tmp_path / "d.csv", "t,v", [(0, 1)])
    with pytest.raises(SystemExit, match="Column not found"):
        pp.main(["xy", str(csv), "--x-col", "t", "--y-col", "nope", "--output-stem", str(tmp_path / "x")])


def test_transmission_cli(tmp_path):
    csv = write_csv(tmp_path / "s.csv", "Wavelength,Voltage", [(1.55e-6, 0.1), (1.551e-6, 0.3), (1.552e-6, 0.2)])
    assert pp.main(["transmission", str(csv), "--output-stem", str(tmp_path / "tr")]) == 0
    assert (tmp_path / "tr.pdf").exists()
    bad = write_csv(tmp_path / "b.csv", "x,y", [(1, 2)])
    with pytest.raises(SystemExit, match="Wavelength"):
        pp.main(["transmission", str(bad), "--output-stem", str(tmp_path / "b")])


def test_demo_copies_match_library():
    root = MODULE.parents[2]
    for copy in (root / "demo" / "scripts" / "paperpalette.py", root / "demo" / "paper" / "paperpalette.py"):
        assert copy.read_text() == MODULE.read_text(), f"{copy} is stale: re-run init --force"


def test_init_in_the_library_folder_writes_only_the_toml(tmp_path):
    lib = tmp_path / "paperpalette.py"
    lib.write_text(MODULE.read_text())
    out = subprocess.run([sys.executable, str(lib), "init", str(tmp_path)], capture_output=True,
                         text=True, cwd=tmp_path)
    assert out.returncode == 0, out.stderr
    assert (tmp_path / "paperpalette.toml").exists()
    assert lib.read_text() == MODULE.read_text()
