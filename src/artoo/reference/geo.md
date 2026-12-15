# Boundary maps

`artoo geo build` turns polygon files into offline packs; the `geo` block in
`artoo-geo` draws them. Nothing is fetched at build or view time.

## Build the packs

```toml
[build]
commands = [
  "artoo geo build work/cousub.zip work/place.zip --id GEOID --name NAME --group STUSPS --keep work/keep.txt --outline work/states.zip --outline-id STUSPS",
]
```

| option | meaning |
|---|---|
| inputs | zipped shapefiles (`.shp` + `.dbf`, geographic coordinates) or GeoJSON |
| `--id` | attribute identifying a feature; unique across inputs |
| `--name` | attribute shown and searched when the data has no name |
| `--group` | `FIELD`, `FIELD[0:2]` or `{A}-{B}`: one detail pack per value |
| `--keep` | ids to keep, one per line or a JSON list |
| `--outline` | a second input drawn as outlines, e.g. states |
| `--outline-id`, `--outline-label` | its id and name fields (default `--id`, `--name`) |
| `--outline-name` | what the block calls it (default `states`) |
| `--projection` | `albers-usa` (default), `mercator`, `equirectangular` |
| `--base-tolerance` | simplification of the national pack, default 0.5 |
| `--detail-tolerance` | simplification of group packs, default 0.02 |
| `--global` | global prefix, default `GEO` |
| `--out` | output directory, default `site/geo` |

Tolerances are pixels of a map 960 wide. `albers-usa` is the usual composite,
with Alaska and Hawaii inset; territories, including Puerto Rico, have no place
in it, and the build lists what it dropped.

The outline's ids should equal the `--group` values: that is what lets a click
on an outline open its area, and gives the area select its names.

## What it writes

- `base.json` and `base.js`: every feature at the base tolerance, plus outlines.
- `detail-<group>.json` and `.js`: one group's features, finer.
- `manifest.json`: input sha256s, projection, tolerances, feature, point and
  byte counts, and everything dropped. It ships with the site.

Each `.js` assigns a global (`GEO_BASE`, `GEO_DETAIL_NJ`), so the page works
from `file://`. The same inputs give the same bytes. A group whose file a later
build no longer writes is removed.

The packs are written straight into the site rather than declared in
`[[data]]`: they are already canonical, there is one per group, and re-encoding
them would inflate them. Build commands run from the artifact directory with
whatever `artoo` is on `PATH`, and are skipped by `--dry-run`, so the packs must
already exist for a dry run to check a `geo` block.

## Pack format (`artoo-geo/1`)

Borders are stored once. `arcs` is a stream of runs of integer points; `rings`
lists, per feature, the arcs that make each ring, a reversed arc written as
`~index`. Multiply by `quantum` for map pixels. Integers are zigzag varints in
the URL-safe base64 alphabet, delta-coded. `ids` is front-coded and
`|`-separated, `names` runs parallel to it, and `group_of` is run-length pairs
indexing `groups`.

## Bind the data

See the `geo` entry in `artoo docs blocks` and `artoo docs artoo-geo`. The build
fails when a pack or field the block names is missing, or when no row's `key`
matches any boundary id.
