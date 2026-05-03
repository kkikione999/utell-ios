"""Phase 3 -- Integration tests for UI interaction and navigation.

Exercises: ios_find_element, ios_find_elements, ios_tap,
ios_tap_coordinates, ios_input_text, ios_clear_text, ios_swipe,
ios_element_exists, ios_get_element_bounds (9 of 14 tools).
"""

from __future__ import annotations

import os
import time
from urllib import error, request

import pytest

from utell_ios import ui_parser
from utell_ios.bridge_client import IOSBridgeClient

BUNDLE_ID = "com.hpsleeper.HpSleeper"
HOST = "127.0.0.1"
PORT = 8100
BACKEND_HEALTH_URL = os.environ.get("BACKEND_URL", "http://localhost:3000") + "/health"

# Approximate tab-bar centre coordinates (iPhone 16 Pro).
TAB_COORDS = {
    "sleep": (40, 816),
    "ranking": (121, 816),
    "friends": (201, 816),
    "messages": (282, 816),
    "profile": (362, 816),
}

# Correct accessibility identifiers from hp-sleeper-ui source.
TAB_ICON_IDS = [
    "tab-home",
    "tab-ranking",
    "tab-friends",
    "tab-messages",
    "tab-profile",
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _backend_is_healthy() -> bool:
    """Return True if the backend health endpoint responds with 200."""
    try:
        req = request.Request(BACKEND_HEALTH_URL, method="GET")
        with request.urlopen(req, timeout=5) as resp:
            return resp.status == 200
    except (error.URLError, OSError):
        return False


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def bridge() -> IOSBridgeClient:
    """Return a bridge client pointing at the primary simulator."""
    return IOSBridgeClient(bundle_id=BUNDLE_ID, host=HOST, port=PORT)


@pytest.fixture()
def launched_app() -> IOSBridgeClient:
    """Launch the app (no login) and yield the client, tearing down after."""
    client = IOSBridgeClient(bundle_id=BUNDLE_ID, host=HOST, port=PORT)
    client.launch_app()
    yield client
    client.terminate_app()


@pytest.fixture()
def logged_in_app() -> IOSBridgeClient:
    """Launch the app, authenticate via dev login, yield the client.

    Cleans up the WDA session even if setup fails before yield.
    Skips the test if the backend is not reachable.
    """
    if not _backend_is_healthy():
        pytest.skip("Backend not running at http://localhost:3000 -- skipping integration tests")

    client = IOSBridgeClient(bundle_id=BUNDLE_ID, host=HOST, port=PORT)
    yielded = False
    try:
        client.launch_app()
        time.sleep(2)  # allow the app UI to settle

        # Tap the dev-mode sign-in button on the login screen.
        login_result = client.find_element("accessibility id", "sign-in-dev")
        if login_result["status"] != "ok" or not login_result.get("element_id"):
            pytest.skip("sign-in-dev button not found -- cannot authenticate")

        client.tap(login_result["element_id"])
        time.sleep(2)  # wait for login to complete and main tab view to appear

        # Navigate to the home tab so every test starts from a known state.
        client.tap_coordinates(*TAB_COORDS["sleep"])
        time.sleep(1)

        yield client
        yielded = True
    finally:
        if not yielded:
            client.terminate_app()

    if yielded:
        client.terminate_app()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_find_element_by_accessibility_id(logged_in_app: IOSBridgeClient) -> None:
    """Find the home tab icon by accessibility identifier."""
    result = logged_in_app.find_element("accessibility id", "tab-home")
    assert result["status"] == "ok", f"find_element failed: {result}"
    assert result.get("element_id"), f"element_id missing: {result}"


@pytest.mark.integration
def test_find_elements_class_name(launched_app: IOSBridgeClient) -> None:
    """Find all XCUIElementTypeButton elements in the hierarchy."""
    result = launched_app.find_elements("class name", "XCUIElementTypeButton")
    assert result["status"] == "ok", f"find_elements failed: {result}"
    assert result["count"] > 0, "Expected at least one button element"


@pytest.mark.integration
def test_tap_element(logged_in_app: IOSBridgeClient) -> None:
    """Find the ranking tab and tap it by element ID."""
    find_result = logged_in_app.find_element("accessibility id", "tab-ranking")
    assert find_result["status"] == "ok", f"find_element failed: {find_result}"
    element_id = find_result["element_id"]
    tap_result = logged_in_app.tap(element_id)
    assert tap_result["status"] == "ok", f"tap failed: {tap_result}"
    time.sleep(1)


@pytest.mark.integration
def test_tap_coordinates(launched_app: IOSBridgeClient) -> None:
    """Tap the profile tab using raw coordinates."""
    result = launched_app.tap_coordinates(362, 816)
    assert result["status"] == "ok", f"tap_coordinates failed: {result}"
    time.sleep(1)


@pytest.mark.integration
def test_element_exists_after_navigation(logged_in_app: IOSBridgeClient) -> None:
    """Navigate to profile, then check appearance-picker exists in the source."""
    logged_in_app.tap_coordinates(362, 816)
    time.sleep(1)
    source = logged_in_app.get_source()
    assert ui_parser.element_exists(source, "appearance-picker"), (
        "appearance-picker not found in source after navigating to profile"
    )


@pytest.mark.integration
def test_get_element_bounds(logged_in_app: IOSBridgeClient) -> None:
    """Navigate to profile and retrieve sign-out-button bounds."""
    logged_in_app.tap_coordinates(362, 816)
    time.sleep(1)
    source = logged_in_app.get_source()
    bounds = ui_parser.get_element_bounds(source, "sign-out-button")
    assert bounds is not None, "sign-out-button not found or has no bounds"
    x, y = bounds
    assert isinstance(x, int) and isinstance(y, int), f"Expected int coords, got {bounds}"
    assert x > 0 and y > 0, f"Expected positive coords, got {bounds}"


@pytest.mark.integration
def test_swipe(launched_app: IOSBridgeClient) -> None:
    """Perform an upward swipe gesture."""
    result = launched_app.swipe(200, 600, 200, 100, duration_ms=300)
    assert result["status"] == "ok", f"swipe failed: {result}"
    time.sleep(1)


@pytest.mark.integration
def test_input_and_clear_text(logged_in_app: IOSBridgeClient) -> None:
    """Navigate to friends tab, find the search field, input then clear text."""
    logged_in_app.tap_coordinates(201, 816)
    time.sleep(1)

    find_result = logged_in_app.find_element("accessibility id", "friend-search-field")
    if find_result["status"] != "ok" or not find_result.get("element_id"):
        pytest.skip("friend-search-field not available on this screen")

    element_id = find_result["element_id"]
    input_result = logged_in_app.input_text(element_id, "test")
    assert input_result["status"] == "ok", f"input_text failed: {input_result}"

    clear_result = logged_in_app.clear_text(element_id)
    assert clear_result["status"] == "ok", f"clear_text failed: {clear_result}"


@pytest.mark.integration
def test_tab_navigation_full(launched_app: IOSBridgeClient) -> None:
    """Sequentially tap every tab and verify the source is non-empty."""
    tab_order = ["sleep", "ranking", "friends", "messages", "profile"]
    for tab_name in tab_order:
        x, y = TAB_COORDS[tab_name]
        tap_result = launched_app.tap_coordinates(x, y)
        assert tap_result["status"] == "ok", (
            f"tap_coordinates failed for {tab_name}: {tap_result}"
        )
        time.sleep(1)
        source = launched_app.get_source()
        assert source, f"get_source returned empty after tapping {tab_name}"


@pytest.mark.integration
def test_find_all_tab_icons(logged_in_app: IOSBridgeClient) -> None:
    """Find all five tab-bar icons by accessibility identifier."""
    missing: list[str] = []
    for icon_id in TAB_ICON_IDS:
        result = logged_in_app.find_element("accessibility id", icon_id)
        if result["status"] != "ok" or not result.get("element_id"):
            missing.append(icon_id)
    assert not missing, f"Tab icons not found: {', '.join(missing)}"
