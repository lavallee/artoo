#!/usr/bin/env bash
# Runnable end-to-end smoke test for the artoo minimal example.
# Works against either an installed `artoo` or a custom binary via ARTOO_BIN.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ARTOO="${ARTOO_BIN:-artoo}"

TMP="$(mktemp -d "${TMPDIR:-/tmp}/artoo-example.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT

echo "== artoo --version =="
"$ARTOO" --version

echo "== build & verify examples/minimal-report (in temp copy) =="
cp -R "$REPO/examples/minimal-report" "$TMP/minimal-report"
"$ARTOO" build "$TMP/minimal-report" --no-browser
"$ARTOO" verify "$TMP/minimal-report"
"$ARTOO" status "$TMP/minimal-report" --json > "$TMP/status.json"
grep -q '"ok": true' "$TMP/status.json"

echo "== scaffold & build fresh artifact =="
"$ARTOO" init "$TMP/fresh-report" --kind report --form article --title "Fresh Smoke Report"
"$ARTOO" build "$TMP/fresh-report" --no-browser
"$ARTOO" status "$TMP/fresh-report" --json | grep -q '"ok": true'

echo "All artoo example checks passed."
