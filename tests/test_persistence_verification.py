"""Integration tests for persistence verification against a live simulator.

Exercises the persistence module functions and their integration with
IOSBridgeClient for the com.hpsleeper.HpSleeper app.

Requires:
  - A booted iOS simulator with HpSleeper installed
  - WDA running on port 8100
  - ripgrep (rg) available on PATH
"""

from __future__ import annotations

import os
import time

import pytest

from utell_ios import persistence
from utell_ios.bridge_client import IOSBridgeClient

BUNDLE_ID = "com.hpsleeper.HpSleeper"
HOST = "127.0.0.1"
PORT = 8100


@pytest.fixture
def bridge() -> IOSBridgeClient:
    """Provide a bridge client connected to the primary simulator."""
    return IOSBridgeClient(bundle_id=BUNDLE_ID, host=HOST, port=PORT)


@pytest.mark.integration
def test_get_simulator_data_root() -> None:
    """get_simulator_data_root returns a path that exists on disk."""
    data_root = persistence.get_simulator_data_root(BUNDLE_ID)
    assert data_root, "Expected a non-empty data root path"
    assert os.path.exists(data_root), f"Data root path does not exist: {data_root}"


@pytest.mark.integration
def test_search_token_in_storage() -> None:
    """search_token_in_storage finds the bundle name in app data."""
    data_root = persistence.get_simulator_data_root(BUNDLE_ID)
    result = persistence.search_token_in_storage(data_root, "HpSleeper")
    assert result["found"] is True, (
        f"Expected 'HpSleeper' to be found in storage under {data_root}"
    )


@pytest.mark.integration
def test_verify_persistence_found() -> None:
    """verify_persistence reports full pass when token exists in storage."""
    result = persistence.verify_persistence(
        bundle_id=BUNDLE_ID, token="HpSleeper"
    )
    assert result["pass"] is True, (
        f"Expected pass=True, got: {result}"
    )


@pytest.mark.integration
def test_verify_persistence_not_found() -> None:
    """verify_persistence reports failure for a nonexistent token."""
    result = persistence.verify_persistence(
        bundle_id=BUNDLE_ID, token="NONEXISTENT_TOKEN_12345"
    )
    assert result["pass"] is False, (
        f"Expected pass=False for nonexistent token, got: {result}"
    )
    assert result["level"] == "none", (
        f"Expected level='none', got: {result}"
    )


@pytest.mark.integration
def test_verify_persistence_with_format() -> None:
    """verify_persistence with expected_format confirms formatted token."""
    result = persistence.verify_persistence(
        bundle_id=BUNDLE_ID, token="HpSleeper", expected_format="HpSleeper"
    )
    assert result["pass"] is True, (
        f"Expected pass=True with format matching token, got: {result}"
    )


@pytest.mark.integration
def test_persistence_via_bridge(bridge: IOSBridgeClient) -> None:
    """Launch app via bridge, verify persistence, then terminate."""
    bridge.launch_app()
    try:
        # Give the app a moment to write data to storage
        time.sleep(1.0)

        result = persistence.verify_persistence(
            bundle_id=BUNDLE_ID, token="HpSleeper"
        )
        assert result["pass"] is True, (
            f"Expected pass=True after app launch, got: {result}"
        )
    finally:
        bridge.terminate_app()
