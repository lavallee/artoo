# artoo-geo 0.1.0

Boundary maps: tens of thousands of real polygons on a canvas, coloured by a data pack, with search, zoom, and per-group detail, offline.

Boundary maps: real polygons (towns, counties, districts, tracts, other
countries) on a canvas, coloured by a data pack, offline. Vendored at
`site/lib/artoo-geo/`; no third-party code. (`artoo-map` is the *code* map.)

Two parts. `artoo geo build` turns boundary files into packs; the `geo` block
binds a pack to your data. `artoo docs geo` covers the build and the block.

## Declaring a map

```markdown
::: geo #map base=GEO_BASE data=OPP rows=towns
detail=GEO_DETAIL_{group} key=g name=n color=k outline=states select=group
tooltip=n,s:State,p:Population noun=towns fallback=towns-table
zero | No outlet located | chart-1
thin | One outlet | chart-2
held-uncertain | Held back: uncertain | chart-5 off
:::
```

`base=` and `data=` go on the fence line. Every other attribute may go there or
on body lines. A body line holding `|` is a category: `value | Label | colour`,
in legend order, with `off` to start it unchecked. `layers=k:zero,thin` names
the same thing without labels. Colours are kit tokens: `chart-1` to `chart-8`,
`accent`, `success`, `warn`, `danger`, `muted`.

For numbers, give `color=` and `domain=low,high` instead. The domain is stated,
never taken from the data, so two builds of a map stay comparable; values
outside it take the end colour.

## What the reader gets

- Hover or tap for a tooltip; on narrow screens it sits under the map. With
  `details`, a panel describes the selected feature (and replaces the tooltip
  on narrow screens).
- Click or tap selects. Inside an outline that is not yet open, clicking
  anywhere but a shown, joined feature opens that area instead.
- Wheel, pinch, drag, `+`, `−`, reset. At rest a vertical swipe still scrolls
  the page.
- Keyboard: the canvas takes arrows, `+`, `-`, `0`, Enter (select the centre)
  and Escape. Search, legend, area select and buttons are ordinary controls.
- A live status line: "Showing 68 of 564 towns · New Jersey".
- `fallback=<id>` links to your own table (a `::: grid #id`); without it the map
  carries a collapsed table of what is shown, first 500 rows.

Colour is not the only cue: the legend has labels and counts, and the tooltip
names the category.

## Scripting

The figure's mount (`<block id>-geo`) emits `geo:select`, which bubbles:

```js
document.addEventListener("geo:select", (e) => {
  const { id, row, name, group } = e.detail;   // row is null if unjoined
});
```

`ArtooGeo.create(mount, config)` is what the block calls; the instance is also
at `mount.artooGeo`, with `setGroup(id)`, `focusFeature(feature)`, `reset()`,
`zoomBy(factor)` and `byId`.

## Limits

- Mapped features under 2.5 screen px are drawn as small squares so they can be
  seen and clicked; their area then says nothing.
- The outline layer is only as fine as the file you gave it, and is not stitched
  to the features' own edges, so the two can part visibly when zoomed far in.
- `mercator` and `equirectangular` do not handle a layer crossing the
  antimeridian.

## Class vocabulary

| class | role |
|---|---|
| `geo` | the map figure; the `geo` block writes it and ArtooGeo fills it |
| `geo-toolbar` | row above the map holding the search box and the group select |
| `geo-search` | feature search: a text input with a keyboard-operable result list |
| `geo-results` | the search result listbox |
| `geo-group` | the group (e.g. state) select and its label |
| `geo-legend` | category toggles with counts, or the sequential scale |
| `geo-key` | one legend entry: checkbox, swatch, label, count |
| `geo-swatch` | the colour chip beside a legend label |
| `geo-ramp` | the gradient bar of a sequential scale, between its domain ends |
| `geo-stage` | positioning context for the canvas, zoom buttons, and tooltip |
| `geo-canvas` | the drawing surface; focusable, and pans and zooms from the keyboard |
| `geo-zoom` | the zoom in, zoom out, and reset buttons |
| `geo-tip` | the tooltip; floats on wide screens, sits under the map on narrow ones |
| `geo-status` | live count of what is shown, announced to screen readers |
| `geo-details` | the optional panel describing the selected feature |
| `geo-table` | the generated table fallback, used when no fallback= table is named |
| `geo-note` | a message when the map cannot draw |

artoo-geo owns `geo-`. A class starting with one of those that the vendored stylesheet does not define is a guess, and `artoo build` reports it with the nearest real class. Your own classes belong outside those prefixes.
