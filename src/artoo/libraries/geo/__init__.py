"""artoo-geo: boundary maps drawn from packs `artoo geo build` wrote.

A dot on a state outline says where a town is and nothing about it: not its
shape, not what it borders, not how much of the county it is. When the unit of
an analysis is a place, the map should draw the place. There are tens of
thousands of them, which is past what SVG can hold and comfortable on a
canvas, so this library draws boundaries from a shared-arc pack to a canvas
and binds them to a ``[[data]]`` pack by id.

Not to be confused with ``artoo-map``, which maps *code*.
"""

from pathlib import Path

from .. import Library
from .blocks import BLOCKS

VERSION = "0.1.0"

NAMESPACES = ("geo-",)

CLASSES = {
    "geo": "the map figure; the `geo` block writes it and ArtooGeo fills it",
    "geo-toolbar": "row above the map holding the search box and the group select",
    "geo-search": "feature search: a text input with a keyboard-operable result list",
    "geo-results": "the search result listbox",
    "geo-group": "the group (e.g. state) select and its label",
    "geo-legend": "category toggles with counts, or the sequential scale",
    "geo-key": "one legend entry: checkbox, swatch, label, count",
    "geo-swatch": "the colour chip beside a legend label",
    "geo-ramp": "the gradient bar of a sequential scale, between its domain ends",
    "geo-stage": "positioning context for the canvas, zoom buttons, and tooltip",
    "geo-canvas": "the drawing surface; focusable, and pans and zooms from the keyboard",
    "geo-zoom": "the zoom in, zoom out, and reset buttons",
    "geo-tip": "the tooltip; floats on wide screens, sits under the map on narrow ones",
    "geo-status": "live count of what is shown, announced to screen readers",
    "geo-details": "the optional panel describing the selected feature",
    "geo-table": "the generated table fallback, used when no fallback= table is named",
    "geo-note": "a message when the map cannot draw",
}

library = Library(
    name="artoo-geo",
    version=VERSION,
    summary="Boundary maps: tens of thousands of real polygons on a canvas, coloured by a data pack, with search, zoom, and per-group detail, offline.",
    root=Path(__file__).parent / "assets",
    namespaces=NAMESPACES,
    classes=CLASSES,
    blocks=BLOCKS,
)
