#!/usr/bin/env bash
# Runnable end-to-end smoke test for the artoo 3-artifact examples gallery.
# Works against either an installed `artoo` or a custom binary via ARTOO_BIN.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ARTOO="${ARTOO_BIN:-artoo}"

TMP="$(mktemp -d "${TMPDIR:-/tmp}/artoo-example.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT

# A build command may call artoo itself (geo-municipalities does).
case "$ARTOO" in */*) PATH="$(cd "$(dirname "$ARTOO")" && pwd):$PATH" ;; esac

echo "== artoo --version =="
"$ARTOO" --version

for example in minimal-report evidence-brief architecture-guide geo-municipalities; do
  echo "== build & verify examples/$example (in temp copy) =="
  cp -R "$REPO/examples/$example" "$TMP/$example"
  "$ARTOO" build "$TMP/$example" --no-browser
  "$ARTOO" verify "$TMP/$example"
  "$ARTOO" status "$TMP/$example" --json > "$TMP/$example-status.json"
  grep -q '"ok": true' "$TMP/$example-status.json"
  grep -q 'data-artoo-provenance-drawer' "$TMP/$example/site/index.html"
done

echo "== verify --no-provenance-drawer escape hatch =="
"$ARTOO" build "$TMP/minimal-report" --no-browser --no-provenance-drawer
if grep -q 'data-artoo-provenance-drawer' "$TMP/minimal-report/site/index.html"; then
  echo "ERROR: --no-provenance-drawer did not omit drawer" >&2
  exit 1
fi

echo "== scaffold & build fresh artifact =="
"$ARTOO" init "$TMP/fresh-report" --kind report --form article --title "Fresh Smoke Report"
"$ARTOO" build "$TMP/fresh-report" --no-browser
"$ARTOO" status "$TMP/fresh-report" --json | grep -q '"ok": true'

echo "All artoo gallery example checks passed."
