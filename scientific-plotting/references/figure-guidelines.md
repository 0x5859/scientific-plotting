# Figure Guidelines

## Contents

- Plot selection
- Canvas and sizing
- Items and colours
- Typography
- Lines, markers, and color
- Axes, ticks, legends, and annotations
- Log-scale axes
- Multi-panel layout
- Export and reproducibility
- Final review checklist

## Plot selection

- Use a line plot with uncertainty bands or error bars for ordered x-values, time series, or dose-response curves.
- Use a scatter plot for pairwise relationships; add a fit or guide only when it supports the argument.
- Use a bar chart only for a small number of discrete categories, when absolute level matters, and when the quantity has a true zero. Quantities in dB, dBm, dBc/Hz or other log ratios have no zero for a bar to start from: use points or lines. For estimated means or effects, prefer points with intervals.
- Use a box plot, violin plot, or histogram for distributions; choose the least stylized option that still reveals the distribution shape.
- Use a heatmap only when the matrix structure matters. Label the colorbar clearly and control the displayed range deliberately (`vmin`/`vmax`; symmetric for `pp.div`).
- Avoid dual y-axes unless the user explicitly asks for them and the comparison cannot be expressed another way.

## Canvas and sizing

- Size figures by column, not by canvas: `pp.figure("single" | "onehalf" | "double")` or a width in mm.
- Default widths: single 85 mm, one-and-a-half 120 mm, double 178 mm. A paper overrides them in `[paper] columns` with the journal's numbers.
- The plot box is fixed in mm: canvas = box + fixed margins (left 12.5, right 3, bottom 9, top 2 mm). Two figures of the same width have identical boxes whatever their tick labels are, so panels line up across the paper.
- Default box height: 0.62 × box width. Pass `box_h=` (mm) when the data needs another aspect ratio, and reuse that height for comparable figures.
- Never use `tight_layout`, `constrained_layout`, `bbox_inches="tight"` or `set_size_inches`: they resize the box. When a label doesn't fit, shorten it or change units; when it recurs, change `[style] margins` for the whole paper.
- Figures with a colorbar reserve a fixed allowance (`colorbar=True`), so all heatmaps in a paper match each other.

## Items and colours

- Register every recurring thing (device, sample, method, condition) in `[items]` of `paperpalette.toml` under its exact legend text, before plotting.
- An item keeps its family in every figure and every plot type (curve ink, bar tint, band pale).
- One-off series use `pp.cycle()`, ordered sweeps `pp.ramp()`, and fits, theory or guides use slate.
- See [palette.md](palette.md) for the families, tones and colour-vision numbers.

## Typography

- Use Arial or Helvetica. Without them, `pp.use()` warns and `check` reports `font`.
- Use one font family across axes labels, ticks, legends, and annotations. Math letters render upright in the text font, but math-mode symbols (`$^\circ$`, `\sqrt`, `\pm`) fall back to Computer Modern: write units and symbols as Unicode (`°C`, `µm`, `±`, `×`).
- Default to 7 pt text at the final printed size unless the venue requires a larger minimum (`[style] font_size = 8`). Keep all text within 5–10 pt.
- Panel letters are bold lowercase (`a`, `b`, …) at 10 pt, placed by `pp.grid` or `pp.panel_label`.
- Write x-axis and y-axis labels in sentence case: capitalize only the first word unless a symbol, acronym, or unit requires its conventional casing.
- Include physical units in parentheses, for example `Current (mA)` or `Time (s)`.
- Use math formatting only for symbols, variables, and equations that actually need it.
- Avoid figure titles by default. Add a title only when the user explicitly asks for one. Let the caption carry the narrative.

## Lines, markers, and color

- Default plotted data line width: 0.5 pt. Nothing thinner than 0.35 pt.
- Default plotting-box spine width: 0.5 pt on all four sides.
- Only increase line width when the user explicitly asks for stronger emphasis or a venue requires heavier strokes.
- Default marker size: 4 pt; markers have an ink edge and a tint face. Error bar caps: 2 pt.
- Limit distinct hues to roughly 4 to 6 in one panel unless the task truly needs more.
- Take every colour from the palette: `pp.style`, `pp.color`, `pp.cycle`, `pp.ramp`, and `cmap="pp.<family>"`/`"pp.div"`.
- Use alpha only to manage overplotting; uncertainty uses the pale tone, not transparency.
- When red and green lines share a panel, give one a dash or markers.
- Bars are plain by default; for greyscale print set `[style] hatch = true`.

## Axes, ticks, legends, and annotations

- Bars need a linear axis that starts at zero. When the values span decades or are in dB, use points instead of bars.
- Keep major ticks sparse enough that labels do not collide; 4 to 6 major ticks per axis is a good default.
- Format numbers simply and avoid unnecessary decimal precision. Avoid matplotlib's offset text (`1e6` above the axis): rescale the data or units instead.
- Draw all four sides of the plotting box as black spines at `0.5 pt`.
- Draw tick marks outward on the left and bottom axes only, with minor ticks (one between majors on linear axes). `[style] ticks = "in"` restores inward ticks for a venue that wants them.
- No grid by default. `[style] grid = true` restores v1's light grid (dashed 0.25 pt major, dotted 0.2 pt log-minor, grey, α 0.5).
- Prefer a compact framed legend (`pp.legend`: 0.5 pt black, square corners), or direct labels for two or three series.
- Keep annotations short, aligned, and outside dense data regions when possible. Use `pp.callout` to point from a data point to an inset or explanation.

## Log-scale axes

- Minor ticks at `2..9 x 10^n`, without labels, outward, 1.5 pt long; when the major labels skip decades (a wide range on a short axis), one unlabelled tick per decade instead. These are applied on save, whenever the scale was set, and replace any minor locator set by hand.
- Tick labels render as `10^n` in the text font.
- No grid unless the paper sets `grid = true`.

## Multi-panel layout

- Use `pp.grid(rows, cols, width)`: equal boxes, fixed gutters (14 mm across, 10.5 mm down), panel letters at a fixed offset from each box.
- Reuse identical axis limits for comparable panels unless there is a strong reason not to.
- Share axes (`sharex`, `sharey`) across comparable panels; repeated tick labels are then hidden.
- Use a common legend for grouped panels when that reduces duplication.

## Export and reproducibility

- `pp.save` writes PDF and PNG by default, PNG at 450 ppi.
- Add `eps` or `svg` only when the user explicitly asks for it or a downstream workflow needs it (`formats=[...]`).
- Text stays editable: TrueType embedding (`pdf.fonttype = 42`, `ps.fonttype = 42`, `svg.fonttype = none`).
- The library lives in the paper's figures folder, so figures rebuild without the skill installed. Keep the data, the scripts and `paperpalette.toml` together.
- Keep the plotting code deterministic. Set a random seed whenever jitter, simulation, subsampling, or randomized layout is involved. PDFs carry no creation date.
- Avoid hand-editing vector output unless the user explicitly asks for illustration work outside the plotting code.

## Final review checklist

- Did `pp.save` report no issues?
- Does the PNG show any text, legend or inset lying on the data? The check can't see this.
- Does the figure still read clearly at journal column width?
- Are axis labels, units, legend labels, and annotations complete?
- Does each item have the same colour as in the paper's other figures?
- Does the colour encoding remain interpretable for grayscale or colorblind viewing?
- Is the uncertainty or statistical summary presented honestly and explicitly?
- Are the exported formats the ones the user or publisher actually needs?
