"""Integration-style tests for the MCP server tool functions."""

from __future__ import annotations

import os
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
