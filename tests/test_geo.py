"""artoo-geo: boundary readers, projections, topology packs, and the `geo` block."""

from __future__ import annotations

import json
import math
import shutil
import struct
import subprocess
import zipfile
from pathlib import Path

import pytest
from click.testing import CliRunner

from artoo import content, libraries, manifest
from artoo.cli import main
from artoo.geo import GeoError, project, topology
from artoo.geo import pack as geo_pack
from artoo.geo.read import read, read_shp, signed_area

# -- fixtures -----------------------------------------------------------------


def _clockwise(x0, y0, x1, y1):
    return [(x0, y0), (x0, y1), (x1, y1), (x1, y0)]


def _shp(records) -> bytes:
    """A polygon .shp; each record is a list of rings, or None for a null shape."""
    body = b""
    for number, rings in enumerate(records, 1):
        if rings is None:
            content_ = struct.pack("<i", 0)
        else:
            closed = [[*ring, ring[0]] for ring in rings]
            points = [p for ring in closed for p in ring]
            starts, at = [], 0
            for ring in closed:
                starts.append(at)
                at += len(ring)
            content_ = struct.pack("<i4d2i", 5, 0, 0, 0, 0, len(closed), len(points))
            content_ += struct.pack(f"<{len(starts)}i", *starts)
            content_ += b"".join(struct.pack("<2d", *p) for p in points)
        body += struct.pack(">2i", number, len(content_) // 2) + content_
    header = struct.pack(">i", 9994) + b"\0" * 20 + struct.pack(">i", (100 + len(body)) // 2)
    header += struct.pack("<2i", 1000, 5) + b"\0" * 64
    return header + body


def _dbf(fields, rows) -> bytes:
    width = 1 + sum(size for _, _, size in fields)
    header = 32 + 32 * len(fields) + 1
    out = struct.pack("<4BIHH", 3, 24, 1, 1, len(rows), header, width) + b"\0" * 20
    for name, kind, size in fields:
        out += name.encode().ljust(11, b"\0") + kind.encode() + b"\0" * 4
        out += bytes([size]) + b"\0" * 15
    out += b"\r"
    for row in rows:
        out += b" " + b"".join(
            str(value).encode().ljust(size)[:size]
            for value, (_, _, size) in zip(row, fields, strict=True))
    return out


def _zip(path: Path, records, fields, rows, prj: str = 'GEOGCS["x"]') -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("t.shp", _shp(records))
        archive.writestr("t.dbf", _dbf(fields, rows))
        archive.writestr("t.prj", prj)
    return path


def _feature(fid, name, group, *rings):
    closed = [[*map(list, ring), list(ring[0])] for ring in rings]
    return {"type": "Feature", "properties": {"id": fid, "name": name, "state": group},
            "geometry": {"type": "Polygon", "coordinates": closed}}


def _wavy(x0, y0, x1, y1, n=12):
    """A shared edge with real shape, so simplification has something to do."""
    return [(x0 + (x1 - x0) * t / n + (0.004 * (t % 3) if 0 < t < n else 0),
             y0 + (y1 - y0) * t / n) for t in range(n + 1)]


def _towns() -> list[dict]:
    seam = _wavy(-89.0, 40.0, -89.0, 41.0)
    west = [(-90.0, 40.0), *seam, (-90.0, 41.0)]
    east = [(-88.0, 40.0), (-88.0, 41.0), *seam[::-1]]
    enclave = [(-89.6, 40.4), (-89.4, 40.4), (-89.4, 40.6), (-89.6, 40.6)]
    return [
        _feature("A1", "Alder", "W", west, enclave[::-1]),
        _feature("A2", "Bram", "E", east),
        _feature("A3", "Mote", "W", enclave),
    ]


def _geojson(path: Path, features) -> Path:
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
    return path


def _states() -> list[dict]:
    return [
        _feature("W", "Westmark", "", [(-90, 40), (-89, 40), (-89, 41), (-90, 41)]),
        _feature("E", "Eastmark", "", [(-89, 40), (-88, 40), (-88, 41), (-89, 41)]),
    ]


def _build(tmp_path: Path, out: Path, features=None, **options) -> geo_pack.Result:
    source = _geojson(tmp_path / "towns.geojson", features or _towns())
    settings = {"id_field": "id", "name_field": "name", "group": "state",
                "projection": "mercator", **options}
    return geo_pack.run(geo_pack.Options(inputs=[source], out=out, **settings))


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _rings(pack: dict) -> dict[str, list[list[tuple[int, int]]]]:
    """Decode a pack back into rings, the way geo.js walks them."""
    arcs = topology.decode_arcs(pack["arcs"])
    out = {}
    for fid, rings in zip(topology.front_decode(pack["ids"]),
                          topology.decode_rings(pack["rings"]), strict=True):
        out[fid] = []
        for ring in rings:
            points: list = []
            for ref in ring:
                arc = arcs[ref] if ref >= 0 else arcs[~ref][::-1]
                points.extend(arc if not points else arc[1:])
            out[fid].append(points)
    return out


def build_example_packs(directory: Path, m) -> None:
    """What the `geo` block's documented example needs: packs, and an OPP data pack."""
    states = _geojson(directory / "states.geojson", _states())
    _build(directory, m.site_dir / "geo", outline=states)
    rows = [{"g": "A1", "n": "Alder", "k": "zero", "s": "WM", "p": 5200},
            {"g": "A2", "n": "Bram", "k": "thin", "s": "EM", "p": 6100}]
    source = directory / "opp.json"
    source.write_text(json.dumps({"towns": rows}))
    m.data_packs = [{"source": source.name, "path": "data/opp.json", "global": "OPP"}]


# -- readers ------------------------------------------------------------------


def test_shapefile_rings_holes_and_multipart(tmp_path):
    outer, hole = _clockwise(0, 0, 4, 4), _clockwise(1, 1, 2, 2)[::-1]
    island = _clockwise(10, 0, 11, 1)
    source = _zip(tmp_path / "t.zip", [[outer, hole, island], None],
                  [("GEOID", "C", 4), ("NAME", "C", 8), ("ALAND", "N", 6)],
                  [("0001", "Alder", 12), ("0002", "Nowhere", "")])

    (props, rings), (second, empty) = read(source)

    assert props == {"GEOID": "0001", "NAME": "Alder", "ALAND": 12}
    assert [is_hole for _, is_hole in rings] == [False, True, False]
    assert rings[0][0] == outer  # the repeated closing vertex is gone
    assert abs(signed_area(rings[1][0])) == 1
    assert second["NAME"] == "Nowhere" and empty == []


def test_shapefile_refusals_name_the_problem(tmp_path):
    fields, rows = [("GEOID", "C", 4)], [("1",)]
    projected = _zip(tmp_path / "p.zip", [[_clockwise(0, 0, 1, 1)]], fields, rows,
                     prj='PROJCS["utm"]')
    with pytest.raises(GeoError, match="projected coordinate system"):
        read(projected)
    (tmp_path / "bad.zip").write_bytes(b"not a zip")
    with pytest.raises(GeoError, match="damaged"):
        read(tmp_path / "bad.zip")
    with pytest.raises(GeoError, match="bad header"):
        read_shp(b"\0" * 120)
    with pytest.raises(GeoError, match="does not exist"):
        read(tmp_path / "absent.zip")


# -- projections --------------------------------------------------------------


@pytest.mark.parametrize(("region", "lonlat", "expected"), [
    # d3 places each part's centre at a known offset from the translate point.
    ("lower48", (-96.6, 38.7), (480, 250)),
    ("alaska", (-156, 58.5), (480 - 0.307 * 1070, 250 + 0.201 * 1070)),
    ("hawaii", (-160, 19.9), (480 - 0.205 * 1070, 250 + 0.212 * 1070)),
])
def test_albers_usa_centres_match_d3(region, lonlat, expected):
    assert project.usa_region(*lonlat) == region
    assert project.albers_usa_regions()[region](*lonlat) == pytest.approx(expected)


def test_albers_usa_has_no_place_for_territories_and_wraps_the_aleutians():
    assert project.usa_region(-66.1, 18.4) is None  # San Juan
    assert project.usa_region(144.8, 13.5) is None  # Guam
    assert project.usa_region(173.2, 52.9) == "alaska"  # Attu, east longitude
    x, _ = project.albers_usa_regions()["alaska"](173.2, 52.9)
    assert x < project.albers_usa_regions()["alaska"](-170, 52.9)[0]


def test_mercator_equirectangular_and_fit():
    assert project.mercator(0, 0) == pytest.approx((0, 0))
    assert project.mercator(180, 45) == pytest.approx((math.pi, -math.asinh(1)))
    assert project.equirectangular(90, 30, standard=60) == pytest.approx(
        (math.pi / 4, -math.pi / 6))
    apply, height = project.fit((0, 0, 2, 1))
    assert apply(0, 0) == (8, 8) and apply(2, 1) == pytest.approx((952, 480))
    assert height == 488


# -- topology and encoding ----------------------------------------------------


def test_a_shared_border_is_one_arc_used_both_ways():
    left = [(0, 0), (10, 0), (10, 5), (10, 10), (0, 10)]
    right = [(10, 0), (20, 0), (20, 10), (10, 10), (10, 5)]
    arcs, (a, b) = topology.build([left, right])
    shared = {r if r >= 0 else ~r for r in a} & {r if r >= 0 else ~r for r in b}
    assert len(shared) == 1
    index = shared.pop()
    assert (index in a) != (index in b)
    assert sorted(arcs[index]) == [(10, 0), (10, 5), (10, 10)]


def test_an_enclave_and_its_hole_share_one_closed_arc():
    hole = [(4, 4), (4, 6), (6, 6), (6, 4)]
    enclave = [(6, 6), (4, 6), (4, 4), (6, 4)]  # same loop, other direction and start
    arcs, refs = topology.build([hole, enclave])
    assert len(arcs) == 1
    assert refs == [[0], [~0]]


def test_simplify_keeps_shape_and_never_collapses_a_ring():
    line = [(0, 0), (5, 1), (10, 0), (15, 40), (20, 0)]
    assert topology.simplify(line, 2) == [0, 2, 3, 4]
    loop = [(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)]
    kept = topology.simplify(loop, 100)
    assert len(kept) == 4 and kept[0] == 0 and kept[-1] == 4


def test_quantize_and_delta_encoding_round_trip():
    assert topology.quantize([(0, 0), (1, 1), (26, 49)], 10) == [(0, 0), (3, 5)]
    assert topology.quantize([(0, 0), (1, 1)], 10) == [(0, 0), (0, 0)]
    arcs = [[(0, 0), (31, -32), (100000, 7)], [(-5, -5), (-5, -5)]]
    assert topology.decode_arcs(topology.encode_arcs(arcs)) == arcs
    rings = [[[0, 1, ~0]], [], [[5, ~2], [1000]]]
    assert topology.decode_rings(topology.encode_rings(rings)) == rings
    ids = ["0100100", "0100124", "0100196", "4819000", "4819000a"]
    assert topology.front_decode(topology.front_code(ids)) == ids


# -- packs --------------------------------------------------------------------


def test_build_writes_json_and_script_packs_with_provenance(tmp_path):
    states = _geojson(tmp_path / "states.geojson", _states())
    result = _build(tmp_path, tmp_path / "geo", outline=states)
    out = tmp_path / "geo"
    assert sorted(p.name for p in out.iterdir()) == [
        "base.js", "base.json", "detail-E.js", "detail-E.json",
        "detail-W.js", "detail-W.json", "manifest.json"]
    base = _load(out / "base.json")
    script = (out / "base.js").read_text()
    assert script.split("window.GEO_BASE = ", 1)[1].rstrip(";\n") == json.dumps(
        base, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    assert base["groups"] == [{"id": "E", "name": "Eastmark"}, {"id": "W", "name": "Westmark"}]
    assert base["names"] == "Alder|Bram|Mote"
    assert base["outline"]["ids"] == ["E", "W"]
    m = _load(out / "manifest.json")
    assert m == result.manifest
    assert m["projection"] == "mercator"
    assert m["tolerance"] == {"base": 0.5, "detail": 0.02}
    assert [i["file"] for i in m["inputs"]] == ["towns.geojson", "states.geojson"]
    assert all(len(i["sha256"]) == 64 for i in m["inputs"])
    assert m["base"]["features"] == 3
    assert m["base"]["bytes"] == (out / "base.json").stat().st_size
    assert m["detail"]["W"]["features"] == 2
    # Finer packs keep more of the wavy seam than the national one.
    assert m["detail"]["E"]["points"] > len(topology.decode_arcs(base["arcs"])[0])


def test_decoded_borders_still_coincide(tmp_path):
    _build(tmp_path, tmp_path / "geo")
    base = _load(tmp_path / "geo" / "base.json")
    rings = _rings(base)
    west, east, mote = rings["A1"], rings["A2"], rings["A3"]
    assert len(west) == 2  # outer and hole
    assert set(west[1]) == set(mote[0])
    assert len(set(west[0]) & set(east[0])) >= 2
    assert all(ring[0] == ring[-1] for feature in rings.values() for ring in feature)


def test_builds_are_byte_identical_whatever_the_feature_order(tmp_path):
    _build(tmp_path, tmp_path / "one")
    _build(tmp_path, tmp_path / "two")
    for path in (tmp_path / "one").iterdir():
        assert path.read_bytes() == (tmp_path / "two" / path.name).read_bytes(), path.name
    _build(tmp_path, tmp_path / "three", features=_towns()[::-1])
    assert _rings(_load(tmp_path / "one" / "base.json")) == _rings(
        _load(tmp_path / "three" / "base.json"))


def test_keep_limits_and_stale_detail_packs_are_removed(tmp_path):
    _build(tmp_path, tmp_path / "geo")
    keep = tmp_path / "keep.json"
    keep.write_text('["A1", "A3", "ZZ"]')
    result = _build(tmp_path, tmp_path / "geo", keep=keep)
    assert not (tmp_path / "geo" / "detail-E.js").exists()
    assert result.manifest["keep"]["unmatched"] == 1
    assert "1 --keep id(s) matched no input feature" in result.notes[0]
    keep.write_text("A2\n")
    assert _build(tmp_path, tmp_path / "geo", keep=keep).manifest["base"]["features"] == 1


def test_territories_are_dropped_by_name_from_the_us_composite(tmp_path):
    features = [*_towns(), _feature("PR1", "Juana", "PR",
                                    [(-66.2, 18.3), (-66.1, 18.3), (-66.1, 18.4)])]
    result = _build(tmp_path, tmp_path / "geo", features=features, projection="albers-usa")
    assert result.manifest["dropped"]["ids"] == ["PR1"]
    assert result.manifest["height"] == 500
    assert any("PR1" in note for note in result.notes)
    assert "PR" not in result.manifest["detail"]


def test_group_expressions():
    props = {"GEOID": "3400160", "ST": "34"}
    assert geo_pack.group_of(props, "ST") == "34"
    assert geo_pack.group_of(props, "GEOID[0:2]") == "34"
    assert geo_pack.group_of(props, "{ST}-{ST}") == "34-34"


def test_build_errors_name_the_flag(tmp_path):
    with pytest.raises(GeoError, match=r"--id field 'GEOID' is not in the input \(it has id"):
        _build(tmp_path, tmp_path / "geo", id_field="GEOID")
    with pytest.raises(GeoError, match="appears twice"):
        _build(tmp_path, tmp_path / "geo", features=[*_towns(), _towns()[0]])


def test_cli_builds_and_reports(tmp_path, monkeypatch):
    _geojson(tmp_path / "towns.geojson", _towns())
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(main, ["geo", "build", "towns.geojson", "--id", "id",
                                       "--projection", "equirectangular"])
    assert result.exit_code == 0, result.output
    assert "base: 3 features" in result.output
    assert (tmp_path / "site" / "geo" / "base.js").is_file()
    failed = CliRunner().invoke(main, ["geo", "build", "towns.geojson", "--id", "nope"])
    assert failed.exit_code == 1 and "--id field 'nope'" in failed.output


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_browser_decoder_reads_what_python_writes(tmp_path):
    _build(tmp_path, tmp_path / "geo")
    library = libraries.get("artoo-geo").root / "geo.js"
    code = (
        "const g=require(process.argv[1]);"
        "const p=JSON.parse(require('fs').readFileSync(process.argv[2]));"
        "console.log(JSON.stringify({ids:g.decode.ids(p.ids),rings:g.decode.rings(p.rings),"
        "arcs:g.decode.arcs(p.arcs,1).map(a=>Array.from(a))}))"
    )
    pack_path = tmp_path / "geo" / "base.json"
    proc = subprocess.run(["node", "-e", code, str(library), str(pack_path)],
                          capture_output=True, text=True, check=True)
    got, pack = json.loads(proc.stdout), _load(pack_path)
    assert got["ids"] == topology.front_decode(pack["ids"])
    assert got["rings"] == topology.decode_rings(pack["rings"])
    assert got["arcs"] == [[c for p in arc for c in p]
                           for arc in topology.decode_arcs(pack["arcs"])]


# -- the block ----------------------------------------------------------------

ROWS = [
    {"g": "A1", "n": "Alder", "k": "zero", "p": 5200},
    {"g": "A3", "n": "Mote", "k": "thin", "p": 6100},
]
FENCE = "::: geo #map base=GEO_BASE data=OPP rows=towns"
BODY = ("detail=GEO_DETAIL_{group} key=g name=n color=k legend\n"
        "layers=k:zero,thin outline=states tooltip=n,p:Population select=group\n"
        "fallback=towns-table noun=towns")


@pytest.fixture
def mapped(artifact):
    """An artifact with built packs and a declared data pack."""
    work = artifact.dir / "work"
    work.mkdir(exist_ok=True)
    (work / "pack.json").write_text(json.dumps({"towns": ROWS}))
    states = _geojson(work / "states.geojson", _states())
    _build(work, artifact.site_dir / "geo", outline=states)
    artifact.data_packs = [{"source": "work/pack.json", "path": "data/pack.json",
                            "global": "OPP"}]
    artifact.content_source = "content.md"
    artifact.save()
    return artifact


def _render(artifact, block: str):
    (artifact.dir / "content.md").write_text(f"# Map\n\n{block}\n")
    return content.render(manifest.load(artifact.dir))


def test_block_renders_and_vendors_the_library(mapped):
    result = _render(mapped, f"{FENCE}\n{BODY}\nzero | No outlet | chart-1\n"
                             "thin | One outlet | chart-2 off\n:::")
    assert result.problems == []
    page = (mapped.site_dir / "index.html").read_text()
    assert '<figure class="article-figure article-breakout geo" id="map"' in page
    assert 'data-block="geo"' in page
    assert '<a href="#towns-table">The same data as a table</a>' in page
    for src in ("data/pack.js", "geo/base.js", "lib/artoo-geo/geo.js"):
        assert f'<script src="{src}"></script>' in page
    assert "detail-W.js" in page and '<script src="geo/detail-W.js">' not in page
    assert '"layers": [{"value": "zero", "label": "No outlet", "color": "chart-1"}' in page
    assert '"off": true' in page
    assert '"tooltip": [["n", "n"], ["p", "Population"]]' in page
    assert any(e["name"] == "artoo-geo" for e in manifest.load(mapped.dir).libraries)


def test_block_numeric_scale(mapped):
    result = _render(mapped, "::: geo base=GEO_BASE data=OPP rows=towns key=g color=p "
                             "domain=0,10000\n:::")
    assert result.problems == []
    assert '"domain": [0, 10000]' in (mapped.site_dir / "index.html").read_text()


@pytest.mark.parametrize(("block", "message"), [
    ("::: geo base=GEO_BASE data=NOPE\n:::",
     "data='NOPE' names no [[data]] pack (declared globals: OPP)"),
    ("::: geo base=GEO_BASE data=OPP rows=towns packs=maps\n:::",
     "no boundary packs in site/maps/"),
    ("::: geo base=OTHER data=OPP rows=towns key=g\n:::", "base='OTHER' is not in site/geo/"),
    (f"{FENCE} key=g detail=GEO_DETAIL\n:::", "needs {group}"),
    (f"{FENCE} key=g detail=OTHER_{{group}}\n:::", "no pack OTHER_E in site/geo/"),
    (f"{FENCE} key=g outline=counties\n:::", "outline='counties' is not in the packs"),
    (f"{FENCE} key=g color=missing\n:::", "color field 'missing' is not in the data"),
    (f"{FENCE} key=g\ntooltip=p,oops\n:::", "tooltip field 'oops' is not in the data"),
    (f"{FENCE} key=n\n:::", "no row joins a boundary"),
    (f"{FENCE} key=g color=p\n:::", "state its scale with domain=low,high"),
    (f"{FENCE} key=g color=p domain=9,1\n:::", "must be two numbers, low,high"),
    (f"{FENCE} key=g color=k\nlayers=p:zero\n:::", "layers= is keyed on 'p'"),
    (f"{FENCE} key=g color=k\nzero | Z | puce\n:::", "unknown 'puce'"),
    (f"{FENCE} key=g color=k layers=k:absent\n:::", "no layer value occurs"),
    (f"{FENCE} key=g\ncolour=k\n:::", "no attribute 'colour' here"),
])
def test_block_errors_say_what_to_change(mapped, block, message):
    result = _render(mapped, block)
    assert result.status == "error"
    assert any(message in problem for problem in result.problems), result.problems
    assert result.problems[0].startswith("content.md:")
