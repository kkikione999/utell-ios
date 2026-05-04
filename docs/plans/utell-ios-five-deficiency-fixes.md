# Plan: Fix five deficiencies in utell-ios

## Goal

Fix 5 deficiencies in utell-ios so it no longer produces misleading results when the app is not in the foreground, when system alerts appear, or when the app is not installed, and improve the quality of accessibility suggestions.

## Scope

- **In:**
  - Add WDA `/wda/activate` call after `simctl launch` in `bridge_client.py` `launch_app()`
  - Add foreground detection in smoke test: check top-level app bundle vs target, report fail or auto-retry if Springboard
  - Add `dismiss_alerts()` method to `bridge_client.py` that calls WDA alert dismiss endpoints
  - Call `dismiss_alerts()` during smoke test after launch step
  - Improve `_derive_identifier()` in `ui_parser.py`: deduplicate results, avoid `unnamed_*`, provide actionable guidance for unnamed elements
  - Add `ios_build_and_install` MCP tool wrapping `xcodebuild build` + `simctl install`
  - Tests for all new logic in `tests/test_bridge_client.py`, `tests/test_ui_parser.py`, `tests/test_server_tools.py`

- **Out:**
  - No changes to MCP protocol layer or transport
  - No changes to `proxy.py` or `persistence.py`
  - No new external dependencies (stdlib + existing `mcp` package only)
  - No CI/CD pipeline configuration
  - No changes to existing tool signatures (backward-compatible additions only)

## Done when

- `pytest` passes fully, covering all new logic
- `launch_app()` in `bridge_client.py` calls WDA activate after simctl launch
- `ios_smoke_test` detects Springboard foreground and reports fail or retries
- `dismiss_alerts()` exists on `IOSBridgeClient` and is called during smoke test
- `_derive_identifier()` produces no `unnamed_*` identifiers; deduplicates; gives actionable guidance
- `ios_build_and_install` tool is registered and callable
- No hardcoded paths or injection vectors in new code

## Phases

### Phase 1 -- Foreground activation in `launch_app`

- **Files:**
  - `src/utell_ios/bridge_client.py` (modify)
  - `tests/test_bridge_client.py` (modify)
- **Depends on:** none
- **Actions:**
  1. In `bridge_client.py`, add an `activate_app()` method that calls `self._post(f"/session/{self.session_id}/wda/activate", {"bundleId": self.bundle_id})`. This method must be called only when `self.session_id` is not None. Return the WDA response dict.
  2. In `bridge_client.py`, modify `launch_app()` to call `self.activate_app()` after `self.create_session()` succeeds and `self.session_id` is set. Log or ignore errors from activate (the launch itself is the critical operation; activate is best-effort).
  3. In `tests/test_bridge_client.py`, add a test `TestLaunchApp::test_launch_app_activates_foreground` that verifies `_urlopen` is called with the activate endpoint after the session is created. Use existing `_mock_http_response` helper. Assert the activate POST happens after the session POST.
  4. In `tests/test_bridge_client.py`, add a test `TestActivateApp::test_activate_app_no_session` that verifies `activate_app()` returns a dict with `status: "error"` (or similar safe result) when `session_id` is None, without making any HTTP call.
- **Post-conditions:**
  - `launch_app()` calls WDA activate after simctl launch + session creation
  - `activate_app()` is a separate public method on `IOSBridgeClient`
  - Two new tests pass

### Phase 2 -- System alert auto-dismiss

- **Files:**
  - `src/utell_ios/bridge_client.py` (modify)
  - `tests/test_bridge_client.py` (modify)
- **Depends on:** none
- **Actions:**
  1. In `bridge_client.py`, add a `dismiss_alerts()` method. It should POST to `/session/{self.session_id}/wda/alert/dismiss`. If that returns an error (no alert present), also try `/session/{self.session_id}/wda/alert/accept`. If both fail, return `{"status": "ok", "alert_present": False}` (no alert is not an error). If either succeeds, return `{"status": "ok", "alert_present": True, "action": "dismiss"|"accept"}`. Guard with `if not self.session_id: return {"status": "ok", "alert_present": False}`.
  2. In `tests/test_bridge_client.py`, add a `TestDismissAlerts` class with three tests:
     - `test_dismiss_alert_success` -- mock the dismiss endpoint returning ok, verify `alert_present: True`
     - `test_dismiss_alert_fallback_to_accept` -- mock dismiss failing, accept succeeding, verify `alert_present: True, action: "accept"`
     - `test_dismiss_alert_none_present` -- mock both returning errors, verify `alert_present: False`
- **Post-conditions:**
  - `dismiss_alerts()` method exists and handles all three scenarios
  - Three new tests pass

### Phase 3 -- Smoke test foreground detection + alert dismissal

- **Files:**
  - `src/utell_ios/server.py` (modify)
  - `src/utell_ios/ui_parser.py` (modify)
  - `tests/test_server_tools.py` (modify)
  - `tests/test_ui_parser.py` (modify)
- **Depends on:** Phase 1, Phase 2
- **Actions:**
  1. In `ui_parser.py`, add a pure function `detect_foreground_app(source_xml: str) -> str | None` that extracts the top-level `XCUIElementTypeApplication` element's `name` or `bundleId` attribute from the XML. Use `_ELEMENT_RE` to find the first `XCUIElementTypeApplication` element, then extract its `name` attribute. Returns the app name string or None if not found. Also export `SPRINGBOARD_IDENTIFIERS = frozenset({"SpringBoard", "com.apple.springboard"})`.
  2. In `tests/test_ui_parser.py`, add tests for `detect_foreground_app`:
     - Test with XML containing `name="MyApp"` -- returns `"MyApp"`
     - Test with XML containing `name="SpringBoard"` -- returns `"SpringBoard"`
     - Test with empty XML -- returns `None`
  3. In `server.py`, in `ios_smoke_test`, after step 4 (UI tree retrieval) succeeds, add a new check step 4b "foreground_detection":
     - Call `ui_parser.detect_foreground_app(source)` to get the foreground app name.
     - If the result is in `ui_parser.SPRINGBOARD_IDENTIFIERS`, set check status to `"fail"` with detail "App not in foreground; SpringBoard detected. The app may have crashed or was not installed." and optionally auto-retry once (call `bridge.launch_app()` again, then re-fetch source and re-check). If retry also shows SpringBoard, keep the fail status.
     - If the result matches `bridge.bundle_id` or is not SpringBoard, set check status to `"pass"`.
     - If the result is None (cannot determine), set check status to `"warn"`.
  4. In `server.py`, in `ios_smoke_test`, after step 3 (app launch) succeeds and before step 4 (UI tree), call `bridge.dismiss_alerts()`. Store the result in a new check `alert_dismissal` with status `"info"` and detail about whether an alert was found.
  5. In `tests/test_server_tools.py`, add a `TestSmokeTestForeground` class:
     - `test_smoke_test_springboard_detected` -- mock bridge so that `get_source` returns XML with `name="SpringBoard"`, verify the overall result contains a `foreground_detection` check with status `"fail"`.
     - `test_smoke_test_foreground_pass` -- mock bridge so that `get_source` returns XML with the target app name, verify `foreground_detection` check has status `"pass"`.
     - `test_smoke_test_alert_dismissed` -- mock bridge `dismiss_alerts` returning `{"alert_present": True}`, verify `alert_dismissal` check exists.
- **Post-conditions:**
  - `detect_foreground_app()` pure function in `ui_parser.py` with tests
  - Smoke test detects SpringBoard and fails accordingly
  - Smoke test calls `dismiss_alerts()` between launch and UI tree retrieval
  - All new server tool tests pass

### Phase 4 -- Suggestion quality improvement

- **Files:**
  - `src/utell_ios/ui_parser.py` (modify)
  - `tests/test_ui_parser.py` (modify)
- **Depends on:** none
- **Actions:**
  1. In `ui_parser.py`, modify `_derive_identifier(name, element_type)` so that when `name` is empty, it returns a more actionable identifier pattern: `f"set_accessibility_id_for_{type_suffix}"` instead of `f"unnamed_{type_suffix}"`. This tells developers what to do rather than just labeling it unnamed.
  2. In `ui_parser.py`, modify `analyze_accessibility()` to deduplicate the `missing` list by `suggested_id`. Before returning, filter so that each `suggested_id` appears only once, keeping the first occurrence. This avoids repetitive suggestions when multiple unnamed buttons exist.
  3. In `ui_parser.py`, in `analyze_accessibility()`, for elements with an empty name, set the `name` field in the missing dict to `""` (empty string) instead of `"(unnamed)"`, and add a new field `guidance` with value `"Set an accessibilityIdentifier on this element so automated tests can find it."`.
  4. In `tests/test_ui_parser.py`, update existing tests:
     - `test_missing_element_suggestions` -- change assertion from `"unnamed_securefield"` to `"set_accessibility_id_for_securefield"`, and from `"unnamed_btn"` to `"set_accessibility_id_for_btn"`.
     - `test_non_ascii_name_falls_back` -- change assertion from `"unnamed_btn"` to `"set_accessibility_id_for_btn"`.
  5. In `tests/test_ui_parser.py`, add new tests:
     - `test_deduplication_of_suggestions` -- XML with 3 unnamed Buttons; verify only 1 suggestion entry for that type appears in `missing`.
     - `test_guidance_field_present` -- verify each missing element has a `guidance` field with actionable text.
- **Post-conditions:**
  - `_derive_identifier()` never returns `unnamed_*` patterns
  - Missing suggestions are deduplicated by suggested_id
  - Each missing suggestion has a `guidance` field
  - All updated and new tests pass

### Phase 5 -- `ios_build_and_install` MCP tool

- **Files:**
  - `src/utell_ios/server.py` (modify)
  - `tests/test_server_tools.py` (modify)
- **Depends on:** none
- **Actions:**
  1. In `server.py`, add a new MCP tool `ios_build_and_install(scheme: str, project_path: str = "", workspace_path: str = "") -> dict[str, Any]`.
     - The tool runs `xcodebuild build -scheme {scheme} -destination 'platform=iOS Simulator,name=iPhone 16' -derivedDataPath /tmp/utell_ios_build {project_or_workspace_flag}` then `xcrun simctl install booted {app_path}`.
     - Determine the `.app` path from the derived data path by searching for `*.app` under `Build/Products/Debug-iphonesimulator/`.
     - Use `subprocess.run` with `capture_output=True, text=True, check=False`. Do NOT use `shell=True` (injection risk).
     - Validate `scheme` parameter: must match `^[A-Za-z0-9_-]+$` regex. Reject with error if not.
     - Validate `project_path` and `workspace_path` if provided: must end in `.xcodeproj` or `.xcworkspace` respectively, and must exist on disk. If neither is provided, attempt to auto-detect by scanning the current directory for `.xcworkspace` first, then `.xcodeproj`.
     - Return `{"success": bool, "build_output": str (last 50 lines), "install_output": str, "app_path": str | None}`.
  2. In `tests/test_server_tools.py`, add a `TestBuildAndInstallTool` class:
     - `test_build_and_install_success` -- mock `subprocess.run` to return success for both commands and a mock `os.listdir`/`glob` to find the `.app`. Verify `success: True` and `app_path` is set.
     - `test_build_and_install_invalid_scheme` -- call with `scheme="../../evil"`, verify `success: False` and error about invalid scheme.
     - `test_build_and_install_build_failure` -- mock `subprocess.run` to return non-zero for build, verify `success: False`.
  3. Ensure the tool is properly registered with `@mcp.tool()` decorator so it appears in the MCP tool list.
- **Post-conditions:**
  - `ios_build_and_install` tool is callable via MCP
  - Scheme parameter is validated against injection
  - Three new tests pass

## Forbidden

- `src/utell_ios/proxy.py` -- must not be modified
- `src/utell_ios/persistence.py` -- must not be modified
- No `shell=True` in any `subprocess.run` call
- No new pip dependencies
- No modification of existing tool function signatures (parameters, return shape)
- No use of `unnamed_` prefix in `_derive_identifier()` output after Phase 4

## Test/verify command

```bash
cd /Users/josh_folder/ios-harness-tool && python -m pytest tests/ -v
```
