"""Integration tests for persistence verification against a live simulator.

Exercises the persistence module functions and their integration with
IOSBridgeClient for the com.hpsleeper.HpSleeper app.

Requires:
  - A booted iOS simulator with HpSleeper installed
  - WDA running on port 8100
  - ripgrep (rg) available on PATH
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from urllib import request as urllib_request

import pytest

from utell_ios import persistence
from utell_ios.bridge_client import IOSBridgeClient

BUNDLE_ID = "com.hpsleeper.HpSleeper"
HOST = "127.0.0.1"
PORT = 8100


def _resolve_data_root_for_port(host: str, port: int) -> str:
    """Resolve the app data root for the simulator behind a WDA port.

    Queries WDA for the device name, matches it to a UDID via ``simctl``,
    then returns the app container data path for that specific device.
    """
    with urllib_request.urlopen(
        f"http://{host}:{port}/wda/device/info", timeout=5
    ) as resp:
        device_name = json.loads(resp.read())["value"]["name"]

    booted = subprocess.run(
        ["xcrun", "simctl", "list", "devices", "booted"],
        capture_output=True,
        text=True,
        check=False,
    )
    match = re.search(
        rf"{re.escape(device_name)}\s*\(([0-9A-F-]{{10,}})\)", booted.stdout
    )
    if not match:
        raise RuntimeError(f"Cannot find UDID for device '{device_name}'")
    udid = match.group(1)

    result = subprocess.run(
        ["xcrun", "simctl", "get_app_container", udid, BUNDLE_ID, "data"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Cannot get app container for {udid}: {result.stderr}")
    return result.stdout.strip()


@pytest.fixture
def bridge() -> IOSBridgeClient:
    """Provide a bridge client with the app launched and ready."""
    client = IOSBridgeClient(bundle_id=BUNDLE_ID, host=HOST, port=PORT)
    client.launch_app()
    time.sleep(1.0)
    yield client
    client.terminate_app()


@pytest.fixture
def data_root() -> str:
    """Resolve the data root for the primary simulator."""
    return _resolve_data_root_for_port(HOST, PORT)


@pytest.mark.integration
def test_get_simulator_data_root() -> None:
    """get_simulator_data_root returns a path that exists on disk."""
    data_root = persistence.get_simulator_data_root(BUNDLE_ID)
    assert data_root, "Expected a non-empty data root path"
    assert os.path.exists(data_root), f"Data root path does not exist: {data_root}"


@pytest.mark.integration
def test_search_token_in_storage(bridge: IOSBridgeClient, data_root: str) -> None:
    """search_token_in_storage finds the bundle name in app data."""
    result = persistence.search_token_in_storage(data_root, "HpSleeper")
    assert result["found"] is True, (
        f"Expected 'HpSleeper' to be found in storage under {data_root}"
    )


@pytest.mark.integration
def test_verify_persistence_found(
    bridge: IOSBridgeClient, data_root: str
) -> None:
    """verify_persistence reports full pass when token exists in storage."""
    result = persistence.verify_persistence(
        bundle_id=BUNDLE_ID, token="HpSleeper", data_root=data_root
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
def test_verify_persistence_with_format(
    bridge: IOSBridgeClient, data_root: str
) -> None:
    """verify_persistence with expected_format confirms formatted token."""
    result = persistence.verify_persistence(
        bundle_id=BUNDLE_ID,
        token="HpSleeper",
        expected_format="HpSleeper",
        data_root=data_root,
    )
    assert result["pass"] is True, (
        f"Expected pass=True with format matching token, got: {result}"
    )


@pytest.mark.integration
def test_persistence_via_bridge(
    bridge: IOSBridgeClient, data_root: str
) -> None:
    """App launched by fixture, verify persistence via bridge client."""
    result = persistence.verify_persistence(
        bundle_id=BUNDLE_ID, token="HpSleeper", data_root=data_root
    )
    assert result["pass"] is True, (
        f"Expected pass=True after app launch, got: {result}"
    )
