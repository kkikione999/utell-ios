# Plan: utell-ios MCP Server

## Goal
Build a Python MCP Server (utell-ios) that wraps WebDriverAgent + iOS simulator control into MCP Tools, enabling AI agents to perform live testing on iOS simulator apps via the standard MCP protocol.

## Scope
- **In:**
  - MCP Server project skeleton (pyproject.toml, src/utell_ios/ package structure)
  - Core Bridge Client (wrapping WDA HTTP protocol: session management, element finding, tap, input, swipe, app lifecycle)
  - UI tree parsing utilities (source XML extraction, screen/identifier extraction, element bounds)
  - Persistence verification module (simulator data root resolution, ripgrep-based storage search)
  - MCP Tools exposing: environment check, app lifecycle (launch/terminate), UI perception (get source, find elements), interaction (tap, input, swipe, clear), persistence verification
  - Proxy bypass handling for all localhost WDA communication
  - Session auto-recovery (self-heal when WDA session expires)
  - Stale Element protection (re-find before interaction)
  - MCP Server configuration template for Claude Code / Cursor integration
  - Unit tests for Bridge Client core methods
  - README with configuration and integration instructions

- **Out:**
  - App code or accessibility identifier setup (user's responsibility)
  - Flutter/SwiftUI build scripts (user customizes per project)
  - CI/CD integration
  - Appium wrapper
  - Real device support
  - Shell scripts from harness.md (check_env.sh, start_wda.sh, build_and_install.sh) -- these are user-side operations, not part of the MCP server

## Done when
1. `pip install -e .` succeeds and the MCP server can be started via stdio transport
2. Each MCP Tool can be independently called and returns structured JSON results
3. Bridge Client core methods have unit tests (session, find, tap, input, swipe, app lifecycle)
4. Project includes a README explaining how to configure and integrate with Claude Code / Cursor

## Phases

### Phase 1 -- Project Skeleton and Bridge Client
- **Files:**
  - `pyproject.toml`
  - `src/utell_ios/__init__.py`
  - `src/utell_ios/bridge_client.py`
  - `src/utell_ios/proxy.py`
- **Depends on:** none
- **Actions:**
  1. Create `pyproject.toml` with: project name `utell-ios`, minimum Python 3.9, dependency on `mcp` SDK (via `mcp[cli]` or appropriate extra), pytest/dev dependencies, `pip install -e .` entry point that exposes a `utell-ios` console script pointing to `utell_ios.server:main`. Use `src/utell_ios/` as the package root.
  2. Create `src/utell_ios/__init__.py` exporting `IOSBridgeClient` and version string.
  3. Create `src/utell_ios/proxy.py` containing a single function `build_opener(host: str) -> urllib.request.OpenerDirector` that returns a `ProxyHandler({})` opener when host is localhost/127.0.0.1/::1, otherwise returns a default opener. This centralizes proxy-bypass logic.
  4. Create `src/utell_ios/bridge_client.py` containing the `IOSBridgeClient` class, adapted from harness.md Step 4, with these specific adjustments:
     - Add `from __future__ import annotations` at the top (required for Python 3.9 compatibility with `str | None` type hints).
     - Use `self._opener` built from `proxy.build_opener(self.host)` in `__init__`, rather than constructing a new opener per request.
     - All HTTP methods (`_request`, `_get`, `_post`, `_delete`) go through `self._opener`.
     - Include all methods from harness.md: `create_session`, `delete_session`, `ensure_session`, `get_source`, `health_check`, `find_element`, `find_elements`, `tap`, `tap_coordinates`, `input_text`, `clear_text`, `swipe`, `launch_app`, `terminate_app`, `_retry_once_on_invalid_session`.
     - W3C element ID fallback: `find_element` and `find_elements` check both `ELEMENT` and `element-6066-11e4-a52e-4f735466cecf` keys.
     - `launch_app` uses `xcrun simctl launch booted <bundle_id>` followed by WDA session creation.
     - `terminate_app` uses `xcrun simctl terminate booted <bundle_id>` followed by session deletion.
- **Post-conditions:**
  - `pip install -e .` succeeds with no errors.
  - `IOSBridgeClient` class is importable from `utell_ios.bridge_client`.
  - `build_opener` is importable from `utell_ios.proxy`.

### Phase 2 -- UI Tree Parsing and Persistence Verification
- **Files:**
  - `src/utell_ios/ui_parser.py`
  - `src/utell_ios/persistence.py`
- **Depends on:** Phase 1
- **Actions:**
  1. Create `src/utell_ios/ui_parser.py` containing pure functions adapted from harness.md Step 7:
     - `find_screens(source_xml: str) -> list[str]` -- extract screen identifiers via regex `screen\.([A-Za-z0-9_]+)`.
     - `find_semantic_ids(source_xml: str) -> list[tuple[str, str]]` -- extract all identifiers via regex matching `identifier="..."` and `name="..."`.
     - `element_exists(source_xml: str, identifier: str) -> bool` -- check if identifier appears in source XML.
     - `get_element_bounds(source_xml: str, identifier: str) -> tuple[int, int] | None` -- parse rect attribute to compute center coordinates.
  2. Create `src/utell_ios/persistence.py` containing functions adapted from harness.md Step 9:
     - `get_simulator_data_root(bundle_id: str) -> str` -- run `xcrun simctl get_app_container booted <bundle_id> data`, with fallback to manual path construction from `xcrun simctl list devices booted`.
     - `search_token_in_storage(data_root: str, token: str) -> dict` -- run `rg -a -F -n <token> <data_root>`, return `{"found": bool, "matches": list[str], "count": int}`.
     - `verify_persistence(bundle_id: str, token: str, expected_format: str | None = None) -> dict` -- full persistence verification returning `{"pass": bool, "level": str, "detail": str, "matches": list}`.
- **Post-conditions:**
  - `ui_parser` and `persistence` modules importable from `utell_ios`.
  - All functions accept and return the exact types specified above.

### Phase 3 -- MCP Server and Tool Definitions
- **Files:**
  - `src/utell_ios/server.py`
- **Depends on:** Phase 1, Phase 2
- **Actions:**
  1. Create `src/utell_ios/server.py` containing the MCP server using the `mcp` Python SDK:
     - Instantiate `mcp.server.Server("utell-ios")` (or use `mcp.server.FastMCP` if available; prefer FastMCP for simpler decorator-based tool registration).
     - Store a module-level `IOSBridgeClient` instance, initialized lazily or via server lifecycle. The `bundle_id` is read from environment variable `UTELL_BUNDLE_ID` (required). `UTELL_WDA_HOST` defaults to `127.0.0.1`, `UTELL_WDA_PORT` defaults to `8100`.
     - Implement a `main()` function that creates the server and runs it with stdio transport. Register this as a console script entry point in pyproject.toml: `utell-ios = utell_ios.server:main`.
  2. Register the following MCP tools (each as a decorated function). Each tool returns a structured dict result:
     - **`ios_check_environment`** -- calls `bridge.health_check()`. Returns `{"ready": bool, "wda_state": dict}`.
     - **`ios_launch_app`** -- calls `bridge.launch_app()`. Returns `{"success": bool, "session_id": str | None}`.
     - **`ios_terminate_app`** -- calls `bridge.terminate_app()`. Returns `{"success": bool}`.
     - **`ios_get_source`** -- calls `bridge.get_source()`, then runs `ui_parser.find_screens` and `ui_parser.find_semantic_ids` on the result. Returns `{"source_length": int, "screens": list[str], "semantic_ids": list, "source_preview": str}` (source_preview is first 2000 chars).
     - **`ios_find_element`** -- params: `strategy: str, value: str`. Calls `bridge.find_element(strategy, value)`. Returns `{"found": bool, "element_id": str | None}`.
     - **`ios_find_elements`** -- params: `strategy: str, value: str`. Calls `bridge.find_elements(strategy, value)`. Returns `{"found": bool, "count": int, "element_ids": list[str]}`.
     - **`ios_tap`** -- params: `element_id: str`. Calls `bridge.tap(element_id)`. Returns `{"success": bool}`. Wraps the tap in `_retry_once_on_invalid_session` logic.
     - **`ios_tap_coordinates`** -- params: `x: int, y: int`. Calls `bridge.tap_coordinates(x, y)`. Returns `{"success": bool}`.
     - **`ios_input_text`** -- params: `element_id: str, text: str`. Re-finds the element first (stale protection: use the same strategy/value that originally found it -- accept `strategy` and `value` params alongside `text` for re-finding). If re-find fails, fall back to the provided element_id. Then calls `bridge.input_text(element_id, text)`. Returns `{"success": bool, "element_refound": bool}`.
     - **`ios_clear_text`** -- params: `element_id: str`. Calls `bridge.clear_text(element_id)`. Returns `{"success": bool}`.
     - **`ios_swipe`** -- params: `x1: int, y1: int, x2: int, y2: int, duration_ms: int = 500`. Calls `bridge.swipe(x1, y1, x2, y2, duration_ms)`. Returns `{"success": bool}`.
     - **`ios_element_exists`** -- params: `identifier: str`. Calls `bridge.get_source()` then `ui_parser.element_exists(source, identifier)`. Returns `{"exists": bool}`.
     - **`ios_get_element_bounds`** -- params: `identifier: str`. Calls `bridge.get_source()` then `ui_parser.get_element_bounds(source, identifier)`. Returns `{"found": bool, "x": int | None, "y": int | None}`.
     - **`ios_verify_persistence`** -- params: `token: str, expected_format: str | None = None`. Calls `persistence.verify_persistence(bundle_id, token, expected_format)`. Returns the full result dict from that function.
  3. All tool functions must handle exceptions gracefully: catch any exception, return `{"success": false, "error": str(exception)}` instead of crashing the MCP server.
  4. All tool functions must call `bridge.ensure_session()` before any WDA-dependent operation, ensuring auto-recovery from expired sessions.
- **Post-conditions:**
  - `utell-ios` console script entry point is registered and starts the MCP server on stdio.
  - All 14 MCP tools are registered and discoverable.
  - Each tool returns structured dict results, never raises exceptions to the MCP caller.

### Phase 4 -- Unit Tests
- **Files:**
  - `tests/__init__.py`
  - `tests/test_bridge_client.py`
  - `tests/test_ui_parser.py`
  - `tests/test_persistence.py`
  - `tests/test_server_tools.py`
- **Depends on:** Phase 1, Phase 2, Phase 3
- **Actions:**
  1. Create `tests/__init__.py` (empty).
  2. Create `tests/test_bridge_client.py` with tests using `unittest.mock.patch` to mock `urllib.request.OpenerDirector.open` and `subprocess.run`:
     - `test_create_session_success` -- mock HTTP 200 response with session ID, verify `session_id` is set.
     - `test_create_session_error` -- mock HTTP 500, verify error status returned.
     - `test_delete_session` -- verify session cleanup.
     - `test_ensure_session_creates_new` -- verify creates session when `session_id` is None.
     - `test_ensure_session_reuses_existing` -- verify no new session when `session_id` is set.
     - `test_health_check_ready` -- mock status endpoint returning `{"value": {"ready": true}}`.
     - `test_find_element_with_legacy_key` -- mock response using `ELEMENT` key.
     - `test_find_element_with_w3c_key` -- mock response using `element-6066-11e4-a52e-4f735466cecf` key.
     - `test_tap_success` -- mock click endpoint.
     - `test_input_text_success` -- mock value endpoint.
     - `test_swipe_success` -- mock actions endpoint.
     - `test_launch_app` -- mock `subprocess.run` for simctl launch and session creation.
     - `test_terminate_app` -- mock `subprocess.run` for simctl terminate and session deletion.
     - `test_proxy_bypass_localhost` -- verify `build_opener("127.0.0.1")` returns ProxyHandler-based opener.
     - `test_proxy_bypass_remote` -- verify `build_opener("192.168.1.1")` returns default opener.
  3. Create `tests/test_ui_parser.py` with tests using sample XML strings:
     - `test_find_screens` -- provide XML with `screen.home`, `screen.settings`, verify both returned.
     - `test_find_semantic_ids` -- provide XML with `identifier="login_button"`, verify extracted.
     - `test_element_exists_true` and `test_element_exists_false`.
     - `test_get_element_bounds` -- provide XML with known rect, verify center calculation.
  4. Create `tests/test_persistence.py` with tests mocking `subprocess.run`:
     - `test_search_token_found` -- mock ripgrep returning matches.
     - `test_search_token_not_found` -- mock ripgrep returning exit code 1.
     - `test_verify_persistence_full_pass` -- token found in storage.
     - `test_verify_persistence_partial` -- raw token found but format not applied.
     - `test_get_simulator_data_root` -- mock `xcrun simctl get_app_container` success path.
  5. Create `tests/test_server_tools.py` with integration-style tests mocking the bridge client:
     - `test_check_environment_tool` -- mock bridge.health_check, verify tool returns structured result.
     - `test_get_source_tool` -- mock bridge.get_source, verify tool returns screens and semantic_ids.
     - `test_find_element_tool` -- mock bridge.find_element.
     - `test_input_text_stale_protection` -- verify element is re-found before input.
- **Post-conditions:**
  - `pytest` runs all tests with zero failures.
  - Bridge client, UI parser, persistence, and server tools each have dedicated test files.
  - Tests cover proxy bypass, session management, element finding (both key formats), all interactions, and error paths.

### Phase 5 -- README and Integration Configuration
- **Files:**
  - `README.md`
  - `examples/mcp_config_claude_code.json`
  - `examples/mcp_config_cursor.json`
- **Depends on:** Phase 3
- **Actions:**
  1. Create `README.md` with sections:
     - Project overview (one paragraph).
     - Prerequisites (Python 3.9+, WDA installed, iOS simulator, ripgrep).
     - Installation: `pip install -e .`.
     - Configuration: environment variables `UTELL_BUNDLE_ID`, `UTELL_WDA_HOST`, `UTELL_WDA_PORT`.
     - Running the server: `utell-ios` command.
     - MCP Tool reference table (tool name, params, return shape).
     - Integration with Claude Code: show JSON snippet for `claude_desktop_config.json` or `.claude.json`.
     - Integration with Cursor: show JSON snippet for Cursor MCP settings.
  2. Create `examples/mcp_config_claude_code.json` with a ready-to-copy config block:
     ```json
     {
       "mcpServers": {
         "utell-ios": {
           "command": "utell-ios",
           "env": {
             "UTELL_BUNDLE_ID": "com.example.yourapp"
           }
         }
       }
     }
     ```
  3. Create `examples/mcp_config_cursor.json` with equivalent Cursor-format config.
- **Post-conditions:**
  - README explains installation, configuration, all tools, and integration.
  - Example config files are valid JSON and ready to copy.

## Forbidden
- `harness.md` -- reference document, must not be modified.
- No `requests`, `httpx`, or any external HTTP library; only `urllib` from stdlib.
- No Appium imports or dependencies.
- No real device support code.
- No build scripts for Flutter/SwiftUI (user customizes these).
- Every `.py` file must include `from __future__ import annotations` as its first non-docstring line for Python 3.9 compatibility with `str | None` and `dict | None` type hints.

## Test/verify command
```bash
# Install the package
pip install -e .

# Run all tests
pytest tests/ -v

# Verify the MCP server starts (will block on stdio; kill with Ctrl-C after confirming startup message)
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"test","version":"0.1.0"}}}' | timeout 3 utell-ios || true
```
