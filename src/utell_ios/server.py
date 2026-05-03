"""MCP Server exposing iOS simulator automation tools via the MCP protocol."""

from __future__ import annotations

import os
from typing import Any

from mcp.server.fastmcp import FastMCP

from utell_ios import persistence, ui_parser
from utell_ios.bridge_client import IOSBridgeClient

# ---------------------------------------------------------------------------
# Module-level state
# ---------------------------------------------------------------------------

_bridge: IOSBridgeClient | None = None


def _get_bridge() -> IOSBridgeClient:
    """Return the lazily-created singleton ``IOSBridgeClient``."""
    global _bridge
    if _bridge is None:
        bundle_id = os.environ.get("UTELL_BUNDLE_ID", "")
        if not bundle_id:
            raise EnvironmentError(
                "UTELL_BUNDLE_ID environment variable is required"
            )
        host = os.environ.get("UTELL_WDA_HOST", "127.0.0.1")
        port = int(os.environ.get("UTELL_WDA_PORT", "8100"))
        _bridge = IOSBridgeClient(
            bundle_id=bundle_id, host=host, port=port,
        )
    return _bridge


# ---------------------------------------------------------------------------
# MCP server instance
# ---------------------------------------------------------------------------

mcp = FastMCP("utell-ios")


# ---------------------------------------------------------------------------
# Tool definitions
# ---------------------------------------------------------------------------


@mcp.tool()
def ios_check_environment() -> dict[str, Any]:
    """Check whether the iOS automation environment is ready.

    Verifies WebDriverAgent connectivity and returns its status.

    Returns:
        ``{"ready": bool, "wda_state": dict}``
    """
    try:
        bridge = _get_bridge()
        result = bridge.health_check()
        return {"success": True, "ready": result.get("ready", False), "wda_state": result}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


@mcp.tool()
def ios_launch_app() -> dict[str, Any]:
    """Launch the target app on the booted iOS simulator.

    Starts the app via ``xcrun simctl launch`` and creates a new WDA session.

    Returns:
        ``{"success": bool, "session_id": str | None}``
    """
    try:
        bridge = _get_bridge()
        result = bridge.launch_app()
        success = result.get("status") == "ok"
        return {"success": success, "session_id": bridge.session_id}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


@mcp.tool()
def ios_terminate_app() -> dict[str, Any]:
    """Terminate the target app on the booted iOS simulator.

    Kills the app via ``xcrun simctl terminate`` and deletes the WDA session.

    Returns:
        ``{"success": bool}``
    """
    try:
        bridge = _get_bridge()
        bridge.terminate_app()
        return {"success": True}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


@mcp.tool()
def ios_get_source() -> dict[str, Any]:
    """Retrieve the full UI accessibility tree of the running app.

    Fetches the XML source, then extracts screen identifiers and semantic IDs.

    Returns:
        ``{"source_length": int, "screens": list[str],
        "semantic_ids": list, "source_preview": str}``
        where *source_preview* is the first 2000 characters of the XML.
    """
    try:
        bridge = _get_bridge()
        bridge.ensure_session()
        source = bridge.get_source()
        screens = ui_parser.find_screens(source)
        semantic_ids = ui_parser.find_semantic_ids(source)
        return {
            "success": True,
            "source_length": len(source),
            "screens": screens,
            "semantic_ids": semantic_ids,
            "source_preview": source[:2000],
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}


@mcp.tool()
def ios_find_element(strategy: str, value: str) -> dict[str, Any]:
    """Find a single UI element using the given locator strategy.

    Args:
        strategy: Locator strategy (e.g. ``"accessibility id"``,
            ``"xpath"``, ``"class name"``).
        value: The locator value to search for.

    Returns:
        ``{"found": bool, "element_id": str | None}``
    """
    try:
        bridge = _get_bridge()
        result = bridge.find_element(strategy, value)
        found = result.get("status") == "ok"
        return {"success": True, "found": found, "element_id": result.get("element_id")}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


@mcp.tool()
def ios_find_elements(strategy: str, value: str) -> dict[str, Any]:
    """Find multiple UI elements using the given locator strategy.

    Args:
        strategy: Locator strategy (e.g. ``"accessibility id"``,
            ``"xpath"``, ``"class name"``).
        value: The locator value to search for.

    Returns:
        ``{"found": bool, "count": int, "element_ids": list[str]}``
    """
    try:
        bridge = _get_bridge()
        result = bridge.find_elements(strategy, value)
        found = result.get("status") == "ok"
        count = result.get("count", 0)
        elements = result.get("elements", [])
        element_ids = [
            e.get("element_id") for e in elements if e.get("element_id")
        ]
        return {"success": True, "found": found, "count": count, "element_ids": element_ids}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


@mcp.tool()
def ios_tap(element_id: str) -> dict[str, Any]:
    """Tap a UI element by its element ID.

    Args:
        element_id: The WDA element identifier to tap.

    Returns:
        ``{"success": bool}``
    """
    try:
        bridge = _get_bridge()
        result = bridge._retry_once_on_invalid_session(lambda: bridge.tap(element_id))
        success = result.get("status") == "ok"
        return {"success": success}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


@mcp.tool()
def ios_tap_coordinates(x: int, y: int) -> dict[str, Any]:
    """Tap at the specified screen coordinates.

    Args:
        x: Horizontal coordinate.
        y: Vertical coordinate.

    Returns:
        ``{"success": bool}``
    """
    try:
        bridge = _get_bridge()
        result = bridge.tap_coordinates(x, y)
        success = result.get("status") == "ok"
        return {"success": success}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


@mcp.tool()
def ios_input_text(
    element_id: str,
    text: str,
    strategy: str = "",
    value: str = "",
) -> dict[str, Any]:
    """Input text into a UI element, with optional stale-element protection.

    If *strategy* and *value* are provided, the element is re-found before
    typing.  If re-finding fails, the original *element_id* is used as a
    fallback.

    Args:
        element_id: The WDA element identifier.
        text: The text to type.
        strategy: Optional locator strategy for re-finding the element.
        value: Optional locator value for re-finding the element.

    Returns:
        ``{"success": bool, "element_refound": bool}``
    """
    try:
        bridge = _get_bridge()
        element_refound = False
        effective_id = element_id

        if strategy and value:
            find_result = bridge.find_element(strategy, value)
            if find_result.get("status") == "ok" and find_result.get(
                "element_id"
            ):
                effective_id = find_result["element_id"]
                element_refound = True

        result = bridge.input_text(effective_id, text)
        success = result.get("status") == "ok"
        return {"success": success, "element_refound": element_refound}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


@mcp.tool()
def ios_clear_text(element_id: str) -> dict[str, Any]:
    """Clear text in a UI element.

    Args:
        element_id: The WDA element identifier to clear.

    Returns:
        ``{"success": bool}``
    """
    try:
        bridge = _get_bridge()
        result = bridge.clear_text(element_id)
        success = result.get("status") == "ok"
        return {"success": success}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


@mcp.tool()
def ios_swipe(
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    duration_ms: int = 500,
) -> dict[str, Any]:
    """Perform a swipe gesture between two points.

    Args:
        x1: Start horizontal coordinate.
        y1: Start vertical coordinate.
        x2: End horizontal coordinate.
        y2: End vertical coordinate.
        duration_ms: Duration of the swipe in milliseconds (default 500).

    Returns:
        ``{"success": bool}``
    """
    try:
        bridge = _get_bridge()
        result = bridge.swipe(x1, y1, x2, y2, duration_ms)
        success = result.get("status") == "ok"
        return {"success": success}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


@mcp.tool()
def ios_element_exists(identifier: str) -> dict[str, Any]:
    """Check whether an element with the given identifier exists in the UI tree.

    Args:
        identifier: The accessibility identifier or name to search for.

    Returns:
        ``{"exists": bool}``
    """
    try:
        bridge = _get_bridge()
        bridge.ensure_session()
        source = bridge.get_source()
        exists = ui_parser.element_exists(source, identifier)
        return {"success": True, "exists": exists}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


@mcp.tool()
def ios_get_element_bounds(identifier: str) -> dict[str, Any]:
    """Get the center coordinates of an element by its identifier.

    Args:
        identifier: The accessibility identifier or name to search for.

    Returns:
        ``{"found": bool, "x": int | None, "y": int | None}``
    """
    try:
        bridge = _get_bridge()
        bridge.ensure_session()
        source = bridge.get_source()
        bounds = ui_parser.get_element_bounds(source, identifier)
        if bounds is not None:
            return {"success": True, "found": True, "x": bounds[0], "y": bounds[1]}
        return {"success": True, "found": False, "x": None, "y": None}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


@mcp.tool()
def ios_verify_persistence(
    token: str,
    expected_format: str = "",
) -> dict[str, Any]:
    """Verify that a token is persisted in the app's simulator data storage.

    Uses ripgrep to search for the token (and optionally its formatted form)
    inside the app's data directory on the booted simulator.

    Args:
        token: The raw token string to search for.
        expected_format: Optional formatted version of the token to search
            for first.

    Returns:
        The full verification result dict with keys ``pass``, ``level``,
        ``detail``, and ``matches``.
    """
    try:
        bridge = _get_bridge()
        result = persistence.verify_persistence(
            bundle_id=bridge.bundle_id,
            token=token,
            expected_format=expected_format or None,
        )
        return {**result, "success": True}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    """Start the utell-ios MCP server on stdio transport."""
    mcp.run(transport="stdio")
