"""Integration tests for persistence verification against a live simulator.

Exercises the persistence module functions and their integration with
IOSBridgeClient for the configured iOS app.

Requires:
  - A booted iOS simulator with the target app installed
  - WDA running on the configured host/port
  - ripgrep (rg) available on PATH
"""

from __future__ import annotations

from typing import Generator

import json
import os
import re
import subprocess
import time
from urllib import request as urllib_request

import pytest

from utell_ios import persistence
from utell_ios.bridge_client import IOSBridgeClient


@pytest.fixture()
def bridge(
    integration_bundle_id: str,
    integration_host: str,
    integration_port: int,
) -> Generator[IOSBridgeClient, None, None]:
    """Bridge client with the app pre-launched for persistence tests."""
    client = IOSBridgeClient(
        bundle_id=integration_bundle_id,
        host=integration_host,
        port=integration_port,
    )
    client.launch_app()
    time.sleep(1.0)
    yield client
    if client.session_id is not None:
        client.terminate_app()


def _resolve_data_root_for_port(host: str, port: int, bundle_id: str) -> str:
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
        ["xcrun", "simctl", "get_app_container", udid, bundle_id, "data"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Cannot get app container for {udid}: {result.stderr}")
    return result.stdout.strip()


@pytest.fixture
def data_root(
    integration_host: str,
    integration_port: int,
    integration_bundle_id: str,
) -> str:
    """Resolve the data root for the primary simulator."""
    return _resolve_data_root_for_port(
        integration_host, integration_port, integration_bundle_id
    )


@pytest.mark.integration
def test_get_simulator_data_root(integration_require_app: None,
                                  integration_bundle_id: str) -> None:
    """get_simulator_data_root returns a path that exists on disk."""
    data_root = persistence.get_simulator_data_root(integration_bundle_id)
    assert data_root, "Expected a non-empty data root path"
    assert os.path.exists(data_root), f"Data root path does not exist: {data_root}"


@pytest.mark.integration
def test_search_token_in_storage(
    integration_require_app: None,
    integration_persistence_token: str,
    bridge: IOSBridgeClient,
    data_root: str,
) -> None:
    """search_token_in_storage finds the bundle name in app data."""
    if not integration_persistence_token:
        pytest.skip("UTELL_INTEGRATION_PERSISTENCE_TOKEN not set")
    result = persistence.search_token_in_storage(data_root, integration_persistence_token)
    assert result["found"] is True, (
        f"Expected token to be found in storage under {data_root}"
    )


@pytest.mark.integration
def test_verify_persistence_found(
    integration_require_app: None,
    integration_bundle_id: str,
    integration_persistence_token: str,
    bridge: IOSBridgeClient,
    data_root: str,
) -> None:
    """verify_persistence reports full pass when token exists in storage."""
    if not integration_persistence_token:
        pytest.skip("UTELL_INTEGRATION_PERSISTENCE_TOKEN not set")
    result = persistence.verify_persistence(
        bundle_id=integration_bundle_id, token=integration_persistence_token, data_root=data_root
    )
    assert result["pass"] is True, (
        f"Expected pass=True, got: {result}"
    )


@pytest.mark.integration
def test_verify_persistence_not_found(
    integration_require_app: None,
    integration_bundle_id: str,
) -> None:
    """verify_persistence reports failure for a nonexistent token."""
    result = persistence.verify_persistence(
        bundle_id=integration_bundle_id, token="NONEXISTENT_TOKEN_12345"
    )
    assert result["pass"] is False, (
        f"Expected pass=False for nonexistent token, got: {result}"
    )
    assert result["level"] == "none", (
        f"Expected level='none', got: {result}"
    )


@pytest.mark.integration
def test_verify_persistence_with_format(
    integration_require_app: None,
    integration_bundle_id: str,
    integration_persistence_token: str,
    bridge: IOSBridgeClient,
    data_root: str,
) -> None:
    """verify_persistence with expected_format confirms formatted token."""
    if not integration_persistence_token:
        pytest.skip("UTELL_INTEGRATION_PERSISTENCE_TOKEN not set")
    result = persistence.verify_persistence(
        bundle_id=integration_bundle_id,
        token=integration_persistence_token,
        expected_format=integration_persistence_token,
        data_root=data_root,
    )
    assert result["pass"] is True, (
        f"Expected pass=True with format matching token, got: {result}"
    )


@pytest.mark.integration
def test_persistence_via_bridge(
    integration_require_app: None,
    integration_bundle_id: str,
    integration_persistence_token: str,
    bridge: IOSBridgeClient,
    data_root: str,
) -> None:
    """App launched by fixture, verify persistence via bridge client."""
    if not integration_persistence_token:
        pytest.skip("UTELL_INTEGRATION_PERSISTENCE_TOKEN not set")
    result = persistence.verify_persistence(
        bundle_id=integration_bundle_id, token=integration_persistence_token, data_root=data_root
    )
    assert result["pass"] is True, (
        f"Expected pass=True after app launch, got: {result}"
    )
