# Roadmap — artoo

Re-grounded after `v0.12.1` heading into `v0.13.0` and `1.0`. The core artifact
contract, verification stack, and library model are now proven in production;
remaining pre-1.0 work focuses on operational hardening, resumable generation
trust, and freezing the extension surfaces.

## Shipped through 0.12.x

- **Artifact contract & deploy firewall (0.1–0.5, 0.10–0.12.1):** `artifact.toml`
  manifests, `site/` publishable root with deny-by-default deploy firewall,
  `github-pages` / `rsync` / `command` deployers, presentation forms
  (`article`, `explorer`, `collection`, `deck`), `[[data]]` packing,
  deterministic Markdown blocks (`::: callout`, `::: grid`, `::: html` islands),
  named looks (`editorial`, `ledger`, `broadsheet`, `field`), and a 3-artifact
  runnable examples gallery (`examples/`).
- **Offline site libraries (0.1–0.7, 0.12.1):** hash-pinned vendoring with
  built-in `artoo-kit`, `artoo-deck`, `artoo-grid`, `artoo-controls`,
  `artoo-map`, and `artoo-diagrams` (vendored Pele), plus build-time invented-class
  and outdated-library checks.
- **Verification & editing loop (0.5, 0.7, 0.10–0.12.1):** static asset/link/JSON
  checks, deterministic design lint, Chromium browser checks and contact sheets
  by default, diagram accessibility warnings (`accDescr:`), `artoo serve` with
  firewall parity and durable `[state]` (`ArtooStore` protocol 2), source maps
  (`artoo-sourcemap/1`), `artoo edit` (Copycat in-place and live editing for
  pages and decks), and revision-bound `artoo review`.
- **Evidence, provenance & code maps (0.2–0.3, 0.6, 0.11–0.12.1):** provider-neutral
  `artoo-evidence/1`, optional `flip` roundtrip (`artoo provenance`,
  `notebook-report`, `artoo feedback`, `flip doctor` deploy gate, private
  projections via `artoo evidence`), self-verifying provenance drawer, and
  `artoo-codegraph/1` (`artoo map build/view/why/path/context/schema`) with
  self-describing Mermaid exports.
- **Agent & developer ergonomics (0.5, 0.12.1):** single-source `artoo docs`,
  generated `AGENTS.md` / `ARTOO_REFERENCE.md`, `artoo skill install`,
  `--json` CLI output, `py.typed`, and published `llms.txt` / landing site.

## Remaining pre-1.0 bets

### Outcome 1 — Harden operational hygiene and verification defaults (0.13.x)

- Keep workspace discovery and diagnostics (`artoo list`, `artoo doctor`) clean
  in repos containing hidden agent/tool worktrees and caches while preserving
  direct path resolution.
- Keep `artoo serve`, `artoo verify`, and `artoo deploy` contracts explicit and
  well-tested for reverse-proxied origins, remote-dependency exceptions, and
  ambiguous host configurations.
- Keep the runnable `examples/` gallery, `site/landing`, and `docs/` reference
  verified continuously in CI without manual sync drift.

*Graduation:* every documented build, serve, verify, and deploy flow passes
deterministically in CI and on real external repositories without worktree
ghosts or unexplained failures.

### Outcome 2 — Make generated explainers resumable and auditable

- Make every LLM-driven generator stage (`explainer`) resumable and record the
  analyzed commit, worker tier, validation result, and generation vintage
  consistently alongside the existing provenance and code-graph receipts.
- Add repeatable evaluation fixtures for factual grounding, offline rendering,
  and private-file non-leakage so generator changes are measured rather than
  eyeballed.

*Graduation:* a reviewer can trace load-bearing explainer claims to repository
evidence and rerun a failed stage without regenerating the whole artifact.
*Kill:* if generated explainers cannot clear that evidence bar, keep artoo
positioned around deterministic authoring, verification, and deployment rather
than presenting LLM generation as a trusted default.

### Outcome 3 — Freeze versioned extension surfaces for 1.0

- Version the `artoo.generators`, `artoo.deployers`, and `artoo.libraries`
  plugin contracts alongside the interchange schemas (`artoo-codegraph/1`,
  `artoo-evidence/1`, `artoo-sourcemap/1`) with compatibility tests.
- Prove deliberate `artoo lib update` upgrades and drift detection across
  externally owned, already-published artifacts.
- Publish concise authoring guides and reference examples for a third-party
  generator, deployer, site library, and external code-graph analyzer.

*Graduation:* an external package can extend each supported plugin or schema
surface without an artoo source checkout. *Kill:* extension points with no
second real consumer stay private implementation details rather than permanent
1.0 APIs.

## Keeping this file honest

Completed work moves to `CHANGELOG.md`; this file keeps only unresolved bets.
Re-ground it after each minor release or any change to the artifact manifest.
