"""Integration-style tests for the MCP server tool functions."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from utell_ios import server


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_bridge_mock() -> MagicMock:
    """Return a MagicMock configured as an IOSBridgeClient."""
    bridge = MagicMock()
    bridge.bundle_id = "com.example.app"
    bridge.session_id = "test-session"
    return bridge


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset_bridge() -> None:
    """Reset the module-level bridge singleton between tests."""
    server._bridge = None
    yield
    server._bridge = None


@pytest.fixture(autouse=True)
def _set_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure required environment variables are set."""
    monkeypatch.setenv("UTELL_BUNDLE_ID", "com.example.app")
    monkeypatch.setenv("UTELL_WDA_HOST", "127.0.0.1")
    monkeypatch.setenv("UTELL_WDA_PORT", "8100")


# ---------------------------------------------------------------------------
# Tool tests
# ---------------------------------------------------------------------------


class TestCheckEnvironmentTool:
    def test_check_environment_tool(self) -> None:
        mock_bridge = _make_bridge_mock()
        mock_bridge.health_check.return_value = {
            "ready": True,
            "state": {"ready": True},
        }
        with patch.object(server, "_get_bridge", return_value=mock_bridge):
            result = server.ios_check_environment()

        assert result["ready"] is True
        assert "wda_state" in result


class TestGetSourceTool:
    def test_get_source_tool(self) -> None:
        sample_xml = (
            '<XCUIElementTypeApplication>'
            '<XCUIElementTypeOther name="screen.home">'
            '<XCUIElementTypeButton identifier="login_button" name="Login" />'
            '</XCUIElementTypeOther>'
            '</XCUIElementTypeApplication>'
        )
        mock_bridge = _make_bridge_mock()
        mock_bridge.get_source.return_value = sample_xml
        with patch.object(server, "_get_bridge", return_value=mock_bridge):
            result = server.ios_get_source()

        assert result["source_length"] == len(sample_xml)
        assert "home" in result["screens"]
        # semantic_ids should contain entries for login_button
        assert len(result["semantic_ids"]) > 0


class TestFindElementTool:
    def test_find_element_tool(self) -> None:
        mock_bridge = _make_bridge_mock()
        mock_bridge.find_element.return_value = {
            "status": "ok",
            "element_id": "elem-001",
            "element": {"ELEMENT": "elem-001"},
        }
        with patch.object(server, "_get_bridge", return_value=mock_bridge):
            result = server.ios_find_element(
                strategy="accessibility id", value="login_button"
            )

        assert result["found"] is True
        assert result["element_id"] == "elem-001"


class TestInputTextStaleProtection:
    def test_input_text_stale_protection(self) -> None:
        """When strategy and value are provided, element is re-found first."""
        mock_bridge = _make_bridge_mock()
        # find_element returns a new element_id
        mock_bridge.find_element.return_value = {
            "status": "ok",
            "element_id": "refreshed-elem",
            "element": {"ELEMENT": "refreshed-elem"},
        }
        mock_bridge.input_text.return_value = {"status": "ok"}

        with patch.object(server, "_get_bridge", return_value=mock_bridge):
            result = server.ios_input_text(
                element_id="stale-elem",
                text="hello",
                strategy="accessibility id",
                value="login_button",
            )

        # find_element should have been called for stale protection
        mock_bridge.find_element.assert_called_once_with(
            "accessibility id", "login_button"
        )
        # input_text should use the refreshed element id
        mock_bridge.input_text.assert_called_once_with("refreshed-elem", "hello")
        assert result["success"] is True
        assert result["element_refound"] is True


class TestErrorHandling:
    def test_error_handling(self) -> None:
        """Tools return error dict instead of raising."""
        with patch.object(
            server, "_get_bridge", side_effect=RuntimeError("WDA down")
        ):
            result = server.ios_check_environment()

        assert result["success"] is False
        assert "WDA down" in result["error"]


class TestBuildAndInstallTool:
    """Tests for the ios_build_and_install MCP tool."""

    def _mock_subprocess_ok(self, stdout: str = "", stderr: str = "") -> MagicMock:
        proc = MagicMock(spec=subprocess.CompletedProcess)
        proc.returncode = 0
        proc.stdout = stdout
        proc.stderr = stderr
        return proc

    def _mock_subprocess_fail(self, stdout: str = "", stderr: str = "error") -> MagicMock:
        proc = MagicMock(spec=subprocess.CompletedProcess)
        proc.returncode = 1
        proc.stdout = stdout
        proc.stderr = stderr
        return proc

    def test_build_and_install_success(self) -> None:
        """Successful build and install returns success=True and app_path set."""
        build_proc = self._mock_subprocess_ok(stdout="BUILD SUCCEEDED\n")
        install_proc = self._mock_subprocess_ok(stdout="Installed\n")

        mock_app = MagicMock(spec=Path)
        mock_app.is_dir.return_value = True
        mock_app.__str__ = lambda self_: "/tmp/utell_ios_build/Build/Products/Debug-iphonesimulator/MyApp.app"

        def fake_run(cmd, **kwargs):
            if "xcodebuild" in cmd:
                return build_proc
            return install_proc

        with (
            patch("utell_ios.server.subprocess.run", side_effect=fake_run),
            patch("utell_ios.server.Path.glob", return_value=[mock_app]),
            patch("utell_ios.server.Path.is_dir", return_value=True),
        ):
            result = server.ios_build_and_install(
                scheme="MyApp",
                project_path="/fake/MyApp.xcodeproj",
            )

        assert result["success"] is True
        assert result["app_path"] is not None
        assert "MyApp.app" in result["app_path"]

    def test_build_and_install_invalid_scheme(self) -> None:
        """Invalid scheme is rejected without running any subprocess."""
        result = server.ios_build_and_install(scheme="../../evil")

        assert result["success"] is False
        assert "error" in result
        assert "Invalid scheme" in result["error"]
        # No subprocess should have been invoked; just verify fast return
        assert result["app_path"] is None

    def test_build_and_install_build_failure(self) -> None:
        """Build failure returns success=False with build output."""
        build_proc = self._mock_subprocess_fail(
            stdout="line1\nline2\nBUILD FAILED",
            stderr="error details",
        )

        with (
            patch(
                "utell_ios.server.subprocess.run",
                return_value=build_proc,
            ),
            patch("utell_ios.server.Path.is_dir", return_value=True),
        ):
            result = server.ios_build_and_install(
                scheme="MyApp",
                project_path="/fake/MyApp.xcodeproj",
            )

        assert result["success"] is False
        assert "BUILD FAILED" in result["build_output"]
        assert result["app_path"] is None


class TestSmokeTestForeground:
    """Tests for foreground detection and alert dismissal in ios_smoke_test."""

    SPRINGBOARD_XML = (
        '<XCUIElementTypeApplication name="SpringBoard">'
        "<XCUIElementTypeWindow />"
        "</XCUIElementTypeApplication>"
    )
    APP_XML = (
        '<XCUIElementTypeApplication name="com.example.app">'
        '<XCUIElementTypeButton name="Login" />'
        "</XCUIElementTypeApplication>"
    )

    def _make_smoke_bridge(self, source_xml: str) -> MagicMock:
        """Return a bridge mock suitable for the smoke test flow."""
        bridge = _make_bridge_mock()
        bridge.health_check.return_value = {"ready": True, "state": {"ready": True}}
        bridge.launch_app.return_value = {"status": "ok"}
        bridge.get_source.return_value = source_xml
        bridge.dismiss_alerts.return_value = {"status": "ok", "alert_present": False}
        return bridge

    def test_smoke_test_springboard_detected(self) -> None:
        """SpringBoard in UI tree produces a failing foreground_detection check."""
        bridge = self._make_smoke_bridge(self.SPRINGBOARD_XML)
        with patch.object(server, "_get_bridge", return_value=bridge):
            result = server.ios_smoke_test()

        fg = result["checks"].get("foreground_detection")
        assert fg is not None
        assert fg["status"] == "fail"
        assert "SpringBoard" in fg["detail"]

    def test_smoke_test_foreground_pass(self) -> None:
        """Target app name in UI tree produces a passing foreground_detection check."""
        bridge = self._make_smoke_bridge(self.APP_XML)
        with patch.object(server, "_get_bridge", return_value=bridge):
            result = server.ios_smoke_test()

        fg = result["checks"].get("foreground_detection")
        assert fg is not None
        assert fg["status"] == "pass"

    def test_smoke_test_alert_dismissed(self) -> None:
        """dismiss_alerts returning alert_present=True creates an alert_dismissal check."""
        bridge = self._make_smoke_bridge(self.APP_XML)
        bridge.dismiss_alerts.return_value = {
            "status": "ok",
            "alert_present": True,
            "action": "dismiss",
        }
        with patch.object(server, "_get_bridge", return_value=bridge):
            result = server.ios_smoke_test()

        alert = result["checks"].get("alert_dismissal")
        assert alert is not None
        assert alert["status"] == "info"
        assert alert["alert_present"] is True
