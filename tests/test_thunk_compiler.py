"""Unit tests for thunk_compiler module."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from utell_ios.thunk_compiler import CompileResult, compile_thunk


def _make_side_effects(*returns):
    """Create a side_effect that returns each item in sequence."""
    return list(returns)


@pytest.fixture(autouse=True)
def _clear_cache():
    import utell_ios.thunk_compiler as mod
    mod._cached_sdk_path = None
    yield
    mod._cached_sdk_path = None


class TestCompileThunk:

    @patch("utell_ios.thunk_compiler.subprocess.run")
    def test_successful_compilation(self, mock_run):
        mock_run.side_effect = _make_side_effects(
            MagicMock(returncode=0, stdout="/fake/sdk\n"),  # xcrun --show-sdk-path
            MagicMock(returncode=0, stderr=""),               # swiftc compile
            MagicMock(returncode=0, stderr=""),               # codesign
        )

        result = compile_thunk(
            thunk_source_path="/tmp/thunk.swift",
            output_dylib_path="/tmp/thunk.dylib",
            build_products_dir="/tmp/products",
            product_name="MyApp",
            sdk_version="18.0",
        )

        assert result.success is True
        assert result.dylib_path == "/tmp/thunk.dylib"
        swiftc_call = mock_run.call_args_list[1][0][0]
        assert "xcrun" in swiftc_call
        assert "swiftc" in swiftc_call
        assert "-emit-library" in swiftc_call
        assert "-Xfrontend" in swiftc_call
        assert "-enable-private-imports" in swiftc_call
        assert "-I" in swiftc_call
        assert "-Xlinker" in swiftc_call
        assert "dynamic_lookup" in swiftc_call

    @patch("utell_ios.thunk_compiler.subprocess.run")
    def test_compilation_failure(self, mock_run):
        mock_run.side_effect = _make_side_effects(
            MagicMock(returncode=0, stdout="/fake/sdk\n"),
            MagicMock(returncode=1, stderr="error: cannot find 'MyView' in scope"),
        )

        result = compile_thunk(
            thunk_source_path="/tmp/thunk.swift",
            output_dylib_path="/tmp/thunk.dylib",
            build_products_dir="/tmp/products",
            product_name="MyApp",
            sdk_version="18.0",
        )

        assert result.success is False
        assert "cannot find" in result.stderr

    @patch("utell_ios.thunk_compiler.subprocess.run")
    def test_sdk_version_in_target(self, mock_run):
        mock_run.side_effect = _make_side_effects(
            MagicMock(returncode=0, stdout="/fake/sdk\n"),
            MagicMock(returncode=0, stderr=""),
            MagicMock(returncode=0, stderr=""),
        )

        compile_thunk(
            thunk_source_path="/tmp/thunk.swift",
            output_dylib_path="/tmp/thunk.dylib",
            build_products_dir="/tmp/products",
            product_name="MyApp",
            sdk_version="18.0",
        )

        swiftc_call = mock_run.call_args_list[1][0][0]
        target_idx = swiftc_call.index("-target")
        assert "arm64-apple-ios18.0-simulator" == swiftc_call[target_idx + 1]


class TestGetSimulatorOSVersion:

    @patch("utell_ios.thunk_compiler.subprocess.run")
    def test_parses_booted_simulator(self, mock_run):
        import json
        simctl_json = json.dumps({
            "devices": {
                "com.apple.CoreSimulator.SimRuntime.iOS-18-0": [
                    {"name": "iPhone 16 Pro", "state": "Booted", "udid": "ABC"},
                ],
            },
        })
        mock_run.return_value = MagicMock(stdout=simctl_json)
        from utell_ios.thunk_compiler import get_simulator_os_version
        assert get_simulator_os_version() == "18.0"

    @patch("utell_ios.thunk_compiler.subprocess.run")
    def test_fallback_on_error(self, mock_run):
        mock_run.side_effect = OSError("no simctl")
        from utell_ios.thunk_compiler import get_simulator_os_version
        assert get_simulator_os_version() == "18.0"
