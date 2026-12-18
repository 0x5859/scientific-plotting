import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "install.sh"


def test_install_refuses_a_destination_that_is_not_the_skill_folder(tmp_path):
    skills = tmp_path / "skills"
    (skills / "other-skill").mkdir(parents=True)
    (skills / "other-skill" / "SKILL.md").write_text("keep me")
    out = subprocess.run(["bash", str(SCRIPT), str(skills)], capture_output=True, text=True)
    assert out.returncode != 0
    assert (skills / "other-skill" / "SKILL.md").read_text() == "keep me"


def test_install_into_the_skill_folder(tmp_path):
    dest = tmp_path / "skills" / "scientific-plotting"
    out = subprocess.run(["bash", str(SCRIPT), str(dest)], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert (dest / "SKILL.md").exists() and (dest / "scripts" / "paperpalette.py").exists()
