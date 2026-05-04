"""Integration tests for multi-simulator parallel operation.

Verifies that two simulators (primary on port 8100, secondary on port 8101)
can be driven concurrently without interference.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import pytest

from utell_ios import ui_parser
from utell_ios.bridge_client import IOSBridgeClient

BUNDLE_ID = "com.hpsleeper.HpSleeper"
PRIMARY_HOST = "127.0.0.1"
PRIMARY_PORT = 8100
SECONDARY_HOST = "127.0.0.1"
SECONDARY_PORT = 8101


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _activate_app(bridge: IOSBridgeClient) -> None:
    """Bring the app to the foreground via WDA activate endpoint.

    Needed when a system alert (e.g. Apple account verification) pushes the
    app to the background after simctl launch.
    """
    if bridge.session_id is None:
        return
    bridge._post(
        f"/session/{bridge.session_id}/wda/apps/activate",
        {"bundleId": BUNDLE_ID},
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


def _is_app_foregrounded(source: str) -> bool:
    """Return True if the accessibility tree belongs to the target app."""
    return BUNDLE_ID in source


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def bridge_primary() -> IOSBridgeClient:
    """Return a fresh IOSBridgeClient targeting the primary simulator."""
    client = IOSBridgeClient(
        bundle_id=BUNDLE_ID, host=PRIMARY_HOST, port=PRIMARY_PORT
    )
    yield client
    client.terminate_app()


@pytest.fixture()
def bridge_secondary() -> IOSBridgeClient:
    """Return a fresh IOSBridgeClient targeting the secondary simulator."""
    client = IOSBridgeClient(
        bundle_id=BUNDLE_ID, host=SECONDARY_HOST, port=SECONDARY_PORT
    )
    yield client
    client.terminate_app()


# ---------------------------------------------------------------------------
# Test 1: Full lifecycle on both simulators (parametrized)
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.parametrize(
    ("port",),
    [(PRIMARY_PORT,), (SECONDARY_PORT,)],
    ids=["primary", "secondary"],
)
def test_lifecycle_on_both_simulators(port: int) -> None:
    """Full app lifecycle (health, launch, source, terminate) on each simulator."""
    bridge = IOSBridgeClient(bundle_id=BUNDLE_ID, host="127.0.0.1", port=port)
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
    ("port",),
    [(PRIMARY_PORT,), (SECONDARY_PORT,)],
    ids=["primary", "secondary"],
)
def test_find_tabs_on_both_simulators(port: int) -> None:
    """After launch, the source XML contains tab bar or login identifiers."""
    bridge = IOSBridgeClient(bundle_id=BUNDLE_ID, host="127.0.0.1", port=port)
    try:
        bridge.launch_app()
        _activate_app(bridge)

        # Accept logged-in tabs, login screen, or Apple sign-in button
        source = _wait_for_ui(bridge, ("tab-home", "login-screen"))
        assert isinstance(source, str)
        assert len(source) > 0
        assert _is_app_foregrounded(source), (
            "App not in foreground; source belongs to a different process"
        )

        has_tabs = ui_parser.element_exists(source, "tab-home")
        has_login = ui_parser.element_exists(source, "login-screen")
        assert has_tabs or has_login, (
            "Source XML contains neither 'tab-home' nor 'login-screen'; "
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
