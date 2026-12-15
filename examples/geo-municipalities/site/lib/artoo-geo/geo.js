/* artoo-geo: boundary maps on a canvas, from `artoo geo build` packs.
 *
 * ArtooGeo.create(mount, {base: window.GEO_BASE, rows: [...], key, name, color,
 *   layers | domain, outline, detail: {group: [script, global]}, select,
 *   tooltip: [[field, label]], details, fallback, noun})
 *
 * The pack stores each shared border once, in integers. Geometry becomes one
 * Path2D per colour, so a redraw is a handful of fills however many features
 * there are; during a gesture the last picture is moved and scaled instead, and
 * redrawn when the gesture settles. No network: detail packs are <script> tags.
 */
(function (global) {
  "use strict";

  var ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
  var VALUE = new Uint8Array(128);
  for (var a = 0; a < ALPHABET.length; a++) VALUE[ALPHABET.charCodeAt(a)] = a;
  var MAX_ZOOM = 300;
  var TINY = 2.5;      // css px below which a mapped feature is drawn as a square
  var RAMP = 24;
  var TABLE_LIMIT = 500;
  var serial = 0;

  function reader(text) {
    var at = 0;
    function unsigned() {
      var value = 0, scale = 1, digit;
      do {
        digit = VALUE[text.charCodeAt(at++)];
        value += (digit & 31) * scale;
        scale *= 32;
      } while (digit & 32);
      return value;
    }
    return {
      unsigned: unsigned,
      signed: function () { var v = unsigned(); return v % 2 ? -(v + 1) / 2 : v / 2; },
      done: function () { return at >= text.length; },
    };
  }

  function decodeArcs(text, quantum) {
    var source = reader(text), arcs = [], px = 0, py = 0;
    while (!source.done()) {
      var n = source.unsigned(), points = new Float64Array(n * 2);
      var x = px + source.signed(), y = py + source.signed();
      px = x; py = y;
      for (var i = 0; i < n; i++) {
        if (i) { x += source.signed(); y += source.signed(); }
        points[2 * i] = x * quantum;
        points[2 * i + 1] = y * quantum;
      }
      arcs.push(points);
    }
    return arcs;
  }

  function decodeRings(text) {
    var source = reader(text), features = [], previous = -1;
    while (!source.done()) {
      var rings = [];
      for (var r = source.unsigned(); r > 0; r--) {
        var ring = [];
        for (var n = source.unsigned(); n > 0; n--) {
          var v = source.unsigned(), back = v % 2, zig = Math.floor(v / 2);
          previous += 1 + (zig % 2 ? -(zig + 1) / 2 : zig / 2);
          ring.push(back ? ~previous : previous);
        }
        rings.push(ring);
      }
      features.push(rings);
    }
    return features;
  }

  function frontDecode(text) {
    var previous = "";
    return (text ? text.split("|") : []).map(function (line) {
      previous = previous.slice(0, parseInt(line.charAt(0), 36)) + line.slice(1);
      return previous;
    });
  }

  /* Give a feature its geometry: flat rings, a bounding box, and an area. */
  function shape(feature, arcs, refs) {
    var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity, area = 0;
    var rings = new Array(refs.length);
    for (var r = 0; r < refs.length; r++) {
      var ring = refs[r], size = 0, k;
      for (k = 0; k < ring.length; k++) {
        size += arcs[ring[k] < 0 ? ~ring[k] : ring[k]].length - 2;
      }
      var flat = rings[r] = new Float64Array(size + 2), at = 0;
      for (k = 0; k < ring.length; k++) {
        var back = ring[k] < 0, arc = arcs[back ? ~ring[k] : ring[k]], n = arc.length / 2;
        // Each arc after the first starts where the last one ended.
        for (var i = k ? 1 : 0; i < n; i++) {
          var from = back ? n - 1 - i : i;
          flat[at++] = arc[2 * from];
          flat[at++] = arc[2 * from + 1];
        }
      }
      var sum = 0;
      for (var p = 0, q = flat.length - 2; p < flat.length; q = p, p += 2) {
        var px = flat[p], py = flat[p + 1];
        sum += flat[q] * py - px * flat[q + 1];
        if (px < x0) x0 = px;
        if (px > x1) x1 = px;
        if (py < y0) y0 = py;
        if (py > y1) y1 = py;
      }
      area += sum / 2;
    }
    var box = [x0, y0, x1, y1];
    feature.rings = rings;
    feature.refs = refs;
    feature.arcs = arcs;
    feature.box = box;
    feature.area = Math.abs(area);
    return feature;
  }

  /* The side of a median feature, which decides how heavy its border can be. */
  function typicalSize(features) {
    var areas = Float64Array.from(features, function (f) { return f.area; }).sort();
    return Math.sqrt(areas[areas.length >> 1] || 1);
  }

  /* Geometry is batched into many small Path2Ds. In Chromium one Path2D with tens
     of thousands of subpaths takes seconds to build; chunks of a hundred do not. */
  var CHUNK = 100;

  function batch() {
    var paths = [], used = CHUNK;
    return {
      paths: paths,
      next: function () {
        if (used === CHUNK) { paths.push(new Path2D()); used = 0; }
        used++;
        return paths[paths.length - 1];
      },
    };
  }

  function line(path, points) {
    path.moveTo(points[0], points[1]);
    for (var i = 2; i < points.length; i += 2) path.lineTo(points[i], points[i + 1]);
  }

  /* All of a feature's rings go in one path, so its holes stay holes. */
  function trace(path, feature) {
    for (var r = 0; r < feature.rings.length; r++) {
      line(path, feature.rings[r]);
      path.closePath();
    }
    return path;
  }

  function arcPaths(features) {
    var out = batch(), seen = new Map();
    features.forEach(function (feature) {
      var used = seen.get(feature.arcs);
      if (!used) seen.set(feature.arcs, used = new Uint8Array(feature.arcs.length));
      feature.refs.forEach(function (ring) {
        ring.forEach(function (ref) {
          var index = ref < 0 ? ~ref : ref;
          if (used[index]) return;
          used[index] = 1;
          line(out.next(), feature.arcs[index]);
        });
      });
    });
    return out.paths;
  }

  function contains(feature, x, y) {
    var box = feature.box;
    if (x < box[0] || x > box[2] || y < box[1] || y > box[3]) return false;
    var inside = false;
    feature.rings.forEach(function (ring) {
      for (var i = 0, j = ring.length - 2; i < ring.length; j = i, i += 2) {
        if ((ring[i + 1] > y) !== (ring[j + 1] > y) &&
            x < (ring[j] - ring[i]) * (y - ring[i + 1]) / (ring[j + 1] - ring[i + 1]) + ring[i]) {
          inside = !inside;
        }
      }
    });
    return inside;
  }

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function button(label, name, act) {
    var node = el("button", null, label);
    node.type = "button";
    node.setAttribute("aria-label", name);
    node.title = name;
    node.addEventListener("click", act);
    return node;
  }

  function format(value) {
    if (value === null || value === undefined || value === "") return "—";
    if (typeof value === "number") return value.toLocaleString("en-US");
    if (Array.isArray(value)) return value.length ? value.join("; ") : "—";
    return String(value);
  }

  function count(n) { return n.toLocaleString("en-US"); }

  function Geo(mount, config) {
    var started = performance.now();
    var host = typeof mount === "string" ? document.querySelector(mount) : mount;
    if (!host) throw new Error("artoo-geo: mount element not found: " + mount);
    this.host = host;
    this.config = config;
    this.uid = "geo-" + (++serial);
    host.textContent = "";
    var pack = config.base;
    if (!pack || pack.format !== "artoo-geo/1" || !document.createElement("canvas").getContext) {
      host.appendChild(el("p", "geo-note", pack
        ? "This browser cannot draw the map; the table has the same data."
        : "The boundary pack did not load."));
      return;
    }
    this.pack = pack;
    this.timings = {};
    this._load();
    this.timings.decode = performance.now() - started;
    this.group = "";
    this.selected = null;
    this.hovered = null;
    this.view = null;
    this.loaded = {};
    this._build();
    this._index();
    this._paths();
    this.timings.build = performance.now() - started - this.timings.decode;
    this._resize();
    this.timings.first = performance.now() - started;
    this._report();
    host.artooGeo = this;
  }

  Geo.prototype._load = function () {
    var pack = this.pack, config = this.config, self = this;
    var arcs = decodeArcs(pack.arcs, pack.quantum);
    var rings = decodeRings(pack.rings);
    var names = pack.names.split("|");
    var members = [], runs = reader(pack.group_of);
    while (!runs.done()) {
      var member = runs.unsigned();
      for (var left = runs.unsigned(); left > 0; left--) members.push(member);
    }
    var rows = new Map();
    config.rows.forEach(function (row) { rows.set(String(row[config.key]), row); });
    this.groups = pack.groups;
    this.features = frontDecode(pack.ids).map(function (id, i) {
      var g = members[i], row = rows.get(id) || null;
      var name = (row && config.name && row[config.name]) || names[i] || id;
      return shape({ id: id, row: row, name: String(name), group: g ? pack.groups[g - 1].id : "" },
                   arcs, rings[i]);
    });
    this.byId = new Map(this.features.map(function (f) { return [f.id, f]; }));
    this.outline = [];
    if (config.outline && pack.outline) {
      var o = pack.outline, oArcs = decodeArcs(o.arcs, pack.quantum);
      this.outline = decodeRings(o.rings).map(function (refs, i) {
        return shape({ id: o.ids[i], name: o.names[i] || o.ids[i] }, oArcs, refs);
      });
    }

    /* A feature's category: an index into this.layers, or -1 for neutral. */
    this.layers = [];
    if (config.domain) {
      var low = config.domain[0], span = config.domain[1] - low;
      for (var s = 0; s < RAMP; s++) this.layers.push({ on: true, step: s / (RAMP - 1) });
      this.features.forEach(function (f) {
        var v = f.row ? f.row[config.color] : null;
        f.layer = typeof v === "number"
          ? Math.round(Math.max(0, Math.min(1, (v - low) / span)) * (RAMP - 1)) : -1;
      });
    } else {
      var index = new Map();
      (config.layers || []).forEach(function (layer, i) {
        index.set(layer.value, i);
        self.layers.push({ value: layer.value, label: layer.label, color: layer.color,
                           on: !layer.off });
      });
      if (!config.color) this.layers.push({ label: "In the data", color: "accent", on: true });
      this.features.forEach(function (f) {
        if (!f.row) f.layer = -1;
        else if (!config.color) f.layer = 0;
        else {
          var at = index.get(String(f.row[config.color]));
          f.layer = at === undefined ? -1 : at;
        }
      });
    }
    this.mapped = this.features.filter(function (f) { return f.layer >= 0; });
    this.typical = { "": typicalSize(this.features) };
  };

  Geo.prototype._build = function () {
    var self = this, config = this.config, host = this.host;
    var toolbar = el("div", "geo-toolbar");

    var search = el("div", "geo-search");
    var input = el("input");
    input.type = "search";
    input.placeholder = "Find by name";
    input.autocomplete = "off";
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-label", "Find " + config.noun + " by name");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-expanded", "false");
    input.setAttribute("aria-controls", this.uid + "-results");
    var results = el("ul", "geo-results");
    results.id = this.uid + "-results";
    results.setAttribute("role", "listbox");
    results.setAttribute("aria-label", "Matches");
    results.hidden = true;
    search.append(input, results);
    toolbar.appendChild(search);
    this._search(input, results);

    if (config.select && this.groups.length) {
      var label = el("label", "geo-group", "Area ");
      var select = el("select");
      select.appendChild(new Option("All", ""));
      this.groups.slice().sort(function (x, y) { return x.name.localeCompare(y.name); })
        .forEach(function (g) { select.appendChild(new Option(g.name, g.id)); });
      select.addEventListener("change", function () { self.setGroup(select.value); });
      label.appendChild(select);
      toolbar.appendChild(label);
      this.select = select;
    }
    host.appendChild(toolbar);

    if (config.color) host.appendChild(this._legend());

    var stage = el("div", "geo-stage");
    var canvas = el("canvas", "geo-canvas");
    canvas.tabIndex = 0;
    canvas.setAttribute("role", "application");
    canvas.setAttribute("aria-label", "Map of " + count(this.features.length) + " " + config.noun +
      ". Arrow keys pan, plus and minus zoom, 0 resets, Enter selects the centre, Escape clears.");
    var zoom = el("div", "geo-zoom");
    zoom.append(
      button("+", "Zoom in", function () { self.zoomBy(1.6); }),
      button("−", "Zoom out", function () { self.zoomBy(1 / 1.6); }),
      button("↺", "Reset the map", function () { self.reset(); }));
    var tip = el("div", "geo-tip");
    tip.hidden = true;
    stage.append(canvas, zoom, tip);
    host.appendChild(stage);

    var status = el("p", "geo-status");
    status.setAttribute("aria-live", "polite");
    host.appendChild(status);

    if (config.details) {
      this.details = el("div", "geo-details");
      this.details.setAttribute("aria-live", "polite");
      this.details.hidden = true;
      host.appendChild(this.details);
    }
    if (!config.fallback) host.appendChild(this._table());

    this.stage = stage;
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.snap = document.createElement("canvas");
    this.tip = tip;
    this.status = status;
    this._pointer();
    this._keys();

    if (global.ResizeObserver) {
      new ResizeObserver(function () {
        if (stage.clientWidth !== self.width) self._resize();
      }).observe(stage);
    }
    new MutationObserver(function () { self._render(); }).observe(document.documentElement,
      { attributes: true, attributeFilter: ["data-theme", "data-look"] });
  };

  Geo.prototype._legend = function () {
    var self = this, config = this.config;
    var legend = el("div", "geo-legend");
    legend.setAttribute("role", "group");
    legend.setAttribute("aria-label", "Legend");
    this.counts = [];
    if (config.domain) {
      var ramp = el("span", "geo-ramp");
      this.ramp = el("i");
      this.ramp.setAttribute("aria-hidden", "true");
      var field = (config.tooltip || []).find(function (t) { return t[0] === config.color; });
      ramp.append(el("span", null, (field ? field[1] : config.color) + ": " +
        format(config.domain[0])), this.ramp, el("span", null, format(config.domain[1])));
      var total = el("span", "geo-key");
      this.counts.push(total);
      legend.append(ramp, total);
      return legend;
    }
    this.layers.forEach(function (layer) {
      var key = el("label", "geo-key");
      var box = el("input");
      box.type = "checkbox";
      box.checked = layer.on;
      box.addEventListener("change", function () {
        layer.on = box.checked;
        self.tip.hidden = true;
        self._render();
        self._report();
      });
      var swatch = el("span", "geo-swatch");
      swatch.setAttribute("aria-hidden", "true");
      swatch.style.background = "var(--" + layer.color + ")";
      var number = el("span");
      self.counts.push(number);
      key.append(box, swatch, el("span", null, layer.label), number);
      legend.appendChild(key);
    });
    return legend;
  };

  Geo.prototype._scope = function (feature) {
    return !this.group || feature.group === this.group;
  };

  Geo.prototype._shown = function (feature) {
    return feature.layer >= 0 && this.layers[feature.layer].on && this._scope(feature);
  };

  Geo.prototype._report = function () {
    var self = this, total = 0, shown = 0;
    var per = this.layers.map(function () { return 0; });
    this.features.forEach(function (f) {
      if (!self._scope(f)) return;
      total++;
      if (f.layer >= 0) per[f.layer]++;
      if (self._shown(f)) shown++;
    });
    if (this.counts) {
      if (this.config.domain) this.counts[0].textContent = count(shown) + " with a value";
      else this.counts.forEach(function (node, i) { node.textContent = count(per[i]); });
    }
    var group = this.groups.find(function (g) { return g.id === self.group; });
    this.status.textContent = "Showing " + count(shown) + " of " + count(total) + " " +
      this.config.noun + (group ? " · " + group.name : "");
    if (this.table && this.table.open) this._fillTable();
  };

  /* A uniform grid over feature boxes: hit-testing looks at one cell. */
  Geo.prototype._index = function () {
    var cell = this.cell = 5, cols = this.cols = Math.ceil(this.pack.width / cell) + 1;
    var grid = this.grid = new Map();
    this.features.forEach(function (f) {
      for (var y = Math.floor(f.box[1] / cell); y <= Math.floor(f.box[3] / cell); y++) {
        for (var x = Math.floor(f.box[0] / cell); x <= Math.floor(f.box[2] / cell); x++) {
          var key = y * cols + x, list = grid.get(key);
          if (list) list.push(f); else grid.set(key, [f]);
        }
      }
    });
  };

  /* The smallest feature under a world point, else a mapped one close by. */
  Geo.prototype.hit = function (x, y) {
    var self = this, best = null, reach = 6 / this.view.scale, cell = this.cell;
    var here = this.grid.get(Math.floor(y / cell) * this.cols + Math.floor(x / cell)) || [];
    here.forEach(function (f) {
      if ((!best || f.area < best.area) && contains(f, x, y)) best = f;
    });
    if (best && best.layer >= 0 && this.layers[best.layer].on) return best;
    var near = null, distance = reach;
    for (var cy = Math.floor((y - reach) / cell); cy <= Math.floor((y + reach) / cell); cy++) {
      for (var cx = Math.floor((x - reach) / cell); cx <= Math.floor((x + reach) / cell); cx++) {
        (self.grid.get(cy * self.cols + cx) || []).forEach(function (f) {
          if (f.layer < 0 || !self.layers[f.layer].on) return;
          if (Math.max(f.box[2] - f.box[0], f.box[3] - f.box[1]) * self.view.scale > 6) return;
          var d = Math.hypot((f.box[0] + f.box[2]) / 2 - x, (f.box[1] + f.box[3]) / 2 - y);
          if (d < distance) { distance = d; near = f; }
        });
      }
    }
    return near || best;
  };

  Geo.prototype._paths = function () {
    var fills = this.layers.map(batch), neutral = batch();
    this.features.forEach(function (f) {
      trace((f.layer >= 0 ? fills[f.layer] : neutral).next(), f);
    });
    this.fills = fills.map(function (b) { return b.paths; });
    this.neutral = neutral.paths;
    this.borders = arcPaths(this.features);
    this.outlinePaths = arcPaths(this.outline);
  };

  Geo.prototype._colors = function () {
    var style = getComputedStyle(this.host), ctx = this.ctx;
    function token(name) { return style.getPropertyValue("--" + name).trim(); }
    function rgb(name) {
      ctx.fillStyle = "#000000";
      ctx.fillStyle = token(name);
      var hex = ctx.fillStyle;
      return [1, 3, 5].map(function (i) { return parseInt(hex.substr(i, 2), 16); });
    }
    var colors = {
      neutral: token("surface-2"), outline: token("muted"),
      text: token("text"), bg: token("bg"),
    };
    if (this.config.domain) {
      var surface = rgb("surface"), accent = rgb("accent"), text = rgb("text");
      var low = mix(surface, accent, 0.18), high = mix(accent, text, 0.45);
      colors.fills = this.layers.map(function (layer) {
        return css(layer.step < 0.6 ? mix(low, accent, layer.step / 0.6)
          : mix(accent, high, (layer.step - 0.6) / 0.4));
      });
      this.ramp.style.background = "linear-gradient(to right," + css(low) + "," +
        css(accent) + " 60%," + css(high) + ")";
    } else {
      colors.fills = this.layers.map(function (layer) { return token(layer.color); });
    }
    return colors;
  };

  function mix(p, q, t) {
    return p.map(function (v, i) { return Math.round(v + (q[i] - v) * t); });
  }

  function css(channels) { return "rgb(" + channels.join(",") + ")"; }

  Geo.prototype._resize = function () {
    var width = this.stage.clientWidth || this.host.clientWidth || this.pack.width;
    var height = Math.round(width * this.pack.height / this.pack.width);
    var old = this.width;
    this.width = width;
    this.height = height;
    this.dpr = global.devicePixelRatio || 1;
    this.canvas.style.height = height + "px";
    this.canvas.width = this.snap.width = Math.round(width * this.dpr);
    this.canvas.height = this.snap.height = Math.round(height * this.dpr);
    this.home = width / this.pack.width;
    if (!this.view) this.view = { scale: this.home, x: 0, y: 0 };
    else {
      var k = width / old;
      this.view = { scale: this.view.scale * k, x: this.view.x * k, y: this.view.y * k };
    }
    this.tip.hidden = true;
    this._touch();
    this._render();
  };

  Geo.prototype._render = function () {
    var started = performance.now();
    var self = this, ctx = this.ctx, view = this.view, dpr = this.dpr;
    var c = this.colors = this._colors();
    var zoom = view.scale / this.home, px = 1 / view.scale;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    ctx.setTransform(dpr * view.scale, 0, 0, dpr * view.scale, dpr * view.x, dpr * view.y);
    ctx.lineJoin = "round";
    var fill = function (path) { ctx.fill(path); };
    var stroke = function (path) { ctx.stroke(path); };
    ctx.fillStyle = c.neutral;
    this.neutral.forEach(fill);
    this.fills.forEach(function (paths, i) {
      ctx.fillStyle = self.layers[i].on ? c.fills[i] : c.neutral;
      paths.forEach(fill);
    });
    /* Borders follow how big a typical feature is on screen: hairlines when
       there are thousands to a state, plain lines once each can be seen. */
    var typical = this.typical[this.group];
    if (typical === undefined) {
      typical = this.typical[this.group] = typicalSize(
        this.features.filter(function (f) { return f.group === self.group; }));
    }
    var size = typical * view.scale;
    ctx.strokeStyle = c.outline;
    ctx.lineWidth = Math.max(0.25, Math.min(1, size / 14)) * px;
    ctx.globalAlpha = Math.max(0.2, Math.min(0.7, size / 14));
    this.borders.forEach(stroke);
    ctx.globalAlpha = 1;
    if (this.outline.length) {
      ctx.strokeStyle = c.outline;
      ctx.lineWidth = Math.max(0.6, Math.min(1.25, this.width / 640)) * px;
      this.outlinePaths.forEach(stroke);
      var current = this.outline.find(function (f) { return f.id === self.group; });
      if (current) {
        ctx.strokeStyle = c.text;
        ctx.lineWidth = 2 * px;
        ctx.stroke(trace(new Path2D(), current));
      }
    }
    /* A town a pixel wide is invisible; mark the mapped ones so they can be seen. */
    this.mapped.forEach(function (f) {
      if (!self.layers[f.layer].on) return;
      var side = Math.max(f.box[2] - f.box[0], f.box[3] - f.box[1]);
      if (side * view.scale >= TINY) return;
      var half = TINY / 2 * px;
      ctx.fillStyle = c.fills[f.layer];
      ctx.fillRect((f.box[0] + f.box[2]) / 2 - half, (f.box[1] + f.box[3]) / 2 - half,
                   half * 2, half * 2);
    });
    var snap = this.snap.getContext("2d");
    snap.clearRect(0, 0, this.snap.width, this.snap.height);
    snap.drawImage(this.canvas, 0, 0);
    this.snapView = { scale: view.scale, x: view.x, y: view.y };
    this._highlight();
    this.timings.draw = performance.now() - started;
  };

  Geo.prototype._highlight = function () {
    var ctx = this.ctx, view = this.view, dpr = this.dpr, self = this;
    ctx.setTransform(dpr * view.scale, 0, 0, dpr * view.scale, dpr * view.x, dpr * view.y);
    [[this.hovered, 1.5], [this.selected, 3]].forEach(function (pair) {
      var f = pair[0];
      if (!f) return;
      var path, box = f.box, small = 6 / view.scale;
      if (Math.max(box[2] - box[0], box[3] - box[1]) < small) {
        path = new Path2D();
        path.arc((box[0] + box[2]) / 2, (box[1] + box[3]) / 2, small, 0, 2 * Math.PI);
      } else path = trace(new Path2D(), f);
      ctx.strokeStyle = self.colors.bg;
      ctx.lineWidth = (pair[1] + 2) / view.scale;
      ctx.stroke(path);
      ctx.strokeStyle = self.colors.text;
      ctx.lineWidth = pair[1] / view.scale;
      ctx.stroke(path);
    });
  };

  /* Repaint from the last full picture: moved and scaled, no geometry. */
  Geo.prototype._blit = function () {
    var ctx = this.ctx, view = this.view, was = this.snapView, dpr = this.dpr;
    var k = view.scale / was.scale;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    ctx.drawImage(this.snap, dpr * (view.x - was.x * k), dpr * (view.y - was.y * k),
                  this.snap.width * k, this.snap.height * k);
    this._highlight();
  };

  Geo.prototype._move = function (view) {
    var self = this, k = view.scale / this.home;
    if (k < 1) k = 1;
    if (k > MAX_ZOOM) k = MAX_ZOOM;
    var scale = this.home * k;
    var ratio = scale / view.scale;
    var x = this.width / 2 - (this.width / 2 - view.x) * ratio;
    var y = this.height / 2 - (this.height / 2 - view.y) * ratio;
    // The map may not be dragged off its own frame.
    x = Math.min(this.width / 2, Math.max(this.width / 2 - this.pack.width * scale, x));
    y = Math.min(this.height / 2, Math.max(this.height / 2 - this.pack.height * scale, y));
    if (k === 1) { x = 0; y = 0; }
    this.view = { scale: scale, x: x, y: y };
    this.tip.hidden = true;
    this._touch();
    if (!this.frame) {
      this.frame = requestAnimationFrame(function () { self.frame = 0; self._blit(); });
    }
    clearTimeout(this.settle);
    this.settle = setTimeout(function () { self._render(); }, 120);
  };

  Geo.prototype._touch = function () {
    // At rest a vertical swipe scrolls the page; zoomed in, it pans the map.
    this.canvas.style.touchAction = this.view.scale > this.home * 1.01 ? "none" : "pan-y";
  };

  Geo.prototype._zoomAt = function (factor, sx, sy) {
    var view = this.view;
    var scale = Math.max(this.home, Math.min(this.home * MAX_ZOOM, view.scale * factor));
    var ratio = scale / view.scale;
    this._move({ scale: scale, x: sx - (sx - view.x) * ratio, y: sy - (sy - view.y) * ratio });
  };

  Geo.prototype.zoomBy = function (factor) {
    this._zoomAt(factor, this.width / 2, this.height / 2);
  };

  Geo.prototype.reset = function () {
    this.selected = this.hovered = null;
    this._showDetails();
    this.setGroup("");
  };

  Geo.prototype.zoomTo = function (box, limit) {
    var self = this;
    var scale = Math.min(this.width / Math.max(box[2] - box[0], 1e-6),
                         this.height / Math.max(box[3] - box[1], 1e-6)) * 0.9;
    scale = Math.max(this.home, Math.min(this.home * (limit || MAX_ZOOM), scale));
    var target = {
      scale: scale,
      x: this.width / 2 - (box[0] + box[2]) / 2 * scale,
      y: this.height / 2 - (box[1] + box[3]) / 2 * scale,
    };
    var from = this.view, started = performance.now();
    cancelAnimationFrame(this.animation);
    if (global.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches) {
      this._move(target);
      return;
    }
    (function step(now) {
      var t = Math.min(1, Math.max(0, (now - started) / 320));
      var e = 1 - Math.pow(1 - t, 3);
      // Interpolate the zoom geometrically and the centre with it.
      var s = from.scale * Math.pow(target.scale / from.scale, e);
      var w = target.scale === from.scale ? e : (s - from.scale) / (target.scale - from.scale);
      var centre = function (v, size, axis) { return (size / 2 - v[axis]) / v.scale; };
      var cx = centre(from, self.width, "x") * (1 - w) + centre(target, self.width, "x") * w;
      var cy = centre(from, self.height, "y") * (1 - w) + centre(target, self.height, "y") * w;
      self._move({ scale: s, x: self.width / 2 - cx * s, y: self.height / 2 - cy * s });
      if (t < 1) self.animation = requestAnimationFrame(step);
    })(started);
  };

  Geo.prototype.setGroup = function (group) {
    this.group = group || "";
    if (this.select) this.select.value = this.group;
    this.tip.hidden = true;
    this._report();
    if (!this.group) {
      this.zoomTo([0, 0, this.pack.width, this.pack.height], 1);
      return;
    }
    var self = this;
    var area = this.outline.find(function (f) { return f.id === self.group; });
    var box = area && area.box;
    if (!box) {
      box = [Infinity, Infinity, -Infinity, -Infinity];
      this.features.forEach(function (f) {
        if (f.group !== self.group) return;
        box = [Math.min(box[0], f.box[0]), Math.min(box[1], f.box[1]),
               Math.max(box[2], f.box[2]), Math.max(box[3], f.box[3])];
      });
    }
    this._detail(this.group);
    this.zoomTo(box);
  };

  /* A group's finer pack arrives as a script, so it works from file://. */
  Geo.prototype._detail = function (group) {
    var self = this, entry = (this.config.detail || {})[group];
    if (!entry || this.loaded[group]) return;
    this.loaded[group] = "loading";
    var apply = function () {
      var pack = global[entry[1]];
      if (!pack) return fail();
      var arcs = decodeArcs(pack.arcs, pack.quantum), rings = decodeRings(pack.rings);
      frontDecode(pack.ids).forEach(function (id, i) {
        var f = self.byId.get(id);
        if (f) shape(f, arcs, rings[i]);
      });
      self.loaded[group] = "loaded";
      self._index();
      self._paths();
      self._render();
    };
    var fail = function () {
      delete self.loaded[group];
      self.status.textContent += " · detailed boundaries did not load";
    };
    if (global[entry[1]]) return apply();
    var script = document.createElement("script");
    script.src = entry[0];
    script.onload = apply;
    script.onerror = fail;
    document.head.appendChild(script);
  };

  Geo.prototype._describe = function (feature) {
    var config = this.config;
    var group = this.groups.find(function (g) { return g.id === feature.group; });
    var layer = feature.layer >= 0 ? this.layers[feature.layer] : null;
    var pairs = [], label = config.color;
    (config.tooltip || []).forEach(function (t) {
      if (config.domain && t[0] === config.color) label = t[1];
      else if (feature.row && t[0] !== config.name) pairs.push([t[1], format(feature.row[t[0]])]);
    });
    var category = "";
    if (!feature.row) category = "Not in the data";
    else if (config.domain) category = label + ": " + format(feature.row[config.color]);
    else if (layer && config.color) category = layer.label;
    else if (config.color) category = "Not in a mapped category";
    return { title: feature.name + (group ? ", " + group.name : ""), category: category,
             pairs: pairs };
  };

  Geo.prototype._fill = function (node, feature) {
    var info = this._describe(feature);
    node.textContent = "";
    node.appendChild(el("strong", null, info.title));
    if (info.category) node.appendChild(el("div", null, info.category));
    if (!info.pairs.length) return;
    var list = el("dl");
    info.pairs.forEach(function (p) { list.append(el("dt", null, p[0]), el("dd", null, p[1])); });
    node.appendChild(list);
  };

  Geo.prototype._tip = function (feature, sx, sy) {
    var tip = this.tip;
    // Narrow screens: under the map, never clipped. The details panel already
    // sits there, so a tooltip would only say the same thing twice.
    var below = this.width < 560;
    if (!feature || (below && this.details)) { tip.hidden = true; return; }
    this._fill(tip, feature);
    tip.hidden = false;
    tip.classList.toggle("geo-tip--below", below);
    if (below) { tip.style.left = tip.style.top = ""; return; }
    var x = sx + 14, y = sy + 14;
    if (x + tip.offsetWidth > this.width) x = sx - tip.offsetWidth - 14;
    if (y + tip.offsetHeight > this.height) y = sy - tip.offsetHeight - 14;
    tip.style.left = Math.max(0, x) + "px";
    tip.style.top = Math.max(0, y) + "px";
  };

  Geo.prototype._showDetails = function () {
    if (!this.details) return;
    this.details.hidden = !this.selected;
    if (this.selected) this._fill(this.details, this.selected);
  };

  Geo.prototype.choose = function (feature) {
    this.selected = feature;
    this._blit();
    this._showDetails();
    if (!feature) return;
    this.host.dispatchEvent(new CustomEvent("geo:select", {
      bubbles: true,
      detail: { id: feature.id, row: feature.row, name: feature.name, group: feature.group },
    }));
  };

  Geo.prototype._world = function (sx, sy) {
    return [(sx - this.view.x) / this.view.scale, (sy - this.view.y) / this.view.scale];
  };

  Geo.prototype._click = function (sx, sy) {
    var p = this._world(sx, sy), self = this;
    var feature = this.hit(p[0], p[1]);
    var area = this.outline.find(function (f) { return contains(f, p[0], p[1]); });
    var opens = area && area.id !== this.group &&
      this.groups.some(function (g) { return g.id === area.id; });
    // A mapped feature is chosen; elsewhere inside an unopened outline, open it.
    if (opens && !(feature && self._mappedOn(feature))) {
      this.setGroup(area.id);
      return;
    }
    this.choose(feature);
    this._tip(feature, sx, sy);
  };

  Geo.prototype._mappedOn = function (feature) {
    return feature.layer >= 0 && this.layers[feature.layer].on;
  };

  Geo.prototype._pointer = function () {
    var self = this, canvas = this.canvas, pointers = new Map(), moved = false, spread = 0;
    function at(e) {
      var box = canvas.getBoundingClientRect();
      return [e.clientX - box.left, e.clientY - box.top];
    }
    canvas.addEventListener("pointerdown", function (e) {
      if (e.button > 0) return;
      cancelAnimationFrame(self.animation);
      if (!pointers.size) moved = false;
      pointers.set(e.pointerId, { at: at(e), from: at(e) });
      canvas.setPointerCapture(e.pointerId);
      spread = 0;
    });
    canvas.addEventListener("pointermove", function (e) {
      var here = at(e), held = pointers.get(e.pointerId);
      if (!held) {
        if (e.pointerType !== "mouse") return;
        var p = self._world(here[0], here[1]), feature = self.hit(p[0], p[1]);
        if (feature !== self.hovered) {
          self.hovered = feature;
          if (!self.frame) self._blit();
        }
        self._tip(feature, here[0], here[1]);
        return;
      }
      var before = held.at;
      held.at = here;
      if (Math.hypot(here[0] - held.from[0], here[1] - held.from[1]) > 5) moved = true;
      if (pointers.size === 1) {
        if (moved) {
          self.hovered = null;
          self._move({ scale: self.view.scale, x: self.view.x + here[0] - before[0],
                       y: self.view.y + here[1] - before[1] });
        }
        return;
      }
      var two = Array.from(pointers.values()).slice(0, 2);
      var distance = Math.hypot(two[0].at[0] - two[1].at[0], two[0].at[1] - two[1].at[1]);
      moved = true;
      if (spread) {
        self._zoomAt(distance / spread, (two[0].at[0] + two[1].at[0]) / 2,
                     (two[0].at[1] + two[1].at[1]) / 2);
      }
      spread = distance;
    });
    function lift(e) {
      if (!pointers.delete(e.pointerId)) return;
      spread = 0;
      if (e.type === "pointerup" && !moved && !pointers.size) {
        var here = at(e);
        self._click(here[0], here[1]);
      }
    }
    canvas.addEventListener("pointerup", lift);
    canvas.addEventListener("pointercancel", lift);
    canvas.addEventListener("pointerleave", function (e) {
      if (e.pointerType !== "mouse" || pointers.size) return;
      self.hovered = null;
      self.tip.hidden = true;
      self._blit();
    });
    canvas.addEventListener("wheel", function (e) {
      // Scrolling out of a map already at rest is scrolling the page.
      if (e.deltaY > 0 && self.view.scale <= self.home * 1.001) return;
      e.preventDefault();
      var here = at(e), unit = e.deltaMode === 1 ? 16 : 1;
      self._zoomAt(Math.exp(-e.deltaY * unit * 0.002), here[0], here[1]);
    }, { passive: false });
  };

  Geo.prototype._keys = function () {
    var self = this;
    this.canvas.addEventListener("keydown", function (e) {
      var pan = { ArrowLeft: [60, 0], ArrowRight: [-60, 0], ArrowUp: [0, 60],
                  ArrowDown: [0, -60] }[e.key];
      if (pan) {
        self._move({ scale: self.view.scale, x: self.view.x + pan[0], y: self.view.y + pan[1] });
      } else if (e.key === "+" || e.key === "=") self.zoomBy(1.6);
      else if (e.key === "-") self.zoomBy(1 / 1.6);
      else if (e.key === "0") self.reset();
      else if (e.key === "Escape") { self.tip.hidden = true; self.choose(null); }
      else if (e.key === "Enter" || e.key === " ") {
        var p = self._world(self.width / 2, self.height / 2), feature = self.hit(p[0], p[1]);
        self.choose(feature);
        self._tip(feature, self.width / 2, self.height / 2);
      } else return;
      e.preventDefault();
    });
  };

  Geo.prototype.focusFeature = function (feature) {
    if (!feature) return;
    if (feature.layer >= 0) this.layers[feature.layer].on = true;
    this.host.querySelectorAll(".geo-legend input").forEach(function (box, i) {
      box.checked = this.layers[i].on;
    }, this);
    if (this.group && feature.group !== this.group) {
      this.group = "";
      if (this.select) this.select.value = "";
    }
    if (feature.group) this._detail(feature.group);
    var box = feature.box, pad = Math.max(box[2] - box[0], box[3] - box[1], 1) * 1.5;
    this.choose(feature);
    this._report();
    this._render();
    this.zoomTo([box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad], 60);
  };

  Geo.prototype._search = function (input, list) {
    var self = this, matches = [], active = -1, lower = null;
    function close() {
      list.hidden = true;
      list.textContent = "";
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
      active = -1;
    }
    function mark(index) {
      active = index;
      Array.from(list.children).forEach(function (li, i) {
        li.setAttribute("aria-selected", String(i === index));
      });
      input.setAttribute("aria-activedescendant", self.uid + "-option-" + index);
    }
    function pick(index) {
      var feature = matches[index];
      close();
      if (!feature) return;
      input.value = feature.name;
      self.focusFeature(feature);
      // The details panel says it already; without one, say it under the map.
      if (self.details) return;
      self._fill(self.tip, feature);
      self.tip.hidden = false;
      self.tip.classList.add("geo-tip--below");
    }
    input.addEventListener("input", function () {
      var q = input.value.trim().toLowerCase();
      close();
      if (q.length < 2) return;
      lower = lower || self.features.map(function (f) { return f.name.toLowerCase(); });
      // The chosen area first, then names that start with the query, then mapped ones.
      var ranked = [[], [], [], [], [], [], [], []];
      for (var i = 0; i < lower.length; i++) {
        var at = lower[i].indexOf(q);
        if (at < 0) continue;
        var rank = (self._scope(self.features[i]) ? 0 : 4) + (at === 0 ? 0 : 2) +
          (self.features[i].row ? 0 : 1);
        if (ranked[rank].length < 8) ranked[rank].push(self.features[i]);
      }
      matches = [].concat.apply([], ranked).slice(0, 8);
      matches.forEach(function (f, i) {
        var group = self.groups.find(function (g) { return g.id === f.group; });
        var li = el("li", null, f.name + (group ? ", " + group.name : ""));
        li.id = self.uid + "-option-" + i;
        li.setAttribute("role", "option");
        li.addEventListener("pointerdown", function (e) { e.preventDefault(); pick(i); });
        list.appendChild(li);
      });
      if (!matches.length) list.appendChild(el("li", null, "No match"));
      list.hidden = false;
      input.setAttribute("aria-expanded", "true");
      if (matches.length) mark(0);
    });
    input.addEventListener("keydown", function (e) {
      if (list.hidden) return;
      if ((e.key === "ArrowDown" || e.key === "ArrowUp") && matches.length) {
        mark((active + (e.key === "ArrowDown" ? 1 : matches.length - 1)) % matches.length);
      } else if (e.key === "Enter") pick(active);
      else if (e.key === "Escape") close();
      else return;
      e.preventDefault();
    });
    input.addEventListener("blur", close);
  };

  Geo.prototype._table = function () {
    var self = this;
    var details = el("details", "geo-table");
    details.appendChild(el("summary", null, "Table of the mapped " + this.config.noun));
    details.appendChild(el("div"));
    details.addEventListener("toggle", function () { if (details.open) self._fillTable(); });
    this.table = details;
    return details;
  };

  Geo.prototype._fillTable = function () {
    var self = this, config = this.config, box = this.table.lastChild;
    var rows = this.mapped.filter(function (f) { return self._shown(f); });
    var fields = (config.tooltip || []).filter(function (t) { return t[0] !== config.name; });
    var table = el("table"), head = table.createTHead().insertRow(), body = table.createTBody();
    ["Name", "Category"].concat(fields.map(function (t) { return t[1]; })).forEach(function (t) {
      head.appendChild(el("th", null, t)).scope = "col";
    });
    rows.slice(0, TABLE_LIMIT).forEach(function (f) {
      var info = self._describe(f), tr = body.insertRow();
      [info.title, info.category].concat(info.pairs.map(function (p) { return p[1]; }))
        .forEach(function (text) { tr.insertCell().textContent = text; });
    });
    box.textContent = "";
    box.tabIndex = 0;
    box.setAttribute("role", "region");
    box.setAttribute("aria-label", "Mapped " + config.noun);
    if (rows.length > TABLE_LIMIT) {
      box.appendChild(el("p", null, "The first " + count(TABLE_LIMIT) + " of " +
        count(rows.length) + "; choose an area or layers to narrow it."));
    }
    box.appendChild(table);
  };

  var ArtooGeo = {
    create: function (mount, config) { return new Geo(mount, config); },
    // The pack readers, so a test can hold them to the Python writer.
    decode: { arcs: decodeArcs, rings: decodeRings, ids: frontDecode },
    version: "0.1.0",
  };

  if (typeof module === "object" && module.exports) module.exports = ArtooGeo;
  global.ArtooGeo = ArtooGeo;
})(typeof window !== "undefined" ? window : this);
