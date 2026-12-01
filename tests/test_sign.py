"""`artoo sign`: C2PA credentials for publishable outputs.

The planning tests need neither the SDK nor cryptography. The end-to-end tests
skip unless the `c2pa` extra is installed, and keep the test credential in a
temporary ARTOO_C2PA_HOME, never the real one.
"""

import json
import struct
import zipfile
import zlib
from pathlib import Path

import pytest
from click.testing import CliRunner

from artoo import manifest as manifest_mod
from artoo import sign
from artoo.cli import main


def _png(width=2, height=2) -> bytes:
    """A valid, tiny RGB PNG, so no fixture file is needed."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    rows = b"".join(b"\x00" + b"\x80\x40\x20" * width for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"><rect width="4" height="4"/></svg>'


@pytest.fixture
def disclosed(artifact):
    artifact.disclosure_ai = "generated"
    artifact.disclosure_agents = ["Claude Opus 5.5", "codex"]
    artifact.disclosure_human_review = True
    artifact.disclosure_editor = "Lyra Forge desk"
    artifact.disclosure_statement = "Drafted by agents; reviewed by an editor."
    artifact.save()
    site = artifact.site_dir
    (site / "img").mkdir(exist_ok=True)
    (site / "img" / "chart.png").write_bytes(_png())
    (site / "img" / "chart.svg").write_bytes(SVG)
    (site / "_private").mkdir(exist_ok=True)
    (site / "_private" / "draft.png").write_bytes(_png())
    return manifest_mod.load(artifact.dir)


@pytest.fixture
def c2pa_home(tmp_path, monkeypatch):
    home = tmp_path / "c2pa-home"
    monkeypatch.setenv("ARTOO_C2PA_HOME", str(home))
    return home


# --- manifest ---------------------------------------------------------------


def test_disclosure_round_trips(disclosed):
    text = manifest_mod.dumps(disclosed)
    assert "[disclosure]" in text
    again = manifest_mod.loads(text)
    assert again.disclosure_ai == "generated"
    assert again.disclosure_agents == ["Claude Opus 5.5", "codex"]
    assert again.disclosure_human_review is True
    assert again.disclosure_editor == "Lyra Forge desk"
    assert again.disclosure_statement.startswith("Drafted")


def test_manifest_without_disclosure_writes_no_table(artifact):
    assert "[disclosure]" not in manifest_mod.dumps(artifact)


def test_validate_rejects_unknown_ai_value(artifact):
    artifact.disclosure_ai = "mostly"
    assert any("disclosure.ai" in p for p in artifact.validate())


# --- planning ---------------------------------------------------------------


def test_sign_refuses_without_disclosure(artifact):
    result = sign.sign(artifact)
    assert not result.ok
    assert any("[disclosure]" in p for p in result.problems)


def test_ai_involvement_needs_agents(artifact):
    artifact.disclosure_ai = "assisted"
    assert any("disclosure.agents" in p for p in sign.disclosure_problems(artifact))
    artifact.disclosure_ai = "none"
    assert sign.disclosure_problems(artifact) == []


@pytest.mark.parametrize(
    "ai, term",
    [
        ("none", "digitalCreation"),
        ("assisted", "algorithmicallyEnhanced"),
        ("composite", "compositeWithTrainedAlgorithmicMedia"),
        ("generated", "trainedAlgorithmicMedia"),
    ],
)
def test_manifest_definition_maps_ai_to_iptc(disclosed, ai, term):
    disclosed.disclosure_ai = ai
    definition = sign.manifest_definition(disclosed, "img/chart.png", "image/png", test=True)
    actions = definition["assertions"][0]
    assert actions["label"] == "c2pa.actions"
    created = actions["data"]["actions"][0]
    assert created["action"] == "c2pa.created"
    assert created["digitalSourceType"] == "http://cv.iptc.org/newscodes/digitalsourcetype/" + term
    assert created["softwareAgent"] == {"name": "Claude Opus 5.5"}
    disclosure = definition["assertions"][1]
    assert disclosure["label"] == sign.DISCLOSURE_LABEL
    assert disclosure["data"]["agents"] == ["Claude Opus 5.5", "codex"]
    assert disclosure["data"]["test_credential"] is True
    assert definition["format"] == "image/png"


def test_signable_assets_respect_the_firewall(disclosed):
    found = {rel.as_posix(): mime for rel, mime in sign.signable_assets(disclosed)}
    assert found["img/chart.png"] == "image/png"
    assert found["img/chart.svg"] == "image/svg+xml"
    assert not any(path.startswith("_private") for path in found)
    assert "index.html" not in found


def test_into_site_sidecar_collision_is_named(disclosed):
    problems = sign.sidecar_collisions(sign.signable_assets(disclosed))
    assert len(problems) == 1
    assert "img/chart.c2pa" in problems[0]


def test_work_sidecars_keep_the_full_name():
    assert sign.sidecar_rel(Path("img/chart.png"), False) == Path(
        "work/c2pa/sidecars/img/chart.png.c2pa"
    )
    assert sign.sidecar_rel(Path("img/chart.png"), True) == Path("img/chart.c2pa")


def test_into_site_refuses_test_credential(disclosed):
    (disclosed.site_dir / "img" / "chart.svg").unlink()
    result = sign.sign(disclosed, into_site=True)
    assert not result.ok
    assert any("--allow-test-cert" in p for p in result.problems)


def test_bundle_is_deterministic_and_firewalled(disclosed, tmp_path):
    first, second = tmp_path / "a.zip", tmp_path / "b.zip"
    members = sign.build_bundle(disclosed, first)
    sign.build_bundle(disclosed, second)
    assert first.read_bytes() == second.read_bytes()
    assert "index.html" in members
    assert "img/chart.png" in members
    assert not any(name.startswith("_private") for name in members)
    with zipfile.ZipFile(first) as archive:
        assert archive.namelist() == sorted(archive.namelist())


def test_cert_home_honours_override(monkeypatch, tmp_path):
    monkeypatch.setenv("ARTOO_C2PA_HOME", str(tmp_path / "x"))
    assert sign.cert_home() == tmp_path / "x"
    monkeypatch.delenv("ARTOO_C2PA_HOME")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    assert sign.cert_home() == tmp_path / "data" / "artoo-c2pa-test"


def test_cli_help_needs_no_sdk():
    result = CliRunner().invoke(main, ["sign", "--help"])
    assert result.exit_code == 0
    assert "--verify" in result.output


def test_cli_cert_and_key_go_together(disclosed):
    result = CliRunner().invoke(main, ["sign", str(disclosed.dir), "--cert", "x.pem"])
    assert result.exit_code != 0
    assert "--cert and --key" in result.output


def test_verify_without_report_names_the_fix(disclosed):
    with pytest.raises(sign.SignError, match="artoo sign"):
        sign.verify(disclosed)


# --- test credential profile (cryptography only) ----------------------------


def test_test_credential_meets_the_c2pa_profile(c2pa_home):
    x509 = pytest.importorskip("cryptography.x509")
    creds = sign.ensure_test_credentials()
    assert creds.test
    assert (c2pa_home / "test-signer.key").stat().st_mode & 0o077 == 0
    leaf = x509.load_pem_x509_certificate(creds.chain_pem)
    root = x509.load_pem_x509_certificate(creds.root_pem)
    assert leaf.issuer == root.subject != leaf.subject
    assert leaf.extensions.get_extension_for_class(x509.BasicConstraints).value.ca is False
    usage = leaf.extensions.get_extension_for_class(x509.KeyUsage)
    assert usage.critical and usage.value.digital_signature and not usage.value.key_cert_sign
    ekus = {oid.dotted_string for oid in leaf.extensions.get_extension_for_class(
        x509.ExtendedKeyUsage).value}
    assert sign.C2PA_CLAIM_SIGNING_EKU in ekus
    assert "2.5.29.37.0" not in ekus
    leaf.extensions.get_extension_for_class(x509.AuthorityKeyIdentifier)
    # A second call reuses the same credential rather than minting a new one.
    assert sign.ensure_test_credentials().chain_pem == creds.chain_pem


# --- end to end (needs the c2pa extra) --------------------------------------


@pytest.fixture
def sdk():
    pytest.importorskip("cryptography")
    return pytest.importorskip("c2pa")


def test_sign_then_verify(sdk, disclosed, c2pa_home):
    result = sign.sign(disclosed)
    assert result.ok, result.problems
    assert {entry["path"] for entry in result.signed} == {"img/chart.png", "img/chart.svg"}
    assert (disclosed.dir / "work/c2pa/sidecars/img/chart.png.c2pa").is_file()
    assert (disclosed.dir / "work/c2pa/site.zip").is_file()
    # site/ is untouched by the default mode.
    assert (disclosed.site_dir / "img" / "chart.png").read_bytes() == _png()
    report = json.loads((disclosed.dir / "work/c2pa/sign-report.json").read_text())
    assert report["test_credential"] is True
    assert report["disclosure"]["ai_involvement"] == "generated"

    checked = sign.verify(disclosed)
    assert checked.ok, checked.problems
    assert {entry["validation_state"] for entry in checked.checked} <= {"Valid", "Trusted"}


def test_verify_catches_a_changed_asset(sdk, disclosed, c2pa_home):
    assert sign.sign(disclosed).ok
    (disclosed.site_dir / "img" / "chart.png").write_bytes(_png(3, 3))
    checked = sign.verify(disclosed)
    assert not checked.ok
    assert any("img/chart.png" in p for p in checked.problems)
    assert any("site bundle is stale" in p for p in checked.problems)


def test_verify_catches_changed_disclosure(sdk, disclosed, c2pa_home):
    assert sign.sign(disclosed, bundle=False).ok
    disclosed.disclosure_ai = "composite"
    checked = sign.verify(disclosed)
    assert any("[disclosure]" in p for p in checked.problems)


def test_verify_flags_an_unsigned_new_asset(sdk, disclosed, c2pa_home):
    assert sign.sign(disclosed, bundle=False).ok
    (disclosed.site_dir / "img" / "new.png").write_bytes(_png())
    checked = sign.verify(disclosed)
    assert any("img/new.png is publishable but unsigned" in p for p in checked.problems)


def test_into_site_with_allow_test_cert_publishes_spec_named_sidecars(
    sdk, disclosed, c2pa_home
):
    (disclosed.site_dir / "img" / "chart.svg").unlink()
    result = sign.sign(disclosed, into_site=True, allow_test_cert=True)
    assert result.ok, result.problems
    assert (disclosed.site_dir / "img" / "chart.c2pa").is_file()
    assert sign.verify(disclosed).ok
