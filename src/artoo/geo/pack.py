"""``artoo geo build``: boundary files in, ``file://``-safe topology packs out.

The output directory holds ``base.{json,js}`` (every feature at a national
tolerance, plus an optional outline layer), ``detail-<group>.{json,js}`` at a
finer one, and ``manifest.json`` recording what they were built from. The same
inputs give the same bytes: nothing here reads a clock or depends on set order.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import GeoError, topology
from . import project as projections
from .read import read, signed_area

FORMAT = "artoo-geo/1"
MANIFEST_FORMAT = "artoo-geo-manifest/1"
MANIFEST = "manifest.json"
_GLOBAL = re.compile(r"^[A-Za-z_$][\w$]*$")
_EXPRESSION = re.compile(r"^(\w+)(?:\[(-?\d*):(-?\d*)\])?$")


@dataclass
class Options:
    inputs: list[Path]
    out: Path
    id_field: str
    name_field: str = ""
    group: str = ""
    keep: Path | None = None
    outline: Path | None = None
    outline_name: str = "states"
    outline_id: str = ""
    outline_label: str = ""
    projection: str = "albers-usa"
    base_tolerance: float = 0.5
    detail_tolerance: float = 0.02
    prefix: str = "GEO"


@dataclass
class Result:
    manifest: dict = field(default_factory=dict)
    written: list[Path] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class _Feature:
    id: str
    name: str
    group: str
    rings: list  # [(points, is_hole)]


def _value(props: dict, name: str, what: str) -> str:
    if name not in props:
        have = ", ".join(sorted(props)) or "none"
        raise GeoError(f"{what} field {name!r} is not in the input (it has {have})")
    value = props[name]
    return "" if value is None else str(value)


def group_of(props: dict, expression: str) -> str:
    """``FIELD``, ``FIELD[0:2]``, or a ``{FIELD}-{OTHER}`` template."""
    if "{" in expression:
        return re.sub(r"\{(\w+)\}", lambda m: _value(props, m.group(1), "--group"), expression)
    match = _EXPRESSION.match(expression)
    if not match:
        raise GeoError(f"--group {expression!r}: write FIELD, FIELD[0:2], or a {{FIELD}} template")
    value = _value(props, match.group(1), "--group")
    if ":" in expression:
        value = value[int(match.group(2) or 0) : int(match.group(3)) if match.group(3) else None]
    return value


def _keep_ids(path: Path) -> set[str]:
    try:
        text = path.read_text(encoding="utf-8").strip()
        if text.startswith("["):
            return {str(value) for value in json.loads(text)}
    except (OSError, ValueError) as exc:
        raise GeoError(f"--keep {path}: {exc}") from None
    return {line.strip() for line in text.splitlines() if line.strip()}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load(opts: Options) -> tuple[list[_Feature], list[_Feature], list[dict], int]:
    wanted = _keep_ids(opts.keep) if opts.keep else None
    features: dict[str, _Feature] = {}
    inputs = []
    for path in opts.inputs:
        rows = read(path)
        inputs.append({"file": path.name, "sha256": _sha256(path), "features_read": len(rows)})
        for props, rings in rows:
            key = _value(props, opts.id_field, "--id")
            if wanted is not None and key not in wanted:
                continue
            if not key or "|" in key:
                raise GeoError(f"{path.name}: {opts.id_field!r} value {key!r} is empty or holds "
                               "'|'; choose another --id field")
            if key in features:
                raise GeoError(
                    f"id {key!r} appears twice across the inputs; limit the build with --keep "
                    "or choose a --id field that is unique"
                )
            features[key] = _Feature(
                key,
                _value(props, opts.name_field, "--name") if opts.name_field else "",
                group_of(props, opts.group) if opts.group else "",
                rings,
            )
    missing = len(wanted - set(features)) if wanted is not None else 0
    outline = []
    if opts.outline:
        rows = read(opts.outline)
        inputs.append({"file": opts.outline.name, "sha256": _sha256(opts.outline),
                       "features_read": len(rows), "role": "outline"})
        id_field = opts.outline_id or opts.id_field
        label = opts.outline_label or opts.name_field
        for props, rings in rows:
            outline.append(_Feature(
                _value(props, id_field, "--outline-id"),
                _value(props, label, "--outline-label") if label else "",
                "", rings,
            ))
    ordered = [features[key] for key in sorted(features)]
    return ordered, sorted(outline, key=lambda f: f.id), inputs, missing


def _anchor(rings) -> tuple[float, float]:
    points = max((r for r, _ in rings), key=lambda r: abs(signed_area(r)))
    return (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))


def _grid(points, is_hole: bool) -> list | None:
    """Planar floats to integer grid points, wound so that holes subtract on a canvas."""
    ring = []
    for x, y in points:
        p = (round(x * topology.GRID), round(y * topology.GRID))
        if not ring or ring[-1] != p:
            ring.append(p)
    if len(ring) > 1 and ring[0] == ring[-1]:
        ring.pop()
    if len(ring) < 3:
        return None
    if (signed_area(ring) < 0) != is_hole:
        ring.reverse()
    return ring


def _projected(features, outline, projection: str):
    """Replace every feature's rings with grid rings. Returns (height, parts lost).

    A feature left with no rings is one the projection has no room for.
    """
    lost_parts = 0
    everything = [*features, *outline]
    if projection == "albers-usa":
        regions = projections.albers_usa_regions()
        height = projections.USA_HEIGHT
        for f in everything:
            region = projections.usa_region(*_anchor(f.rings)) if f.rings else None
            out = []
            for points, hole in f.rings if region else []:
                xy = [regions[region](lon, lat) for lon, lat in points]
                # Outlying islands can fall off the composite's canvas entirely.
                if not any(-20 <= x <= 980 and -20 <= y <= 520 for x, y in xy):
                    lost_parts += 1
                    continue
                ring = _grid(xy, hole)
                if ring:
                    out.append((ring, hole))
            f.rings = out
        return height, lost_parts

    if projection == "mercator":
        forward = projections.mercator
    elif projection == "equirectangular":
        lats = [lat for f in everything for points, _ in f.rings for _, lat in points]
        standard = (min(lats) + max(lats)) / 2 if lats else 0.0

        def forward(lon, lat):
            return projections.equirectangular(lon, lat, standard)
    else:
        raise GeoError(f"--projection {projection!r}: use {', '.join(projections.PROJECTIONS)}")
    raw = [[([forward(lon, lat) for lon, lat in pts], hole) for pts, hole in f.rings]
           for f in everything]
    xs = [p[0] for rings in raw for pts, _ in rings for p in pts]
    ys = [p[1] for rings in raw for pts, _ in rings for p in pts]
    if not xs:
        raise GeoError("the inputs hold no polygons to draw")
    fit, height = projections.fit((min(xs), min(ys), max(xs), max(ys)))
    for f, rings in zip(everything, raw, strict=True):
        f.rings = [(ring, hole) for pts, hole in rings
                   if (ring := _grid([fit(*p) for p in pts], hole))]
    return height, lost_parts


def _topology(features):
    """Arcs over all features' rings, and per feature per ring its refs."""
    arcs, refs = topology.build([ring for f in features for ring, _ in f.rings])
    at, per_feature = 0, []
    for f in features:
        per_feature.append(refs[at : at + len(f.rings)])
        at += len(f.rings)
    return arcs, per_feature


def _visible_rings(feature, refs, tolerance: float) -> list:
    """Drop parts smaller than the tolerance, never a feature's largest."""
    if len(feature.rings) < 2:
        return refs
    areas = [abs(signed_area(ring)) for ring, _ in feature.rings]
    limit = (tolerance * topology.GRID) ** 2
    largest = areas.index(max(areas))
    return [r for i, r in enumerate(refs) if i == largest or areas[i] >= limit]


def _encode(arcs, features, per_feature, tolerance: float, step: int) -> tuple[dict, int]:
    """Simplify, quantize and renumber just the arcs these features reference."""
    limit = tolerance * topology.GRID
    chosen = [_visible_rings(f, refs, tolerance)
              for f, refs in zip(features, per_feature, strict=True)]
    kept: dict[int, set] = {}
    for rings in chosen:
        for ring in rings:
            for ref in ring:
                index = ref if ref >= 0 else ~ref
                if index not in kept:
                    kept[index] = set(topology.simplify(arcs[index], limit))
    # A ring of several arcs can thin to a line even though each arc is fine.
    for rings in chosen:
        for ring in rings:
            indexes = [r if r >= 0 else ~r for r in ring]
            while sum(len(kept[i]) - 1 for i in indexes) < 3:
                longest = max(indexes, key=lambda i: len(arcs[i]) - len(kept[i]))
                if not topology.add_vertex(arcs[longest], kept[longest]):
                    break
    number: dict[int, int] = {}
    out_arcs, out_rings = [], []
    for rings in chosen:
        converted = []
        for ring in rings:
            refs = []
            for ref in ring:
                index = ref if ref >= 0 else ~ref
                if index not in number:
                    number[index] = len(out_arcs)
                    out_arcs.append(topology.quantize(
                        [arcs[index][i] for i in sorted(kept[index])], step))
                refs.append(number[index] if ref >= 0 else ~number[index])
            converted.append(refs)
        out_rings.append(converted)
    encoded = {"arcs": topology.encode_arcs(out_arcs), "rings": topology.encode_rings(out_rings)}
    return encoded, sum(len(a) for a in out_arcs)


def _step(tolerance: float, divisor: int) -> int:
    """Quantum in grid units: fine enough that snapping stays inside the tolerance."""
    return max(1, round((tolerance / divisor if tolerance > 0 else 0.01) * topology.GRID))


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _write(out: Path, stem: str, global_name: str, pack: dict) -> dict:
    body = _dumps(pack)
    json_path, js_path = out / f"{stem}.json", out / f"{stem}.js"
    json_path.write_bytes((body + "\n").encode())
    # U+2028/9 are legal in JSON strings and were not always legal in scripts.
    script = body.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    js_path.write_bytes(
        ("/* Generated by artoo geo build. The sibling JSON is canonical. */\n"
         f"window.{global_name} = {script};\n").encode())
    return {"global": global_name, "json": json_path.name, "script": js_path.name,
            "bytes": json_path.stat().st_size, "script_bytes": js_path.stat().st_size}


def _previous_files(out: Path) -> set[str]:
    """Files an earlier build in this directory claimed, so stale groups can go."""
    try:
        old = json.loads((out / MANIFEST).read_text(encoding="utf-8"))
        if old.get("format") != MANIFEST_FORMAT:
            return set()
        entries = [old.get("base") or {}, *(old.get("detail") or {}).values()]
        return {name for e in entries for name in (e.get("json"), e.get("script"))
                if name and Path(name).name == name}
    except (OSError, ValueError, AttributeError):
        return set()


def run(opts: Options) -> Result:
    if not opts.inputs:
        raise GeoError("give at least one input file")
    if not _GLOBAL.match(opts.prefix):
        raise GeoError(f"--global {opts.prefix!r} is not a JavaScript name")
    features, outline, inputs, keep_missing = _load(opts)
    if not features:
        raise GeoError("no features to draw; check --keep and --id against the inputs")
    height, lost_parts = _projected(features, outline, opts.projection)
    drawn = [f for f in features if f.rings]
    outline_drawn = [f for f in outline if f.rings]
    if not drawn:
        raise GeoError(f"no feature falls inside the {opts.projection} projection")

    result = Result()
    if keep_missing:
        result.notes.append(f"{keep_missing} --keep id(s) matched no input feature")
    lost = [f.id for f in features if not f.rings]
    lost_outline = [f.id for f in outline if not f.rings]
    for kind, ids in (("feature", lost), ("outline feature", lost_outline)):
        if ids:
            sample = ", ".join(ids[:8]) + (" …" if len(ids) > 8 else "")
            result.notes.append(
                f"dropped {len(ids)} {kind}(s) outside {opts.projection} "
                f"(territories) or without a polygon: {sample}"
            )
    if lost_parts:
        result.notes.append(f"dropped {lost_parts} outlying part(s) that fall off the canvas")

    arcs, per_feature = _topology(drawn)
    base_step = _step(opts.base_tolerance, 2)
    frame = {"format": FORMAT, "projection": opts.projection, "width": projections.WIDTH,
             "height": height}

    names = {f.id: f.name for f in outline_drawn}
    groups = sorted({f.group for f in drawn if f.group})
    safe = {g: re.sub(r"\W", "_", g, flags=re.A) for g in groups}
    if len({s.lower() for s in safe.values()}) != len(safe):
        raise GeoError("two --group values differ only in punctuation or case; pick another field")

    encoded, points = _encode(arcs, drawn, per_feature, opts.base_tolerance, base_step)
    order = {g: i + 1 for i, g in enumerate(groups)}  # 0 = ungrouped
    # Sorted ids usually keep a group together, so membership is run-length coded.
    member = topology.Writer()
    for key, run in itertools.groupby(drawn, lambda f: f.group):
        member.unsigned(order.get(key, 0))
        member.unsigned(sum(1 for _ in run))
    base = {
        **frame, "kind": "base", "quantum": base_step / topology.GRID,
        "tolerance": opts.base_tolerance,
        "ids": topology.front_code([f.id for f in drawn]),
        "names": "|".join(" ".join(f.name.replace("|", "/").split()) for f in drawn),
        "groups": [{"id": g, "name": names.get(g) or g} for g in groups],
        "group_of": member.text(),
        **encoded,
    }
    outline_entry = None
    if outline_drawn:
        o_arcs, o_refs = _topology(outline_drawn)
        o_encoded, o_points = _encode(o_arcs, outline_drawn, o_refs, opts.base_tolerance,
                                      base_step)
        base["outline"] = {
            "name": opts.outline_name,
            "ids": [f.id for f in outline_drawn],
            "names": [f.name for f in outline_drawn],
            **o_encoded,
        }
        outline_entry = {"name": opts.outline_name, "features": len(outline_drawn),
                         "points": o_points}

    opts.out.mkdir(parents=True, exist_ok=True)
    stale = _previous_files(opts.out)
    base_entry = _write(opts.out, "base", f"{opts.prefix}_BASE", base)
    base_entry.update(features=len(drawn), points=points)

    detail = {}
    detail_step = _step(opts.detail_tolerance, 4)
    for group in groups:
        chosen = [i for i, f in enumerate(drawn) if f.group == group]
        members = [drawn[i] for i in chosen]
        encoded, count = _encode(arcs, members, [per_feature[i] for i in chosen],
                                 opts.detail_tolerance, detail_step)
        pack = {**frame, "kind": "detail", "group": group,
                "quantum": detail_step / topology.GRID, "tolerance": opts.detail_tolerance,
                "ids": topology.front_code([f.id for f in members]), **encoded}
        entry = _write(opts.out, f"detail-{safe[group]}",
                       f"{opts.prefix}_DETAIL_{safe[group]}", pack)
        entry.update(features=len(members), points=count)
        detail[group] = entry

    manifest = {
        "format": MANIFEST_FORMAT,
        "projection": opts.projection,
        "width": projections.WIDTH,
        "height": height,
        "tolerance": {"base": opts.base_tolerance, "detail": opts.detail_tolerance},
        "fields": {"id": opts.id_field, "name": opts.name_field, "group": opts.group},
        "inputs": inputs,
        "keep": {"file": opts.keep.name, "sha256": _sha256(opts.keep), "unmatched": keep_missing}
        if opts.keep else None,
        "dropped": {"count": len(lost), "ids": lost, "outline": lost_outline,
                    "outlying_parts": lost_parts},
        "base": base_entry,
        "detail": detail,
        "outline": outline_entry,
    }
    (opts.out / MANIFEST).write_bytes(
        (json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode())
    current = {name for e in [base_entry, *detail.values()] for name in (e["json"], e["script"])}
    for name in sorted(stale - current):
        (opts.out / name).unlink(missing_ok=True)
    result.manifest = manifest
    result.written = [opts.out / name for name in sorted(current)] + [opts.out / MANIFEST]
    return result
