"""Unit tests for preview_loader module."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from utell_ios.preview_loader import (
    PreviewState,
    _clear_state,
    _get_simulator_destination,
    _load_state,
    _save_state,
    _send_to_loader,
)


class TestPreviewState:

    def test_roundtrip(self):
        state = PreviewState(
            socket_path="/tmp/test.sock",
            module_name="MyApp",
            product_name="MyApp",
            build_products_dir="/tmp/products",
            app_path="/tmp/MyApp.app",
            sdk_version="18.0",
        )
        d = state.to_dict()
        restored = PreviewState.from_dict(d)
        assert restored.socket_path == state.socket_path
        assert restored.module_name == state.module_name

    def test_from_dict_ignores_extra_keys(self):
        d = {"socket_path": "/tmp/x.sock", "module_name": "App", "extra": "ignored"}
        state = PreviewState.from_dict(d)
        assert state.socket_path == "/tmp/x.sock"


class TestStatePersistence:

    def test_save_and_load(self, tmp_path):
        import utell_ios.preview_loader as pl
        original_path = pl._STATE_PATH
        pl._STATE_PATH = tmp_path / "state.json"

        try:
            state = PreviewState(
                socket_path="/tmp/test.sock",
                module_name="TestApp",
                product_name="TestApp",
                build_products_dir="/tmp/p",
                app_path="/tmp/TestApp.app",
                sdk_version="18.0",
            )
            _save_state(state)
            loaded = _load_state()
            assert loaded is not None
            assert loaded.module_name == "TestApp"
        finally:
            pl._STATE_PATH = original_path

    def test_load_missing_returns_none(self, tmp_path):
        import utell_ios.preview_loader as pl
        original_path = pl._STATE_PATH
        pl._STATE_PATH = tmp_path / "nonexistent.json"

        try:
            assert _load_state() is None
        finally:
            pl._STATE_PATH = original_path


class TestSendToLoader:

    def test_socket_not_found(self):
        result = _send_to_loader("/tmp/nonexistent.sock", "/tmp/lib.dylib")
        assert result["ok"] is False
        assert "not found" in result["error"]


class TestGetSimulatorDestination:

    def test_parses_booted_device(self):
        simctl_json = json.dumps({
            "devices": {
                "com.apple.CoreSimulator.SimRuntime.iOS-18-2": [
                    {"name": "iPhone 16 Pro", "state": "Booted", "udid": "ABC"},
                ],
            },
        })
        mock_result = MagicMock()
        mock_result.stdout = simctl_json
        with patch("utell_ios.preview_loader.subprocess.run", return_value=mock_result):
            dest = _get_simulator_destination()
        assert dest == "platform=iOS Simulator,name=iPhone 16 Pro,OS=18.2"

    def test_fallback_on_empty_output(self):
        mock_result = MagicMock()
        mock_result.stdout = "{}"
        with patch("utell_ios.preview_loader.subprocess.run", return_value=mock_result):
            dest = _get_simulator_destination()
        assert dest == "platform=iOS Simulator,name=iPhone 16"

    def test_fallback_on_exception(self):
        with patch("utell_ios.preview_loader.subprocess.run", side_effect=OSError):
            dest = _get_simulator_destination()
        assert dest == "platform=iOS Simulator,name=iPhone 16"

    def test_picks_first_when_multiple_booted(self):
        simctl_json = json.dumps({
            "devices": {
                "com.apple.CoreSimulator.SimRuntime.iOS-17-5": [
                    {"name": "iPhone SE", "state": "Booted", "udid": "111"},
                    {"name": "iPhone 15", "state": "Booted", "udid": "222"},
                ],
            },
        })
        mock_result = MagicMock()
        mock_result.stdout = simctl_json
        with patch("utell_ios.preview_loader.subprocess.run", return_value=mock_result):
            dest = _get_simulator_destination()
        assert "iPhone SE" in dest
        assert "OS=17.5" in dest
