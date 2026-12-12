# Offline Bundle Evidence Brief

Self-contained HTML artifacts trade dynamic server features for durable,
offline readability. This brief pairs concrete bundle measurements with an
`artoo-evidence/1` claim ledger so every assertion stays traceable from the
rendered page.

## Measured delivery footprint

A vendored `artoo-kit` article carries its own tokens, layout rules, and
favicon directly under `site/lib/` [C1]. Opening the resulting `index.html`
from `file://` requires zero network requests and zero build toolchains [C2].

| Artifact surface | External requests | Offline `file://` open | Provenance included |
| --- | --- | --- | --- |
| Minimal Artoo article | 0 | Works directly | Drawer + manifest stamp |
| Evidence-backed Artoo brief | 0 | Works directly | Drawer + claim panel |
| Typical CDN-backed doc page | 8–25 | Degrades offline | External repo link only |

## Evidence projection flow

```mermaid
flowchart LR
  accTitle: Evidence projection flow
  accDescr: work/evidence.json and content.md feed artoo build, which writes site/index.html and site/data/provenance.json.
  A[work/evidence.json] --> B[artoo build]
  C[content.md] --> B
  B --> D[site/index.html]
  B --> E[site/data/provenance.json]
  E --> D
```

## Reader takeaway

Open the **Provenance · built with artoo** pill in the bottom-right corner to
inspect this page's build timestamp, git revision, source files, and build
command without leaving the document.
