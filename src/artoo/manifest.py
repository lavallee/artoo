"""The artifact manifest: ``artifact.toml`` load, validate, and stable write.

The manifest is the source of truth for an artifact. Everything else —
listings, deploy routing, library provenance — derives from it. Writes are
deterministic (fixed key order, scalars before tables) so manifests diff
cleanly in git.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlsplit

MANIFEST_NAME = "artifact.toml"

KINDS = [
    "explainer",
    "report",
    "reference-guide",
    "research-review",
    "walkthrough",
    "presentation",
    "case-study",
    "explorer",
    "note",
]

STATUSES = ["draft", "building", "live", "archived"]

FORMS = ["article", "explorer", "collection", "deck"]
VERIFY_BROWSER = ["auto", "always", "never"]
# Named token sets in artoo-kit's tokens.css; keep in step with `[data-look]` there.
LOOKS = ["editorial", "ledger", "broadsheet", "field"]

_KIND_FORMS = {
    "explorer": "explorer",
    "presentation": "deck",
    "reference-guide": "collection",
}

_JS_GLOBAL = re.compile(r"^[A-Za-z_$][\w$]*$")


def _valid_remote_prefix(entry: object) -> bool:
    """Return True if *entry* is a valid http(s) origin or URL prefix."""
    if not isinstance(entry, str) or not entry or any(c.isspace() for c in entry):
        return False
    if "\\" in entry or "%5c" in entry.lower() or "*" in entry:
        return False
    parsed = urlsplit(entry)
    if parsed.scheme.lower() not in {"http", "https"}:
        return False
    if not parsed.netloc or parsed.netloc.endswith(":"):
        return False
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        return False
    if parsed.query or parsed.fragment or "?" in entry or "#" in entry:
        return False
    try:
        hostname = parsed.hostname
        _ = parsed.port
    except ValueError:
        return False
    if not hostname:
        return False
    if ".." in parsed.path.split("/") or ".." in unquote(parsed.path).replace("\\", "/").split("/"):
        return False
    return True


def allow_remote_problems(m: Manifest) -> list[str]:
    """Return validation problems for ``[verify] allow_remote`` entries."""
    if not isinstance(m.verify_allow_remote, list):
        return ["verify.allow_remote must be a list of http(s) origin or URL prefixes"]
    problems: list[str] = []
    for entry in m.verify_allow_remote:
        if not _valid_remote_prefix(entry):
            problems.append(
                f"verify.allow_remote entry {entry!r} must be a valid http:// or https:// origin or URL prefix"
            )
    return problems


@dataclass
class Manifest:
    slug: str
    title: str
    description: str = ""
    kind: str = "report"
    form: str = ""
    status: str = "draft"
    created: str = ""
    updated: str = ""

    build_commands: list[str] = field(default_factory=list)
    site: str = "site"
    state_collections: list[str] = field(default_factory=list)
    content_source: str = ""
    content_pages: str = ""
    content_order: list[str] = field(default_factory=list)
    # Opt-in: mark each rendered block with an opaque `data-artoo-src` id and write
    # work/artoo-sourcemap.json, the map an in-page editor reads instead of
    # matching rendered text back to Markdown.
    content_sourcemap: bool = False
    # Opt-out: inject a subtle Provenance Drawer pill into generated HTML reports.
    content_provenance_drawer: bool = True
    data_packs: list[dict] = field(default_factory=list)
    evidence_source: str = ""
    notebook: str = ""

    # Research (flip) roundtrip. `include_private` is the explicit opt-in that
    # lets provenance ingestion pass `--include-private` to flip; without it the
    # projection is policy-filtered exactly as flip ships it. `rendered_uid` and
    # `rendered_updated` are the notebook vintage the site was last rendered
    # from — the join `artoo status` uses to detect a stale render.
    research_include_private: bool = False
    # `publish = false` keeps the notebook projection private: it lands in
    # work/provenance.json, never site/, and no evidence panel is rendered.
    research_publish: bool = True
    rendered_uid: str = ""
    rendered_updated: str = ""

    # [edit]: how `artoo edit` opens the artifact in an in-page editor.
    edit_config: str = ""
    edit_comments: str = ""
    edit_status: str = ""
    edit_live: bool = False

    deploy_target: str = ""
    deploy_config: dict = field(default_factory=dict)

    workers: dict = field(default_factory=dict)
    # Verification policy. `browser` is "auto" (run Chromium checks when
    # Playwright is present), "always" (fail without it) or "never". `allow`
    # names design-lint rules this artifact deliberately breaks. `allow_remote`
    # lists http(s) origins or URL prefixes allowed at runtime (e.g. analytics).
    verify_browser: str = "auto"
    verify_allow: list[str] = field(default_factory=list)
    verify_allow_remote: list[str] = field(default_factory=list)
    # A named set of kit token overrides; "" is the kit default.
    look: str = ""
    libraries: list[dict] = field(default_factory=list)
    vendor: list[dict] = field(default_factory=list)

    # Set on load; not serialized.
    path: Path | None = None

    @property
    def dir(self) -> Path:
        if self.path is None:
            raise ValueError("manifest has no path (not loaded from disk)")
        return self.path.parent

    @property
    def site_dir(self) -> Path:
        return self.dir / self.site

    @property
    def effective_form(self) -> str:
        """Presentation form, inferred for manifests written before forms existed."""
        return self.form or _KIND_FORMS.get(self.kind, "article")

    @property
    def notebook_dir(self) -> Path | None:
        return self.dir / self.notebook if self.notebook else None

    def validate(self) -> list[str]:
        problems = []
        if not self.slug:
            problems.append("artifact.slug is required")
        elif not all(c.isalnum() or c in "-_" for c in self.slug):
            problems.append(f"artifact.slug {self.slug!r} may only contain [a-zA-Z0-9-_]")
        if not self.title:
            problems.append("artifact.title is required")
        if self.kind not in KINDS:
            problems.append(f"artifact.kind {self.kind!r} not one of {', '.join(KINDS)}")
        if self.verify_browser not in VERIFY_BROWSER:
            problems.append(
                f"verify.browser {self.verify_browser!r} not one of {', '.join(VERIFY_BROWSER)}"
            )
        if not all(isinstance(rule, str) for rule in self.verify_allow):
            problems.append("verify.allow must be a list of lint rule names")
        problems.extend(allow_remote_problems(self))
        if self.look and self.look not in LOOKS:
            problems.append(f"artifact.look {self.look!r} not one of {', '.join(LOOKS)}")
        if self.form and self.form not in FORMS:
            problems.append(f"artifact.form {self.form!r} not one of {', '.join(FORMS)}")
        if self.status not in STATUSES:
            problems.append(f"artifact.status {self.status!r} not one of {', '.join(STATUSES)}")
        if ".." in self.site or Path(self.site).is_absolute():
            problems.append("build.site must be a relative path inside the artifact")
        from .state import StateStore
        if not isinstance(self.state_collections, list) or not StateStore.valid(*self.state_collections):
            problems.append("state.collections must be a list of slug names")
        if self.state_collections:
            site = Path(self.site)
            state = Path("state")
            if site == state or site in state.parents or state in site.parents:
                problems.append("state/ must not overlap build.site")
        if self.content_source and Path(self.content_source).is_absolute():
            problems.append("content.source must be relative to the artifact")
        if self.content_pages and Path(self.content_pages).is_absolute():
            problems.append("content.pages must be relative to the artifact")
        if self.content_source and self.content_pages:
            problems.append("[content] may set source or pages, not both")
        if self.content_order and not self.content_pages:
            problems.append("content.order requires content.pages")
        if not all(isinstance(page, str) for page in self.content_order):
            problems.append("content.order entries must be strings")
        else:
            if len(self.content_order) != len(set(self.content_order)):
                problems.append("content.order must not repeat pages")
            if self.content_order and self.content_order[0] != "index.md":
                problems.append("content.order must start with index.md")
            for page in self.content_order:
                if Path(page).name != page or not page.endswith(".md"):
                    problems.append("content.order entries must be top-level .md filenames")
        if self.evidence_source and Path(self.evidence_source).is_absolute():
            problems.append("evidence.source must be relative to the artifact")
        # The notebook binding is a relative path. It may escape the artifact
        # dir with ``..``: the read-direction generator (`generate
        # notebook-report`) renders *from* a canonical flip notebook that lives
        # elsewhere (SPEC §11 — the render is derived, the notebook is the
        # source of truth), so an external, parent-escaping path is legitimate.
        # It must still be relative (never absolute) and never overlap site/.
        if self.notebook and Path(self.notebook).is_absolute():
            problems.append("research.notebook must be a relative path, not absolute")
        if self.notebook:
            site = Path(self.site)
            nb = Path(self.notebook)
            if nb == site or site in nb.parents or nb in site.parents:
                problems.append("research.notebook must not overlap build.site")
        if self.content_sourcemap and not (self.content_source or self.content_pages):
            problems.append("content.sourcemap needs content.source or content.pages to map")
        for key, value in (
            ("edit.config", self.edit_config),
            ("edit.comments", self.edit_comments),
            ("edit.status", self.edit_status),
        ):
            if value and (Path(value).is_absolute() or ".." in Path(value).parts):
                problems.append(f"{key} must be a path inside the artifact")
            elif value and (Path(value) == Path(self.site) or Path(self.site) in Path(value).parents):
                problems.append(f"{key} must not be inside build.site, which can publish")
        for lib in self.libraries:
            if "name" not in lib:
                problems.append("[[libraries]] entry missing name")
        for v in self.vendor:
            for key in ("name", "url", "path"):
                if key not in v:
                    problems.append(f"[[vendor]] entry missing {key}")
        for pack in self.data_packs:
            for key in ("source", "path", "global"):
                if key not in pack:
                    problems.append(f"[[data]] entry missing {key}")
            source = str(pack.get("source", ""))
            dest = str(pack.get("path", ""))
            script = str(pack.get("script", ""))
            global_name = str(pack.get("global", ""))
            if source and Path(source).is_absolute():
                problems.append("[[data]].source must be relative to the artifact")
            for key, value in (("path", dest), ("script", script)):
                if value and (Path(value).is_absolute() or ".." in Path(value).parts):
                    problems.append(f"[[data]].{key} must stay inside build.site")
            if dest and Path(dest).suffix.lower() != ".json":
                problems.append("[[data]].path must name a .json file")
            if script and Path(script).suffix.lower() != ".js":
                problems.append("[[data]].script must name a .js file")
            if global_name and not _JS_GLOBAL.fullmatch(global_name):
                problems.append(f"[[data]].global {global_name!r} is not a JavaScript name")
        return problems

    def save(self, path: Path | None = None) -> Path:
        target = path or self.path
        if target is None:
            raise ValueError("no path to save manifest to")
        if target.is_dir():
            target = target / MANIFEST_NAME
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(dumps(self), encoding="utf-8")
        self.path = target
        return target


def _toml_str(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def _toml_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    return _toml_str(str(value))


def _table(name: str, pairs: list[tuple[str, object]]) -> str:
    lines = [f"[{name}]"]
    for key, value in pairs:
        lines.append(f"{key} = {_toml_value(value)}")
    return "\n".join(lines) + "\n"


def dumps(m: Manifest) -> str:
    """Serialize with stable ordering: scalars before tables, fixed key order."""
    blocks = []

    artifact_pairs: list[tuple[str, object]] = [("slug", m.slug), ("title", m.title)]
    if m.description:
        artifact_pairs.append(("description", m.description))
    artifact_pairs.append(("kind", m.kind))
    if m.form:
        artifact_pairs.append(("form", m.form))
    if m.look:
        artifact_pairs.append(("look", m.look))
    artifact_pairs.append(("status", m.status))
    if m.created:
        artifact_pairs.append(("created", m.created))
    if m.updated:
        artifact_pairs.append(("updated", m.updated))
    blocks.append(_table("artifact", artifact_pairs))

    build_pairs: list[tuple[str, object]] = []
    if m.build_commands:
        build_pairs.append(("commands", m.build_commands))
    if m.site != "site":
        build_pairs.append(("site", m.site))
    if build_pairs:
        blocks.append(_table("build", build_pairs))

    if m.state_collections:
        blocks.append(_table("state", [("collections", m.state_collections)]))

    content_pairs: list[tuple[str, object]] = []
    if m.content_source:
        content_pairs.append(("source", m.content_source))
    if m.content_pages:
        content_pairs.append(("pages", m.content_pages))
    if m.content_order:
        content_pairs.append(("order", m.content_order))
    if m.content_sourcemap:
        content_pairs.append(("sourcemap", True))
    if not m.content_provenance_drawer:
        content_pairs.append(("provenance_drawer", False))
    if content_pairs:
        blocks.append(_table("content", content_pairs))

    if m.evidence_source:
        blocks.append(_table("evidence", [("source", m.evidence_source)]))

    research_pairs: list[tuple[str, object]] = []
    if m.notebook:
        research_pairs.append(("notebook", m.notebook))
    if m.research_include_private:
        research_pairs.append(("include_private", m.research_include_private))
    if not m.research_publish:
        research_pairs.append(("publish", False))
    if m.rendered_uid:
        research_pairs.append(("rendered_uid", m.rendered_uid))
    if m.rendered_updated:
        research_pairs.append(("rendered_updated", m.rendered_updated))
    if research_pairs:
        blocks.append(_table("research", research_pairs))

    edit_pairs: list[tuple[str, object]] = [
        (key, value)
        for key, value in (
            ("config", m.edit_config),
            ("comments", m.edit_comments),
            ("status", m.edit_status),
            ("live", m.edit_live),
        )
        if value
    ]
    if edit_pairs:
        blocks.append(_table("edit", edit_pairs))

    verify_pairs: list[tuple[str, object]] = []
    if m.verify_browser != "auto":
        verify_pairs.append(("browser", m.verify_browser))
    if m.verify_allow:
        verify_pairs.append(("allow", m.verify_allow))
    if m.verify_allow_remote:
        verify_pairs.append(("allow_remote", m.verify_allow_remote))
    if verify_pairs:
        blocks.append(_table("verify", verify_pairs))

    if m.workers:
        blocks.append(_table("workers", sorted(m.workers.items())))

    if m.deploy_target:
        blocks.append(_table("deploy", [("target", m.deploy_target)]))
        if m.deploy_config:
            blocks.append(
                _table(f"deploy.{m.deploy_target}", sorted(m.deploy_config.items()))
            )

    for lib in m.libraries:
        pairs = [(k, lib[k]) for k in ("name", "version", "sha256", "path") if k in lib]
        blocks.append("[[libraries]]\n" + "\n".join(f"{k} = {_toml_value(v)}" for k, v in pairs) + "\n")

    for pack in m.data_packs:
        ordered = ("source", "path", "script", "global")
        pairs = [(k, pack[k]) for k in ordered if k in pack]
        pairs.extend(sorted((k, value) for k, value in pack.items() if k not in ordered))
        blocks.append(
            "[[data]]\n"
            + "\n".join(f"{k} = {_toml_value(value)}" for k, value in pairs)
            + "\n"
        )

    for v in m.vendor:
        pairs = [(k, v[k]) for k in ("name", "url", "sha256", "path") if k in v]
        blocks.append("[[vendor]]\n" + "\n".join(f"{k} = {_toml_value(val)}" for k, val in pairs) + "\n")

    return "\n".join(blocks)


def loads(text: str) -> Manifest:
    data = tomllib.loads(text)
    artifact = data.get("artifact", {})
    build = data.get("build", {})
    content = data.get("content", {})
    research = data.get("research", {})
    evidence = data.get("evidence", {})
    deploy = data.get("deploy", {})
    target = deploy.get("target", "")
    deploy_config = deploy.get(target, {}) if target else {}
    verify = data.get("verify", {})
    raw_allow_remote = verify.get("allow_remote", [])
    verify_allow_remote = (
        list(raw_allow_remote) if isinstance(raw_allow_remote, list) else raw_allow_remote
    )

    return Manifest(
        slug=artifact.get("slug", ""),
        title=artifact.get("title", ""),
        description=artifact.get("description", ""),
        kind=artifact.get("kind", "report"),
        form=artifact.get("form", ""),
        look=artifact.get("look", ""),
        status=artifact.get("status", "draft"),
        created=str(artifact.get("created", "")),
        updated=str(artifact.get("updated", "")),
        build_commands=list(build.get("commands", [])),
        site=build.get("site", "site"),
        state_collections=data.get("state", {}).get("collections", []),
        content_source=content.get("source", ""),
        content_pages=content.get("pages", ""),
        content_order=list(content.get("order", [])),
        content_sourcemap=bool(content.get("sourcemap", False)),
        content_provenance_drawer=bool(content.get("provenance_drawer", True)),
        data_packs=[dict(x) for x in data.get("data", [])],
        evidence_source=evidence.get("source", ""),
        notebook=research.get("notebook", ""),
        research_include_private=bool(research.get("include_private", False)),
        research_publish=bool(research.get("publish", True)),
        rendered_uid=str(research.get("rendered_uid", "")),
        rendered_updated=str(research.get("rendered_updated", "")),
        edit_config=str(data.get("edit", {}).get("config", "")),
        edit_comments=str(data.get("edit", {}).get("comments", "")),
        edit_status=str(data.get("edit", {}).get("status", "")),
        edit_live=bool(data.get("edit", {}).get("live", False)),
        deploy_target=target,
        deploy_config=dict(deploy_config),
        workers=dict(data.get("workers", {})),
        verify_browser=str(verify.get("browser", "auto")),
        verify_allow=list(verify.get("allow", [])),
        verify_allow_remote=verify_allow_remote,
        libraries=[dict(x) for x in data.get("libraries", [])],
        vendor=[dict(x) for x in data.get("vendor", [])],
    )


def load(path: Path) -> Manifest:
    """Load a manifest from an artifact dir or a direct path to artifact.toml."""
    if path.is_dir():
        path = path / MANIFEST_NAME
    if not path.is_file():
        raise FileNotFoundError(f"no {MANIFEST_NAME} at {path}")
    m = loads(path.read_text(encoding="utf-8"))
    m.path = path.resolve()
    return m


def new(
    slug: str,
    title: str,
    kind: str = "report",
    description: str = "",
    form: str = "",
) -> Manifest:
    return Manifest(
        slug=slug,
        title=title,
        description=description,
        kind=kind,
        form=form,
        status="draft",
        created=date.today().isoformat(),
    )
