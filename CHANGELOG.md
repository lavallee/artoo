# Changelog

All notable changes to artoo are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Documentation
- README has a Credits section naming the projects whose ideas artoo uses, and what came from each.

## [0.14.0] — 2026-12-14

### Added

- **Boundary maps (`artoo geo build`, `artoo-geo` 0.1.0, `::: geo`):** zipped
  shapefiles or GeoJSON become deterministic, `file://`-safe topology packs
  (shared borders, `albers-usa` / `mercator` / `equirectangular`, per-group
  detail), and a Markdown block draws them on a canvas joined to a `[[data]]`
  pack by id, with build-time checks for missing packs, fields and joins. See
  `artoo docs geo`.

## [0.13.0] — 2026-12-13

### Added

- **Intentional remote runtime allowlist (`[verify] allow_remote`):** `artifact.toml`
  now accepts `[verify] allow_remote = ["https://..."]` so public artifacts can
  declare deliberate external runtime origins or path prefixes (such as analytics
  or embeds) while keeping `artoo verify` and `artoo build` strictly offline by
  default. Includes hardened scheme/host/default-port matching (`:443`/`:80`),
  path-segment boundary checks, percent-encoded/backslash traversal rejection,
  and validation parity in both `Manifest.validate()` and `verify.static()`.

### Changed

- **Dogfooded `site/landing` and re-grounded `ROADMAP.md`:** Declared
  `allow_remote = ["https://www.googletagmanager.com/"]` and updated vendored
  `artoo-kit` (`0.8.0` → `0.8.1`) in `site/landing/artifact.toml`; re-grounded
  `ROADMAP.md` from `v0.1` to current pre-1.0 priorities.

### Fixed

- **Hidden worktree/cache ghost artifacts in `artoo list` / `artoo doctor`:**
  Added `.claude`, `.codex`, `.worktrees`, `.tox`, `.mypy_cache`, and `.nox` to
  `discover.SKIP_DIRS` while preserving direct resolution of explicit paths.
- **Invalid duplicate `[verify]` table in `src/artoo/reference/manifest.md`:**
  Merged the duplicate `[verify]` tables so the documented TOML example parses
  cleanly with `tomllib.loads()`.
- **Loopback proxy resilience in `tests/test_serve.py`:** Routed loopback test
  fetches through a direct no-proxy opener so the test suite passes cleanly when
  `HTTP_PROXY`/`HTTPS_PROXY` are set in the environment.

## [0.12.1] — 2026-12-12

### Added

- **Self-verifying Provenance Drawer & 3-artifact examples gallery:** builds
  now embed a self-verifying provenance drawer summarizing inputs, hashes, and
  checks, alongside a 3-artifact examples gallery (`minimal-report`,
  `evidence-brief`, `architecture-guide`) and runnable `examples/run.sh`.
- **DevEx polish:** synchronized README with non-goals, runnable examples + CI
  smoke, PEP 561 `py.typed`, and root `llms.txt`.
- **`[edit] live = true` (#21):** opens pages in Copycat's live mode.
- **`artoo edit` opens a deck (#22).** A deck authored as HTML (`form = "deck"` or
  `kind = "presentation"`, no `[content]`) is edited on the slide itself, with
  Copycat: text in place, slides added, duplicated, deleted, moved and reordered
  in the overview, acts and short labels, speaker notes, the agent briefed on the
  markup contract and the `deck-` prefix rule. No source map is needed: the
  generated config registers `site/index.html` as an HTML source and marks the page
  as a deck. Saves change only the edited characters of the file, then run
  `artoo build --no-browser .` as a check. `artoo docs edit` has the details.
- **artoo-deck 0.2.0.** `deck.js` leaves keys and swipes to editable text (also
  inside a shadow root, and when another listener has claimed the key), exposes
  `window.artooDeck` with `go`, `toggle` and `refresh()` (read the slides again
  after they were added, removed or reordered), and fires `deck:change` on the
  stage. Space on a focused button presses it without also turning the slide, and
  a swipe no longer doubles as the browser's swipe back (`overscroll-behavior-x`
  on the root). The markup contract is unchanged; decks on 0.1.0 keep working and
  take the new version with `artoo lib update artoo-deck`.

### Fixed

- **Build manifest stamping (#23):** `artoo build` now stamps the updated date
  without rewriting host tables in `artoo.toml`.
- **The deck scaffold no longer writes a NUL byte (#22).** `--deck-print-id` in a new
  deck's `<style>` was meant to end with the CSS escape `\00b7` (a middle dot);
  the template's unescaped backslash wrote a NUL character and `b7` instead, so the
  printed foot was wrong and the file was not plain text. Decks already scaffolded
  keep the byte until it is corrected by hand.

## [0.12.0] — 2026-11-23

### Added

- **A diagram has to say what it shows.** `artoo verify` and `artoo build` warn
  about a Mermaid diagram with no `accDescr:`, naming the page and how many. The
  description is what a screen reader says, and what an agent can check against
  the request without looking at the picture. It is a warning, so no build fails.
- **Code maps describe themselves.** `artoo map view --format mermaid` now starts
  with `accTitle:` (the view's question) and `accDescr:`, a line made from the
  same nodes and edges as the picture: how many parts and links, and the first
  few links in words. `codegraph.describe_view` returns that line.

### Credits

- Both follow [open-diagram](https://github.com/lukendeasy/open-diagram) by
  [Luke Deasy](https://github.com/lukendeasy) (MIT), where every picture carries
  a plain-words description built from its own data. The idea is his; no code of
  open-diagram is used.

## [0.11.0] — 2026-11-19

### Added

- **Source maps.** `[content] sourcemap = true` marks every block a build renders
  from Markdown (headings, paragraphs, list items, tables, quotes, image figures,
  and each page's title, dek and masthead) with an opaque `data-artoo-src` id and
  writes `work/artoo-sourcemap.json` (`artoo-sourcemap/1`): for each page and id,
  the file and line range it came from, and every file's SHA-256 at build time.
  A build command that assembles pages from other files keeps the map true with
  `<!-- artoo:source FILE:LINE derives=… -->` origin comments, which never render.
  See `artoo docs edit`.
- **`artoo edit`** opens an artifact's pages for editing in place with Copycat
  (found through `--copycat` or `COPYCAT_HOME`, a soft dependency like flip):
  builds, writes or reads the editor config (`[edit] config`, `comments`,
  `status`), and serves on loopback, with `--share-origin` for one authenticated
  https origin and `--agent` for the editor's agent panel.
- **A private notebook projection.** `[research] publish = false` writes the flip
  projection to `work/provenance.json`, never `site/`, with no panel. With a
  source map, each block then carries its evidence: notebook sources whose
  captured hash matches a file it came from or derives from, claims citing them
  whose numbers appear in the block, and derived files the notebook does not hold
  at their current revision. A page's `evidence:` front matter names notebook ids
  it answers; an unknown id fails the build. `artoo evidence` prints it.
- **Collection labels.** A page's `label:` front matter names it in collection
  navigation, the breadcrumb and previous/next links, so a page can keep a long
  title as its heading.

## [0.10.4] — 2026-11-19

### Fixed

- **An `&` is escaped once, not twice.** A heading such as `## News & Observer` reached the
  on-this-page contents as `News &amp;amp; Observer`, and a link URL with a query string
  (`?a=1&b=2`) reached the browser as `?a=1&amp;b=2`. Body text, link text, table cells and
  `::: html` islands were already right.

## [0.10.3] — 2026-11-09

### Fixed

- **`artoo deploy` in branch mode no longer refuses its own second deploy.**
  Once GitHub Pages was serving the publishing branch, detection reported the
  site as `docs` mode and the manifest's `mode = "branch"` was rejected as a
  mismatch. A Pages source at the root of the manifest's branch now agrees
  with branch mode; any other branch or folder is still refused.

## [0.10.2] — 2026-11-07

### Fixed

- A toggle with three or four options no longer runs off a phone screen: its bar tightens below 480px and wraps
  as a last resort (artoo-kit 0.8.1). Found by the browser checks on a four-look comparison at 390px.

## [0.10.1] — 2026-11-07

### Added

- **Features** on the Pages site: everything artoo does in one list, grouped, with how you reach each feature and
  the release it arrived in. The source is `site/landing/work/features.json`, which other tools can read;
  `scripts/build-features.py` renders it with artoo's own Markdown converter. The landing site moves to artoo-kit 0.8.0.

### Fixed

- `work/verification/` ignores its own contents, so the screenshots and contact sheet that every `artoo build`
  rewrites don't end up committed and churning in Git.

## [0.10.0] — 2026-11-07

Bakes in what agent-driven HTML generation has converged on: a constrained
intermediate compiled to vetted markup, a declared escape hatch, checks the
tool runs rather than rules the author must remember, and one look at the
result instead of a polish loop. The research behind it lives in the
`generation-architecture` notebook.

### Added

- **Blocks in Markdown content.** `::: callout`, `::: stats`, `::: pullquote`,
  `::: pullnumber`, `::: figure`, `::: wide`, `::: full`, `::: cards` and
  `::: lede` (artoo-kit), and `::: grid data=PACK` (artoo-grid), bound to a
  `[[data]]` pack by global name, with its column fields checked against the
  pack at build time so no figure is retyped from the data. Unformatted grid
  columns take their format from the data (thousands separators, decimals,
  booleans as Yes/No); tables of up to 60 rows grow to fit instead of
  scrolling in a box; columns fit the page on desktop and keep their widths
  on phones. Each block is
  declared once by its library; that declaration validates, renders and
  documents it (`artoo docs blocks`). A block written wrong fails the build at
  `content.md:LINE`, naming the attribute or block that exists. Nesting is by
  colon count; `#id` names a block for linking and for revision.
- **`::: html` islands**, the escape hatch: raw HTML copied verbatim, still
  under the class check, verification, the design lint and the browser checks.
- **Browser checks by default.** `artoo build` opens every page in Chromium at
  phone and desktop width when Playwright is installed (`[verify] browser =
  "auto"`, or `"always"` / `"never"`; `--browser/--no-browser` overrides).
  Problems: page and console errors, horizontal overflow naming the elements
  that cause it, broken images, Mermaid that did not render. Warnings: clipped
  text, text under 10.5px, WCAG contrast, positioned text overlapping text.
  Each finding names the page, the viewports, an element path, the nearest
  section, and, for block output, the source line (`content.md:42`).
- **A contact sheet.** `work/verification/contact-sheet.png` puts every page
  at desktop and phone side by side: one image to look at once.
- **Design lint.** Deterministic, named rules beside the invented-class check:
  `raw-color`, `foreign-font`, `gradient-text`, `glass`, `emoji-icon`,
  `numbered-eyebrow`, `card-as-container`, `stock-copy`. Findings are
  warnings with `file:line` and a fix in kit tokens; `[verify] allow` opts an
  artifact out of a rule it breaks on purpose. Calibrated against 513 local
  artifacts until false positives were rare.
- **Named looks.** `look = "ledger" | "broadsheet" | "field"` in `[artifact]`
  (default `editorial`): token sets in artoo-kit 0.8.0 that hold WCAG AA in
  light and dark, so artifacts built from the same blocks need not read as
  one product.

### Changed

- `AGENTS.md` teaches blocks before raw HTML, revising the source in place by
  `#id` instead of regenerating a page, and fixing what findings name before
  looking at the contact sheet once. Shared-data guidance now loads only for
  artifacts that declare `[state]`, which keeps the automatic guide under its
  word budget.
- A content error stops the build before site checks, so a missing page is
  not reported as a second, misleading problem.

- artoo-grid 0.2.0: in-cell bars span at most two thirds of the cell, so the
  figure never sits on its own bar.

Tested before release with a 12-run A/B of agent authoring (same briefs, same
checks): blocks finished in a median 41s against 73.5s for raw HTML, at
about half the output tokens and 31% lower cost, with all builds passing.
A first round lost a blind design review; the grid defaults and the island
guidance above are what brought it to parity.

### Fixed

- Long provenance source URLs wrap instead of widening the page on a phone
  (artoo-kit 0.8.0).

## [0.9.4] — 2026-11-07

### Fixed

- A long word or bare URL in prose (paragraphs, list items, captions, table cells)
  breaks when it would otherwise widen the page on a phone (artoo-kit 0.7.3).
  Found by `artoo verify --browser` on a page citing a raw GitHub URL.

## [0.9.3] — 2026-11-07

### Fixed

- Long inline code anywhere in a page (a command, an environment variable), not
  only in table cells, wraps instead of widening the page on a phone (artoo-kit
  0.7.2). Found by `artoo verify --browser` on toucan's agent guide and quick start.

## [0.9.2] — 2026-11-07

### Fixed

- `\|` inside a Markdown table cell is a literal pipe, as in GitHub-flavoured
  Markdown, so command syntax like `accept\|reject` stays in its cell instead of
  splitting it. Found writing toucan's feature list.

## [0.9.1] — 2026-11-07

### Fixed

- A wide Markdown table no longer widens the page on a phone. Pipe tables now sit in
  a focusable `article-table` region that scrolls sideways, and long code in a table
  cell wraps (artoo-kit 0.7.1). Found by `artoo verify --browser` on a walkthrough
  collection's asset table at 390px.

## [0.9.0] — 2026-11-07

### Added

- **Video figures in Markdown content.** A paragraph that is only an image whose
  `src` is a video (`.mp4`, `.webm`, `.mov`, `.m4v`) renders as a silent loop:
  `<video class="article-loop" autoplay loop muted playsinline>` inside an
  `article-figure`, named by the alt text (`aria-label`), with the optional title
  as its `figcaption`. A sibling `<stem>.poster.png` in `site/` becomes its poster.
- **Toggle figures.** A ```` ```toggle ```` fence of 2–4 `Label: ![alt](src)` lines
  and an optional `caption:` line renders an `article-toggle` figure: one image or
  loop at a time, switched by labelled radios. Pure CSS, so it works from `file://`.
  A fence that doesn't parse stays a code block.
- **Pipe tables** in Markdown content: header row, `|---|---:|` separator (`---:`
  right-aligns and marks the column `numeric`), body rows.
- **Page front matter** on article and collection pages: `description` (the page's
  own dek and meta description), `kicker`, `image` (`og:image` with a large Twitter
  card) and `image_alt`. Other keys are ignored. Every collection page used to show
  the manifest's description.
- **artoo-kit 0.7.0:** `article-loop` and `article-toggle` in the vocabulary and
  stylesheet; kit.js pauses loops and shows their controls for readers who prefer
  reduced motion, and a click toggles a loop.

### Changed

- A class that the installed library defines but the artifact's vendored copy
  doesn't is now reported as an outdated library ("comes from artoo-kit 0.7.0, but
  this artifact vendors 0.6.1 — run `artoo lib update artoo-kit`"), not as an
  invented class.
- `artoo verify` counts a `<video>` without an accessible name (`aria-label`,
  `aria-labelledby` or `title`) alongside images without alt.

## [0.8.0] — 2026-10-27

### Added

- **Images in Markdown content.** `![alt](src)` renders as an `<img>` with its
  alt text, inline in a paragraph. A paragraph that is only an image becomes a
  `<figure class="article-figure">`, and an optional title,
  `![alt](src "caption")`, becomes its `figcaption` (inline markup allowed).
  Attributes are escaped, image syntax inside code spans stays literal, and
  `artoo verify` already checks that each image exists locally and has alt text.
  Article and collection pages, and the `notebook-report` generator, all get it.

## [0.7.0] — 2026-10-26

### Added

- **`artoo-diagrams`, Mermaid-syntax diagrams rendered offline.** A new built-in
  site library vendors [Pele](https://pele.run) 1.10.1, which renders every
  diagram type built into Mermaid 12.1 at about a quarter of mermaid.js's weight,
  synchronously and with no runtime dependencies. Its colors and fonts are bound
  to the artoo-kit tokens, so diagrams follow the light/dark toggle without being
  redrawn, and wide diagrams re-lay themselves out on narrow screens. Nodes take
  theme-aware roles (`:::accent`, `:::warn`, `:::muted`) in place of literal
  `style` colors. `ArtooDiagrams.render(element)` renders blocks added at runtime.
- **Diagrams in Markdown content.** A ` ```mermaid ` fence in an article or
  collection page renders as a diagram; `artoo build` vendors `artoo-diagrams`
  the first time a page needs it and never re-vendors a pinned copy.
- **A diagram contract for agents.** `artoo docs artoo-diagrams`, the generated
  `AGENTS.md` and `ARTOO_REFERENCE.md`, the installable skill, and the Pages
  reference all carry the same guidance: accessible titles and descriptions,
  roles rather than colors, escaping, wide diagrams, and what Pele does not render.
- **A pinned, auditable upstream.** `scripts/update-pele.py` refreshes the bundle
  only when the npm tarball matches the registry's integrity hash and npm's SLSA
  provenance names a build of `obsidianmd/pele` at that release's tag. It rejects
  the unrelated 2020 package that once held the name. A weekly workflow runs it
  and opens a PR after the suite passes. The library version reads
  `<pele>+artoo.<revision>`, so `artoo lib status` shows which Pele an artifact
  carries.
- **Diagram examples** on the [Pages site](https://lavallee.github.io/artoo/diagrams.html),
  published from the `site/landing` artifact.
- **Source-owned, revision-bound review.** `artoo review <artifact> "finding"
  --page <file>` appends a private finding to `work/reviews.jsonl`, bound to a
  digest of exactly the files the firewall would serve plus the Git head;
  `--resolves <id>` records the fix against the new render. `artoo docs review`
  documents the path from draft to private review.
- **Opt-in durable artifact state.** `[state] collections = [...]` lets `artoo
  serve` store named JSON documents under the artifact's `state/` directory with
  revision checks: a stale write is a 409 conflict, never last-writer-wins.

### Changed

- **The explainer renders diagrams with `artoo-diagrams`** and no longer
  downloads mermaid.js from a CDN at generate time. An artifact that already
  records the `artoo-mermaid` library keeps mermaid.js.
- **ArtooStore speaks protocol 2.** Saves carry the revision last read, failed
  writes are kept for explicit recovery, and legacy browser copies are imported
  only after an explicit comparison. HTTP failures never silently become
  browser-only saves. A protocol-1 server must be upgraded.
- artoo-kit 0.6.1: `kit.js` leaves `.mermaid` blocks to Pele when both renderers
  are loaded, so nothing is drawn twice.

### Fixed

- `artoo build` now fails a page that contains Mermaid source but loads no
  renderer, naming the missing script and the command that adds it, instead of
  shipping a wall of source text.
- `artoo lib list` and `artoo lib status` keep their columns aligned for long
  library versions.

### Notes

Pele is three weeks old and releases every few days, so the library is named for
its role, not its engine: artifacts write Mermaid against `artoo-diagrams`, and
the renderer can change behind that name. Every artifact keeps its hash-pinned
copy until `artoo lib update artoo-diagrams`. mermaid.js stays available through
the separate `artoo-mermaid` package for HTML labels and external Mermaid plugins.
In the light theme, Pele draws pie-slice and timeline-section labels in the
background color, so `artoo-diagrams` leads with the darkest palette hues; only
the first reaches 4.5:1 with white text.

## [0.6.0] — 2026-08-30

### Added

- **Evidence-bearing code graphs.** `artoo map build` now emits the versioned,
  renderer-neutral `artoo-codegraph/1` contract: snapshot and analyzer receipts,
  repository-relative nodes, typed relationships, truth classes, confidence,
  reasons, source coordinates, runtime-trace slots, and saved bounded views. A
  bundled JSON Schema gives external analyzers the same boundary without making
  them Artoo dependencies.
- **Conservative Python architecture recovery.** The built-in analyzer records
  packages, modules, classes, functions and signatures, local imports,
  resolvable local calls, declared project dependencies, and command entry
  points. Parse failures, unsupported languages, exclusions, dirty state, and
  truncation remain explicit; absolute workstation paths never enter the graph.
- **Codebase interrogation verbs.** `artoo map view` projects a saved or focused
  graph under direction, depth, node-budget, relationship-kind, and truth-layer
  limits; `why` exposes the reason and coordinates behind adjacent edges;
  `path` finds a shortest directed evidence path; `context` ranks transparent,
  question-relevant source coordinates under an approximate token budget;
  `schema` prints the interchange contract. Mermaid is a deterministic export
  of the same selected view, not a model-owned source of truth.
- **`artoo-map`, an offline interactive site library.** A vendored
  Cytoscape.js 3.34.0 build renders stable breadth-first views with focus,
  incoming/outgoing traversal, directed paths, declared/static/runtime/inferred
  layer toggles, evidence inspection, source links when the snapshot is clean,
  URL state, and JSON, Mermaid, and static SVG exports. A keyboard-navigable
  node table carries the same selection beneath the canvas.

### Changed

- Every `artoo generate explainer` run now retains
  `work/codegraph.generated.json`, publishes the same renderer-neutral graph and
  `file://` loader under `site/data/`, vendors `artoo-map`, and adds a dedicated
  Code map page. Per-area analysis prompts use the graph's bounded context rank
  as navigation help while explicitly refusing to treat rank as architectural
  importance.
- `artoo docs code-maps`, `artoo docs artoo-map`, the installable skill, generated
  artifact reference, `llms.txt`, Pages reference, and published JSON Schema now
  describe the same contract and extension boundary.

### Notes

The graph schema, CLI, explainer integration, and renderer remain inside Artoo
during 0.x because they share artifact custody, offline vendoring, verification,
documentation, and the publish firewall. External language analyzers already
have the JSON boundary. A parser or renderer should split into another package
only after dependency weight, release cadence, or independent consumers create
a real operational boundary.

## [0.5.0] — 2026-08-30

### Added

- **Presentation forms independent of artifact kinds.** New manifests record
  `form = article | explorer | collection | deck`; older manifests infer the
  same behavior from kind. Articles and collections can render conservative
  Markdown into deterministic shells, while deleting `[content]` preserves raw
  HTML as the escape hatch.
- **`artoo-controls` and `[[data]]` packing.** Explorers now start with search,
  declared filters, chips, result counts, reset, URL state, CSV, accessible
  empty state, and optional saved configurations. One canonical private JSON
  source produces both publishable JSON and a `file://`-safe JavaScript global.
- **Provider-neutral evidence and stronger verification.** `artoo-evidence/1`
  projects through the existing provenance panel with Flip as an optional
  adapter. Static builds check assets, internal links and anchors, duplicate
  IDs, and remote runtime dependencies; `artoo verify --browser` adds optional
  console, overflow, and screenshot proof through a soft Playwright import.
- **Split agent context.** Generated `AGENTS.md` is now a concise working
  contract; the full vendored class vocabulary moves to the generated,
  on-demand `ARTOO_REFERENCE.md`.

- **`artoo-grid`, a third built-in site library.** Dense comparison tables —
  a few hundred entities across a few dozen measures — declared rather than
  assembled, over a vendored Tabulator 6.3.1 build: sorting, frozen identity
  columns, column groups, a column picker, in-cell bars and percentile heat,
  free-text filtering, and CSV export. The editorial rules live in the column
  formats, which is the reason to have formats rather than a callback per
  column. Two of them are not configurable, because both failures are silent
  and expensive: **missing is never zero** (`null`, `NaN` and `""` render as
  an em dash in every format; a row carrying `<field>_state === "suppressed"`
  says *suppressed*, because a value a publisher withheld and a value nobody
  collected are different facts), and **blanks sort to the bottom in both
  directions** (a district with no measurement has not scored zero and must
  never top a ranking by ascending sort). Bar and heat domains recompute on
  every `setData`, so a table that reranks on a slider rescales honestly
  instead of comparing today's numbers against yesterday's maximum.
- **`artoo serve`, and durable state for explorers.** A page whose value is
  the configuration a reader arrived at is only useful the second time if that
  configuration survives. `artoo serve` runs the artifact on loopback with a
  small JSON store under `/_artoo/state`, writing named documents into the
  artifact's own `state/` directory — real files, next to the work, committed
  with it, readable in a diff. `state/` is a sibling of `site/`, so the
  firewall can never publish one. Every request is checked against the same
  firewall rule a deploy applies, so it shows exactly what a deploy would — a
  withheld file is absent, not merely unlinked, and a page that only works
  because it reached a private working file fails locally instead of after
  publication — while files are read live, so an edit appears on reload
  without a restart. A withheld path answers 404 whether or not the file
  exists, so the refusal is not an oracle for what is hidden. Document names
  are slug-validated before they become path segments; writes go through a
  temp file and a rename.
- **`ArtooStore` in artoo-kit.** The client for that store, with the honest
  fallback: from `file://` or a plain static host there is nothing to write
  to, so it uses `localStorage` and reports `durable === false`. Print
  `store.describe()` rather than let a reader believe a save reached disk.
  `artoo lib update artoo-kit` picks up the new asset.
- **`artoo docs serve`.** The new topic, covering the state API and where
  saved documents land.

### Changed

- Artoo now owns its artifact brief and accessible foundation directly.
  `work/artifact-brief.md` replaces the DES-shaped design brief, the DES badge
  is gone, and `vizier-guide` remains only as a deprecated compatibility recipe.
- artoo-kit 0.5.0 adds `.nav-card`, deprecates generic `.card`, and adds the
  collection pager. Visual effects are no longer rejected as a proxy for taste.
- A site library may now declare `vendored` file globs. Classes defined in a
  third-party dist file belong to the upstream project, not to the library's
  contract, so they are excluded from the vocabulary the library is asked to
  document — while still shipping, and still not being flagged when an artifact
  uses one. Without this, vendoring an engine's stylesheet would force a
  library to document several hundred classes it does not own, and the class
  table exists precisely so the next author does not have to read those.

- **The contract travels with the artifact.** `artoo init` now writes an
  `AGENTS.md` into the artifact it creates: the golden path, the firewall
  rule, and a table of every class the vendored site library defines, with
  its role. `artoo lib add` and `artoo lib update` regenerate it, so it can
  never advertise a version the artifact is not carrying. The tables are
  generated from the vendored stylesheets; anything written outside the
  managed block is preserved.
- **`artoo docs`.** The reference — quickstart, manifest, firewall,
  provenance, generators, and one topic per site library — answers to a
  command instead of living in an installed wheel. `artoo docs --all` prints
  the lot in one read.
- **`artoo skill install`.** Writes `SKILL.md` plus an offline `references/`
  set for a coding agent, into `./.claude/skills/artoo` or (`--user`) the
  home equivalent. `artoo skill show` pipes it to stdout.
- **A build-time check on invented classes.** `artoo build`, `artoo status`,
  and `artoo doctor` report any class used inside a site library's declared
  namespace that its vendored stylesheet does not define, and name the
  nearest real class when the mistake is a typo. An invented class renders
  as nothing at all, which reads as a styling bug and is not one.
- **Machine-readable output.** `--json` on `status`, `build`, and `doctor`,
  matching `list --json`. `build --json` still exits non-zero on failure
  while emitting a parseable report.
- **A published reference.** `docs/llms.txt`, `docs/llms-full.txt`, and
  `docs/reference/*.md` on the Pages site, for readers who cannot run the
  CLI. Generated by `scripts/sync-docs-site.py`; a test fails if they drift.

### Notes

The problem was never that artoo's conventions were undocumented — the kit
README already covered the class vocabulary, the SVG token gotcha, and the
chart palette. It was that all of it lived inside the installed wheel, and
the person authoring an artifact is standing in a different repo entirely.
Given a starter page and four vendored stylesheets, the only available moves
were to reverse-engineer the layout or to copy a previous artifact and
inherit whatever was wrong with it.

So the reference now has one source, `artoo.docs`, rendered onto four
surfaces: the CLI, each artifact's `AGENTS.md`, the installable skill, and
the Pages site. Two tests hold it together — one asserting each library's
documented vocabulary matches its stylesheets in both directions, one
asserting the published copy is not stale — because a reference that drifts
from the tool is worse than none.

## [0.4.0] — 2026-08-11

### Added

- **`presentation` as a first-class kind.** A deck is a different reading mode
  from an article — one frame at a time, an act structure, speaker notes, a
  landscape page when printed — not a styled article. `presentation` joins
  `KINDS`, and `artoo init --kind presentation` now stamps a working three-slide
  deck rather than an article skeleton. It was already the fourth most used kind
  in the wild while being rejected by validation, so every deck reported a red
  mark on `artoo status` forever.
- **`artoo-deck`, the second built-in site library.** Chrome, slide machinery, a
  small content vocabulary, and a landscape print stylesheet, vendored to
  `site/lib/artoo-deck/` with a pinned hash like any library. Navigation reads
  structure from the markup (`data-act`, `data-short`, `.deck-notes`) rather than
  from configuration, and degrades to a complete printable document with
  JavaScript off.

### Fixed

- **Kind-aware scaffolding, which DESIGN.md described and `init` did not do.**
  `kind` previously reached the starter page only as a kicker string; every kind
  produced the same article. It now selects both the skeleton and the library.

### Notes

Every class in `artoo-deck` is prefixed `deck-`, and a test enforces it. The
prefix is load-bearing rather than cosmetic: chrome and content share one
stylesheet, and an unprefixed `.bar` fixed-header rule will set `height: 46px`
on an SVG `<rect class="bar">` and silently collapse every bar in a chart. That
is a real incident from a hand-built deck, and it is the reason the machinery
now ships as a library instead of being copied between artifacts.

## [0.3.0] — 2026-07-25

### Added

- **flip roundtrip (structural verbs)** — the two directions of the notebook⇄
  artifact loop, both degrading cleanly when flip is absent:
  - **`artoo generate notebook-report --notebook <path> [--out <dir>]`** — the
    read-direction generator. Renders a report artifact *from* an existing flip
    notebook (canonical) rather than recording into a fresh one. Fully
    deterministic: no worker CLIs, no model calls. Consumes the notebook's
    `flip-render/1` projection (honouring flip's visibility policy) plus the
    current draft (`drafts/current`, else the newest `drafts/vN`). With a draft
    it renders the draft Markdown to HTML; with none it emits an honest,
    clearly-marked skeleton (questions, claims by status, sources by grade). The
    page carries the provenance panel, claim anchors, and a colophon that names
    the notebook vintage and states the regeneration contract loudly: the
    generator owns its output dir, regen overwrites, and hand edits belong in the
    notebook (flip principle 8). `artifact.toml` records the `[research]`
    notebook binding (which may point outside the artifact) and the render
    vintage. `--include-private` renders a non-public notebook in full.
  - **`artoo feedback <artifact> "<text>" [--claim C7 | --source A3] [--as-log]`**
    — the reverse direction. Routes artifact-side feedback INTO the attached
    notebook, never touching `site/`: by default opens a flip question whose text
    carries the artifact ref and the cited id; `--as-log` records a flip log
    event instead. A cited `--claim`/`--source` id is verified with `flip
    resolve --json` and refused if unknown (typo protection). A breadcrumb
    (ts/ref/text/routed-as) is appended to the artifact's private
    `work/feedback.jsonl`. Refuses with an actionable message when no notebook is
    attached or flip is absent.
- A conservative built-in Markdown→HTML converter for the flip-draft subset
  (headings, paragraphs, lists, fenced code, blockquotes, rules, and inline
  bold/italic/code/links), used by `notebook-report`. Documented limits: no
  nested lists, tables, images, or HTML passthrough. Bracketed flip ids (`[C7]`)
  are left intact for the kit's claim-anchor hydrator.

### Changed

- `[research] notebook` may now be a relative path that points *outside* the
  artifact directory (e.g. `../demo-nb`). The read-direction generator renders
  from a canonical notebook that legitimately lives elsewhere (SPEC §11); the
  binding must still be relative (never absolute) and never overlap `site/`.
- `flip_read` now runs flip with the notebook as the working directory in
  addition to the `--notebook` pin, so subcommands that resolve the enclosing
  workspace from cwd (notably `resolve`) work when artoo is invoked from
  anywhere.

## [0.2.0] — 2026-07-24

### Changed

- New artifacts use the DES-governed light editorial starter and include a
  private `work/design-brief.md`; artoo-kit 0.2.0 adds explicit editorial type
  roles while keeping existing vendored artifact bytes untouched.
- Explainer planning and page prompts begin from the reader decision, headline
  claim, evidence limits, counter-reading, and licit comparisons instead of
  dashboard-like component composition.
- **artoo-kit 0.3.0**: adds the provenance panel (`components.css` styles +
  `provenance.js` hydrator + in-prose claim anchors), a default `favicon.svg`,
  and a kit `README.md` documenting panel usage plus the SVG `fill="var(--…)"`
  gotcha and chart guidance. Existing vendored bytes are untouched until an
  explicit `artoo lib update artoo-kit`.
- Explainer pages now link the kit favicon, and — when a notebook projection is
  produced — carry the provenance panel and a notebook-aware colophon that names
  the render vintage.

### Added

- **flip roundtrip (read half)** — artoo now *reads* an attached flip notebook
  back out, activating when flip is on `PATH` (or pinned via `ARTOO_FLIP_BIN`)
  and degrading silently when it is absent:
  - **Provenance ingestion.** `artoo provenance <artifact>` (and every non-dry
    `artoo build`) runs `flip export json` and lands the policy-filtered
    `flip-render/1` projection at `site/data/provenance.json`, plus a
    `provenance.js` global loader so the panel hydrates from `file://`. The
    notebook `uid`+`updated` are recorded in `artifact.toml` as the render
    vintage. `--include-private` is used only when the manifest opts in with
    `[research] include_private = true`; otherwise flip's own visibility /
    `source_trail_public` filter is never bypassed.
  - **Provenance panel + colophon** (artoo-kit): a data-driven panel — sources
    with grades/independence, claims with status and verification-method badges,
    counts, notebook vintage and generated stamp — that renders nothing when no
    projection is present.
  - **Claim anchors.** Bracketed flip ids (`[C7]`, `[A3]`, `[F1]`) that exist in
    the projection become stable in-prose anchors (`id="claim-C7"`) linking to
    their panel entry, with the claim text/status as a tooltip. Done client-side
    by the kit, never touching code blocks; ids the projection does not know are
    left alone.
  - **Staleness.** `artoo status` compares the recorded render vintage against
    the live notebook manifest and reports fresh / stale / never-rendered /
    unknown — advisory, never a failure.
  - **Deploy gate.** `artoo deploy` runs `flip doctor --json` on an attached
    notebook; ERROR-level findings block with an actionable message.
    `--allow-doctor-errors` overrides; absent flip or notebook skips with a note.
- `artoo status` and `artoo build` validate every `*.json` under `site/data/`
  and report parse errors as findings.
- `artoo vizier-guide` optionally records a successful local `vizier guide`
  invocation and its complete output in private artifact work files without a
  Vizier import dependency or direct model call.

## [0.1.0] — 2026-07-10

Published on PyPI as **`artoo-artifacts`** — the bare `artoo` name is
blocked by a confusable-name collision with the abandoned `ar_too`
project. The import package and the command are `artoo` either way.

First public release. Proven end-to-end on day one: the explainer
generator ran against the public [somm](https://github.com/lavallee/somm)
repo (55k LOC → 15 analysis briefs → 6 pages) and published to GitHub
Pages through the github-pages adapter.

### Added

- Artifact model: `artifact.toml` manifest, `site/` publishable root,
  research backing behind a deny-by-default deploy firewall.
- CLI: `init`, `list`, `status`, `build`, `deploy`, `lib`, `generate`,
  `doctor`.
- Deploy adapters: `github-pages` (legacy `/docs`, workflow, and branch
  modes), `rsync` (named targets, secrets outside the repo), `command`.
- Site libraries: vendored-with-provenance model; built-in `artoo-kit`
  (tokens, base, article layout, components).
- Plugin system: `artoo.generators`, `artoo.deployers`, `artoo.libraries`
  entry-point groups.
- Workers: tiered delegation to local agent CLIs (`codex` for analysis
  fan-out, `claude` for synthesis); no API keys in core.
- `explainer` generator: multi-page repo explainer with deterministic
  inventory, per-module analysis, narrative synthesis, Mermaid diagrams,
  and a build colophon.
- Optional flip integration (`artoo[research]`): generator runs recorded
  as reporter's-notebook sources, claims, and sessions.
