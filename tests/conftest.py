"""Shared pytest fixtures for integration tests.

All fixtures read app-specific configuration from environment variables so that
integration tests are decoupled from any particular app (e.g. hp-sleeper).

Environment variables
---------------------
UTELL_BUNDLE_ID
    The bundle identifier of the iOS app under test.
    Example: ``com.hpsleeper.HpSleeper``

UTELL_INTEGRATION_HOST
    Hostname or IP of the primary WDA instance.
    Default: ``127.0.0.1``

UTELL_INTEGRATION_PORT
    Port of the primary WDA instance.
    Default: ``8100``

UTELL_INTEGRATION_SECONDARY_HOST
    Hostname or IP of the secondary WDA instance.
    Default: ``127.0.0.1``

UTELL_INTEGRATION_SECONDARY_PORT
    Port of the secondary WDA instance.
    Default: ``8101``

UTELL_INTEGRATION_TAB_COORDS
    JSON object mapping tab names to ``[x, y]`` coordinate pairs for the
    app's tab bar.  Parsed as ``dict[str, tuple[int, int]]``.
    Example: ``'{"sleep":[40,816],"ranking":[121,816],"friends":[201,816],"messages":[282,816],"profile":[362,816]}'``

UTELL_INTEGRATION_TAB_IDS
    JSON array of accessibility identifiers for tab-bar icons.
    Parsed as ``list[str]``.
    Example: ``'["tab-home","tab-ranking","tab-friends","tab-messages","tab-profile"]'``

UTELL_INTEGRATION_LOGIN_ID
    Accessibility identifier for the dev-mode sign-in button.
    Example: ``sign-in-dev``

UTELL_INTEGRATION_SEARCH_FIELD_ID
    Accessibility identifier for a text-input field (e.g. friend search).
    Example: ``friend-search-field``

UTELL_INTEGRATION_PROFILE_ELEMENT_ID
    Accessibility identifier for an element on the profile/settings screen.
    Example: ``appearance-picker``

UTELL_INTEGRATION_SIGNOUT_ID
    Accessibility identifier for the sign-out button.
    Example: ``sign-out-button``

UTELL_INTEGRATION_PERSISTENCE_TOKEN
    String token searched for in app storage during persistence tests.
    Example: ``HpSleeper``

UTELL_INTEGRATION_FOREGROUND_IDS
    JSON array of accessibility identifiers that indicate the app is
    in the foreground.  Parsed as ``tuple[str, ...]``.
    Example: ``'["tab-home","login-screen"]'``
"""

from __future__ import annotations

import json
import os

import pytest

from utell_ios.bridge_client import IOSBridgeClient


# ---------------------------------------------------------------------------
# Marker registration
# ---------------------------------------------------------------------------


def pytest_configure(config: pytest.Config) -> None:
    """Register the ``integration`` marker to suppress unknown-mark warnings."""
    config.addinivalue_line(
        "markers", "integration: integration test requiring a live simulator"
    )


# ---------------------------------------------------------------------------
# Simple env-var fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def integration_bundle_id() -> str:
    """Return the bundle ID from the environment, or empty string if unset."""
    return os.environ.get("UTELL_BUNDLE_ID", "")


@pytest.fixture()
def integration_host() -> str:
    """Return the primary WDA host (default ``127.0.0.1``)."""
    return os.environ.get("UTELL_INTEGRATION_HOST", "127.0.0.1")


@pytest.fixture()
def integration_port() -> int:
    """Return the primary WDA port (default ``8100``)."""
    return int(os.environ.get("UTELL_INTEGRATION_PORT", "8100"))


@pytest.fixture()
def integration_secondary_host() -> str:
    """Return the secondary WDA host (default ``127.0.0.1``)."""
    return os.environ.get("UTELL_INTEGRATION_SECONDARY_HOST", "127.0.0.1")


@pytest.fixture()
def integration_secondary_port() -> int:
    """Return the secondary WDA port (default ``8101``)."""
    return int(os.environ.get("UTELL_INTEGRATION_SECONDARY_PORT", "8101"))


# ---------------------------------------------------------------------------
# JSON-parsed env-var fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def integration_tab_coords() -> dict[str, tuple[int, int]]:
    """Return tab-bar coordinates parsed from the ``UTELL_INTEGRATION_TAB_COORDS`` JSON env var."""
    raw = os.environ.get("UTELL_INTEGRATION_TAB_COORDS", "")
    if not raw:
        return {}
    try:
        parsed: dict[str, list[int]] = json.loads(raw)
    except json.JSONDecodeError as exc:
        pytest.fail(f"Invalid JSON in UTELL_INTEGRATION_TAB_COORDS: {exc}")
    return {name: (coords[0], coords[1]) for name, coords in parsed.items()}


@pytest.fixture()
def integration_tab_ids() -> list[str]:
    """Return tab icon accessibility IDs parsed from ``UTELL_INTEGRATION_TAB_IDS``."""
    raw = os.environ.get("UTELL_INTEGRATION_TAB_IDS", "")
    if not raw:
        return []
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        pytest.fail(f"Invalid JSON in UTELL_INTEGRATION_TAB_IDS: {exc}")


@pytest.fixture()
def integration_login_id() -> str:
    """Return the accessibility ID for the dev-login button (default empty)."""
    return os.environ.get("UTELL_INTEGRATION_LOGIN_ID", "")


@pytest.fixture()
def integration_search_field_id() -> str:
    """Return the accessibility ID for a text-input field (default empty)."""
    return os.environ.get("UTELL_INTEGRATION_SEARCH_FIELD_ID", "")


@pytest.fixture()
def integration_profile_element_id() -> str:
    """Return the accessibility ID for a profile-screen element (default empty)."""
    return os.environ.get("UTELL_INTEGRATION_PROFILE_ELEMENT_ID", "")


@pytest.fixture()
def integration_signout_id() -> str:
    """Return the accessibility ID for the sign-out button (default empty)."""
    return os.environ.get("UTELL_INTEGRATION_SIGNOUT_ID", "")


@pytest.fixture()
def integration_persistence_token() -> str:
    """Return the persistence token string (default empty)."""
    return os.environ.get("UTELL_INTEGRATION_PERSISTENCE_TOKEN", "")


@pytest.fixture()
def integration_foreground_ids() -> tuple[str, ...]:
    """Return foreground indicator IDs parsed from ``UTELL_INTEGRATION_FOREGROUND_IDS``."""
    raw = os.environ.get("UTELL_INTEGRATION_FOREGROUND_IDS", "")
    if not raw:
        return ()
    try:
        return tuple(json.loads(raw))
    except json.JSONDecodeError as exc:
        pytest.fail(f"Invalid JSON in UTELL_INTEGRATION_FOREGROUND_IDS: {exc}")


# ---------------------------------------------------------------------------
# Guard fixture
# ---------------------------------------------------------------------------


@pytest.fixture()
def integration_require_app(integration_bundle_id: str) -> None:
    """Skip the requesting test when ``UTELL_BUNDLE_ID`` is not set."""
    if not integration_bundle_id:
        pytest.skip("UTELL_BUNDLE_ID not set; skipping integration test")


# ---------------------------------------------------------------------------
# Bridge-client fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def bridge_primary(
    integration_bundle_id: str,
    integration_host: str,
    integration_port: int,
) -> IOSBridgeClient:
    """Return a fresh ``IOSBridgeClient`` targeting the primary simulator.

    Tears down by calling ``terminate_app()`` if a session exists.
    """
    client = IOSBridgeClient(
        bundle_id=integration_bundle_id,
        host=integration_host,
        port=integration_port,
    )
    yield client
    if client.session_id is not None:
        client.terminate_app()


@pytest.fixture()
def bridge_secondary(
    integration_bundle_id: str,
    integration_secondary_host: str,
    integration_secondary_port: int,
) -> IOSBridgeClient:
    """Return a fresh ``IOSBridgeClient`` targeting the secondary simulator.

    Tears down by calling ``terminate_app()`` if a session exists.
    """
    client = IOSBridgeClient(
        bundle_id=integration_bundle_id,
        host=integration_secondary_host,
        port=integration_secondary_port,
    )
    yield client
    if client.session_id is not None:
        client.terminate_app()


@pytest.fixture()
def bridge(
    integration_bundle_id: str,
    integration_host: str,
    integration_port: int,
) -> IOSBridgeClient:
    """Return a fresh ``IOSBridgeClient`` targeting the primary simulator.

    Single-simulator client for test files that need only one connection.
    Tears down by calling ``terminate_app()`` if a session exists.
    """
    client = IOSBridgeClient(
        bundle_id=integration_bundle_id,
        host=integration_host,
        port=integration_port,
    )
    yield client
    if client.session_id is not None:
        client.terminate_app()
