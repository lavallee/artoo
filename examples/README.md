# Artoo Examples Gallery

Three runnable, self-contained artifacts showing Artoo's core forms and
verification loop. Every example opens directly from a `file://` URL with zero
external requests and includes the floating **Provenance · built with artoo**
drawer.

| Artifact | Form & Look | What it demonstrates | Build command |
| --- | --- | --- | --- |
| [`minimal-report/`](minimal-report/) | `article` (`editorial`) | Single-file Markdown report, vendored `artoo-kit`, deploy firewall, Provenance Drawer | `artoo build examples/minimal-report --no-browser` |
| [`evidence-brief/`](evidence-brief/) | `article` (`editorial`) | `artoo-evidence/1` claim/source panel (`work/evidence.json`), offline Mermaid diagram (`artoo-diagrams`), comparison table | `artoo build examples/evidence-brief --no-browser` |
| [`architecture-guide/`](architecture-guide/) | `collection` (`ledger`) | Multi-page collection (`index`, `pipeline`, `firewall`), collection nav, breadcrumbs, prev/next pager, per-page Provenance Drawer | `artoo build examples/architecture-guide --no-browser` |

## Run all examples end-to-end

```bash
./examples/run.sh
```

`examples/run.sh` copies each gallery artifact into a temporary directory, runs
`artoo build --no-browser`, `artoo verify`, and `artoo status --json`, verifies
the Provenance Drawer and `--no-provenance-drawer` escape hatch, and scaffolds a
fresh artifact from scratch.
