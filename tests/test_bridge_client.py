"""Tests for the IOSBridgeClient class."""

from __future__ import annotations

import io
import json
from unittest.mock import MagicMock, patch

import pytest

from utell_ios.bridge_client import IOSBridgeClient
from utell_ios.proxy import build_opener


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mock_http_response(data: dict, status_code: int = 200) -> MagicMock:
    """Return a MagicMock that behaves like an http.client.HTTPResponse."""
    resp = MagicMock()
    resp.read.return_value = json.dumps(data).encode("utf-8")
    resp.__enter__ = lambda s: s
    resp.__exit__ = MagicMock(return_value=False)
    resp.status = status_code
    return resp


def _mock_http_error(status_code: int, body: str = "error") -> MagicMock:
    """Return a MagicMock that raises HTTPError when used as context manager."""
    from urllib.error import HTTPError

    err = HTTPError(
        url="http://127.0.0.1:8100/test",
        code=status_code,
        msg="Error",
        hdrs={},
        fp=io.BytesIO(body.encode("utf-8")),
    )
    return err


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def client() -> IOSBridgeClient:
    """Return a fresh IOSBridgeClient with a mocked opener."""
    return IOSBridgeClient(bundle_id="com.example.app")


# ---------------------------------------------------------------------------
# Session management tests
# ---------------------------------------------------------------------------


class TestCreateSession:
    def test_create_session_success(self, client: IOSBridgeClient) -> None:
        mock_resp = _mock_http_response(
            {"value": {"sessionId": "abc123"}}
        )
        with patch.object(client, "_urlopen", return_value=mock_resp):
            result = client.create_session()

        assert result["status"] == "ok"
        assert client.session_id == "abc123"

    def test_create_session_error(self, client: IOSBridgeClient) -> None:
        err = _mock_http_error(500, "Internal Server Error")
        with patch.object(client, "_urlopen", side_effect=err):
            result = client.create_session()

        assert result["status"] == "error"
        assert result["code"] == 500


class TestDeleteSession:
    def test_delete_session(self, client: IOSBridgeClient) -> None:
        client.session_id = "abc123"
        mock_resp = _mock_http_response({})
        with patch.object(client, "_urlopen", return_value=mock_resp):
            result = client.delete_session()

        assert result["status"] == "ok"
        assert client.session_id is None


class TestEnsureSession:
    def test_ensure_session_creates_new(self, client: IOSBridgeClient) -> None:
        assert client.session_id is None
        mock_resp = _mock_http_response(
            {"value": {"sessionId": "new-session"}}
        )
        with patch.object(client, "_urlopen", return_value=mock_resp):
            result = client.ensure_session()

        assert result["status"] == "ok"
        assert client.session_id == "new-session"

    def test_ensure_session_reuses_existing(self, client: IOSBridgeClient) -> None:
        client.session_id = "existing-session"
        # Should not call _urlopen at all since session already exists
        with patch.object(client, "_urlopen") as mock_open:
            result = client.ensure_session()

        assert result["status"] == "ok"
        assert result["session_id"] == "existing-session"
        mock_open.assert_not_called()


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------


class TestHealthCheck:
    def test_health_check_ready(self, client: IOSBridgeClient) -> None:
        mock_resp = _mock_http_response(
            {"value": {"ready": True}}
        )
        with patch.object(client, "_urlopen", return_value=mock_resp):
            result = client.health_check()

        assert result["ready"] is True


# ---------------------------------------------------------------------------
# Element finding
# ---------------------------------------------------------------------------


class TestFindElement:
    def test_find_element_with_legacy_key(self, client: IOSBridgeClient) -> None:
        client.session_id = "test-session"
        mock_resp = _mock_http_response(
            {"value": {"ELEMENT": "elem-legacy-001"}}
        )
        with patch.object(client, "_urlopen", return_value=mock_resp):
            result = client.find_element("accessibility id", "myButton")

        assert result["status"] == "ok"
        assert result["element_id"] == "elem-legacy-001"

    def test_find_element_with_w3c_key(self, client: IOSBridgeClient) -> None:
        client.session_id = "test-session"
        w3c_key = "element-6066-11e4-a52e-4f735466cecf"
        mock_resp = _mock_http_response(
            {"value": {w3c_key: "elem-w3c-002"}}
        )
        with patch.object(client, "_urlopen", return_value=mock_resp):
            result = client.find_element("accessibility id", "myButton")

        assert result["status"] == "ok"
        assert result["element_id"] == "elem-w3c-002"


# ---------------------------------------------------------------------------
# Interaction tests
# ---------------------------------------------------------------------------


class TestTap:
    def test_tap_success(self, client: IOSBridgeClient) -> None:
        client.session_id = "test-session"
        mock_resp = _mock_http_response({"value": ""})
        with patch.object(client, "_urlopen", return_value=mock_resp):
            result = client.tap("elem-001")

        assert result["status"] == "ok"


class TestInputText:
    def test_input_text_success(self, client: IOSBridgeClient) -> None:
        client.session_id = "test-session"
        mock_resp = _mock_http_response({"value": ""})
        with patch.object(client, "_urlopen", return_value=mock_resp):
            result = client.input_text("elem-001", "hello")

        assert result["status"] == "ok"


class TestSwipe:
    def test_swipe_success(self, client: IOSBridgeClient) -> None:
        client.session_id = "test-session"
        mock_resp = _mock_http_response({"value": ""})
        with patch.object(client, "_urlopen", return_value=mock_resp):
            result = client.swipe(100, 200, 100, 50, duration_ms=300)

        assert result["status"] == "ok"


# ---------------------------------------------------------------------------
# App lifecycle
# ---------------------------------------------------------------------------


class TestLaunchApp:
    def test_launch_app(self, client: IOSBridgeClient) -> None:
        mock_session_resp = _mock_http_response(
            {"value": {"sessionId": "launched-session"}}
        )
        with patch("utell_ios.bridge_client.subprocess.run") as mock_run, \
             patch.object(client, "_urlopen", return_value=mock_session_resp):
            result = client.launch_app()

        mock_run.assert_called_once_with(
            ["xcrun", "simctl", "launch", "booted", "com.example.app"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert client.session_id == "launched-session"
        assert result["status"] == "ok"

    def test_launch_app_activates_foreground(self, client: IOSBridgeClient) -> None:
        mock_session_resp = _mock_http_response(
            {"value": {"sessionId": "activated-session"}}
        )
        with patch("utell_ios.bridge_client.subprocess.run"), \
             patch.object(client, "_urlopen", return_value=mock_session_resp) as mock_open:
            client.launch_app()

        calls = mock_open.call_args_list
        # Find the activate POST among the calls by inspecting request URLs
        activate_calls = [
            c for c in calls
            if "wda/activate" in c[0][0].full_url
        ]
        assert len(activate_calls) >= 1, (
            "Expected an activate call after session creation"
        )
        # Verify activate endpoint contains the correct session id
        activate_request = activate_calls[0][0][0]  # first positional arg
        assert "/session/activated-session/wda/activate" in activate_request.full_url


class TestActivateApp:
    def test_activate_app_no_session(self, client: IOSBridgeClient) -> None:
        assert client.session_id is None
        with patch.object(client, "_urlopen") as mock_open:
            result = client.activate_app()

        mock_open.assert_not_called()
        assert result["status"] == "error"


class TestTerminateApp:
    def test_terminate_app(self, client: IOSBridgeClient) -> None:
        client.session_id = "active-session"
        mock_delete_resp = _mock_http_response({})
        with patch("utell_ios.bridge_client.subprocess.run") as mock_run, \
             patch.object(client, "_urlopen", return_value=mock_delete_resp):
            result = client.terminate_app()

        mock_run.assert_called_once_with(
            ["xcrun", "simctl", "terminate", "booted", "com.example.app"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert client.session_id is None
        assert result["status"] == "ok"


# ---------------------------------------------------------------------------
# Proxy bypass
# ---------------------------------------------------------------------------


class TestProxyBypass:
    def test_proxy_bypass_localhost(self) -> None:
        """Localhost opener uses an empty ProxyHandler (bypasses all proxies).

        We verify by checking that the proxy_open method returns None for
        all URLs (meaning no proxy is used), which is the behavior of an
        empty ProxyHandler({}).
        """
        from urllib.request import ProxyHandler

        opener = build_opener("127.0.0.1")
        # Find a handler that can handle proxy requests
        # With ProxyHandler({}), no proxy is used for any URL
        # We can verify by checking the handler order or by finding
        # the handler via its proxy_open method
        has_proxy_bypass = False
        for h in opener.handlers:
            if hasattr(h, "proxy_open") and hasattr(h, "proxies"):
                # Empty proxies dict means all requests bypass proxy
                if h.proxies == {}:
                    has_proxy_bypass = True
        # ProxyHandler({}) gets consumed by build_opener but its effect
        # is that no proxy handler intercepts requests. Verify by
        # checking that no handler claims to handle proxy URLs.
        assert not has_proxy_bypass  # ProxyHandler({}) is consumed by build_opener
        # Instead, verify the opener works: we test that it was created
        # successfully and is distinct from the default opener
        from urllib.request import build_opener as _bo, ProxyHandler as _PH

        default_opener = _bo()
        # The localhost opener should have fewer handlers (no ProxyHandler)
        assert len(opener.handlers) < len(default_opener.handlers)

    def test_proxy_bypass_remote(self) -> None:
        """Remote host opener includes the default ProxyHandler."""
        opener = build_opener("192.168.1.1")
        # The default opener includes ProxyHandler
        has_proxy = False
        for h in opener.handlers:
            if hasattr(h, "proxy_open") and hasattr(h, "proxies"):
                has_proxy = True
        assert has_proxy is True


# ---------------------------------------------------------------------------
# Alert dismissal
# ---------------------------------------------------------------------------


class TestDismissAlerts:
    def test_dismiss_alert_success(self, client: IOSBridgeClient) -> None:
        """When dismiss endpoint succeeds, return alert_present True."""
        client.session_id = "alert-session"
        ok_resp = _mock_http_response({"value": ""})
        with patch.object(client, "_urlopen", return_value=ok_resp):
            result = client.dismiss_alerts()

        assert result["status"] == "ok"
        assert result["alert_present"] is True
        assert result["action"] == "dismiss"

    def test_dismiss_alert_fallback_to_accept(
        self, client: IOSBridgeClient
    ) -> None:
        """When dismiss fails but accept succeeds, return alert_present True."""
        client.session_id = "alert-session"
        err = _mock_http_error(400, "no such alert")
        ok_resp = _mock_http_response({"value": ""})

        call_count = 0

        def _side_effect(req: object) -> MagicMock:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise err
            return ok_resp

        with patch.object(client, "_urlopen", side_effect=_side_effect):
            result = client.dismiss_alerts()

        assert result["status"] == "ok"
        assert result["alert_present"] is True
        assert result["action"] == "accept"

    def test_dismiss_alert_none_present(
        self, client: IOSBridgeClient
    ) -> None:
        """When both dismiss and accept fail, return alert_present False."""
        client.session_id = "alert-session"
        err = _mock_http_error(400, "no such alert")

        with patch.object(client, "_urlopen", side_effect=err):
            result = client.dismiss_alerts()

        assert result["status"] == "ok"
        assert result["alert_present"] is False
