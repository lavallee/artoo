"""Boundary maps: turn polygon files into the packs the ``artoo-geo`` library draws.

Pure Python on purpose. GDAL and shapely would make ``artoo geo build`` a
system-package install, and everything a boundary map needs (read polygons,
project, share borders, thin vertices) is small enough to own.
"""


class GeoError(ValueError):
    """An input artoo cannot build from; the message says which flag or file fixes it."""
