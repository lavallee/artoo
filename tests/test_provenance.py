"""Provenance ingestion, staleness, and data-JSON validation."""

import json

from artoo import manifest as manifest_mod
from artoo import provenance

from conftest import SAMPLE_PROJECTION


def test_ingest_writes_projection_and_stamps_vintage(notebook_artifact, flip_stub):
    flip_stub.set_export(SAMPLE_PROJECTION)
    result = provenance.ingest(notebook_artifact)
    assert result.status == "written"

    dest = notebook_artifact.site_dir / "data" / "provenance.json"
    assert dest.is_file()
    data = json.loads(dest.read_text())
    assert data["contract"] == "flip-render/1"

    # Offline (file://) global loader written alongside.
    js = (notebook_artifact.site_dir / "data" / "provenance.js").read_text()
    assert "window.__ARTOO_PROVENANCE__" in js

    # Vintage stamped into the manifest and persisted.
    assert result.vintage == {"uid": "nb-abc123", "updated": "2026-07-24"}
    reloaded = manifest_mod.load(notebook_artifact.path)
    assert reloaded.rendered_uid == "nb-abc123"
    assert reloaded.rendered_updated == "2026-07-24"

    assert result.counts["sources"] == 2
    assert result.counts["grades"] == {"A": 1, "B": 1}
    assert result.counts["load_bearing"] == 1


def test_ingest_skips_without_notebook(artifact, flip_stub):
    result = provenance.ingest(artifact)
    assert result.status == "skipped"
    assert "no flip notebook" in result.note


def test_neutral_evidence_projects_without_flip(artifact, monkeypatch, tmp_path):
    monkeypatch.delenv("ARTOO_FLIP_BIN", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))
    source = artifact.dir / "work" / "evidence.json"
    source.write_text(
        json.dumps(
            {
                "contract": "artoo-evidence/1",
                "sources": [{"id": "A1", "title": "Dataset"}],
                "claims": [{"id": "C1", "text": "Supported", "sources": ["A1"]}],
            }
        )
    )
    artifact.evidence_source = "work/evidence.json"
    result = provenance.ingest(artifact)
    assert result.status == "written"
    assert result.counts["sources"] == 1
    assert json.loads(result.path.read_text())["contract"] == "artoo-evidence/1"


def test_neutral_evidence_rejects_unknown_source_reference(artifact):
    source = artifact.dir / "work" / "evidence.json"
    source.write_text(
        json.dumps(
            {
                "contract": "artoo-evidence/1",
                "sources": [],
                "claims": [{"id": "C1", "text": "Unsupported", "sources": ["A9"]}],
            }
        )
    )
    artifact.evidence_source = "work/evidence.json"
    result = provenance.ingest(artifact)
    assert result.status == "error"
    assert "unknown sources" in result.note


def test_ingest_skips_without_flip(notebook_artifact, monkeypatch, tmp_path):
    monkeypatch.delenv("ARTOO_FLIP_BIN", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))
    result = provenance.ingest(notebook_artifact)
    assert result.status == "skipped"
    assert "flip is not installed" in result.note


def test_ingest_error_on_policy_refusal(notebook_artifact, flip_stub):
    flip_stub.refuse_export("notebook visibility is 'internal'")
    result = provenance.ingest(notebook_artifact)
    assert result.status == "error"
    assert "internal" in result.note


def test_include_private_opt_in_reaches_flip(notebook_artifact, flip_stub, monkeypatch):
    # The manifest opt-in must add --include-private to the flip invocation.
    seen = {}
    real = provenance.flip_read.export_json

    def spy(nb_dir, *, include_private=False):
        seen["include_private"] = include_private
        return real(nb_dir, include_private=include_private)

    monkeypatch.setattr(provenance.flip_read, "export_json", spy)
    flip_stub.set_export(SAMPLE_PROJECTION)

    notebook_artifact.research_include_private = True
    notebook_artifact.save()
    provenance.ingest(notebook_artifact)
    assert seen["include_private"] is True


def test_staleness_states(notebook_artifact, flip_stub):
    # No recorded vintage yet.
    assert provenance.staleness(notebook_artifact)["state"] == "never"

    flip_stub.set_export(SAMPLE_PROJECTION)
    provenance.ingest(notebook_artifact)
    assert provenance.staleness(notebook_artifact)["state"] == "fresh"

    # Notebook moves on: bump the live frontmatter `updated`.
    index = notebook_artifact.dir / "notebook" / "index.md"
    index.write_text(index.read_text().replace("2026-07-24", "2026-08-01"), encoding="utf-8")
    assert provenance.staleness(notebook_artifact)["state"] == "stale"


def test_staleness_none_without_notebook(artifact):
    assert provenance.staleness(artifact)["state"] == "none"


def test_staleness_unknown_when_notebook_unreadable(artifact):
    artifact.notebook = "notebook"  # declared but no index.md on disk
    assert provenance.staleness(artifact)["state"] == "unknown"


def test_data_json_problems(artifact):
    data_dir = artifact.site_dir / "data"
    data_dir.mkdir(parents=True)
    (data_dir / "good.json").write_text('{"ok": true}')
    assert provenance.data_json_problems(artifact.site_dir) == []
    (data_dir / "bad.json").write_text("{not json")
    problems = provenance.data_json_problems(artifact.site_dir)
    assert len(problems) == 1
    assert "bad.json" in problems[0]


def test_provenance_drawer_renders_in_article_and_passes_lint(artifact):
    from artoo import build

    result = build.build(artifact)
    assert result.ok, result.problems
    assert result.warnings == []
    page = (artifact.site_dir / "index.html").read_text(encoding="utf-8")
    assert "data-artoo-provenance-drawer" in page
    assert "data-artoo-provenance-drawer-style" in page
    assert "Provenance · built with artoo" in page
    assert artifact.title in page
    assert f"<code>{artifact.slug}</code>" in page
    assert "<code>content.md</code>" in page
    assert "<code>artoo build</code>" in page
    assert "https://lavallee.github.io/artoo/" in page


def test_provenance_drawer_escapes_html_safely(artifact):
    artifact.title = '<script>alert("xss")</script> & "Quotes"'
    artifact.build_commands = ['echo "<b>unsafe</b>"']
    drawer = provenance.render_drawer(
        artifact,
        source_file="content/<unsafe>.md",
        built_at="2026-12-12T18:00:00Z",
        git_rev="<abc123>",
    )
    assert "<script>" not in drawer
    assert "<b>unsafe</b>" not in drawer
    assert "<unsafe>" not in drawer
    assert "<abc123>" not in drawer
    assert "&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt; &amp; &quot;Quotes&quot;" in drawer
    assert "&lt;b&gt;unsafe&lt;/b&gt;" in drawer
    assert "&lt;unsafe&gt;" in drawer
    assert "&lt;abc123&gt;" in drawer


def test_provenance_drawer_respects_manifest_opt_out_and_cli_override(artifact):
    from click.testing import CliRunner

    from artoo import build, cli, manifest as manifest_mod

    # Default manifest serialization stays clean (does not emit provenance_drawer = true).
    assert "provenance_drawer" not in manifest_mod.dumps(artifact)

    # Manifest opt-out round-trips cleanly and omits drawer + style.
    artifact.content_provenance_drawer = False
    artifact.save()
    reloaded = manifest_mod.load(artifact.dir)
    assert reloaded.content_provenance_drawer is False
    result = build.build(reloaded)
    assert result.ok, result.problems
    page = (reloaded.site_dir / "index.html").read_text(encoding="utf-8")
    assert "data-artoo-provenance-drawer" not in page
    assert "data-artoo-provenance-drawer-style" not in page

    runner = CliRunner()
    # CLI --provenance-drawer overrides manifest opt-out.
    cli_on = runner.invoke(
        cli.main, ["build", str(reloaded.dir), "--no-browser", "--provenance-drawer"]
    )
    assert cli_on.exit_code == 0, cli_on.output
    assert "data-artoo-provenance-drawer" in (reloaded.site_dir / "index.html").read_text(
        encoding="utf-8"
    )

    # CLI --no-provenance-drawer overrides default on.
    reloaded.content_provenance_drawer = True
    reloaded.save()
    cli_off = runner.invoke(
        cli.main, ["build", str(reloaded.dir), "--no-browser", "--no-provenance-drawer"]
    )
    assert cli_off.exit_code == 0, cli_off.output
    assert "data-artoo-provenance-drawer" not in (reloaded.site_dir / "index.html").read_text(
        encoding="utf-8"
    )


def test_provenance_drawer_renders_on_collection_pages_with_git_rev(tmp_path):
    import subprocess

    from artoo import build, scaffold

    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)

    guide = scaffold.init_artifact(repo / "guide", title="Ops Guide", kind="reference-guide")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)
    expected_rev = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()

    result = build.build(guide)
    assert result.ok, result.problems
    index_html = (guide.site_dir / "index.html").read_text(encoding="utf-8")
    evidence_html = (guide.site_dir / "evidence.html").read_text(encoding="utf-8")
    assert f"<code>{expected_rev}</code>" in index_html
    assert "<code>content/index.md</code>" in index_html
    assert f"<code>{expected_rev}</code>" in evidence_html
    assert "<code>content/evidence.md</code>" in evidence_html
