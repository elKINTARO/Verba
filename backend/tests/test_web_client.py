import pytest
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient

from app.api.web import mount_web_client


@pytest.fixture
def dist(tmp_path):
    (tmp_path / "index.html").write_text("<!doctype html><title>Verba</title>")
    assets = tmp_path / "_expo"
    assets.mkdir()
    (assets / "app.js").write_text("console.log('bundle')")
    return tmp_path


@pytest.fixture
def client(dist):
    app = FastAPI()

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get("/api/users/me")
    async def me():
        return {"id": "u1"}

    mount_web_client(app, str(dist))
    return TestClient(app)


def test_the_api_still_owns_its_routes(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/users/me").json() == {"id": "u1"}


def test_the_root_serves_the_app_shell(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "<title>Verba</title>" in response.text


def test_static_assets_are_served_as_themselves(client):
    response = client.get("/_expo/app.js")
    assert response.status_code == 200
    assert "bundle" in response.text


def test_a_client_side_deep_link_returns_the_shell(client):
    response = client.get("/chat/2b4f1d6e-0000-4000-8000-000000000000")
    assert response.status_code == 200
    assert "<title>Verba</title>" in response.text


def test_a_missing_build_is_reported_loudly(tmp_path, caplog):
    import logging

    app = FastAPI()
    with caplog.at_level(logging.WARNING):
        mount_web_client(app, str(tmp_path))

    assert any("index.html" in r.getMessage() for r in caplog.records)


def test_nothing_is_served_without_a_build(tmp_path):
    app = FastAPI()

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    mount_web_client(app, str(tmp_path))
    client = TestClient(app)

    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/").status_code == 404


def test_unset_dist_dir_is_a_no_op():
    app = FastAPI()
    mount_web_client(app, "")
    assert not any(getattr(route, "name", None) == "web" for route in app.routes)


def test_the_mount_does_not_swallow_the_websocket(dist):
    app = FastAPI()

    @app.websocket("/api/ws")
    async def socket(websocket: WebSocket):
        await websocket.accept()
        await websocket.send_json({"type": "hello"})
        await websocket.close()

    mount_web_client(app, str(dist))

    with TestClient(app).websocket_connect("/api/ws") as ws:
        assert ws.receive_json() == {"type": "hello"}


class TestSecurityHeaders:

    def _csp(self, response) -> dict[str, str]:
        raw = response.headers["content-security-policy"]
        return {
            part.split(" ", 1)[0]: part.split(" ", 1)[1] if " " in part else ""
            for part in (p.strip() for p in raw.split(";"))
        }

    def test_the_app_shell_carries_a_policy(self, client):
        directives = self._csp(client.get("/"))
        assert directives["default-src"] == "'self'"
        assert directives["object-src"] == "'none'"

    def test_scripts_are_restricted_to_our_own_origin(self, client):
        script_src = self._csp(client.get("/"))["script-src"]
        assert script_src == "'self'"

    def test_styles_may_be_inline_because_the_export_needs_it(self, client):
        assert "'unsafe-inline'" in self._csp(client.get("/"))["style-src"]

    def test_the_socket_and_api_are_reachable(self, client):
        assert "'self'" in self._csp(client.get("/"))["connect-src"]

    def test_a_file_the_person_just_chose_can_be_read_back(self, client):
        directives = self._csp(client.get("/"))

        for scheme in ("blob:", "data:"):
            assert scheme in directives["connect-src"], f"{scheme} cannot be read back"
            assert scheme in directives["img-src"], f"a {scheme} thumbnail will not render"

    def test_a_recording_may_be_played_from_the_store_and_from_a_blob(self, client):
        directives = self._csp(client.get("/"))

        sources = directives["media-src"].split()

        assert "'self'" in sources
        assert "blob:" in sources
        assert not {"*", "data:", "http:", "https:"} & set(sources), "media may not come from anywhere"
        assert set(directives["img-src"].split()) - {"data:"} <= set(sources), (
            "a voice message is fetched like a photo and ends up at the same bucket"
        )

    def test_the_socket_is_named_by_hand_because_self_does_not_cover_it(self, client):
        connect = self._csp(client.get("/"))["connect-src"]

        assert "wss://testserver" in connect

    def test_the_socket_named_is_the_host_that_answered(self, client):
        connect = self._csp(client.get("/", headers={"Host": "verba.example"}))["connect-src"]

        assert "wss://verba.example" in connect
        assert "wss://testserver" not in connect

    def test_the_store_is_named_when_photos_are_answered_from_one(self, monkeypatch):
        from app.api import web
        from app.core.config import settings

        monkeypatch.setattr(settings, "storage_provider", "r2")
        monkeypatch.setattr(settings, "r2_account_id", "acct")
        monkeypatch.setattr(settings, "r2_jurisdiction", "eu")

        assert "https://acct.eu.r2.cloudflarestorage.com" in web._image_sources()

    def test_nothing_is_named_when_the_bytes_never_leave_us(self, monkeypatch):
        from app.api import web
        from app.core.config import settings

        monkeypatch.setattr(settings, "storage_provider", "memory")

        assert web._image_sources() == "'self' data: blob:"

    def test_no_host_other_than_ours_is_reachable(self, client):
        connect = self._csp(client.get("/"))["connect-src"]

        assert "*" not in connect
        assert "http" not in connect

    def test_the_page_cannot_be_framed_or_have_its_base_rewritten(self, client):
        directives = self._csp(client.get("/"))
        assert directives["frame-ancestors"] == "'none'"
        assert directives["base-uri"] == "'none'"

    def test_a_deep_link_is_protected_too(self, client):
        assert "content-security-policy" in client.get("/chat/some-uuid").headers

    def test_the_bundle_is_protected_too(self, client):
        assert "content-security-policy" in client.get("/_expo/app.js").headers

    def test_the_browser_is_told_never_to_come_back_over_http(self, client):
        hsts = client.get("/").headers["strict-transport-security"]

        assert "max-age=" in hsts
        assert int(hsts.split("max-age=")[1].split(";")[0]) >= 31536000
        assert "preload" not in hsts
        assert "includesubdomains" not in hsts.lower()

    def test_sniffing_and_referrers_are_locked_down(self, client):
        headers = client.get("/").headers
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["referrer-policy"] == "same-origin"

    def test_the_api_gets_no_csp_because_a_csp_is_about_html(self, client):
        assert "content-security-policy" not in client.get("/health").headers

    def test_it_can_be_switched_off_without_a_rebuild(self, client, monkeypatch):
        from app.core.config import settings

        monkeypatch.setattr(settings, "web_csp_enabled", False)
        assert "content-security-policy" not in client.get("/").headers


CLIENT_ROUTES = ["/contacts", "/settings", "/chat/abc-123", "/contact/abc-123", "/verify"]


@pytest.mark.parametrize("path", CLIENT_ROUTES)
def test_reloading_a_screen_gives_the_app_not_an_api_answer(client, path):
    """The bug this exists for: `/contacts` was a tab AND an endpoint.

    A reload is a browser navigation with no bearer token, so it reached the API
    and got `{"error":{"code":"unauthorized"}}` rendered as raw JSON where the app
    should have been. Any path that is not under /api belongs to the client.
    """
    response = client.get(path, headers={"Accept": "text/html"})

    assert response.status_code == 200
    assert "<title>Verba</title>" in response.text


@pytest.mark.parametrize("path", CLIENT_ROUTES)
def test_the_real_app_claims_no_client_path(path):
    """The guard, not the symptom: asked of the actual application, not a stand-in.

    Checked by behaviour rather than by reading app.routes — this FastAPI keeps
    included routers as opaque objects there, so an introspection guard silently
    inspected nothing and passed while the bug was reinstated.

    401 is the tell: it means an API route answered a request that carried no
    token, which is exactly what the browser sends on a reload. Without a built
    client to fall back to, the right answer here is 404.
    """
    from app.main import app

    response = TestClient(app).get(path, headers={"Accept": "text/html"})

    assert response.status_code != 401, f"{path} is still owned by the API"
    assert response.status_code == 404


def test_the_api_itself_is_not_left_bare():
    from starlette.testclient import TestClient

    from app.main import app as real_app

    headers = TestClient(real_app).get("/health").headers

    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "same-origin"
    assert "max-age=" in headers["strict-transport-security"]


@pytest.mark.parametrize("path", ["/api/nope", "/api/attachments/abc", "/api"])
def test_an_api_path_nobody_serves_is_a_404_not_the_app_shell(client, path):
    response = client.get(path)

    assert response.status_code == 404
    assert "<title>Verba</title>" not in response.text


@pytest.mark.parametrize("host", ["x.com; worker-src *", "x.com worker-src", "x.com'"])
def test_a_forged_host_cannot_write_into_the_policy(client, host):
    policy = client.get("/", headers={"host": host}).headers["content-security-policy"]

    assert "worker-src" not in policy
    assert "x.com" not in policy


@pytest.mark.parametrize("host", ["verba.example.com", "localhost:8000", "[::1]:8000"])
def test_a_real_host_is_still_named_for_the_socket(client, host):
    policy = client.get("/", headers={"host": host}).headers["content-security-policy"]

    assert f"wss://{host}" in policy


def test_a_host_with_a_trailing_line_break_is_not_trusted():
    from app.api.web import _host_of

    assert _host_of({"headers": [(b"host", b"x.com\n")]}) is None
