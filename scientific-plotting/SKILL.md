---
name: scientific-plotting
description: Use when making, restyling or exporting figures for a research paper, thesis or report - turning CSV or tabular data into plots, cleaning up an existing matplotlib figure, fixing fonts, labels, spacing or colours, laying out multi-panel figures, keeping figures consistent across a paper, or exporting PDF, PNG, SVG or EPS. Triggers include "make this figure cleaner for a paper", "improve the styling of this plot", "turn this data into a scientific plot", "make all my figures match", and Chinese requests such as "把这张图整理得更适合论文", "美化这张图", or "用这份数据画科研图".
---

# Scientific Plotting

## Overview

Every figure in a paper should look like one hand made it. This skill does that with one
library, `scripts/paperpalette.py`, copied into the paper's figures folder, plus a per-paper
`paperpalette.toml`. Together they fix the plot-box size in millimetres, the palette, and the
colour each recurring item gets in every figure. Change presentation, never the analysis.

Not for: schematic diagrams, 3D or interactive plots. If the only input is a raster image,
restyle conservatively and say the data can't be recovered from pixels. Needs Python 3.11+
and matplotlib 3.9+ (use the project's environment, e.g. `uv run`).

## Workflow

1. **Find or set up the paper folder.** Look for `paperpalette.toml` in the figures folder or
   above it. If there is none, run
   `python <this skill>/scripts/paperpalette.py init <paper>/figures --name "<paper title>"`
   (`init` creates `figures/`; use the folder name if the title is unknown).
   If a `paperpalette.py` copy already exists there, compare versions (`python <copy> --version`
   against the skill's). When the skill's is newer, tell the user and ask before
   `init --force`: an upgrade can change how existing figures look.
2. **Register items before plotting.** An *item* is anything that recurs across figures: a
   device, sample, method, condition. Add it to `[items]` under its exact legend text, with a
   family from `red`, `blue`, `amber`, `green`, `indigo`. If the user has a preferred mapping,
   use it; otherwise assign families in that order, by first appearance in the paper, and
   state the mapping. Not items:
   - an ordered sweep (temperatures, powers, samples 1–5) → `pp.ramp(family, n)`;
   - unordered one-off series → `pp.cycle(n)` (skips families items own);
   - fits, theory, guides, reference lines → `pp.color("slate")`, which no item may use.
3. **One script per figure, beside the toml.** Put code that two figures share (data loading,
   a panel drawn in both) in one helper module next to them, so it can't drift. Build paths
   from the script's folder, not the working directory:

   ```python
   from pathlib import Path

   import paperpalette as pp

   OUT = Path(__file__).resolve().parent / "output"
   pp.use()                                    # finds paperpalette.toml (here or above), applies it
   fig, ax = pp.figure("single")               # or pp.grid(rows, cols, "double")
   for label in ("RIO laser", "TOPTICA laser"):
       f, L = load(label)
       ax.plot(f, L, **pp.style(label))        # ink colour + legend label, fixed for the paper
   ax.set_xscale("log")
   ax.set_xlabel("Offset frequency (Hz)")      # sentence case, unit in parentheses
   ax.set_ylabel("Phase noise (dBc/Hz)")
   pp.legend(ax, loc="upper right")
   pp.save(fig, OUT / "fig1_phase_noise")      # checks, then PDF + PNG at 450 ppi
   ```

4. **Pick the encoding** with [references/plot-types.md](references/plot-types.md): one
   recipe per helper (bands, error bars, scatter, bars, histograms, box/violin, heatmaps,
   insets, callouts).
5. **Fix every issue `save()` prints** (`[rule] message`), then save again. See the table
   below. Silence means no issues.
6. **Open the PNG and look.** The check can't see text or legends lying on data lines; move
   insets, legends and annotations off the data yourself.
7. **Deliver** the script(s), the PDF + PNG, the item mapping, and every assumption that
   affects interpretation: units, normalisation, averaging (e.g. dB vs linear mean),
   smoothing, excluded ranges, chosen width. If the data itself looks wrong (inconsistent
   unit conventions, artefacts, invalid regions), plot it as given and report what you saw:
   masking, cutting or recomputing is the user's call.

## Check messages and their fixes

| Rule | Meaning | Fix |
|---|---|---|
| `clip` | text crosses the canvas edge | shorten the label or unit, rescale data (kHz not Hz), or set `[style] margins` for the whole paper |
| `overlap` | two texts collide (ticks, labels, panel letters, colorbar labels, insets) | fewer ticks, shorter labels, move the inset; widen `gutter` paper-wide if it recurs |
| `font` / `font_size` | not Arial/Helvetica, or outside 5–10 pt | remove per-text font overrides; install Arial if missing |
| `color` | a colour or colormap not from the palette | `pp.style`, `pp.color`, `pp.cycle`, `pp.ramp`; `cmap="pp.<family>"` or `"pp.div"` |
| `linewidth` | a line under 0.35 pt | use the default 0.5 pt |
| `box` | the plot box isn't the size it was created with | remove `tight_layout`, `set_position`, `set_size_inches` |
| `item_color` | an item drawn in a colour that isn't its own | use `pp.style(label)` / the helpers instead of a literal colour |
| `red_green` | red and green solid lines share an axes | dash one (`linestyle = "--"` on the item) or add markers |

`pp.save(fig, stem, strict=True)` turns issues into an error, useful in a build script.

## House rules

- Arial/Helvetica, 7 pt everywhere; panel letters bold lowercase 10 pt (`pp.grid` adds them).
- 0.5 pt data lines and spines; full box; ticks outward on left and bottom; minor ticks on;
  no grid (a paper can restore the light v1 grid with `[style] grid = true`).
- Framed legend (0.5 pt black, square corners), or direct labels for two or three series.
  Keep the legend in the same corner across a paper's figures when the data allows.
- Sentence-case axis labels with units in parentheses; no titles inside the figure. Write
  units and symbols as Unicode (`°C`, `µm`, `±`, `×`): math-mode symbols such as `$^\circ$`
  fall back to a non-Arial font.
- Widths: `single` 85 mm, `onehalf` 120 mm, `double` 178 mm unless `[paper] columns` says
  otherwise. Same width ⇒ same plot box, so panels across the paper line up.
- Bars: tint fill, black 0.5 pt outline, plain (hatching via `[style] hatch = true` for
  greyscale print).
- PDF + PNG at 450 ppi with TrueType fonts embedded; EPS/SVG only on request
  (`formats=["pdf", "png", "svg"]`).

## Common mistakes

- **Layout calls that resize the box:** `fig.tight_layout()`, `constrained_layout`,
  `bbox_inches="tight"`, `plt.subplots(figsize=...)`. Use `pp.figure` / `pp.grid` and let
  `pp.save` write the fixed canvas.
- **Literal colours** (`"tab:blue"`, `"#1f77b4"`, `cmap="viridis"`): the check rejects them.
- **Bars without a true zero.** A bar's length is its message, so bars need a linear axis
  that starts at a meaningful zero: counts, rates, fractions, shares. Quantities in dB, dBm,
  dBc/Hz, log ratios or °C, and anything that needs a log axis, have no such zero: use points
  (`pp.errorbar` / `pp.scatter` on the category axis) or lines. If the user explicitly asks for
  bars of such a quantity, draw the points, say in one line why, and offer bars if they still
  want them.
- **An item renamed in one figure** ("RIO" here, "RIO laser" there): the mapping follows the
  exact label. Register the label you want readers to see and reuse it.
- **Re-assigning a family per figure:** items keep their family for the whole paper; change
  the toml once if the mapping must change, then re-run every figure script.
- **Silencing a check instead of fixing it.** Every rule exists because the figure would look
  different from its siblings in print.

## Resources

- [references/figure-guidelines.md](references/figure-guidelines.md): plot selection, sizing,
  typography, axes, multi-panel layout, export, final review checklist.
- [references/palette.md](references/palette.md): the colour families, what each tone is for,
  cycles, colormaps, colour-vision numbers.
- [references/plot-types.md](references/plot-types.md): a short recipe per helper.
- `python scripts/paperpalette.py specimen --out <path>`: one page showing the paper's style,
  palette and every plot type. Run it inside a paper folder to see that paper's overrides.
- Quick one-off plots from a CSV keep v1's CLI:
  `python scripts/paperpalette.py xy data.csv --x-col t --y-col v --output-stem out/fig`.
