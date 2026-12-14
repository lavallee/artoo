from pathlib import Path

import pytest

from artoo import manifest as m


def make():
    man = m.new("chart-forms", "Chart forms", kind="reference-guide", description="43 patterns")
    man.build_commands = ["echo hi"]
    man.deploy_target = "github-pages"
    man.deploy_config = {"subpath": "reader", "mode": "docs"}
    man.workers = {"analysis": "codex"}
    man.libraries = [{"name": "artoo-kit", "version": "0.1.0", "sha256": "abc"}]
    man.vendor = [{"name": "mermaid", "url": "https://x/m.js", "sha256": "def", "path": "site/lib/vendor/m.js"}]
    return man


def test_roundtrip():
    man = make()
    man.form = "collection"
    man.content_pages = "content"
    man.content_order = ["index.md", "evidence.md"]
    man.data_packs = [
        {"source": "work/items.json", "path": "data/items.json", "global": "ARTOO_DATA"}
    ]
    man.evidence_source = "work/evidence.json"
    text = m.dumps(man)
    back = m.loads(text)
    assert back.slug == "chart-forms"
    assert back.kind == "reference-guide"
    assert back.form == "collection"
    assert back.content_pages == "content"
    assert back.content_order == ["index.md", "evidence.md"]
    assert back.data_packs[0]["global"] == "ARTOO_DATA"
    assert back.evidence_source == "work/evidence.json"
    assert back.build_commands == ["echo hi"]
    assert back.deploy_target == "github-pages"
    assert back.deploy_config == {"subpath": "reader", "mode": "docs"}
    assert back.workers == {"analysis": "codex"}
    assert back.libraries[0]["name"] == "artoo-kit"
    assert back.vendor[0]["path"] == "site/lib/vendor/m.js"


def test_dumps_stable():
    assert m.dumps(make()) == m.dumps(make())


def test_scalars_before_tables():
    text = m.dumps(make())
    assert text.index("[artifact]") < text.index("[build]") < text.index("[deploy]")


def test_validation_catches_problems():
    man = make()
    man.slug = "bad slug!"
    man.kind = "nonsense"
    man.status = "wat"
    man.site = "../evil"
    problems = man.validate()
    assert len(problems) == 4


def test_notebook_may_not_overlap_site():
    man = make()
    man.notebook = "site/notes"
    assert any("overlap" in p for p in man.validate())


def test_save_and_load(tmp_path: Path):
    man = make()
    saved = man.save(tmp_path)
    assert saved.name == "artifact.toml"
    loaded = m.load(tmp_path)
    assert loaded.title == "Chart forms"
    assert loaded.dir == tmp_path.resolve()


def test_load_missing(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        m.load(tmp_path)


def test_string_escaping():
    man = m.new("x", 'He said "hi"\nback', kind="note")
    assert m.loads(m.dumps(man)).title == 'He said "hi"\nback'


def test_research_roundtrip():
    man = make()
    man.notebook = "notebook"
    man.research_include_private = True
    man.rendered_uid = "nb-abc123"
    man.rendered_updated = "2026-07-24"
    back = m.loads(m.dumps(man))
    assert back.notebook == "notebook"
    assert back.research_include_private is True
    assert back.rendered_uid == "nb-abc123"
    assert back.rendered_updated == "2026-07-24"


def test_research_table_only_when_set():
    man = make()  # no notebook, no research fields
    assert "[research]" not in m.dumps(man)


def test_old_manifests_infer_form_from_kind():
    assert m.loads('[artifact]\nslug="x"\ntitle="X"\nkind="presentation"').effective_form == "deck"
    assert m.loads('[artifact]\nslug="x"\ntitle="X"\nkind="report"').effective_form == "article"


def test_data_destinations_must_stay_inside_site():
    man = make()
    man.data_packs = [
        {"source": "items.json", "path": "../items.json", "global": "bad-name"}
    ]
    problems = man.validate()
    assert any("stay inside" in problem for problem in problems)
    assert any("JavaScript name" in problem for problem in problems)


def test_verify_and_look_round_trip(tmp_path):
    from artoo import manifest

    m = manifest.new("x", "X")
    m.look = "ledger"
    m.verify_browser = "never"
    m.verify_allow = ["raw-color"]
    m.save(tmp_path)
    loaded = manifest.load(tmp_path)
    assert (loaded.look, loaded.verify_browser, loaded.verify_allow) == ("ledger", "never", ["raw-color"])
    assert loaded.validate() == []
    assert "[verify]" in (tmp_path / "artifact.toml").read_text()


def test_verify_and_look_defaults_stay_out_of_the_file(tmp_path):
    from artoo import manifest

    manifest.new("x", "X").save(tmp_path)
    text = (tmp_path / "artifact.toml").read_text()
    assert "[verify]" not in text and "look" not in text


def test_verify_and_look_validate():
    from artoo import manifest

    m = manifest.new("x", "X")
    m.look, m.verify_browser = "neon", "sometimes"
    problems = " ".join(m.validate())
    assert "artifact.look 'neon'" in problems and "verify.browser 'sometimes'" in problems


def test_verify_allow_remote_roundtrip(tmp_path):
    man = m.new("x", "X")
    man.verify_allow_remote = [
        "https://www.googletagmanager.com/",
        "https://cdn.example.com/assets",
    ]
    assert man.validate() == []
    man.save(tmp_path)
    text = (tmp_path / "artifact.toml").read_text(encoding="utf-8")
    assert "[verify]" in text
    assert 'allow_remote = ["https://www.googletagmanager.com/", "https://cdn.example.com/assets"]' in text
    loaded = m.load(tmp_path)
    assert loaded.verify_allow_remote == [
        "https://www.googletagmanager.com/",
        "https://cdn.example.com/assets",
    ]
    assert loaded.validate() == []


@pytest.mark.parametrize(
    "bad_entry",
    [
        "*",
        "http://",
        "https://",
        "javascript:alert(1)",
        "/relative/path",
        "relative/path",
        "",
        "   ",
        "https://example.com/with space",
        "https://*",
        "https://*.example.com",
        "https://example.com/lib/*",
        "https://example.com:notaport",
        "https://example.com:/",
        "https://user:pass@example.com/",
        "https://trusted.com@evil.com/",
        "https://example.com?id=1",
        "https://example.com/a#frag",
        "https://example.com/a/../b",
        "https://example.com/a/%2e%2e/b",
        r"https://example.com/a\b",
        "https://example.com/a%5cb",
        123,
    ],
)
def test_verify_allow_remote_rejects_invalid_entries(bad_entry):
    man = m.new("x", "X")
    man.verify_allow_remote = [bad_entry]
    problems = man.validate()
    assert any("verify.allow_remote" in problem for problem in problems)


def test_verify_allow_remote_rejects_non_list():
    loaded = m.loads(
        '[artifact]\nslug = "x"\ntitle = "X"\n\n[verify]\nallow_remote = "https://example.com"\n'
    )
    problems = loaded.validate()
    assert any("verify.allow_remote must be a list" in problem for problem in problems)


def test_reference_manifest_toml_example_parses():
    import re
    import tomllib

    ref_path = Path(__file__).resolve().parent.parent / "src" / "artoo" / "reference" / "manifest.md"
    text = ref_path.read_text(encoding="utf-8")
    blocks = re.findall(r"```toml\n(.*?)```", text, flags=re.S)
    assert blocks, "expected at least one toml block in src/artoo/reference/manifest.md"
    for block in blocks:
        parsed = tomllib.loads(block)
        assert "artifact" in parsed
        assert "verify" in parsed
        assert parsed["verify"]["allow_remote"] == ["https://www.googletagmanager.com/"]
