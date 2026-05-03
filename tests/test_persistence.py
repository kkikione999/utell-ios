"""Tests for the persistence verification module."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from utell_ios.persistence import (
    get_simulator_data_root,
    search_token_in_storage,
    verify_persistence,
)


def _mock_completed_process(
    returncode: int = 0, stdout: str = "", stderr: str = ""
) -> MagicMock:
    """Return a MagicMock mimicking subprocess.CompletedProcess."""
    mock = MagicMock()
    mock.returncode = returncode
    mock.stdout = stdout
    mock.stderr = stderr
    return mock


# ---------------------------------------------------------------------------
# search_token_in_storage
# ---------------------------------------------------------------------------


class TestSearchToken:
    def test_search_token_found(self) -> None:
        rg_output = "/data/file.json:5:some_token_value"
        mock = _mock_completed_process(stdout=rg_output)
        with patch("utell_ios.persistence.subprocess.run", return_value=mock):
            result = search_token_in_storage("/data", "some_token_value")

        assert result["found"] is True
        assert result["count"] == 1
        assert "/data/file.json:5:some_token_value" in result["matches"]

    def test_search_token_not_found(self) -> None:
        mock = _mock_completed_process(returncode=1)
        with patch("utell_ios.persistence.subprocess.run", return_value=mock):
            result = search_token_in_storage("/data", "missing_token")

        assert result["found"] is False
        assert result["matches"] == []


# ---------------------------------------------------------------------------
# verify_persistence
# ---------------------------------------------------------------------------


class TestVerifyPersistence:
    def test_verify_persistence_full_pass(self) -> None:
        """Token found in storage -> full pass."""
        xcrun_mock = _mock_completed_process(stdout="/sim/data")
        rg_mock = _mock_completed_process(
            stdout="/sim/data/db:1:my-token"
        )
        with patch(
            "utell_ios.persistence.subprocess.run",
            side_effect=[xcrun_mock, rg_mock],
        ):
            result = verify_persistence("com.example.app", "my-token")

        assert result["pass"] is True
        assert result["level"] == "full"

    def test_verify_persistence_partial(self) -> None:
        """Raw token found but expected format not applied."""
        xcrun_mock = _mock_completed_process(stdout="/sim/data")
        # First rg call: formatted token not found (rc=1)
        # Second rg call: raw token found
        rg_formatted = _mock_completed_process(returncode=1)
        rg_raw = _mock_completed_process(stdout="/sim/data/db:1:raw-token")
        with patch(
            "utell_ios.persistence.subprocess.run",
            side_effect=[xcrun_mock, rg_formatted, rg_raw],
        ):
            result = verify_persistence(
                "com.example.app", "raw-token", expected_format="formatted-token"
            )

        assert result["pass"] is False
        assert result["level"] == "partial"

    def test_verify_persistence_not_found(self) -> None:
        """Token not found at all."""
        xcrun_mock = _mock_completed_process(stdout="/sim/data")
        rg_mock = _mock_completed_process(returncode=1)
        with patch(
            "utell_ios.persistence.subprocess.run",
            side_effect=[xcrun_mock, rg_mock],
        ):
            result = verify_persistence("com.example.app", "missing-token")

        assert result["pass"] is False
        assert result["level"] == "none"


# ---------------------------------------------------------------------------
# get_simulator_data_root
# ---------------------------------------------------------------------------


class TestGetSimulatorDataRoot:
    def test_get_simulator_data_root(self) -> None:
        """Primary xcrun path succeeds."""
        mock = _mock_completed_process(stdout="/sim/data/path\n")
        with patch("utell_ios.persistence.subprocess.run", return_value=mock):
            result = get_simulator_data_root("com.example.app")

        assert result == "/sim/data/path"

    def test_get_simulator_data_root_fallback(self) -> None:
        """Primary xcrun fails, fallback constructs path from UDID."""
        fail_mock = _mock_completed_process(returncode=1)
        booted_output = (
            "== Devices ==\n"
            "    iPhone 16 (ABCDE12345-67890) (Shutdown)\n"
        )
        booted_mock = _mock_completed_process(stdout=booted_output)

        with patch(
            "utell_ios.persistence.subprocess.run",
            side_effect=[fail_mock, booted_mock],
        ):
            result = get_simulator_data_root("com.example.app")

        # UDID extracted from the output: ABCDE12345-67890
        assert "ABCDE12345-67890" in result
