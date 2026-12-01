"""C2PA Content Credentials for an artifact's publishable outputs (opt-in spike).

HTML is not a C2PA asset type, so an artifact is credentialed in two layers:

1. **Per asset.** Every publishable file in a format C2PA can bind (images,
   SVG, PDF, audio, video) gets a signed manifest. The default writes it as a
   detached ``.c2pa`` sidecar under ``work/c2pa/sidecars/`` so site/ stays
   byte-identical to what ``artoo build`` produced and nothing publishes by
   accident. ``into_site`` writes the sidecar beside the asset under the name the
   spec tells validators to look for (same path, ``.c2pa`` extension, C2PA 2.3
   §15.5.3.1), which makes it publish with the site.
2. **The whole site.** The publishable tree (exactly what the firewall would
   stage) is packed into a deterministic ZIP and signed with an embedded
   manifest. For ZIP the SDK binds with a collection data hash over every member
   (C2PA 2.3 §18.8), so the bundle is a verifiable record of every HTML, CSS and
   JS byte that shipped, even though those files cannot carry credentials
   themselves.

Every manifest carries a ``c2pa.actions`` ``c2pa.created`` action whose IPTC
``digitalSourceType`` comes from ``[disclosure].ai`` in artifact.toml, plus an
artoo disclosure assertion with the agents, human review and editor named
there.

The signing key is a locally generated **test** credential unless a real
certificate is passed. Test credentials live outside every repository, under
``$ARTOO_C2PA_HOME`` or ``$XDG_DATA_HOME/artoo-c2pa-test`` (default
``~/.local/share/artoo-c2pa-test``). Validators will report them as untrusted;
that is correct and is why ``into_site`` refuses a test credential unless the
caller insists.

``c2pa-python`` and ``cryptography`` are soft imports (``pip install
'artoo-artifacts[c2pa]'``): everything that only plans, packs or validates the
manifest works without them.
"""

from __future__ import annotations

import hashlib
import json
import os
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath

from . import __version__, firewall
from .manifest import AI_INVOLVEMENT, Manifest

# Formats the C2PA SDK can bind a manifest to (c2pa-rs docs/supported-formats.md,
# read-only camera raw formats left out). Keyed by suffix; the value is the MIME
# type handed to the SDK.
SIGNABLE = {
    ".avif": "image/avif",
    ".gif": "image/gif",
    ".heic": "image/heic",
    ".heif": "image/heif",
    ".jpeg": "image/jpeg",
    ".jpg": "image/jpeg",
    ".jxl": "image/jxl",
    ".m4a": "audio/mp4",
    ".mov": "video/quicktime",
    ".mp3": "audio/mpeg",
    ".mp4": "video/mp4",
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".wav": "audio/wav",
    ".webp": "image/webp",
}

# The SDK's ZIP handler registers "zip" and "application/x-zip" (c2pa-rs
# sdk/src/asset_handlers/zip_io.rs); plain "application/zip" is not among them.
ZIP_FORMAT = "application/x-zip"

_IPTC = "http://cv.iptc.org/newscodes/digitalsourcetype/"
# [disclosure].ai → IPTC digital source type (C2PA 2.3 §18.15.4.5).
DIGITAL_SOURCE_TYPES = {
    "none": _IPTC + "digitalCreation",
    "assisted": _IPTC + "algorithmicallyEnhanced",
    "composite": _IPTC + "compositeWithTrainedAlgorithmicMedia",
    "generated": _IPTC + "trainedAlgorithmicMedia",
}
assert set(DIGITAL_SOURCE_TYPES) == set(AI_INVOLVEMENT)

# Entity-specific assertion labels use the owner's reverse domain (C2PA 2.3 §6.2.1).
DISCLOSURE_LABEL = "io.github.lavallee.artoo.disclosure"
DISCLOSURE_SCHEMA = "artoo-disclosure/1"
REPORT_SCHEMA = "artoo-c2pa-report/1"

# c2pa-kp-claimSigning (C2PA 2.3 §14.5). emailProtection rides along because
# older validators required it (same section).
C2PA_CLAIM_SIGNING_EKU = "1.3.6.1.4.1.62558.2.1"

OUT_DIR = Path("work") / "c2pa"
SIDECAR_DIR = OUT_DIR / "sidecars"
BUNDLE_NAME = "site.zip"
REPORT_NAME = "sign-report.json"
TEST_CERT_DAYS = 90

# Fixed ZIP member timestamp: the earliest DOS date, so the same site always
# packs to the same bytes.
_ZIP_EPOCH = (1980, 1, 1, 0, 0, 0)

_INSTALL_HINT = "install the extra: pip install 'artoo-artifacts[c2pa]' (or uv sync --extra c2pa)"


class SignError(Exception):
    """A refusal that names the fix."""


def available() -> bool:
    """Is the C2PA SDK importable?"""
    try:
        import c2pa  # noqa: F401
    except ImportError:
        return False
    return True


def _sdk():
    try:
        import c2pa
    except ImportError as exc:
        raise SignError(f"c2pa-python is not installed; {_INSTALL_HINT}") from exc
    return c2pa


# --- credentials -----------------------------------------------------------


def cert_home() -> Path:
    """Where the local test credential lives: never inside a repository."""
    override = os.environ.get("ARTOO_C2PA_HOME")
    if override:
        return Path(override).expanduser()
    data = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(data) / "artoo-c2pa-test"


@dataclass
class Credentials:
    chain_pem: bytes  # signer certificate, then any intermediates; not the root
    key_pem: bytes
    root_pem: bytes = b""  # the anchor a verifier needs; only known for test credentials
    test: bool = True
    source: str = ""

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.chain_pem).hexdigest()


def _write_private(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)


def _leaf_expired(pem: bytes) -> bool:
    from cryptography import x509

    cert = x509.load_pem_x509_certificate(pem)
    return cert.not_valid_after_utc <= datetime.now(timezone.utc) + timedelta(days=1)


def ensure_test_credentials(home: Path | None = None, days: int = TEST_CERT_DAYS) -> Credentials:
    """Load the local test root + signer, generating them on first use or expiry.

    The profile follows C2PA 2.3 §14.5.1: an ES256 end-entity signer with
    ``cA`` false, a critical key usage asserting only digitalSignature, a
    non-empty EKU without anyExtendedKeyUsage, and an Authority Key Identifier,
    issued by a separate local root. A self-signed leaf would fail the profile.
    """
    home = home or cert_home()
    files = {name: home / f"{name}.pem" for name in ("test-root", "test-signer")}
    key_path = home / "test-signer.key"
    if all(p.is_file() for p in (*files.values(), key_path)):
        chain = files["test-signer"].read_bytes()
        try:
            expired = _leaf_expired(chain)
        except ImportError as exc:
            raise SignError(f"cryptography is not installed; {_INSTALL_HINT}") from exc
        if not expired:
            return Credentials(
                chain_pem=chain,
                key_pem=key_path.read_bytes(),
                root_pem=files["test-root"].read_bytes(),
                test=True,
                source=str(home),
            )
    _generate_test_credentials(home, days)
    return ensure_test_credentials(home, days)


def _generate_test_credentials(home: Path, days: int) -> None:
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID, ObjectIdentifier
    except ImportError as exc:
        raise SignError(f"cryptography is not installed; {_INSTALL_HINT}") from exc

    home.mkdir(parents=True, exist_ok=True)
    os.chmod(home, 0o700)
    now = datetime.now(timezone.utc)
    start = now - timedelta(minutes=5)

    def name(common: str) -> x509.Name:
        return x509.Name(
            [
                x509.NameAttribute(NameOID.COMMON_NAME, common),
                x509.NameAttribute(NameOID.ORGANIZATION_NAME, "artoo local TEST credential"),
            ]
        )

    def no_usage(**on) -> x509.KeyUsage:
        flags = dict(
            digital_signature=False, content_commitment=False, key_encipherment=False,
            data_encipherment=False, key_agreement=False, key_cert_sign=False,
            crl_sign=False, encipher_only=False, decipher_only=False,
        )
        flags.update(on)
        return x509.KeyUsage(**flags)

    root_key = ec.generate_private_key(ec.SECP256R1())
    root_name = name("artoo C2PA TEST root - not for publication")
    root_ski = x509.SubjectKeyIdentifier.from_public_key(root_key.public_key())
    root = (
        x509.CertificateBuilder()
        .subject_name(root_name)
        .issuer_name(root_name)
        .public_key(root_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(start)
        .not_valid_after(now + timedelta(days=days * 4))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(no_usage(key_cert_sign=True, crl_sign=True), critical=True)
        .add_extension(root_ski, critical=False)
        .sign(root_key, hashes.SHA256())
    )

    leaf_key = ec.generate_private_key(ec.SECP256R1())
    leaf = (
        x509.CertificateBuilder()
        .subject_name(name("artoo C2PA TEST signer - not for publication"))
        .issuer_name(root_name)
        .public_key(leaf_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(start)
        .not_valid_after(now + timedelta(days=days))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(no_usage(digital_signature=True), critical=True)
        .add_extension(
            x509.ExtendedKeyUsage(
                [ObjectIdentifier(C2PA_CLAIM_SIGNING_EKU), ExtendedKeyUsageOID.EMAIL_PROTECTION]
            ),
            critical=False,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(leaf_key.public_key()), critical=False
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(root_ski),
            critical=False,
        )
        .sign(root_key, hashes.SHA256())
    )

    pem = serialization.Encoding.PEM
    pkcs8 = serialization.PrivateFormat.PKCS8
    plain = serialization.NoEncryption()
    (home / "test-root.pem").write_bytes(root.public_bytes(pem))
    (home / "test-signer.pem").write_bytes(leaf.public_bytes(pem))
    _write_private(home / "test-root.key", root_key.private_bytes(pem, pkcs8, plain))
    _write_private(home / "test-signer.key", leaf_key.private_bytes(pem, pkcs8, plain))
    (home / "README.txt").write_text(
        "Local TEST credential for `artoo sign`. Generated "
        f"{now.date().isoformat()}, signer valid {days} days.\n"
        "Validators report it as untrusted. Never publish content signed with it as\n"
        "the publisher's credential, and never copy these keys into a repository.\n",
        encoding="utf-8",
    )


def load_credentials(cert: Path, key: Path) -> Credentials:
    """A real signer: a PEM chain (signer first, no root) and its private key."""
    for label, path in (("--cert", cert), ("--key", key)):
        if not path.is_file():
            raise SignError(f"{label} {path} does not exist")
    return Credentials(
        chain_pem=cert.read_bytes(), key_pem=key.read_bytes(), test=False, source=str(cert)
    )


# --- planning (no SDK needed) ----------------------------------------------


def disclosure_problems(m: Manifest) -> list[str]:
    """What stops `artoo sign` before it touches a key."""
    problems = []
    if not m.disclosure_ai:
        problems.append(
            "artifact.toml has no [disclosure] ai = …; declare how much a model made "
            f"({' | '.join(AI_INVOLVEMENT)}) before signing — the credential states it"
        )
    elif m.disclosure_ai not in AI_INVOLVEMENT:
        problems.append(
            f"disclosure.ai {m.disclosure_ai!r} not one of {', '.join(AI_INVOLVEMENT)}"
        )
    if m.disclosure_ai in ("assisted", "composite", "generated") and not m.disclosure_agents:
        problems.append(
            "disclosure.agents is empty; name the model(s) or agent(s) involved, "
            'e.g. agents = ["Claude Opus 5.5"]'
        )
    return problems


def disclosure_data(m: Manifest, test: bool) -> dict:
    """The artoo disclosure assertion, derived only from artifact.toml."""
    return {
        "schema": DISCLOSURE_SCHEMA,
        "artifact": m.slug,
        "ai_involvement": m.disclosure_ai,
        "digital_source_type": DIGITAL_SOURCE_TYPES.get(m.disclosure_ai, ""),
        "agents": list(m.disclosure_agents),
        "human_review": bool(m.disclosure_human_review),
        "editor": m.disclosure_editor,
        "statement": m.disclosure_statement,
        "test_credential": bool(test),
    }


def manifest_definition(m: Manifest, title: str, mime: str, test: bool) -> dict:
    """The manifest JSON the SDK's Builder takes for one asset or the bundle."""
    action: dict = {
        "action": "c2pa.created",
        "digitalSourceType": DIGITAL_SOURCE_TYPES[m.disclosure_ai],
    }
    if m.disclosure_agents:
        # v2 actions take a generator-info map; a list of several agents would
        # need softwareAgents + indices, which the disclosure assertion covers.
        action["softwareAgent"] = {"name": m.disclosure_agents[0]}
    return {
        "claim_generator_info": [{"name": "artoo", "version": __version__}],
        "title": title,
        "format": mime,
        "assertions": [
            {"label": "c2pa.actions", "data": {"actions": [action]}},
            {"label": DISCLOSURE_LABEL, "data": disclosure_data(m, test)},
        ],
    }


def signable_assets(m: Manifest) -> list[tuple[Path, str]]:
    """(site-relative path, MIME) for every publishable file C2PA can bind."""
    found = []
    for rel in firewall.iter_publishable(m.site_dir):
        mime = SIGNABLE.get(rel.suffix.lower())
        if mime:
            found.append((rel, mime))
    return found


def sidecar_rel(rel: Path, into_site: bool) -> Path:
    """Where an asset's sidecar goes, relative to the artifact dir.

    In site/ the spec's lookup name is used (``chart.png`` → ``chart.c2pa``).
    Under work/ the full name is kept (``chart.png.c2pa``) so two assets that
    differ only by extension never collide.
    """
    if into_site:
        return rel.with_suffix(".c2pa")
    return SIDECAR_DIR / rel.parent / f"{rel.name}.c2pa"


def sidecar_collisions(assets: list[tuple[Path, str]]) -> list[str]:
    """Assets that would share one spec-named sidecar in site/."""
    seen: dict[Path, Path] = {}
    problems = []
    for rel, _ in assets:
        target = rel.with_suffix(".c2pa")
        if target in seen:
            problems.append(
                f"{seen[target]} and {rel} would share the sidecar {target}; rename one, "
                "or sign without --into-site"
            )
        else:
            seen[target] = rel
    return problems


def build_bundle(m: Manifest, dest: Path) -> list[str]:
    """Pack exactly what the firewall would publish into a deterministic ZIP.

    Sorted members, a fixed timestamp and fixed permissions: the same site packs
    to the same bytes, so a re-sign after no change is visibly a no-op.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    members = []
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for rel in firewall.iter_publishable(m.site_dir):
            name = PurePosixPath(*rel.parts).as_posix()
            info = zipfile.ZipInfo(name, date_time=_ZIP_EPOCH)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            info.create_system = 3
            archive.writestr(info, (m.site_dir / rel).read_bytes())
            members.append(name)
    return members


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --- signing ---------------------------------------------------------------


@dataclass
class SignResult:
    ok: bool = True
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    signed: list[dict] = field(default_factory=list)
    bundle: str = ""
    report: str = ""
    test_credential: bool = True


def _signer(c2pa, creds: Credentials, tsa_url: str):
    info = c2pa.C2paSignerInfo(
        alg=c2pa.C2paSigningAlg.ES256,
        sign_cert=creds.chain_pem,
        private_key=creds.key_pem,
        ta_url=tsa_url or None,
    )
    return c2pa.Signer.from_info(info)


def _sign_context(c2pa):
    # Thumbnails would put a rendered copy of every image inside its manifest.
    return c2pa.Context.from_dict({"builder": {"thumbnail": {"enabled": False}}})


def sign(
    m: Manifest,
    creds: Credentials | None = None,
    *,
    into_site: bool = False,
    bundle: bool = True,
    tsa_url: str = "",
    allow_test_cert: bool = False,
) -> SignResult:
    """Sign every C2PA-capable publishable asset and, by default, the site bundle."""
    result = SignResult()
    result.problems.extend(disclosure_problems(m))
    problems = firewall.check(m)
    result.problems.extend(problems)
    assets = signable_assets(m) if m.site_dir.is_dir() else []
    if into_site:
        result.problems.extend(sidecar_collisions(assets))
        if (creds is None or creds.test) and not allow_test_cert:
            result.problems.append(
                "--into-site with the local TEST credential would publish credentials no "
                "validator trusts; pass --cert/--key for a real certificate, or "
                "--allow-test-cert for a throwaway preview"
            )
    if result.problems:
        result.ok = False
        return result

    c2pa = _sdk()
    creds = creds or ensure_test_credentials()
    result.test_credential = creds.test
    out_dir = m.dir / OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    with _sign_context(c2pa) as ctx:
        for rel, mime in assets:
            target_rel = sidecar_rel(rel, into_site)
            target = (m.site_dir if into_site else m.dir) / target_rel
            target.parent.mkdir(parents=True, exist_ok=True)
            definition = manifest_definition(m, rel.as_posix(), mime, creds.test)
            try:
                with _signer(c2pa, creds, tsa_url) as signer:
                    with c2pa.Builder(definition, ctx) as builder:
                        builder.set_no_embed()
                        with open(m.site_dir / rel, "rb") as source:
                            manifest_bytes = builder.sign(signer, mime, source)
            except Exception as exc:  # the SDK raises C2paError subclasses
                result.problems.append(f"{rel}: signing failed — {exc}")
                continue
            target.write_bytes(manifest_bytes)
            result.signed.append(
                {
                    "path": rel.as_posix(),
                    "mime": mime,
                    "sha256": _sha256(m.site_dir / rel),
                    "sidecar": (
                        (Path(m.site) / target_rel) if into_site else target_rel
                    ).as_posix(),
                }
            )

        if into_site:
            expected = {Path(s["sidecar"]).relative_to(m.site) for s in result.signed}
            for rel in firewall.iter_publishable(m.site_dir):
                if rel.suffix == ".c2pa" and rel not in expected:
                    result.warnings.append(
                        f"{rel} is a sidecar for no current asset; delete it before deploying"
                    )

        bundle_info: dict = {}
        if bundle:
            unsigned = out_dir / "site.unsigned.zip"
            signed_path = out_dir / BUNDLE_NAME
            members = build_bundle(m, unsigned)
            definition = manifest_definition(m, f"{m.slug} (site bundle)", ZIP_FORMAT, creds.test)
            try:
                with _signer(c2pa, creds, tsa_url) as signer:
                    with c2pa.Builder(definition, ctx) as builder:
                        with open(unsigned, "rb") as source, open(signed_path, "w+b") as dest:
                            builder.sign(signer, ZIP_FORMAT, source, dest)
                bundle_info = {
                    "path": (OUT_DIR / BUNDLE_NAME).as_posix(),
                    "members": members,
                    "sha256": _sha256(signed_path),
                }
                result.bundle = bundle_info["path"]
            except Exception as exc:
                signed_path.unlink(missing_ok=True)
                result.problems.append(
                    f"site bundle: signing failed — {exc}. This SDK build may lack the ZIP "
                    "handler; rerun with --no-bundle to sign assets only"
                )
            finally:
                unsigned.unlink(missing_ok=True)

    report = {
        "schema": REPORT_SCHEMA,
        "artifact": m.slug,
        "signed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "artoo": __version__,
        "sdk": getattr(c2pa, "sdk_version", lambda: "")(),
        "test_credential": creds.test,
        "credential_source": creds.source,
        "certificate_sha256": creds.fingerprint,
        "timestamp_authority": tsa_url,
        "sidecars_in_site": into_site,
        "disclosure": disclosure_data(m, creds.test),
        "assets": result.signed,
        "bundle": bundle_info,
    }
    report_path = out_dir / REPORT_NAME
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    result.report = (OUT_DIR / REPORT_NAME).as_posix()
    if not assets:
        result.warnings.append(
            "no publishable file is a C2PA-capable format; only the site bundle carries "
            "a credential"
        )
    if creds.test:
        result.warnings.append(
            "signed with the local TEST credential: validators will call it untrusted"
        )
    if not tsa_url:
        result.warnings.append(
            "no time-stamp authority (--tsa): the signature is valid only while the "
            "certificate is"
        )
    result.ok = not result.problems
    return result


# --- verification ----------------------------------------------------------


@dataclass
class VerifyResult:
    ok: bool = True
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checked: list[dict] = field(default_factory=list)


def load_report(m: Manifest) -> dict:
    path = m.dir / OUT_DIR / REPORT_NAME
    if not path.is_file():
        raise SignError(f"no {OUT_DIR / REPORT_NAME}; run `artoo sign` first")
    return json.loads(path.read_text(encoding="utf-8"))


def _failure_codes(store: dict) -> list[str]:
    results = store.get("validation_results") or {}
    active = results.get("activeManifest") or {}
    codes = [str(item.get("code", "")) for item in active.get("failure", [])]
    codes += [str(item.get("code", "")) for item in store.get("validation_status") or []]
    return [code for code in codes if code]


def _active(store: dict) -> dict:
    return (store.get("manifests") or {}).get(store.get("active_manifest", ""), {})


def _assertion(manifest: dict, label: str) -> dict | None:
    for item in manifest.get("assertions", []):
        if item.get("label") == label:
            return item.get("data")
    return None


def _check_store(store: dict, where: str, m: Manifest, report: dict, result: VerifyResult):
    state = store.get("validation_state", "")
    entry = {"path": where, "validation_state": state}
    result.checked.append(entry)
    if state not in ("Valid", "Trusted"):
        codes = ", ".join(_failure_codes(store)) or "no failure code reported"
        result.problems.append(f"{where}: credential does not validate ({state}): {codes}")
        return
    disclosure = _assertion(_active(store), DISCLOSURE_LABEL)
    expected = disclosure_data(m, bool(report.get("test_credential", True)))
    if disclosure is None:
        result.problems.append(f"{where}: manifest has no {DISCLOSURE_LABEL} assertion")
    elif disclosure != expected:
        result.problems.append(
            f"{where}: [disclosure] in artifact.toml changed since signing; run `artoo sign`"
        )


def verify(m: Manifest) -> VerifyResult:
    """Validate every recorded credential against the site as it is now."""
    result = VerifyResult()
    report = load_report(m)
    c2pa = _sdk()
    settings: dict = {"verify": {"remote_manifest_fetch": False}}
    if report.get("test_credential"):
        try:
            root = ensure_test_credentials().root_pem
        except SignError as exc:
            raise SignError(f"cannot load the test root to verify against: {exc}") from exc
        # user_anchors adds to the SDK's anchors rather than replacing them.
        settings["trust"] = {"user_anchors": root.decode("ascii")}
        result.warnings.append(
            "trusting the local TEST root for this check; public validators will not"
        )

    current = {rel.as_posix(): mime for rel, mime in signable_assets(m)}
    recorded = {entry["path"]: entry for entry in report.get("assets", [])}
    for path in sorted(set(current) - set(recorded)):
        result.problems.append(f"{path} is publishable but unsigned; run `artoo sign`")

    with c2pa.Context.from_dict(settings) as ctx:
        for path, entry in sorted(recorded.items()):
            asset = m.site_dir / path
            sidecar = m.dir / entry["sidecar"]
            if not asset.is_file():
                result.problems.append(f"{path} was signed but is no longer in the site")
                continue
            if not sidecar.is_file():
                result.problems.append(f"{path}: sidecar {entry['sidecar']} is missing")
                continue
            try:
                with open(asset, "rb") as stream:
                    with c2pa.Reader(entry["mime"], stream, sidecar.read_bytes(), context=ctx) as r:
                        store = json.loads(r.json())
            except Exception as exc:
                result.problems.append(f"{path}: could not read the credential — {exc}")
                continue
            _check_store(store, path, m, report, result)

        bundle = report.get("bundle") or {}
        if bundle:
            signed = m.dir / bundle["path"]
            if not signed.is_file():
                result.problems.append(f"site bundle {bundle['path']} is missing")
            else:
                try:
                    with open(signed, "rb") as stream:
                        with c2pa.Reader(ZIP_FORMAT, stream, context=ctx) as r:
                            store = json.loads(r.json())
                    _check_store(store, bundle["path"], m, report, result)
                except Exception as exc:
                    result.problems.append(f"site bundle: could not read the credential — {exc}")
                result.problems.extend(_bundle_drift(m, signed))

    if report.get("test_credential"):
        result.warnings.append("the credential is a local TEST certificate")
    result.ok = not result.problems
    return result


def _bundle_drift(m: Manifest, signed: Path) -> list[str]:
    """Does the signed bundle still hold exactly what site/ would publish now?"""
    problems = []
    with zipfile.ZipFile(signed) as archive:
        packed = {
            name: archive.read(name)
            for name in archive.namelist()
            if not name.startswith("META-INF/content_credential")
        }
    live = {
        PurePosixPath(*rel.parts).as_posix(): (m.site_dir / rel).read_bytes()
        for rel in firewall.iter_publishable(m.site_dir)
    }
    for name in sorted(set(live) - set(packed)):
        problems.append(f"site bundle: {name} is publishable now but was not signed")
    for name in sorted(set(packed) - set(live)):
        problems.append(f"site bundle: {name} was signed but is no longer published")
    for name in sorted(set(packed) & set(live)):
        if packed[name] != live[name]:
            problems.append(f"site bundle: {name} changed since signing")
    if problems:
        problems.append("site bundle is stale; run `artoo sign` after the last build")
    return problems


def summary(result: SignResult | VerifyResult) -> dict:
    """JSON-ready view for --json."""
    data = {"ok": result.ok, "problems": result.problems, "warnings": result.warnings}
    if isinstance(result, SignResult):
        data.update(
            signed=result.signed,
            bundle=result.bundle,
            report=result.report,
            test_credential=result.test_credential,
        )
    else:
        data["checked"] = result.checked
    return data


__all__ = [
    "Credentials",
    "SignError",
    "available",
    "build_bundle",
    "cert_home",
    "disclosure_problems",
    "ensure_test_credentials",
    "load_credentials",
    "manifest_definition",
    "sign",
    "signable_assets",
    "summary",
    "verify",
]
