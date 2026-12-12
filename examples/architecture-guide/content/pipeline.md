---
label: Build Pipeline
kicker: Architecture Guide
---
# Build Pipeline

`artoo build` executes a deterministic sequence from the artifact directory so
relative paths remain portable across machines and CI runners.

## Stage order

1. **Manifest validation** rejects invalid forms, overlapping directories, or
   malformed `[[data]]` entries before running any shell command.
2. **Evidence & data packing** projects declared `artoo-evidence/1` files and
   `[[data]]` packs into `site/data/`.
3. **Markdown rendering** compiles `content/` into HTML pages, injects the
   self-contained Provenance Drawer, and auto-vendors `artoo-diagrams` if a
   Mermaid block is present.
4. **Static verification & design lint** checks internal links, vendored
   library class namespaces, and token discipline.
