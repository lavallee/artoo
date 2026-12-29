# Releasing artoo

1. `uv run pytest -q` and `uv run ruff check src tests` pass locally.
2. Bump the version in **both** places, in lockstep:
   - `pyproject.toml` → `[project] version`
   - `src/artoo/__init__.py` → `__version__`
3. Update `CHANGELOG.md`: dated heading, Added/Changed/Fixed sections.
4. Add any new capabilities to the landing page source (`site/landing/site/`).
   The version badge and the rest of the shared header and footer come from
   `lavallee/kit`: run its `scripts/estate_sync.py --root <parent of this checkout> artoo`.
   Then publish the copy in `docs/` with `uv run artoo deploy site/landing`
   and `uv run python scripts/sync-docs-site.py`. The deploy clears `docs/` first, so restore
   the one file neither command writes: `git checkout docs/demo.gif`.
5. Commit a clean `chore(release): X.Y.Z`.
6. Tag: `git tag -a vX.Y.Z -m "artoo X.Y.Z"` → push `main` and the tag.
7. `gh release create vX.Y.Z` with focused notes and a compare link.
8. Publishing the release triggers `.github/workflows/publish.yml`
   (PyPI trusted publishing via the `pypi-artoo-artifacts` environment;
   the distribution is `artoo-artifacts`, import/CLI stay `artoo`). Verify the
   run; re-dispatch with `gh workflow run publish.yml` if needed.
   Fallback: `uv build && uv publish` with a token.

Semantic versioning:

- **Patch** — fixes, docs; no surface change.
- **Minor** — new backward-compatible surface (CLI command, adapter,
  entry point, manifest field with a default).
- **Major** — breaking CLI flags, manifest schema, or entry-point
  signatures. Changes to firewall semantics are always breaking.
