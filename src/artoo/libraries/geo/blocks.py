"""The ``geo`` Markdown block: boundary packs bound to a data pack by name.

Everything that can be wrong about the binding is wrong silently in a browser
(a misspelt field is just a grey map), so the build checks it: both packs
exist, the fields are in the data, the ids actually join, and every layer and
colour named is one the map can draw.
"""

from __future__ import annotations

import json
from pathlib import Path

from ...blocks import Attr, Block, Call, esc, parse_args
from ...geo import topology

MANIFEST_FORMAT = "artoo-geo-manifest/1"
COLOURS = tuple(f"chart-{n}" for n in range(1, 9)) + ("accent", "success", "warn", "danger",
                                                      "muted")
# Okabe–Ito in the order that stays legible on paper: yellow (chart-7) goes late.
DEFAULT_COLOURS = ("chart-1", "chart-2", "chart-5", "chart-6", "chart-4", "chart-3", "chart-8",
                   "chart-7")
_MAX_CATEGORIES = 12


def _attributes(call: Call) -> tuple[dict[str, str], list[tuple[int, str]]] | None:
    """Fence attributes plus continuation lines; lines with a ``|`` describe layers."""
    attrs = dict(call.attrs)
    layer_lines = []
    ok = True
    known = [a.name for a in call.block.attrs]
    for offset, line in call.lines():
        if "|" in line:
            layer_lines.append((offset, line))
            continue
        _, pairs, words = parse_args(line)
        for word in words:
            spec = call.block.attr(word)
            if spec is None or not spec.flag:
                call.error(f"unexpected word {word!r}; a body line is `attribute=value` or "
                           "`value | Label | colour`", offset)
                ok = False
            attrs[word] = ""
        for key, value in pairs.items():
            spec = call.block.attr(key)
            if spec is None or spec.flag:
                call.error(f"no attribute {key!r} here; it takes {', '.join(known)}", offset)
                ok = False
            attrs[key] = value
    return (attrs, layer_lines) if ok else None


def _data_pack(call: Call, global_name: str, key: str):
    pack = next((p for p in call.ctx.data_packs if p.get("global") == global_name), None)
    if pack is None:
        declared = ", ".join(sorted(str(p.get("global")) for p in call.ctx.data_packs)) or "none"
        call.error(
            f"data={global_name!r} names no [[data]] pack (declared globals: {declared}); "
            'add a [[data]] entry with global = "…" to artifact.toml'
        )
        return None, None
    try:
        source = Path(str(call.ctx.artifact_dir)) / str(pack.get("source", ""))
        value = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        call.error(f"the source of data pack {global_name!r} cannot be read as JSON")
        return pack, None
    for part in key.split(".") if key else []:
        value = value.get(part) if isinstance(value, dict) else None
    if not isinstance(value, list):
        where = f"key {key!r} of " if key else ""
        call.error(f"{where}pack {global_name!r} is not a list of rows; "
                   "point rows= at the array (e.g. rows=items)")
        return pack, None
    return pack, [row for row in value if isinstance(row, dict)]


def _manifest(call: Call, directory: str) -> dict | None:
    site = Path(str(call.ctx.site_dir))
    if Path(directory).is_absolute() or ".." in Path(directory).parts:
        call.error(f"packs={directory!r} must be a directory inside the site")
        return None
    try:
        value = json.loads((site / directory / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        value = None
    if not isinstance(value, dict) or value.get("format") != MANIFEST_FORMAT:
        call.error(
            f"no boundary packs in site/{directory}/; add an `artoo geo build … "
            f"--out site/{directory}` line to [build] commands, or set packs= to where they are"
        )
        return None
    return value


def _number(value: float):
    return int(value) if value == int(value) else value


def _fields(spec: str) -> list[list[str]]:
    """``n,p:Population,d`` → [[field, label], …]."""
    out = []
    for part in spec.split(","):
        name, _, label = part.strip().partition(":")
        if name:
            out.append([name, label.strip() or name])
    return out


def _layers(call: Call, attrs, layer_lines, rows, color: str) -> list[dict] | None:
    layers: list[dict] = []
    spec = attrs.get("layers", "")
    if spec:
        field, sep, values = spec.partition(":")
        if not sep:
            field, values = color, spec
        if field.strip() != color:
            call.error(f"layers= is keyed on {field.strip()!r} but color={color!r}; "
                       "layers toggle the colour categories, so name the same field")
            return None
        layers = [{"value": v.strip()} for v in values.split(",") if v.strip()]
    listed = {layer["value"]: layer for layer in layers}
    for offset, line in layer_lines:
        parts = [p.strip() for p in line.split("|")]
        value = parts[0]
        if value not in listed:
            if spec:
                call.error(f"layer line {value!r} is not one of layers=", offset)
                return None
            listed[value] = {"value": value}
            layers.append(listed[value])
        layer = listed[value]
        if len(parts) > 1 and parts[1]:
            layer["label"] = parts[1]
        for token in " ".join(parts[2:]).split():
            if token == "off":
                layer["off"] = True
            elif token in COLOURS:
                layer["color"] = token
            else:
                call.error(f"layer {value!r}: unknown {token!r}; colours are "
                           f"{', '.join(COLOURS)}, and `off` starts it unchecked", offset)
                return None
    present = {str(row[color]) for row in rows if row.get(color) is not None}
    if not layers:
        layers = [{"value": value} for value in sorted(present)]
        if len(layers) > _MAX_CATEGORIES:
            call.error(f"color={color!r} has {len(layers)} categories, too many to tell apart; "
                       "list the ones to show in layers=, or give domain= for a numeric scale")
            return None
    absent = [layer["value"] for layer in layers if layer["value"] not in present]
    if layers and len(absent) == len(layers):
        sample = ", ".join(sorted(present)[:8])
        call.error(f"no layer value occurs in {color!r} (the data has {sample})")
        return None
    for index, layer in enumerate(layers):
        layer.setdefault("label", layer["value"])
        layer.setdefault("color", DEFAULT_COLOURS[index % len(DEFAULT_COLOURS)])
    return layers


def _geo(call: Call) -> str:
    parsed = _attributes(call)
    if parsed is None:
        return ""
    attrs, layer_lines = parsed
    directory = attrs.get("packs", "geo").strip("/")
    manifest = _manifest(call, directory)
    global_name = attrs.get("data", "")
    pack, rows = _data_pack(call, global_name, attrs.get("rows", ""))
    if manifest is None or rows is None:
        return ""

    base = manifest["base"]
    if attrs["base"] != base["global"]:
        call.error(f"base={attrs['base']!r} is not in site/{directory}/; "
                   f"that build's base pack is {base['global']}")
        return ""
    details = {}
    pattern = attrs.get("detail", "")
    if pattern:
        if "{group}" not in pattern:
            call.error("detail= names one pack per group, so it needs {group}, "
                       f"e.g. detail={base['global'].removesuffix('_BASE')}_DETAIL_{{group}}")
            return ""
        by_global = {e["global"]: e for e in manifest["detail"].values()}
        for group, entry in manifest["detail"].items():
            expected = pattern.replace("{group}", "".join(
                c if c.isascii() and (c.isalnum() or c == "_") else "_" for c in group))
            if expected not in by_global:
                call.error(f"detail={pattern!r}: no pack {expected} in site/{directory}/; "
                           "the pattern must match the --global used by `artoo geo build`")
                return ""
            details[group] = [f"{directory}/{entry['script']}", expected]
        if not details:
            call.error("detail= given, but the packs have no groups; build them with --group")
            return ""
    outline = attrs.get("outline", "")
    if outline and outline != (manifest.get("outline") or {}).get("name"):
        have = (manifest.get("outline") or {}).get("name")
        call.error(f"outline={outline!r} is not in the packs; "
                   + (f"they have {have!r}" if have else "build them with --outline"))
        return ""
    select = attrs.get("select", "")
    if select and (select != "group" or not manifest["fields"].get("group")):
        call.error("select= takes only `group`, and needs packs built with --group")
        return ""

    fields = {k for row in rows for k in row}
    key, name, color = attrs.get("key", "id"), attrs.get("name", ""), attrs.get("color", "")
    tooltip = _fields(attrs.get("tooltip", ""))
    for attr, field in [("key", key), ("name", name), ("color", color)] + [
            ("tooltip", f) for f, _ in tooltip]:
        if field and rows and field not in fields:
            sample = ", ".join(sorted(fields)[:12])
            call.error(f"{attr} field {field!r} is not in the data (it has {sample})")
            return ""
    try:
        source = Path(str(call.ctx.site_dir)) / directory / base["json"]
        ids = set(topology.front_decode(json.loads(source.read_text(encoding="utf-8"))["ids"]))
    except (OSError, ValueError, KeyError, IndexError):
        call.error(f"site/{directory}/{base['json']} cannot be read; rebuild the packs")
        return ""
    joined = sum(1 for row in rows if str(row.get(key)) in ids)
    if rows and not joined:
        sample = ", ".join(sorted(ids)[:3])
        call.error(f"no row joins a boundary: key={key!r} values never match the pack's ids "
                   f"(such as {sample}); point key= at the field holding those ids")
        return ""

    config: dict = {"key": key, "noun": attrs.get("noun", "features")}
    if name:
        config["name"] = name
    if tooltip:
        config["tooltip"] = tooltip
    domain = attrs.get("domain", "")
    if domain:
        if not color or "layers" in attrs or layer_lines:
            call.error("domain= states a numeric scale: give it with color= and without layers")
            return ""
        try:
            low, high = (float(v) for v in domain.split(","))
        except ValueError:
            low = high = 0.0
        if not low < high:
            call.error(f"domain={domain!r} must be two numbers, low,high")
            return ""
        if any(not isinstance(row[color], int | float) for row in rows
               if row.get(color) is not None):
            call.error(f"domain= needs numbers in {color!r}; drop it to colour by category")
            return ""
        config.update(color=color, domain=[_number(low), _number(high)])
    elif color:
        numeric = [row[color] for row in rows if isinstance(row.get(color), int | float)
                   and not isinstance(row.get(color), bool)]
        if numeric and "layers" not in attrs and not layer_lines:
            call.error(f"color={color!r} is numeric; state its scale with domain=low,high "
                       f"(the data runs {_number(min(numeric))} to {_number(max(numeric))})")
            return ""
        layers = _layers(call, attrs, layer_lines, rows, color)
        if layers is None:
            return ""
        config.update(color=color, layers=layers)
    elif "layers" in attrs or layer_lines:
        call.error("layers need color= to say which field they are categories of")
        return ""
    if outline:
        config["outline"] = outline
    if select:
        config["select"] = True
    if "details" in attrs:
        config["details"] = True
    fallback = attrs.get("fallback", "").lstrip("#")
    if fallback:
        config["fallback"] = fallback
    if details:
        config["detail"] = details

    call.ctx.need_script(str(pack.get("script", ""))
                         or str(Path(str(pack.get("path", ""))).with_suffix(".js")))
    call.ctx.need_script(f"{directory}/{base['script']}")
    mount = f"{call.id}-geo" if call.id else call.ctx.next_id("artoo-geo")
    payload = json.dumps(config, ensure_ascii=False).replace("</", "<\\/")
    lookup = json.dumps(attrs.get("rows", "")).replace("</", "<\\/")
    caption = attrs.get("caption", "")
    figcaption = f"<figcaption>{call.inline(caption)}</figcaption>" if caption else ""
    skip = (f'<p class="geo-note"><a href="#{esc(fallback)}">The same data as a table</a></p>'
            if fallback else "")
    return (
        f'<figure class="article-figure article-breakout geo"><div id="{esc(mount)}">'
        '<noscript>This map needs JavaScript.</noscript></div>'
        f"{skip}{figcaption}"
        '<script>document.addEventListener("DOMContentLoaded",function(){'
        f"var d=window[{json.dumps(global_name)}],k={lookup},c={payload};"
        "if(k){k.split('.').forEach(function(p){d=d&&d[p];});}"
        f"c.base=window[{json.dumps(base['global'])}];c.rows=Array.isArray(d)?d:[];"
        f"ArtooGeo.create({json.dumps('#' + mount)},c);}});"
        "</script></figure>"
    )


BLOCKS = (
    Block(
        name="geo",
        library="artoo-geo",
        summary=(
            "a boundary map from `artoo geo build` packs, coloured by a [[data]] pack joined on "
            "id. Attributes may continue on body lines; a `value | Label | colour` body line "
            "names a category (`off` starts it unchecked). Fields, packs, and the join are "
            "checked at build time"
        ),
        render=_geo,
        attrs=(
            Attr("base", "global of the base boundary pack", required=True),
            Attr("data", "the [[data]] pack's global name", required=True),
            Attr("detail", "global pattern of the detail packs, containing {group}"),
            Attr("packs", "site directory `artoo geo build` wrote to (default geo)"),
            Attr("rows", "dotted key of the row array inside the data pack"),
            Attr("key", "row field holding the feature id (default id)"),
            Attr("name", "row field holding the display name"),
            Attr("color", "row field to colour by: categories, or numbers with domain="),
            Attr("layers", "field:value,value… the categories, in legend order"),
            Attr("domain", "low,high of a sequential numeric scale"),
            Attr("legend", "accepted; a coloured map always draws its legend", flag=True),
            Attr("outline", "outline layer in the base pack to draw, e.g. states"),
            Attr("tooltip", "field or field:Label, comma separated"),
            Attr("select", "`group`: offer a group select (e.g. a state)", choices=("group",)),
            Attr("details", "show a panel describing the selected feature", flag=True),
            Attr("noun", "what a feature is, for the status line, e.g. towns"),
            Attr("fallback", "id of a table on the page holding the same data"),
            Attr("caption", "figure caption under the map"),
        ),
        body="lines",
        styles=("lib/artoo-geo/geo.css",),
        scripts=("lib/artoo-geo/geo.js",),
        example=(
            "::: geo base=GEO_BASE data=OPP rows=towns\n"
            "detail=GEO_DETAIL_{group} key=g name=n color=k outline=states select=group\n"
            "tooltip=n,s,p:Population noun=towns fallback=towns-table\n"
            "zero | No outlet located | chart-1\n"
            "thin | One outlet | chart-2\n"
            "held | Held back | chart-5 off\n:::"
        ),
    ),
)
