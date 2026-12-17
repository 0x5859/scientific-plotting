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

__version__ = "2.0.0"


def use(path=None, *, search=True, **overrides):
    return None
