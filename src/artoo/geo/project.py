"""Projections, applied at build time so the browser only ever draws planar points.

``albers-usa`` follows d3's composite (lower 48, with Alaska and Hawaii inset)
at 960×500. Territories have no place in that composite and come back as
``None`` so the build can drop them by name.
"""

from __future__ import annotations

import math

PROJECTIONS = ("albers-usa", "mercator", "equirectangular")
WIDTH = 960.0
USA_HEIGHT = 500.0
_PAD = 8.0


class Conic:
    """A conic equal-area projection with d3's rotate, centre, parallels, scale, translate."""

    def __init__(self, rotate, center, parallels, scale, translate):
        p0, p1 = math.radians(parallels[0]), math.radians(parallels[1])
        self.n = (math.sin(p0) + math.sin(p1)) / 2
        self.c = 1 + math.sin(p0) * (2 * self.n - math.sin(p0))
        self.r0 = math.sqrt(self.c) / self.n
        self.rotate, self.scale = rotate, scale
        cx, cy = self._raw(center[0] - rotate, center[1])  # d3 centres on the unrotated raw
        self.dx, self.dy = translate[0] - scale * cx, translate[1] + scale * cy

    def _raw(self, lon: float, lat: float) -> tuple[float, float]:
        lam = math.radians((lon + self.rotate + 180) % 360 - 180)
        r = math.sqrt(max(self.c - 2 * self.n * math.sin(math.radians(lat)), 0)) / self.n
        return r * math.sin(lam * self.n), self.r0 - r * math.cos(lam * self.n)

    def __call__(self, lon: float, lat: float) -> tuple[float, float]:
        x, y = self._raw(lon, lat)
        return x * self.scale + self.dx, self.dy - y * self.scale


def usa_region(lon: float, lat: float) -> str | None:
    """Which part of the composite a feature belongs to, or ``None`` if it has none."""
    if lat > 50 and (lon < -129 or lon > 170):
        return "alaska"
    if 18 < lat < 29 and -179 < lon < -154:
        return "hawaii"
    if 24 <= lat <= 49.5 and -125 <= lon <= -66:
        return "lower48"
    return None


def albers_usa_regions(scale: float = 1070.0) -> dict[str, Conic]:
    tx, ty = WIDTH / 2, USA_HEIGHT / 2
    return {
        "lower48": Conic(96, (-0.6, 38.7), (29.5, 45.5), scale, (tx, ty)),
        "alaska": Conic(154, (-2, 58.5), (55, 65), scale * 0.35,
                        (tx - 0.307 * scale, ty + 0.201 * scale)),
        "hawaii": Conic(157, (-3, 19.9), (8, 18), scale,
                        (tx - 0.205 * scale, ty + 0.212 * scale)),
    }


def mercator(lon: float, lat: float) -> tuple[float, float]:
    phi = math.radians(max(-85.0, min(85.0, lat)))
    return math.radians(lon), -math.log(math.tan(math.pi / 4 + phi / 2))


def equirectangular(lon: float, lat: float, standard: float = 0.0) -> tuple[float, float]:
    return math.radians(lon) * math.cos(math.radians(standard)), -math.radians(lat)


def fit(bounds: tuple[float, float, float, float]):
    """Scale raw planar coordinates to 960 wide. Returns (transform, height)."""
    x0, y0, x1, y1 = bounds
    span = max(x1 - x0, 1e-12)
    k = (WIDTH - 2 * _PAD) / span
    height = math.ceil((y1 - y0) * k + 2 * _PAD)

    def apply(x: float, y: float) -> tuple[float, float]:
        return (x - x0) * k + _PAD, (y - y0) * k + _PAD

    return apply, float(height)
