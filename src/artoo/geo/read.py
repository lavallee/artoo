"""Read polygons and their attributes from a zipped shapefile or GeoJSON.

Both readers return the same thing: ``(properties, rings)`` per feature, where
``rings`` is a list of ``(points, is_hole)`` in longitude/latitude, without the
repeated closing vertex. Zip members are read into memory and never extracted.
"""

from __future__ import annotations

import json
import struct
import zipfile
from pathlib import Path

from . import GeoError

Ring = tuple[list[tuple[float, float]], bool]
Feature = tuple[dict, list[Ring]]

_POLYGON_TYPES = {5, 15, 25}  # Polygon, PolygonZ, PolygonM: X/Y lead all three


def signed_area(points) -> float:
    total = 0.0
    x0, y0 = points[-1]
    for x1, y1 in points:
        total += x0 * y1 - x1 * y0
        x0, y0 = x1, y1
    return total / 2


def _open(points: list) -> list:
    return points[:-1] if len(points) > 1 and points[0] == points[-1] else points


def read_dbf(data: bytes, encoding: str = "utf-8") -> list[dict]:
    count, header, width = struct.unpack("<IHH", data[4:12])
    fields, offset, start = [], 32, 1  # byte 0 of a record is the deletion flag
    while offset < header - 1 and data[offset] != 0x0D:
        name = data[offset : offset + 11].split(b"\0")[0].decode("ascii", "replace")
        kind, size = chr(data[offset + 11]), data[offset + 16]
        fields.append((name, kind, start, size))
        start += size
        offset += 32
    rows = []
    for index in range(count):
        base = header + index * width
        row = {}
        for name, kind, at, size in fields:
            text = data[base + at : base + at + size].decode(encoding, "replace").strip(" \0")
            if kind in "NF" and text:
                try:
                    row[name] = float(text) if "." in text or "e" in text.lower() else int(text)
                    continue
                except ValueError:
                    pass
            row[name] = text
        rows.append(row)
    return rows


def read_shp(data: bytes) -> list[list[Ring]]:
    """Rings per record. A null record is an empty list, so rows stay aligned."""
    if len(data) < 100 or struct.unpack(">i", data[:4])[0] != 9994:
        raise GeoError("not a .shp file (bad header)")
    out, offset = [], 100
    while offset + 8 <= len(data):
        length = struct.unpack(">i", data[offset + 4 : offset + 8])[0] * 2
        body = offset + 8
        offset = body + length
        kind = struct.unpack("<i", data[body : body + 4])[0]
        if kind == 0:
            out.append([])
            continue
        if kind not in _POLYGON_TYPES:
            raise GeoError(f"shape type {kind} is not a polygon; artoo geo draws areas only")
        parts, points = struct.unpack("<ii", data[body + 36 : body + 44])
        starts = list(struct.unpack(f"<{parts}i", data[body + 44 : body + 44 + 4 * parts]))
        at = body + 44 + 4 * parts
        flat = struct.unpack(f"<{2 * points}d", data[at : at + 16 * points])
        rings = []
        for first, stop in zip(starts, [*starts[1:], points], strict=True):
            ring = _open(list(zip(flat[2 * first : 2 * stop : 2], flat[2 * first + 1 : 2 * stop : 2],
                                  strict=True)))
            if len(ring) >= 3:
                # The format marks a hole by winding: outer rings run clockwise.
                rings.append((ring, signed_area(ring) > 0))
        out.append(rings)
    return out


def read_zip(path: Path) -> list[Feature]:
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        shapes = [n for n in names if n.lower().endswith(".shp")]
        if len(shapes) != 1:
            raise GeoError(f"{path.name} must hold exactly one .shp (found {len(shapes)})")
        stem = shapes[0][:-4]
        by_lower = {n.lower(): n for n in names}

        def member(suffix: str) -> bytes | None:
            name = by_lower.get((stem + suffix).lower())
            return archive.read(name) if name else None

        dbf = member(".dbf")
        if dbf is None:
            raise GeoError(f"{path.name} has no {stem}.dbf beside its .shp")
        prj = (member(".prj") or b"").decode("ascii", "replace")
        if prj.lstrip().startswith("PROJCS"):
            raise GeoError(
                f"{path.name} is in a projected coordinate system; artoo geo projects from "
                "longitude/latitude, so supply a geographic (lon/lat) file"
            )
        encoding = (member(".cpg") or b"utf-8").decode("ascii", "replace").strip() or "utf-8"
        rows = read_dbf(dbf, encoding)
        rings = read_shp(archive.read(shapes[0]))
    if len(rows) != len(rings):
        raise GeoError(f"{path.name}: {len(rings)} shapes but {len(rows)} attribute rows")
    return list(zip(rows, rings, strict=True))


def read_geojson(path: Path) -> list[Feature]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GeoError(f"{path.name} is not readable GeoJSON: {exc}") from None
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
        raise GeoError(f"{path.name} must be a GeoJSON FeatureCollection")
    out = []
    for feature in data.get("features", []):
        geometry = feature.get("geometry") or {}
        props = dict(feature.get("properties") or {})
        if "id" in feature:
            props.setdefault("id", feature["id"])
        kind = geometry.get("type")
        if kind == "Polygon":
            polygons = [geometry.get("coordinates", [])]
        elif kind == "MultiPolygon":
            polygons = geometry.get("coordinates", [])
        elif kind is None:
            polygons = []
        else:
            raise GeoError(f"{path.name}: geometry {kind!r} is not a polygon")
        rings = []
        for polygon in polygons:
            for index, raw in enumerate(polygon):
                ring = _open([(float(p[0]), float(p[1])) for p in raw])
                if len(ring) >= 3:
                    rings.append((ring, index > 0))
        out.append((props, rings))
    return out


def read(path: Path) -> list[Feature]:
    if not path.is_file():
        raise GeoError(f"input {path} does not exist")
    reader = {".zip": read_zip, ".geojson": read_geojson, ".json": read_geojson}.get(
        path.suffix.lower())
    if reader:
        try:
            return reader(path)
        except GeoError:
            raise
        except (zipfile.BadZipFile, struct.error, LookupError, TypeError, ValueError) as exc:
            raise GeoError(f"{path.name} is damaged or not what it claims to be: {exc}") from None
    raise GeoError(f"{path.name}: give a zipped shapefile (.zip) or GeoJSON (.geojson, .json)")
