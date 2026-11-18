from pathlib import Path

from artoo import firewall


def test_is_publishable():
    assert firewall.is_publishable(Path("index.html"))
    assert firewall.is_publishable(Path("lib/kit/tokens.css"))
    assert firewall.is_publishable(Path(".nojekyll"))
    assert not firewall.is_publishable(Path("_drafts/x.html"))
    assert not firewall.is_publishable(Path("a/_private/x.html"))
    assert not firewall.is_publishable(Path(".somm/calls.db"))
    assert not firewall.is_publishable(Path("notebook.md"))
    assert not firewall.is_publishable(Path("deep/notes.md"))
    assert not firewall.is_publishable(Path("artifact.toml"))


def test_stage_copies_only_publishable(artifact):
    site = artifact.site_dir
    (site / "_working").mkdir()
    (site / "_working" / "secret.html").write_text("x")
    (site / "notes.md").write_text("private")
    (site / "data.json").write_text("{}")

    dest = artifact.dir / "staged"
    staged = firewall.stage(artifact, dest)
    names = {str(p) for p in staged}
    assert "index.html" in names
    assert "data.json" in names
    assert not any("secret" in n or "notes.md" in n for n in names)
    assert (dest / "data.json").exists()
    assert not (dest / "_working").exists()


def test_check_flags_missing_index(artifact):
    (artifact.site_dir / "index.html").unlink()
    assert any("index.html" in p for p in firewall.check(artifact))


def test_check_flags_notebook_inside_site(artifact):
    nb = artifact.site_dir / "nb"
    nb.mkdir()
    artifact.notebook = "site/nb"
    assert any("would ship" in p for p in firewall.check(artifact))


def test_withheld_lists_denied_files(artifact):
    (artifact.site_dir / "notes.md").write_text("x")
    held = firewall.withheld(artifact.site_dir)
    assert Path("notes.md") in held


def test_cloudflare_deployment_controls_are_explicit_and_root_only(artifact):
    site = artifact.site_dir
    (site / "nested").mkdir()
    for name in ("_redirects", "_headers"):
        (site / name).write_text("control")
        (site / "nested" / name).write_text("private")
    (site / "_extra").write_text("private")
    dest = artifact.dir / "stage"
    artifact.deploy_target = "command"
    assert Path("_headers") not in firewall.stage_deployment(artifact, dest)
    artifact.deploy_config["cloudflare_pages_controls"] = True
    staged = firewall.stage_deployment(artifact, dest)
    assert {p.as_posix() for p in staged if "_" in p.name} == {"_headers", "_redirects"}
    assert (dest / "_headers").read_text() == "control"
    for name in ("_extra", "nested/_headers", "nested/_redirects"):
        assert not (dest / name).exists()
    artifact.deploy_target = "rsync"
    assert Path("_headers") not in firewall.stage_deployment(artifact, dest)


def test_cloudflare_deployment_requires_regular_controls(artifact):
    import pytest

    site = artifact.site_dir
    dest = artifact.dir / "stage"
    artifact.deploy_target = "command"
    artifact.deploy_config["cloudflare_pages_controls"] = True
    (site / "_headers").write_text("control")
    with pytest.raises(ValueError, match="_redirects"):
        firewall.stage_deployment(artifact, dest)
    (site / "_redirects").symlink_to(site / "index.html")
    with pytest.raises(ValueError, match="_redirects"):
        firewall.stage_deployment(artifact, dest)
