"""Integration tests for UI interaction and navigation.

Exercises: ios_find_element, ios_find_elements, ios_tap,
ios_tap_coordinates, ios_input_text, ios_clear_text, ios_swipe,
ios_element_exists, ios_get_element_bounds (9 of 14 tools).

All app-specific values (bundle ID, tab coordinates, accessibility IDs)
are injected via conftest fixtures from environment variables.
"""

from __future__ import annotations

import os
import time
from urllib import error, request

import pytest

from utell_ios import ui_parser
from utell_ios.bridge_client import IOSBridgeClient

BACKEND_HEALTH_URL = os.environ.get("BACKEND_URL", "http://localhost:3000") + "/health"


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


@pytest.fixture()
def launched_app(
    integration_bundle_id: str,
    integration_host: str,
    integration_port: int,
) -> IOSBridgeClient:
    """Launch the app (no login) and yield the client, tearing down after."""
    client = IOSBridgeClient(
        bundle_id=integration_bundle_id,
        host=integration_host,
        port=integration_port,
    )
    client.launch_app()
    yield client
    client.terminate_app()


@pytest.fixture()
def logged_in_app(
    integration_bundle_id: str,
    integration_host: str,
    integration_port: int,
    integration_login_id: str,
    integration_tab_coords: dict[str, tuple[int, int]],
) -> IOSBridgeClient:
    """Launch the app, authenticate via dev login, yield the client.

    Cleans up the WDA session even if setup fails before yield.
    Skips the test if the backend is not reachable.
    """
    if not integration_login_id:
        pytest.skip("UTELL_INTEGRATION_LOGIN_ID not set; skipping logged-in test")
    if not integration_tab_coords:
        pytest.skip("UTELL_INTEGRATION_TAB_COORDS not set; skipping logged-in test")

    if not _backend_is_healthy():
        pytest.skip("Backend not running at http://localhost:3000 -- skipping integration tests")

    client = IOSBridgeClient(
        bundle_id=integration_bundle_id,
        host=integration_host,
        port=integration_port,
    )
    yielded = False
    try:
        client.launch_app()
        time.sleep(2)  # allow the app UI to settle

        # Tap the dev-mode sign-in button on the login screen.
        login_result = client.find_element("accessibility id", integration_login_id)
        if login_result["status"] != "ok" or not login_result.get("element_id"):
            pytest.skip(f"Login button '{integration_login_id}' not found -- cannot authenticate")

        client.tap(login_result["element_id"])
        time.sleep(2)  # wait for login to complete and main tab view to appear

        # Navigate to the home tab so every test starts from a known state.
        first_tab_name = next(iter(integration_tab_coords))
        client.tap_coordinates(*integration_tab_coords[first_tab_name])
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
def test_find_element_by_accessibility_id(
    integration_require_app: None,
    logged_in_app: IOSBridgeClient,
    integration_tab_ids: list[str],
) -> None:
    """Find the home tab icon by accessibility identifier."""
    if not integration_tab_ids:
        pytest.skip("UTELL_INTEGRATION_TAB_IDS not set; skipping test")
    result = logged_in_app.find_element("accessibility id", integration_tab_ids[0])
    assert result["status"] == "ok", f"find_element failed: {result}"
    assert result.get("element_id"), f"element_id missing: {result}"


@pytest.mark.integration
def test_find_elements_class_name(
    integration_require_app: None,
    launched_app: IOSBridgeClient,
) -> None:
    """Find all XCUIElementTypeButton elements in the hierarchy."""
    result = launched_app.find_elements("class name", "XCUIElementTypeButton")
    assert result["status"] == "ok", f"find_elements failed: {result}"
    assert result["count"] > 0, "Expected at least one button element"


@pytest.mark.integration
def test_tap_element(
    integration_require_app: None,
    logged_in_app: IOSBridgeClient,
    integration_tab_ids: list[str],
) -> None:
    """Find the ranking tab and tap it by element ID."""
    if len(integration_tab_ids) < 2:
        pytest.skip("UTELL_INTEGRATION_TAB_IDS has fewer than 2 entries; skipping test")
    find_result = logged_in_app.find_element("accessibility id", integration_tab_ids[1])
    assert find_result["status"] == "ok", f"find_element failed: {find_result}"
    element_id = find_result["element_id"]
    tap_result = logged_in_app.tap(element_id)
    assert tap_result["status"] == "ok", f"tap failed: {tap_result}"
    time.sleep(1)


@pytest.mark.integration
def test_tap_coordinates(
    integration_require_app: None,
    launched_app: IOSBridgeClient,
    integration_tab_coords: dict[str, tuple[int, int]],
) -> None:
    """Tap the profile tab using raw coordinates."""
    if "profile" not in integration_tab_coords:
        pytest.skip("UTELL_INTEGRATION_TAB_COORDS has no 'profile' entry; skipping test")
    x, y = integration_tab_coords["profile"]
    result = launched_app.tap_coordinates(x, y)
    assert result["status"] == "ok", f"tap_coordinates failed: {result}"
    time.sleep(1)


@pytest.mark.integration
def test_element_exists_after_navigation(
    integration_require_app: None,
    logged_in_app: IOSBridgeClient,
    integration_tab_coords: dict[str, tuple[int, int]],
    integration_profile_element_id: str,
) -> None:
    """Navigate to profile, then check profile element exists in the source."""
    if "profile" not in integration_tab_coords:
        pytest.skip("UTELL_INTEGRATION_TAB_COORDS has no 'profile' entry; skipping test")
    if not integration_profile_element_id:
        pytest.skip("UTELL_INTEGRATION_PROFILE_ELEMENT_ID not set; skipping test")
    x, y = integration_tab_coords["profile"]
    logged_in_app.tap_coordinates(x, y)
    time.sleep(1)
    source = logged_in_app.get_source()
    assert ui_parser.element_exists(source, integration_profile_element_id), (
        f"'{integration_profile_element_id}' not found in source after navigating to profile"
    )


@pytest.mark.integration
def test_get_element_bounds(
    integration_require_app: None,
    logged_in_app: IOSBridgeClient,
    integration_tab_coords: dict[str, tuple[int, int]],
    integration_signout_id: str,
) -> None:
    """Navigate to profile and retrieve sign-out button bounds."""
    if "profile" not in integration_tab_coords:
        pytest.skip("UTELL_INTEGRATION_TAB_COORDS has no 'profile' entry; skipping test")
    if not integration_signout_id:
        pytest.skip("UTELL_INTEGRATION_SIGNOUT_ID not set; skipping test")
    x, y = integration_tab_coords["profile"]
    logged_in_app.tap_coordinates(x, y)
    time.sleep(1)
    source = logged_in_app.get_source()
    bounds = ui_parser.get_element_bounds(source, integration_signout_id)
    assert bounds is not None, f"'{integration_signout_id}' not found or has no bounds"
    bx, by = bounds
    assert isinstance(bx, int) and isinstance(by, int), f"Expected int coords, got {bounds}"
    assert bx > 0 and by > 0, f"Expected positive coords, got {bounds}"


@pytest.mark.integration
def test_swipe(
    integration_require_app: None,
    launched_app: IOSBridgeClient,
) -> None:
    """Perform an upward swipe gesture."""
    result = launched_app.swipe(200, 600, 200, 100, duration_ms=300)
    assert result["status"] == "ok", f"swipe failed: {result}"
    time.sleep(1)


@pytest.mark.integration
def test_input_and_clear_text(
    integration_require_app: None,
    logged_in_app: IOSBridgeClient,
    integration_tab_coords: dict[str, tuple[int, int]],
    integration_search_field_id: str,
) -> None:
    """Navigate to friends tab, find the search field, input then clear text."""
    if "friends" not in integration_tab_coords:
        pytest.skip("UTELL_INTEGRATION_TAB_COORDS has no 'friends' entry; skipping test")
    if not integration_search_field_id:
        pytest.skip("UTELL_INTEGRATION_SEARCH_FIELD_ID not set; skipping test")
    x, y = integration_tab_coords["friends"]
    logged_in_app.tap_coordinates(x, y)
    time.sleep(1)

    find_result = logged_in_app.find_element("accessibility id", integration_search_field_id)
    if find_result["status"] != "ok" or not find_result.get("element_id"):
        pytest.skip(f"'{integration_search_field_id}' not available on this screen")

    element_id = find_result["element_id"]
    input_result = logged_in_app.input_text(element_id, "test")
    assert input_result["status"] == "ok", f"input_text failed: {input_result}"

    clear_result = logged_in_app.clear_text(element_id)
    assert clear_result["status"] == "ok", f"clear_text failed: {clear_result}"


@pytest.mark.integration
def test_tab_navigation_full(
    integration_require_app: None,
    launched_app: IOSBridgeClient,
    integration_tab_coords: dict[str, tuple[int, int]],
) -> None:
    """Sequentially tap every tab and verify the source is non-empty."""
    if not integration_tab_coords:
        pytest.skip("UTELL_INTEGRATION_TAB_COORDS not set; skipping test")
    for tab_name, (x, y) in integration_tab_coords.items():
        tap_result = launched_app.tap_coordinates(x, y)
        assert tap_result["status"] == "ok", (
            f"tap_coordinates failed for {tab_name}: {tap_result}"
        )
        time.sleep(1)
        source = launched_app.get_source()
        assert source, f"get_source returned empty after tapping {tab_name}"


@pytest.mark.integration
def test_find_all_tab_icons(
    integration_require_app: None,
    logged_in_app: IOSBridgeClient,
    integration_tab_ids: list[str],
) -> None:
    """Find all tab-bar icons by accessibility identifier."""
    if not integration_tab_ids:
        pytest.skip("UTELL_INTEGRATION_TAB_IDS not set; skipping test")
    missing: list[str] = []
    for icon_id in integration_tab_ids:
        result = logged_in_app.find_element("accessibility id", icon_id)
        if result["status"] != "ok" or not result.get("element_id"):
            missing.append(icon_id)
    assert not missing, f"Tab icons not found: {', '.join(missing)}"
