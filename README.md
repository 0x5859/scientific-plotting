# scientific-plotting

**An agent skill that gives every figure in a paper one consistent look: the same plot-box
size, the same typography and line weights, and the same colour for each recurring item,
across all figures and plot types.**

v2 rewrites the skill as a small figure design system. It is still one skill, and the agent
still writes ordinary matplotlib scripts. The difference is that a paper now carries its own
style file, and every figure is checked against it before it is saved.

![Specimen sheet](./assets/specimen.png)

*The specimen sheet: the palette with colour-vision and greyscale previews, the colormaps,
and every supported plot type. Run `python scientific-plotting/scripts/paperpalette.py
specimen` to draw it.*

## How it keeps a paper consistent

- **Fixed plot boxes.** Figures are sized from the plot area, in millimetres, not from the
  canvas. Every single-column figure has the same box, whatever its tick labels.
- **Items keep their colour.** A per-paper `paperpalette.toml` pins each recurring device,
  method or condition to one colour family. That item is the same colour in every figure, as
  a curve, a bar or a marker.
- **Paired tones.** Each family has three tones with fixed jobs:
  - an **ink** for lines and edges;
  - a **tint** for large areas;
  - a **pale** for bands and backgrounds.

  The curve colours come from v1. The soft fills come from colour-block references.
- **Checked before saving.** `pp.save()` reports:
  - text clipped at the canvas edge;
  - overlapping labels;
  - the wrong font, or text outside 5–10 pt;
  - colours from outside the palette;
  - lines thinner than 0.35 pt;
  - plot boxes resized after creation;
  - an item drawn in the wrong colour;
  - red and green lines that colour-blind readers can't tell apart.
- **Reproducible.** The library is one file. It is copied into the paper's figures folder,
  so the figures rebuild without the skill installed.

## Structure

- `scientific-plotting/` is the skill package. Copy or link it into your agent's skills folder
  (`~/.claude/skills/` for Claude Code, `~/.agents/skills/` for Codex and other agents).
  - `SKILL.md`: the workflow the agent follows.
  - `references/`: figure guidelines, the palette, and a recipe per plot type.
  - `scripts/paperpalette.py`: the library and its command line.
- `demo/` has the v1 demo rebuilt on v2 (`demo/scripts/`) and a three-figure mini paper
  (`demo/paper/`).
- `tests/` holds the pytest suite, for development only.

## Using it in a paper

Ask the agent in plain language, in English or Chinese, for example:

```text
Make Fig. 3 from data/sweep.csv for my paper, single column, and keep it consistent
with the other figures.
```

```text
读取 data 文件夹中的数据，画一张单栏的相位噪声图，和论文里其他图保持一致。
```

Behind the scenes the skill:

1. Sets up the paper folder once:

   ```bash
   python scientific-plotting/scripts/paperpalette.py init paper/figures --name "My paper"
   ```

2. Registers the recurring items in `paper/figures/paperpalette.toml`:

   ```toml
   [items]
   "RIO laser" = "red"
   "TOPTICA laser" = "blue"
   ```

3. Writes one script per figure:

   ```python
   from pathlib import Path

   import paperpalette as pp

   OUT = Path(__file__).resolve().parent / "output"
   pp.use()
   fig, ax = pp.figure("single")
   ax.plot(f, L, **pp.style("RIO laser"))
   ax.set_xscale("log")
   ax.set_xlabel("Offset frequency (Hz)")
   ax.set_ylabel("Phase noise (dBc/Hz)")
   pp.legend(ax)
   pp.save(fig, OUT / "fig1_phase_noise")
   ```

## Example: the demo paper

The two lasers keep their colours across a line plot, a bar chart and error bars. All three
figures share the same box rules.

| Fig. 1 (single column) | Fig. 2 (single column) |
|---|---|
| ![Fig. 1](./demo/paper/output/fig1_phase_noise.png) | ![Fig. 2](./demo/paper/output/fig2_decade_bars.png) |

![Fig. 3 (double column)](./demo/paper/output/fig3_map.png)

> The data was acquired directly from an electrical spectrum analyzer, using a delayed
> self-heterodyne setup with a 5 µs delay. It characterizes a RIO PLANEX™ 1550 nm laser and a
> TOPTICA CTL 1550 laser. The measurement conditions do not necessarily reflect the optimal
> linewidth performance of these lasers.

## Changes from v1

| | v1 | v2 |
|---|---|---|
| Ticks | inward, all sides | outward, left and bottom, with minor ticks (`ticks = "in"` restores v1) |
| Grid | on for log axes | off (`grid = true` restores v1's grid) |
| Legend | frameless | thin black square frame |
| Panel labels | `(a)` | bold `a` |
| Size | 12 × 6 cm canvas | column width (85 / 120 / 178 mm) with a fixed plot box |
| Colour | one 10-colour list | six families × ink / tint / pale; items pinned per paper |
| Plot types | lines, basic scatter and bars | plus bands, error bars, grouped and stacked bars, histograms, box and violin, heatmaps, insets, callouts |
| Checks | none | automatic before every save |
| Code | `scripts/plot_utils_reference.py` | `scripts/paperpalette.py` (the `xy` and `transmission` commands keep their flags) |

Kept from v1: Arial/Helvetica at 7 pt, 0.5 pt lines and spines, PDF + PNG at 450 ppi,
TrueType font embedding, sentence-case labels, no titles, and the red `#9B2629` / blue
`#2166AC` curve colours.

## Requirements

Python 3.11+, matplotlib 3.9+ and numpy; pandas only for the `xy` and `transmission`
commands.

## Development

```bash
uv sync
```

```bash
uv run pytest
```

```bash
uv run python scientific-plotting/scripts/paperpalette.py specimen --out /tmp/specimen
```

After changing the library, refresh the demo's copies with
`python scientific-plotting/scripts/paperpalette.py init demo/paper --force`, and do the same
for `demo/scripts`. A test fails while they are stale.

## Limitations

- Data plots only: no schematic diagrams, 3D plots or interactive figures.
- The check can't see text, legends or insets lying on data lines, so look at the PNG.
- Built on matplotlib. A paper whose figures come from other tools only shares the palette,
  through the hex values in `references/palette.md`.
