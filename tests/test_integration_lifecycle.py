"""Integration tests for app lifecycle: check_environment, launch, get_source, terminate."""

from __future__ import annotations

import pytest

from utell_ios import ui_parser
from utell_ios.bridge_client import IOSBridgeClient

BUNDLE_ID = "com.hpsleeper.HpSleeper"
PRIMARY_HOST = "127.0.0.1"
PRIMARY_PORT = 8100
SECONDARY_HOST = "127.0.0.1"
SECONDARY_PORT = 8101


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
    # Teardown: ensure session is cleaned up even if a test fails mid-way.
    if client.session_id is not None:
        client.terminate_app()


@pytest.fixture()
def bridge_secondary() -> IOSBridgeClient:
    """Return a fresh IOSBridgeClient targeting the secondary simulator."""
    client = IOSBridgeClient(
        bundle_id=BUNDLE_ID, host=SECONDARY_HOST, port=SECONDARY_PORT
    )
    yield client
    if client.session_id is not None:
        client.terminate_app()


# ---------------------------------------------------------------------------
# Test 1: check_environment on both simulators
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.parametrize(
    ("host", "port"),
    [
        (PRIMARY_HOST, PRIMARY_PORT),
        (SECONDARY_HOST, SECONDARY_PORT),
    ],
    ids=["primary", "secondary"],
)
def test_check_environment(host: str, port: int) -> None:
    """WDA health_check returns ready=True on both simulators."""
    bridge = IOSBridgeClient(bundle_id=BUNDLE_ID, host=host, port=port)
    result = bridge.health_check()
    assert result["ready"] is True


# ---------------------------------------------------------------------------
# Test 2: launch_app
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_launch_app(bridge_primary: IOSBridgeClient) -> None:
    """Launching the app returns ok and sets a session_id."""
    result = bridge_primary.launch_app()
    assert result["status"] == "ok"
    assert bridge_primary.session_id is not None


# ---------------------------------------------------------------------------
# Test 3: get_source after launch
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_get_source_after_launch(bridge_primary: IOSBridgeClient) -> None:
    """get_source returns valid XML; ui_parser helpers work without error."""
    bridge_primary.launch_app()

    source = bridge_primary.get_source()
    assert isinstance(source, str)
    assert len(source) > 0
    assert "XCUIElementTypeApplication" in source

    screens = ui_parser.find_screens(source)
    assert isinstance(screens, list)

    semantic_ids = ui_parser.find_semantic_ids(source)
    assert isinstance(semantic_ids, list)


# ---------------------------------------------------------------------------
# Test 4: terminate_app
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_terminate_app(bridge_primary: IOSBridgeClient) -> None:
    """Terminating the app returns ok."""
    bridge_primary.launch_app()

    result = bridge_primary.terminate_app()
    assert result["status"] == "ok"
    assert bridge_primary.session_id is None


# ---------------------------------------------------------------------------
# Test 5: full lifecycle in sequence
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_lifecycle_full_cycle(bridge_primary: IOSBridgeClient) -> None:
    """Sequential health_check -> launch -> get_source -> terminate all succeed."""
    # Step 1: health check
    health = bridge_primary.health_check()
    assert health["ready"] is True

    # Step 2: launch
    launch = bridge_primary.launch_app()
    assert launch["status"] == "ok"
    assert bridge_primary.session_id is not None

    # Step 3: get source
    source = bridge_primary.get_source()
    assert isinstance(source, str)
    assert len(source) > 0
    assert "XCUIElementTypeApplication" in source

    # Step 4: terminate
    terminate = bridge_primary.terminate_app()
    assert terminate["status"] == "ok"
    assert bridge_primary.session_id is None
