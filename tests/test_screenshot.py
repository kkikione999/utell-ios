"""Unit tests for screenshot functionality in bridge_client."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from utell_ios.bridge_client import IOSBridgeClient


class TestScreenshot:

    @patch.object(IOSBridgeClient, "_get")
    @patch.object(IOSBridgeClient, "ensure_session")
    def test_screenshot_success(self, mock_session, mock_get):
        mock_get.return_value = {
            "status": "ok",
            "value": {"value": "aGVsbG8="},
        }
        client = IOSBridgeClient(bundle_id="com.test.app")
        client.session_id = "test-session"
        result = client.screenshot()
        assert result["status"] == "ok"
        assert result["png_base64"] == "aGVsbG8="
        mock_get.assert_called_once_with("/session/test-session/screenshot")

    @patch.object(IOSBridgeClient, "_get")
    @patch.object(IOSBridgeClient, "ensure_session")
    def test_screenshot_failure(self, mock_session, mock_get):
        mock_get.return_value = {
            "status": "error",
            "code": 500,
            "body": "Internal error",
        }
        client = IOSBridgeClient(bundle_id="com.test.app")
        client.session_id = "test-session"
        result = client.screenshot()
        assert result["status"] == "error"
