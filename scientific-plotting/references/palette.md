# Palette

## Contents

- Families and tones
- What each tone is for
- Items, one-offs, sweeps and the neutral
- Cycles
- Colormaps
- Colour vision and greyscale

## Families and tones

| Family | ink | tint | pale |
|---|---|---|---|
| red | `#9B2629` | `#F69696` | `#FDDEDC` |
| blue | `#2166AC` | `#96BADE` | `#D8E4F0` |
| amber | `#B68C00` | `#F0C08A` | `#F6E4D2` |
| green | `#547E30` | `#C0DEB4` | `#DEF0D8` |
| slate | `#4E5969` | `#C0C8D3` | `#E5E8ED` |
| indigo | `#3C2A90` | `#B8B8EA` | `#E3E4F9` |
| white (fills only) | — | `#FFFFFF` | `#FFFFFF` |

Red and blue inks are v1's curve colours. Tints come from the colour-block references. Green
tones and the blue pale come from the diagram reference. Other tones were derived in OKLCH,
keeping the family's hue.

## What each tone is for

- **ink**: lines, marker edges, error bars, text that names a series.
- **tint**: large areas, such as bars, histograms, box and violin bodies, marker faces.
- **pale**: uncertainty bands, highlighted spans, backgrounds.

An item uses all three tones of its family: a red ink curve in Fig. 2, a red tint bar in
Fig. 4 and a red pale band in Fig. 5 all read as the same thing.

Get a tone with `pp.color(label_or_family, "ink" | "tint" | "pale")`. The helpers apply the
right tone for you.

## Items, one-offs, sweeps and the neutral

- **Item:** a thing that recurs across figures. Register it in `[items]`:
  `"Device A" = "red"`. When there are more items than families, two items can share a family
  if a second cue tells them apart:
  `"Device B" = { family = "red", linestyle = "--" }` (or `marker = "s"`, or `hatch = "//"`
  for bars). Two items may not share both family and cue. Hatch alone doesn't separate lines.
- **One-off:** a series that appears in one figure only. `pp.cycle(n)` gives colours from
  families no item owns. Pass `avoid=[items in this figure]` when every family is owned.
- **Sweep:** an ordered series such as temperature or power. `pp.ramp(family, n)` gives
  graded shades of one family, light to dark.
- **Neutral:** slate is reserved for fits, theory, guides, reference lines and callouts. It
  can't be an item.

With a paper file, `pp.style(label)` and `pp.color(label)` raise for an unregistered label.
That's deliberate: register the label or treat it as a one-off. Without a paper file, labels
get cycle colours in call order and a single warning; nothing keeps them fixed across figures.

## Cycles

- Curves: red, blue, amber, green, indigo (`pp.CURVE_CYCLE`).
- Fills: blue, red, amber, white, green, indigo (`pp.FILL_CYCLE`), in the bar reference's
  order.

## Colormaps

- `pp.<family>`: sequential, pale to tint to ink, interpolated in OKLab with monotonic
  lightness. `pp.blue` is the default for images.
- `pp.div`: blue ink, through white, to red ink. Use it for signed data and set a symmetric
  `vmin`/`vmax`.
- Colours sampled from these maps (for example by `pp.ramp`) pass the colour check. Any other
  colormap fails it.

## Colour vision and greyscale

- Every ink has a contrast of at least 3:1 against white.
- The first four curve inks stay at least ΔE_ok 7.5 apart under deuteranopia, protanopia and
  tritanopia simulation.
- The weakest pair is red and green under deuteranopia, at ΔE_ok ≈ 7.8, so green comes fourth
  in the curve cycle. `check` reports `red_green` when solid, unmarked red and green lines
  share an axes.
- Pairs of tints have the same greyscale lightness: red and blue tints (OKLab L 0.772 vs
  0.775), and amber and green tints. Bars are plain by default; for venues printed in
  greyscale set `[style] hatch = true`, which gives each family a fixed hatch.
- `python paperpalette.py specimen` draws every tone under each simulation and in greyscale.
