"""Shared arcs, simplification, and the compact integer encoding.

A border between two towns is one arc referenced twice. That halves the bytes,
and it is what keeps simplification honest: thinning a shared arc once moves
both towns together, where thinning each ring separately opens slivers.

Coordinates arrive here as integers (planar pixels × :data:`GRID`) so that
"the same vertex" is an equality test, not a tolerance.
"""

from __future__ import annotations

GRID = 10_000  # integer units per planar pixel
_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
_VALUE = {char: value for value, char in enumerate(_ALPHABET)}

Point = tuple[int, int]


def build(rings: list[list[Point]]) -> tuple[list[list[Point]], list[list[int]]]:
    """Cut rings at junctions and store each distinct run once.

    ``rings`` are open (no repeated last vertex). Returns the arcs and, per
    ring, its arc references: ``i`` forwards, ``~i`` backwards.
    """
    seen: dict[Point, tuple] = {}
    junctions: set[Point] = set()
    for ring in rings:
        for index, point in enumerate(ring):
            before, after = ring[index - 1], ring[(index + 1) % len(ring)]
            pair = (before, after) if before <= after else (after, before)
            if seen.setdefault(point, pair) != pair:
                junctions.add(point)

    arcs: list[list[Point]] = []
    index_of: dict[tuple, int] = {}

    def ref(run: list[Point]) -> int:
        key = tuple(run)
        if key in index_of:
            return index_of[key]
        back = tuple(reversed(run))
        if run[0] == run[-1]:
            back = tuple(_rotate_closed(list(back)))
        if back in index_of:
            return ~index_of[back]
        index_of[key] = len(arcs)
        arcs.append(run)
        return len(arcs) - 1

    refs = []
    for ring in rings:
        cuts = [i for i, point in enumerate(ring) if point in junctions]
        if not cuts:
            refs.append([ref(_rotate_closed([*ring, ring[0]]))])
            continue
        turned = ring[cuts[0] :] + ring[: cuts[0]]
        turned.append(turned[0])
        stops = [i - cuts[0] for i in cuts] + [len(ring)]
        refs.append([ref(turned[a : b + 1]) for a, b in zip(stops, stops[1:], strict=False)])
    return arcs, refs


def _rotate_closed(run: list[Point]) -> list[Point]:
    """Start a closed run at its smallest vertex, so equal loops compare equal."""
    body = run[:-1]
    start = body.index(min(body))
    body = body[start:] + body[:start]
    body.append(body[0])
    return body


def _farthest(points, a: int, b: int) -> tuple[int, float]:
    """The vertex strictly between a and b farthest from that segment, and distance²."""
    ax, ay = points[a]
    bx, by = points[b]
    dx, dy = bx - ax, by - ay
    length = dx * dx + dy * dy
    best, at = -1.0, -1
    for i in range(a + 1, b):
        px, py = points[i][0] - ax, points[i][1] - ay
        if length:
            t = (px * dx + py * dy) / length
            if t > 1:
                px, py = px - dx, py - dy
            elif t > 0:
                px, py = px - t * dx, py - t * dy
        d = px * px + py * py
        if d > best:
            best, at = d, i
    return at, best


def simplify(points: list[Point], tolerance: float) -> list[int]:
    """Douglas-Peucker: indexes to keep, endpoints always, ``tolerance`` in grid units.

    A closed arc is split at the vertex farthest from its start and keeps at
    least a triangle, so a ring can never simplify away to nothing.
    """
    last = len(points) - 1
    if last < 2:
        return list(range(len(points)))
    keep = {0, last}
    limit = tolerance * tolerance
    if points[0] == points[last]:
        far, _ = _farthest(points, 0, last)
        keep.add(far)
        stack = [(0, far), (far, last)]
    else:
        stack = [(0, last)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        at, distance = _farthest(points, a, b)
        if distance > limit:
            keep.add(at)
            stack.append((a, at))
            stack.append((at, b))
    if points[0] == points[last] and len(keep) < 4:
        add_vertex(points, keep)
    return sorted(keep)


def add_vertex(points: list[Point], keep) -> bool:
    """Put back the most important dropped vertex. ``keep`` is a set of indexes."""
    ordered = sorted(keep)
    best, chosen = -1.0, None
    for a, b in zip(ordered, ordered[1:], strict=False):
        at, distance = _farthest(points, a, b)
        if at >= 0 and distance > best:
            best, chosen = distance, at
    if chosen is None:
        return False
    keep.add(chosen)
    return True


def quantize(points: list[Point], step: int) -> list[Point]:
    """Snap to multiples of ``step``, dropping vertices that land on their neighbour."""
    out: list[Point] = []
    for x, y in points:
        q = ((x + step // 2) // step, (y + step // 2) // step)
        if not out or out[-1] != q:
            out.append(q)
    if len(out) == 1:
        out.append(out[0])  # an arc keeps two endpoints even when it is sub-quantum
    return out


class Writer:
    """Zigzag varints in a JSON-safe alphabet: 5 bits a character, high bit = more."""

    def __init__(self) -> None:
        self.chars: list[str] = []

    def unsigned(self, value: int) -> None:
        while value >= 32:
            self.chars.append(_ALPHABET[32 | (value & 31)])
            value >>= 5
        self.chars.append(_ALPHABET[value])

    def signed(self, value: int) -> None:
        self.unsigned(value * 2 if value >= 0 else -value * 2 - 1)

    def text(self) -> str:
        return "".join(self.chars)


class Reader:
    def __init__(self, text: str) -> None:
        self.text, self.at = text, 0

    def unsigned(self) -> int:
        value = shift = 0
        while True:
            digit = _VALUE[self.text[self.at]]
            self.at += 1
            value |= (digit & 31) << shift
            if not digit & 32:
                return value
            shift += 5

    def signed(self) -> int:
        value = self.unsigned()
        return -(value >> 1) - 1 if value & 1 else value >> 1


def encode_arcs(arcs: list[list[Point]]) -> str:
    """Per arc: vertex count, start relative to the previous start, then steps."""
    out = Writer()
    px = py = 0
    for arc in arcs:
        out.unsigned(len(arc))
        x, y = arc[0]
        out.signed(x - px)
        out.signed(y - py)
        px, py = x, y
        for nx, ny in arc[1:]:
            out.signed(nx - x)
            out.signed(ny - y)
            x, y = nx, ny
    return out.text()


def decode_arcs(text: str) -> list[list[Point]]:
    source = Reader(text)
    arcs, px, py = [], 0, 0
    while source.at < len(text):
        count = source.unsigned()
        x, y = px + source.signed(), py + source.signed()
        px, py = x, y
        arc = [(x, y)]
        for _ in range(count - 1):
            x, y = x + source.signed(), y + source.signed()
            arc.append((x, y))
        arcs.append(arc)
    return arcs


def encode_rings(features: list[list[list[int]]]) -> str:
    """Per feature: ring count; per ring: ref count and refs, delta from the last one."""
    out = Writer()
    previous = -1
    for rings in features:
        out.unsigned(len(rings))
        for ring in rings:
            out.unsigned(len(ring))
            for ref in ring:
                index = ref if ref >= 0 else ~ref
                step = index - previous - 1  # a first use is the next new arc: 0
                out.unsigned((step * 2 if step >= 0 else -step * 2 - 1) * 2 + (ref < 0))
                previous = index
    return out.text()


def decode_rings(text: str) -> list[list[list[int]]]:
    source = Reader(text)
    features, previous = [], -1
    while source.at < len(text):
        rings = []
        for _ in range(source.unsigned()):
            ring = []
            for _ in range(source.unsigned()):
                value = source.unsigned()
                zig, back = value >> 1, value & 1
                step = -(zig >> 1) - 1 if zig & 1 else zig >> 1
                previous = previous + 1 + step
                ring.append(~previous if back else previous)
            rings.append(ring)
        features.append(rings)
    return features


_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"


def front_code(ids: list[str]) -> str:
    """One ``|``-separated entry per id: a base-36 shared-prefix length, then the rest.

    Not a newline: JSON spends two bytes escaping one, 70 KB across a nation.
    """
    lines, previous = [], ""
    for value in ids:
        shared = 0
        limit = min(len(previous), len(value), 35)
        while shared < limit and previous[shared] == value[shared]:
            shared += 1
        lines.append(_DIGITS[shared] + value[shared:])
        previous = value
    return "|".join(lines)


def front_decode(text: str) -> list[str]:
    out, previous = [], ""
    for line in text.split("|") if text else []:
        previous = previous[: _DIGITS.index(line[0])] + line[1:]
        out.append(previous)
    return out
