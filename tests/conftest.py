"""Test setup: import the vendorable module straight from the skill folder."""
import os
import sys
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")

SCRIPTS = Path(__file__).resolve().parents[1] / "scientific-plotting" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import pytest  # noqa: E402

import paperpalette as pp  # noqa: E402


@pytest.fixture(autouse=True)
def house():
    """Every test starts from house defaults with no paper file and no figures."""
    pp.use(None, search=False)
    yield
    plt.close("all")
