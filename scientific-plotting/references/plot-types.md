# Plot types

Each recipe below assumes `import paperpalette as pp`, an earlier `pp.use()`, and axes from
`pp.figure()` or `pp.grid()`. `key` means an item label or a family name. Every helper
except `callout` returns the matplotlib object it draws, so you can adjust it further.

## Contents

- Curves (linear or log)
- Uncertainty band
- Points with error bars
- Scatter
- Bars (grouped or stacked)
- Histogram
- Box and violin
- Heatmap or image
- Inset
- Callout
- Ordered sweep
- Multi-panel

## Curves (linear or log)

```python
ax.plot(x, y, **pp.style("Device A"))                 # an item: ink colour, label, cues
ax.plot(x, fit, color=pp.color("slate"), linestyle="--", label="Fit")
ax.set_xscale("log")                                  # minor ticks are applied on save:
                                                      # 2..9 per decade, or one per decade
                                                      # when labels skip decades
pp.legend(ax, loc="upper right")
```

## Uncertainty band

```python
pp.band(ax, x, y - err, y + err, "Device A")          # pale tone, no edge, behind the lines
ax.plot(x, y, **pp.style("Device A"))
```

## Points with error bars

```python
pp.errorbar(ax, x, y, "Device A", yerr=sd)            # ink bars and edges, tint faces, 2 pt caps
```

The marker comes from the item's `marker` setting, or `"o"` if it has none.

## Scatter

```python
pp.scatter(ax, x, y, "Device A")                      # tint face, ink edge
```

## Bars (grouped or stacked)

```python
pp.bars(ax, ["M1", "M2", "M3"], {"Ours": [4.2, 3.9, 3.3], "Base": [3.1, 2.4, 2.0]})
pp.bars(ax, cats, {"TP": tp, "EP": ep, "PP": pp_, "DP": dp}, stacked=True, width=0.45)
```

- Item series use their own tint. Other series take fill colours from families no item owns,
  including white for an "other" category.
- Bars need a linear axis with a true zero. For dB, dBm, log ratios, °C or values spanning
  decades, use points on the category axis instead:

  ```python
  x = np.arange(len(cats))
  for k, label in enumerate(("Device A", "Device B")):
      pp.errorbar(ax, x + (k - 0.5) * 0.15, means[label], label, yerr=sds[label])
  ax.set_xticks(x, cats)
  ```
- `hatch=True` overrides the paper's `hatch` setting for one chart.

## Histogram

```python
pp.hist(ax, samples, "Device A", bins=30)             # one tint shape, black outline
```

To compare two distributions, prefer two panels or a box/violin plot over overlapping
histograms.

## Box and violin

```python
pp.boxplot(ax, {"A": a, "B": b, "C": c})              # tint boxes, black lines and medians
pp.violin(ax, {"A": a, "B": b, "C": c})
```

## Heatmap or image

```python
fig, ax = pp.figure("single", colorbar=True)          # reserves room for the colorbar
im, cbar = pp.heatmap(ax, Z, x=xs, y=ys, cmap="pp.blue", label="Power (dB)")
im, cbar = pp.heatmap(ax, D, cmap="pp.div", vmin=-v, vmax=v, label="Detuning (GHz)")
```

- Without `x`/`y`, the array is drawn with `origin="lower"`: row 0 at the bottom, like a
  plot, not an image. Pass both `x` and `y` for physical coordinates.
- Every figure made with `colorbar=True` in the paper has the same box size.
- In a `pp.grid(..., colorbar=True)`, every panel reserves the allowance, so the panels stay
  equal.

## Inset

```python
ins = pp.inset(ax, (0.62, 0.15, 0.33, 0.4))           # parent-axes fractions
ins.plot(x, y, **pp.style("Device A"))
ins.set_xlim(...); ins.set_xticks([...])              # few ticks: inset labels are still 7 pt
```

Keep the inset's tick labels off the parent's tick labels and off the data. The check catches
text-on-text collisions, not text on data.

## Callout

```python
pp.callout(ax, (70, -52), (70, -100), "w/ packaging", text="Packaged")
```

This draws a hollow circle on the point, in the item's ink, and a dashed arrow towards the
explanation or the inset it refers to.

## Ordered sweep

```python
for T, col in zip(temps, pp.ramp("green", len(temps))):
    ax.plot(x, y[T], color=col)
ax.text(0.05, 0.92, "T = 10…50 K", transform=ax.transAxes, va="top")
```

## Multi-panel

```python
fig, axes = pp.grid(2, 3, "double", sharex=True)      # equal boxes; letters a–f added
```

- Use `sharex`/`sharey` when panels are comparable; they also hide repeated tick labels.
- Panels that share a quantity should share their limits.
- Pass `labels=False` to leave out the panel letters.
- `box_h=` (mm) sets a different box height for the whole grid.
