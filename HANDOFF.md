# HANDOFF: `artoo sign` C2PA spike (Tate gap sprint G2, 2026-11-30)

Branch `tate/c2pa-sign-20261201`, worktree `~/Projects/artoo-c2pa-20261201`. The commit is local
only. Nothing was pushed, merged, released or deployed. Delete this file before merging; it is a
handoff note, not repository documentation.

## Why

Tate's capability model scores F1.6, AI disclosure and transparency, as "behind". The estate has no
C2PA signing anywhere. The decision record is in
`~/Projects/artoo-private/docs/yoinker/github-contentauth-c2pa-python.md`: it borrows c2pa-python as
an optional extra and tries a sidecar plus site-bundle design. It is uncommitted in artoo-private
and needs the maintainer's review. George idea `01M8QJ2QX4KQMFW3SFCFP1D2D0` is the matching raw
idea for artoo; it can be shaped from that record.

## What was built

- **`src/artoo/sign.py`** (new) does the following:
  - **Per-asset signing.** Every publishable file in a C2PA-bindable format gets a detached
    manifest. The formats are JPEG, PNG, SVG, WebP, GIF, AVIF, HEIC, TIFF, JXL, PDF, MP3, MP4, MOV,
    WAV and M4A. Publishable means the firewall's own `iter_publishable`. Manifests are written to
    `work/c2pa/sidecars/<path>.c2pa` by default, which never publishes. With `--into-site` they go
    beside the asset under the spec lookup name (`chart.png` → `chart.c2pa`, C2PA 2.3 §15.5.3.1),
    and then they publish.
  - **Site bundle.** A deterministic ZIP of exactly what would publish (sorted, fixed timestamps)
    is signed with an embedded manifest at `work/c2pa/site.zip`. For ZIP the SDK binds a collection
    data hash over every member (§18.8). This is the only layer that covers HTML, CSS and JS.
  - **Disclosure.** Each manifest carries a `c2pa.actions` `c2pa.created` action. Its IPTC
    `digitalSourceType` comes from `[disclosure].ai`: none → digitalCreation, assisted →
    algorithmicallyEnhanced, composite → compositeWithTrainedAlgorithmicMedia, generated →
    trainedAlgorithmicMedia. `softwareAgent` is the first agent. The `io.github.lavallee.artoo.disclosure`
    assertion carries all agents, `human_review`, `editor`, `statement` and a `test_credential` flag.
  - **Test credential.** A local ES256 root plus a signer with the `c2pa-kp-claimSigning` EKU,
    built to the §14.5.1 profile. It lives in `$ARTOO_C2PA_HOME` or
    `$XDG_DATA_HOME/artoo-c2pa-test` (default `~/.local/share/artoo-c2pa-test`), with the
    directory at 0700 and keys at 0600. It is generated on first use and regenerated when the
    signer expires (90 days). Nothing was generated on lisbon during this session.
  - **Verification.** `verify()` re-reads every recorded credential against site/ as it is now.
    It trusts the test root via `trust.user_anchors` only when the report says the credential was a
    test one. It fails on an invalid credential, a changed asset, a missing sidecar, a publishable
    but unsigned asset, a `[disclosure]` change since signing, and bundle drift: files added,
    removed or changed.
  - **Report.** `work/c2pa/sign-report.json` (`artoo-c2pa-report/1`).
- **`artoo sign [PATH]`** in `src/artoo/cli.py` takes `--verify`, `--into-site`, `--no-bundle`,
  `--cert/--key` (a real PEM chain and key), `--tsa URL`, `--allow-test-cert` and `--json`.
  `--into-site` refuses the test credential unless `--allow-test-cert` is given, so test
  credentials cannot ship by accident.
- **`[disclosure]` table** in `src/artoo/manifest.py`: `ai`, `agents`, `human_review`, `editor`,
  `statement`, with round-trip and validation. It is documented in `src/artoo/reference/manifest.md`,
  and `docs/` was regenerated with `scripts/sync-docs-site.py`.
- **Optional extra** `c2pa = ["c2pa-python>=0.39,<0.40", "cryptography>=41"]` in `pyproject.toml`,
  with `uv.lock` updated by `uv lock`. Both libraries are soft imports, so core artoo and
  `artoo sign --help` work without them.
- **Tests** in `tests/test_sign.py` (new). Planning, manifest and CLI tests need no SDK. The
  credential-profile test needs `cryptography`. The end-to-end tests are skipped unless `c2pa` is
  installed.
- **CHANGELOG** has an Unreleased entry.

## What can and cannot be signed

- **Can:** images, SVG, PDF, audio and video in site/ (as sidecars, or embedded in a future mode),
  and the whole publishable site as a signed ZIP.
- **Cannot:** HTML pages themselves. C2PA 2.3 has no HTML binding. Structured-text support (CSS,
  JS, Markdown) is behind a non-default c2pa-rs feature and excludes HTML. Unstructured-text
  embedding (Unicode variation selectors) was rejected because it puts invisible characters in
  published prose.
- **Viewer reach.** Most consumer viewers read embedded manifests. Sidecars are found only by
  validators that follow §15.5.3.1, or through an HTTP `Link: rel=c2pa-manifest` header (§15.5.3.2),
  which GitHub Pages cannot set.

## Measured results

None. The machine was under load and the owner ordered no test runs, so the only checks were these:

| Command | Result |
| --- | --- |
| `uv lock` | added c2pa-python, cryptography and their transitive deps to the lock |
| `uv sync` (base, no extra) | ok |
| `uv run python -c "import artoo.sign, artoo.cli"` | ok; `available()` → False (extra not installed) |
| `uv run artoo sign --help` | ok |
| `uv run ruff check src/artoo/sign.py src/artoo/cli.py src/artoo/manifest.py tests/test_sign.py` | All checks passed |
| `uv run python scripts/sync-docs-site.py` | regenerated `docs/reference/manifest.md`, `docs/llms-full.txt` |

The SDK calls are written against c2pa-python v0.39.0 source (`src/c2pa/c2pa.py` @26cad53) and have
never executed. Expect the first real run to surface API or format surprises, especially these:

1. Whether the native library in the wheel includes the ZIP handler. If it does not, the bundle
   step fails with a road-sign error; fall back to `--no-bundle`.
2. Whether one disclosure assertion's data round-trips exactly. Verify compares dicts for equality.
3. The exact `validation_state` the SDK gives a test-root chain. The tests accept Valid or Trusted.

## Un-run tests (run these on a quiet machine)

```bash
cd ~/Projects/artoo-c2pa-20261201
uv sync --extra c2pa                         # downloads the c2pa native library
uv run pytest -q tests/test_sign.py          # the new tests, with the end-to-end ones live
uv run pytest -q                             # full suite: manifest/docs changes touch shared tests
uv run ruff check src tests
# manual cross-check on a real artifact, e.g. Tate's report:
cd ~/Projects/tate/report && uv run --project ~/Projects/artoo-c2pa-20261201 artoo sign . && \
  uv run --project ~/Projects/artoo-c2pa-20261201 artoo sign --verify .
# optional independent validator: c2patool <asset> --external-manifest <asset>.c2pa
```

The Tate report needs a `[disclosure]` table first, or `artoo sign` refuses and says so.

## Gates (owner decisions)

1. **Maintainer review** of the design: a new artifact.toml table, a new command, and an optional
   native dependency. Choices made by default, all reversible:
   - sidecars default to `work/` rather than site/;
   - the custom assertion label is `io.github.lavallee.artoo.disclosure`;
   - "assisted" maps to IPTC `algorithmicallyEnhanced`;
   - the bundle is not published.
2. **Production certificate.** Choose between a CA on the C2PA Trust List and an IPTC Origin
   Verified Publisher certificate (eligibility, cost and current issuance unknown; the IPTC
   announcement is from April 2024). Store the key in a KMS or HSM, not a file. Pick an RFC 3161
   TSA, which the EU labelling code reading calls for. `--cert/--key/--tsa` already accept these.
3. **Publishing credentials.** Decide whether sidecars and the bundle ship (`--into-site`, a
   `Link` header on Cloudflare), and whether `artoo deploy` should refuse test-signed content or
   require a fresh `sign --verify`. Deploy is not wired in this spike.
4. **Legal read** (Tate G7 / F12.5) on whether Art. 50 or California law requires
   machine-readable marking for estate output. Art. 50(2) binds providers. Art. 50(4) lifts the
   text duty for human-reviewed, editorially owned content.

## Not done

There is no embedded-manifest mode, no deploy gate, no Dirk integration, no per-path disclosure
overrides (a code-generated chart and a model-generated image get the same digitalSourceType), and
no CAWG identity assertion. There is also no `artoo docs` topic for signing. If one is added, run
`scripts/sync-docs-site.py`.
