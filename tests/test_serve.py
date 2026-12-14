"""`artoo serve` — the live site behind the firewall, and the state store.

These run a real server on a real socket. The state API's whole job is to turn
a reader's configuration into a file on disk, so testing it against a mock
would test the mock; and the firewall guarantee ("a private file is absent,
not merely unlinked") is only true of an actual HTTP fetch.
"""

import json
import threading
import urllib.error
import urllib.request

import pytest

from artoo import serve as serve_mod


@pytest.fixture
def server(artifact):
    """A running server for a scaffolded artifact, on an OS-assigned port."""
    artifact.state_collections = ["presets"]
    httpd, publishable, state_dir = serve_mod.serve(artifact, port=0, quiet=True)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address[:2]
    try:
        yield {
            "url": f"http://{host}:{port}",
            "publishable": publishable,
            "state_dir": state_dir,
            "artifact": artifact,
        }
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def _open_loopback(url_or_req, *, timeout=5):
    """Open a loopback request directly, bypassing HTTP_PROXY/HTTPS_PROXY."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return opener.open(url_or_req, timeout=timeout)


def request(url, method="GET", payload=None):
    if method == "PUT" and isinstance(payload, dict):
        payload = {"expected_revision": None, **payload}
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data:
        req.add_header("Content-Type", "application/json")
    with _open_loopback(req, timeout=5) as res:
        body = res.read()
        return res.status, (json.loads(body) if body else None)


def test_the_site_is_served(server):
    status, _ = 0, None
    with _open_loopback(server["url"] + "/index.html", timeout=5) as res:
        status = res.status
        body = res.read().decode()
    assert status == 200
    assert "<html" in body.lower()


def test_a_withheld_file_is_absent_rather_than_unlinked(server):
    """The server shows what a deploy would show, so an underscore path 404s.

    A page that only works because it reached a private working file has to
    fail here — the alternative is discovering it after publication, when the
    file either shipped or the page broke.
    """
    site = server["artifact"].site_dir
    (site / "_private.json").write_text('{"secret": true}')
    with pytest.raises(urllib.error.HTTPError) as exc:
        _open_loopback(server["url"] + "/_private.json", timeout=5)
    assert exc.value.code == 404


def test_a_withheld_path_that_does_not_exist_answers_the_same_way(server):
    """404 either way, so the refusal is not an oracle for what is hidden."""
    with pytest.raises(urllib.error.HTTPError) as exc:
        _open_loopback(server["url"] + "/_absent.json", timeout=5)
    assert exc.value.code == 404


def test_an_edit_is_served_without_restarting(server):
    """The one command whose job is iteration must not need a restart.

    A staged snapshot would guarantee the firewall by construction and freeze
    the artifact at startup, which is the wrong trade for a working surface.
    """
    site = server["artifact"].site_dir
    (site / "late.txt").write_text("added after the server started")
    with _open_loopback(server["url"] + "/late.txt", timeout=5) as res:
        assert res.read().decode() == "added after the server started"

    (site / "late.txt").write_text("and then changed")
    with _open_loopback(server["url"] + "/late.txt", timeout=5) as res:
        assert res.read().decode() == "and then changed"


def test_nothing_is_cached(server):
    """Live reads only help if the browser asks for the file again."""
    with _open_loopback(server["url"] + "/index.html", timeout=5) as res:
        assert "no-store" in res.headers.get("Cache-Control", "")
    status, _ = request(server["url"] + "/_artoo/state/presets")
    assert status == 200


def test_a_saved_document_becomes_a_file_on_disk(server):
    status, result = request(
        server["url"] + "/_artoo/state/presets/means-heavy",
        method="PUT",
        payload={"document": {"weights": {"income": 0.6, "levy": 0.4}}},
    )
    assert status == 200
    assert result["durable"] is True

    path = server["state_dir"] / "presets" / "means-heavy.json"
    assert path.is_file()
    written = json.loads(path.read_text())
    assert written["document"]["weights"]["income"] == 0.6
    assert written["name"] == "means-heavy"

    # state/ is a sibling of site/, which is what keeps it out of any deploy.
    assert server["state_dir"].parent == server["artifact"].dir
    assert "state" not in {p.parts[0] for p in server["publishable"]}


def test_roundtrip_list_load_and_delete(server):
    base = server["url"] + "/_artoo/state/presets"
    request(base + "/a", method="PUT", payload={"document": [1, 2, 3]})
    request(base + "/b", method="PUT", payload={"document": {"k": "v"}})

    _, listing = request(base)
    assert [e["name"] for e in listing["entries"]] == ["a", "b"]
    assert all(e["updated"].endswith("Z") for e in listing["entries"])

    _, doc = request(base + "/a")
    assert doc["document"] == [1, 2, 3]

    status, _ = request(base + "/a", method="DELETE",
                        payload={"expected_revision": doc["revision"]})
    assert status == 204
    _, listing = request(base)
    assert [e["name"] for e in listing["entries"]] == ["b"]


def test_an_empty_collection_lists_rather_than_errors(server):
    """A page asking for its presets before any exist gets [], not a 404.

    The probe in ArtooStore uses this call to decide whether saves are durable,
    so an empty store has to answer successfully or every first run reports
    itself as browser-only.
    """
    status, listing = request(server["url"] + "/_artoo/state/presets")
    assert status == 200
    assert listing["entries"] == []


@pytest.mark.parametrize("name", ["../escape", "..", "a/b", "", "with space", "x" * 65])
def test_a_document_name_that_is_not_a_slug_is_refused(server, name):
    """The path is built from a validated name, so traversal never reaches disk."""
    from urllib.parse import quote

    url = server["url"] + "/_artoo/state/presets/" + quote(name, safe="")
    with pytest.raises(urllib.error.HTTPError) as exc:
        request(url, method="PUT", payload={"document": {}})
    assert exc.value.code in (400, 404)


def test_a_body_without_a_document_key_is_refused(server):
    with pytest.raises(urllib.error.HTTPError) as exc:
        request(
            server["url"] + "/_artoo/state/presets/x",
            method="PUT",
            payload={"weights": {}},
        )
    assert exc.value.code == 400


def test_loading_a_document_that_was_never_saved_is_a_404(server):
    with pytest.raises(urllib.error.HTTPError) as exc:
        request(server["url"] + "/_artoo/state/presets/never-saved")
    assert exc.value.code == 404


def test_a_save_replaces_rather_than_appends(server):
    base = server["url"] + "/_artoo/state/presets/v"
    _, first = request(base, method="PUT", payload={"document": {"n": 1}})
    request(base, method="PUT", payload={"document": {"n": 2},
                                         "expected_revision": first["revision"]})
    _, doc = request(base)
    assert doc["document"] == {"n": 2}
    files = list((server["state_dir"] / "presets").glob("*.json"))
    assert [f.name for f in files] == ["v.json"], "the atomic write left a temp file behind"


@pytest.mark.parametrize("headers", [
    {"Host": "evil.example"}, {"Origin": "https://evil.example"},
    {"Origin": "null"}, {"Sec-Fetch-Site": "cross-site"},
])
def test_state_rejects_untrusted_request(server, headers):
    req = urllib.request.Request(server["url"] + "/_artoo/state/presets", headers=headers)
    with pytest.raises(urllib.error.HTTPError) as exc:
        _open_loopback(req)
    assert exc.value.code == 403


def test_protocol_and_preconditions(server):
    base = server["url"] + "/_artoo/state/presets"
    _, probe = request(base)
    assert probe["protocol"] == 2
    req = urllib.request.Request(base + "/v", data=b'{"document":{}}', method="PUT",
                                 headers={"Content-Type": "application/json"})
    with pytest.raises(urllib.error.HTTPError) as exc:
        _open_loopback(req)
    assert exc.value.code == 428
    request(base + "/v", method="PUT", payload={"document": {}})
    with pytest.raises(urllib.error.HTTPError) as exc:
        request(base + "/v", method="PUT", payload={"document": {"changed": True}})
    assert exc.value.code == 409


def test_disabled_collection(server):
    with pytest.raises(urllib.error.HTTPError) as exc:
        request(server["url"] + "/_artoo/state/unlisted")
    assert exc.value.code == 403


@pytest.mark.parametrize('method', ['GET', 'HEAD'])
def test_static_symlink_cannot_expose_private_state(server, method):
    secret = server['artifact'].dir / 'secret.json'
    secret.write_text('{"private":true}')
    (server['artifact'].site_dir / 'innocent.json').symlink_to(secret)
    req = urllib.request.Request(server['url'] + '/innocent.json', method=method)
    with pytest.raises(urllib.error.HTTPError) as exc:
        _open_loopback(req)
    assert exc.value.code == 404


@pytest.mark.parametrize('route', ['/', '/folder/'])
def test_directory_index_symlink_cannot_expose_private_state(server, route):
    secret = server['artifact'].dir / 'secret.html'
    secret.write_text('private state')
    folder = server['artifact'].site_dir / route.strip('/')
    folder.mkdir(exist_ok=True)
    index = folder / 'index.html'
    index.unlink(missing_ok=True)
    index.symlink_to(secret)
    with pytest.raises(urllib.error.HTTPError) as exc:
        _open_loopback(server['url'] + route)
    assert exc.value.code == 404


def test_loopback_requests_ignore_proxy_env(server, monkeypatch):
    """Loopback test fetches bypass ambient HTTP(S)_PROXY settings."""
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)

    with _open_loopback(server["url"] + "/index.html") as res:
        assert res.status == 200
        assert "<html" in res.read().decode().lower()

    status, listing = request(server["url"] + "/_artoo/state/presets")
    assert status == 200
    assert listing["entries"] == []
