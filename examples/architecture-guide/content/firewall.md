---
label: Publish Firewall
kicker: Architecture Guide
---
# Publish Firewall

Every artifact separates public presentation (`site/`) from private working
material (`work/`, `state/`, notebooks, and `_`-prefixed files).

## Deny-by-default rules

- Only files inside `site/` that pass firewall rules can be staged by
  `artoo serve` or shipped by `artoo deploy`.
- Files beginning with `_` (such as `_notes.md`) and dotfiles are withheld
  automatically even if placed inside `site/`.
- Verification contact sheets land under `work/verification/` with their own
  `.gitignore`, keeping review screenshots out of published bundles.
