"""Integration tests for multi-simulator parallel operation.

Verifies that two simulators can be driven concurrently without interference.
Uses conftest fixtures for all app-specific configuration.
"""

from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import pytest

from utell_ios import ui_parser
from utell_ios.bridge_client import IOSBridgeClient


# ---------------------------------------------------------------------------
# Helper for parametrize (env vars read at collection time)
# ---------------------------------------------------------------------------


def _load_simulator_params() -> list[tuple[str, int]]:
    """Read primary and secondary simulator params from env at collection time.

    Returns a list of ``(host, port)`` tuples suitable for ``pytest.mark.parametrize``.
    """
    return [
        (
            os.environ.get("UTELL_INTEGRATION_HOST", "127.0.0.1"),
            int(os.environ.get("UTELL_INTEGRATION_PORT", "8100")),
        ),
        (
            os.environ.get("UTELL_INTEGRATION_SECONDARY_HOST", "127.0.0.1"),
            int(os.environ.get("UTELL_INTEGRATION_SECONDARY_PORT", "8101")),
        ),
    ]


_PARAMS = _load_simulator_params()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _activate_app(bridge: IOSBridgeClient, bundle_id: str) -> None:
    """Bring the app to the foreground via WDA activate endpoint.

    Needed when a system alert (e.g. Apple account verification) pushes the
    app to the background after simctl launch.
    """
    if bridge.session_id is None:
        return
    bridge._post(
        f"/session/{bridge.session_id}/wda/apps/activate",
        {"bundleId": bundle_id},
    )
    time.sleep(1)


def _wait_for_ui(
    bridge: IOSBridgeClient,
    identifiers: tuple[str, ...],
    timeout: float = 10.0,
    poll: float = 1.0,
) -> str:
    """Poll source XML until one of *identifiers* appears or *timeout* elapses.

    Returns the last source XML for the caller to assert on.
    """
    deadline = time.monotonic() + timeout
    source = ""
    while time.monotonic() < deadline:
        source = bridge.get_source()
        if any(ui_parser.element_exists(source, uid) for uid in identifiers):
            return source
        time.sleep(poll)
    return source


def _is_app_foregrounded(source: str, bundle_id: str) -> bool:
    """Return True if the accessibility tree belongs to the target app."""
    return bundle_id in source


# ---------------------------------------------------------------------------
# Test 1: Full lifecycle on both simulators (parametrized)
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.parametrize(
    ("host", "port"),
    _PARAMS,
    ids=["primary", "secondary"],
)
def test_lifecycle_on_both_simulators(
    integration_require_app: None,
    integration_bundle_id: str,
    host: str,
    port: int,
) -> None:
    """Full app lifecycle (health, launch, source, terminate) on each simulator."""
    bridge = IOSBridgeClient(bundle_id=integration_bundle_id, host=host, port=port)
    try:
        health = bridge.health_check()
        assert health["ready"] is True

        launch = bridge.launch_app()
        assert launch["status"] == "ok"

        source = bridge.get_source()
        assert isinstance(source, str)
        assert "XCUIElementTypeApplication" in source

        terminate = bridge.terminate_app()
        assert terminate["status"] == "ok"
    finally:
        if bridge.session_id is not None:
            bridge.delete_session()


# ---------------------------------------------------------------------------
# Test 2: Find tab or login identifiers on both simulators
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.parametrize(
    ("host", "port"),
    _PARAMS,
    ids=["primary", "secondary"],
)
def test_find_tabs_on_both_simulators(
    integration_require_app: None,
    integration_bundle_id: str,
    integration_foreground_ids: tuple[str, ...],
    host: str,
    port: int,
) -> None:
    """After launch, the source XML contains tab bar or login identifiers."""
    bridge = IOSBridgeClient(bundle_id=integration_bundle_id, host=host, port=port)
    try:
        bridge.launch_app()
        _activate_app(bridge, integration_bundle_id)

        foreground_ids = integration_foreground_ids
        source = _wait_for_ui(bridge, foreground_ids)
        assert isinstance(source, str)
        assert len(source) > 0
        assert _is_app_foregrounded(source, integration_bundle_id), (
            "App not in foreground; source belongs to a different process"
        )

        has_expected = any(
            ui_parser.element_exists(source, uid) for uid in foreground_ids
        )
        if foreground_ids:
            assert has_expected, (
                "Source XML contains none of the expected foreground identifiers; "
                "app may not have loaded correctly"
            )

        bridge.terminate_app()
    finally:
        if bridge.session_id is not None:
            bridge.delete_session()


# ---------------------------------------------------------------------------
# Test 3: Simultaneous launch on both simulators via ThreadPoolExecutor
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_simultaneous_launch(
    integration_require_app: None,
    bridge_primary: IOSBridgeClient,
    bridge_secondary: IOSBridgeClient,
) -> None:
    """Launch the app on both simulators concurrently and verify both succeed."""
    bridges = [bridge_primary, bridge_secondary]
    results: dict[str, dict] = {}

    def launch_labelled(bridge: IOSBridgeClient, label: str) -> tuple[str, dict]:
        return label, bridge.launch_app()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = {
            pool.submit(launch_labelled, b, f"port_{b.port}"): b for b in bridges
        }
        for future in as_completed(futures):
            label, result = future.result()
            results[label] = result

    assert len(results) == 2, "Expected results from both simulators"
    for label, result in results.items():
        assert result["status"] == "ok", f"{label} launch failed: {result}"

    # Terminate both
    for bridge in bridges:
        bridge.terminate_app()
