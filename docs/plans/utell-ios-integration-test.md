# Plan: utell-ios MCP Integration Test for hp-sleeper-ui

## Goal

End-to-end real test of utell-ios MCP: configure it for the hp-sleeper-ui project, launch WDA on multiple simulators, run Python test scripts covering all 14 MCP tools against the HpSleeper iOS app, and produce a final evaluation report.

## Scope

- **In:**
  - Add utell-ios MCP entry to `/Users/josh_folder/hp-sleeper-ui/.claude/settings.local.json` with `UTELL_BUNDLE_ID=com.hpsleeper.HpSleeper`
  - Clone and set up WebDriverAgent at `~/.utell-ios/WebDriverAgent` (does not exist yet)
  - Build and start WDA on the already-boototed iPhone 16 Pro simulator (UDID `7F4FF299-B44A-4F4B-BAA7-138575E89766`, port 8100)
  - Boot 1 additional simulator (iPhone 16, UDID `D86A049D-616A-4AEA-ADF4-B558CA99A223`) and start a second WDA instance on port 8101
  - Write 3 Python integration test scripts that call bridge_client directly (bypassing MCP stdio transport) to exercise all 14 tools
  - Test copy A: App lifecycle (ios_check_environment, ios_launch_app, ios_get_source, ios_terminate_app)
  - Test copy B: UI interaction and navigation (ios_find_element, ios_find_elements, ios_tap, ios_tap_coordinates, ios_input_text, ios_clear_text, ios_swipe, ios_element_exists, ios_get_element_bounds)
  - Test copy C: Persistence verification (ios_launch_app, ios_get_source, ios_verify_persistence)
  - Patch missing accessibilityIdentifier in hp-sleeper-ui Swift source if discovered during testing
  - Produce a final evaluation report at `/Users/josh_folder/ios-harness-tool/docs/plans/utell-ios-integration-report.md`

- **Out:**
  - Replacing or removing the existing mobile-mcp configuration
  - Testing watchOS functionality
  - Modifying backend code
  - Modifying utell-ios source code (`/Users/josh_folder/ios-harness-tool/src/utell_ios/`)
  - Modifying existing unit tests (`/Users/josh_folder/ios-harness-tool/tests/test_*.py`)

## Done when

- utell-ios MCP entry exists in `/Users/josh_folder/hp-sleeper-ui/.claude/settings.local.json` with correct bundle ID
- WDA is running and reachable on at least 2 simulators (ports 8100 and 8101)
- All 3 Python integration test scripts are written and pass (or identifier gaps are documented)
- Any critical missing accessibilityIdentifier has been patched in hp-sleeper-ui Swift source and re-tested
- Final report exists at `/Users/josh_folder/ios-harness-tool/docs/plans/utell-ios-integration-report.md`

## Phases

### Phase 1 -- MCP Configuration and WDA Setup

- **Files:**
  - `/Users/josh_folder/hp-sleeper-ui/.claude/settings.local.json` (modify -- add utell-ios entry)
  - `~/.utell-ios/WebDriverAgent/` (create -- clone from GitHub)
- **Depends on:** none
- **Actions:**
  1. Clone WebDriverAgent into `~/.utell-ios/WebDriverAgent`:
     ```
     mkdir -p ~/.utell-ios
     git clone https://github.com/appium/WebDriverAgent.git ~/.utell-ios/WebDriverAgent
     cd ~/.utell-ios/WebDriverAgent && ./Scripts/bootstrap.sh
     ```
  2. Build WDA for the booted iPhone 16 Pro simulator:
     ```
     xcodebuild build-for-testing \
       -project ~/.utell-ios/WebDriverAgent/WebDriverAgent.xcodeproj \
       -scheme WebDriverAgentRunner \
       -destination 'platform=iOS Simulator,id=7F4FF299-B44A-4F4B-BAA7-138575E89766' \
       -derivedDataPath ~/.utell-ios/wda-build-primary
     ```
  3. Start WDA on port 8100 in background for the primary simulator:
     ```
     xcodebuild test-without-building \
       -project ~/.utell-ios/WebDriverAgent/WebDriverAgent.xcodeproj \
       -scheme WebDriverAgentRunner \
       -destination 'platform=iOS Simulator,id=7F4FF299-B44A-4F4B-BAA7-138575E89766' \
       -derivedDataPath ~/.utell-ios/wda-build-primary \
       WDAPORT=8100 &
     ```
  4. Verify WDA is responding: `curl -s http://127.0.0.1:8100/status | python3 -m json.tool`
  5. Boot the second simulator (iPhone 16):
     ```
     xcrun simctl boot D86A049D-616A-4AEA-ADF4-B558CA99A223
     ```
  6. Build and start WDA on port 8101 for the second simulator:
     ```
     xcodebuild build-for-testing \
       -project ~/.utell-ios/WebDriverAgent/WebDriverAgent.xcodeproj \
       -scheme WebDriverAgentRunner \
       -destination 'platform=iOS Simulator,id=D86A049D-616A-4AEA-ADF4-B558CA99A223' \
       -derivedDataPath ~/.utell-ios/wda-build-secondary
     xcodebuild test-without-building \
       -project ~/.utell-ios/WebDriverAgent/WebDriverAgent.xcodeproj \
       -scheme WebDriverAgentRunner \
       -destination 'platform=iOS Simulator,id=D86A049D-616A-4AEA-ADF4-B558CA99A223' \
       -derivedDataPath ~/.utell-ios/wda-build-secondary \
       WDAPORT=8101 &
     ```
  7. Verify second WDA: `curl -s http://127.0.0.1:8101/status | python3 -m json.tool`
  8. Read `/Users/josh_folder/hp-sleeper-ui/.claude/settings.local.json`, add the utell-ios MCP entry alongside the existing `sleeper-app` entry. The updated `mcpServers` section should contain both:
     ```json
     "utell-ios": {
       "command": "utell-ios",
       "env": {
         "UTELL_BUNDLE_ID": "com.hpsleeper.HpSleeper"
       }
     }
     ```
  9. Install the app on the second simulator:
     ```
     xcrun simctl install D86A049D-616A-4AEA-ADF4-B558CA99A223 <path-to-HpSleeper.app>
     ```
     (Find the .app path from the existing Xcode build artifacts on the primary simulator.)
- **Post-conditions:**
  - WDA responds with `{"value": {"ready": true}}` on both port 8100 and 8101
  - hp-sleeper-ui `.claude/settings.local.json` contains the `utell-ios` MCP entry
  - HpSleeper app is installed on both simulators

### Phase 2 -- Test Script A: App Lifecycle

- **Files:**
  - `/Users/josh_folder/ios-harness-tool/tests/test_integration_lifecycle.py` (create)
- **Depends on:** Phase 1
- **Actions:**
  1. Create `test_integration_lifecycle.py` with pytest markers `@pytest.mark.integration`.
  2. Import `IOSBridgeClient` from `utell_ios.bridge_client`.
  3. Create a module-level fixture `bridge_primary` that instantiates `IOSBridgeClient(bundle_id="com.hpsleeper.HpSleeper", host="127.0.0.1", port=8100)`.
  4. Create a second fixture `bridge_secondary` with `port=8101`.
  5. Write test `test_check_environment`:
     - Call `bridge.health_check()`.
     - Assert `result["ready"] is True`.
     - Run against both fixtures (parametrize).
  6. Write test `test_launch_app`:
     - Call `bridge.launch_app()`.
     - Assert `result["status"] == "ok"`.
     - Assert `bridge.session_id is not None`.
  7. Write test `test_get_source_after_launch`:
     - Ensure app is launched (call `launch_app` if no session).
     - Call `bridge.get_source()`.
     - Assert returned string is non-empty and contains `XCUIElementTypeApplication`.
     - Import `ui_parser.find_screens` and `ui_parser.find_semantic_ids`, call both, assert `screens` list is non-empty.
  8. Write test `test_terminate_app`:
     - Call `bridge.terminate_app()`.
     - Assert `result["status"] == "ok"`.
     - Assert `bridge.session_id is None`.
  9. Write test `test_lifecycle_full_cycle`:
     - check_environment -> launch -> get_source -> terminate.
     - Assert each step succeeds sequentially.
  10. Run with: `cd /Users/josh_folder/ios-harness-tool && python -m pytest tests/test_integration_lifecycle.py -v -s`
- **Post-conditions:**
  - Script exercises `ios_check_environment`, `ios_launch_app`, `ios_get_source`, `ios_terminate_app` (4 of 14 tools)
  - All 5 tests pass on the primary simulator

### Phase 3 -- Test Script B: UI Interaction and Navigation

- **Files:**
  - `/Users/josh_folder/ios-harness-tool/tests/test_interaction_navigation.py` (create)
- **Depends on:** Phase 1
- **Actions:**
  1. Create `test_interaction_navigation.py` with `@pytest.mark.integration`.
  2. Create fixture `bridge` (primary simulator, port 8100) and an `app_launched` fixture that calls `launch_app()` in setup and `terminate_app()` in teardown.
  3. Write test `test_find_element_by_accessibility_id`:
     - Call `bridge.find_element("accessibility id", "bed.double.fill")` (sleep tab icon).
     - Assert `result["status"] == "ok"` and `result["element_id"]` is truthy.
  4. Write test `test_find_elements_class_name`:
     - Call `bridge.find_elements("class name", "XCUIElementTypeButton")`.
     - Assert `result["status"] == "ok"` and `result["count"] > 0`.
  5. Write test `test_tap_element`:
     - Find the "ranking" tab element by accessibility id `chart.bar.fill`.
     - Call `bridge.tap(element_id)`.
     - Assert `result["status"] == "ok"`.
  6. Write test `test_tap_coordinates`:
     - Tap the "profile" tab at approximately (362, 816).
     - Call `bridge.tap_coordinates(362, 816)`.
     - Assert `result["status"] == "ok"`.
  7. Write test `test_element_exists`:
     - Import `ui_parser.element_exists`.
     - Get source, check `element_exists(source, "appearance-picker")`.
     - Assert it returns `True` (after navigating to profile tab).
  8. Write test `test_get_element_bounds`:
     - Import `ui_parser.get_element_bounds`.
     - Get source, call `get_element_bounds(source, "sign-out-button")`.
     - Assert result is a tuple `(x, y)` with positive integers.
  9. Write test `test_swipe`:
     - Call `bridge.swipe(200, 600, 200, 100, duration_ms=300)`.
     - Assert `result["status"] == "ok"`.
  10. Write test `test_input_and_clear_text`:
      - Navigate to a tab or view with a text input if one exists (e.g., friends search).
      - Find a text field element, call `bridge.input_text(element_id, "test")`.
      - Assert success. Then call `bridge.clear_text(element_id)`. Assert success.
      - If no text field is found on the current screen, skip with `pytest.skip("No text field available")`.
  11. Write test `test_tab_navigation_full`:
      - From home, tap each tab in sequence using `tap_coordinates` with known tab positions:
        - Sleep (40, 816) -> Ranking (121, 816) -> Friends (201, 816) -> Messages (282, 816) -> Profile (362, 816)
      - After each tap, get source and verify the expected label/text appears.
  12. Run with: `cd /Users/josh_folder/ios-harness-tool && python -m pytest tests/test_interaction_navigation.py -v -s`
- **Post-conditions:**
  - Script exercises `ios_find_element`, `ios_find_elements`, `ios_tap`, `ios_tap_coordinates`, `ios_input_text`, `ios_clear_text`, `ios_swipe`, `ios_element_exists`, `ios_get_element_bounds` (9 of 14 tools)
  - Tab navigation works through all 5 tabs
  - All tests pass or have clear skip reasons for missing UI elements

### Phase 4 -- Test Script C: Persistence Verification

- **Files:**
  - `/Users/josh_folder/ios-harness-tool/tests/test_persistence_verification.py` (create)
- **Depends on:** Phase 1
- **Actions:**
  1. Create `test_persistence_verification.py` with `@pytest.mark.integration`.
  2. Import `IOSBridgeClient` and `persistence` module.
  3. Create fixture `bridge` (primary simulator, port 8100).
  4. Write test `test_get_simulator_data_root`:
     - Call `persistence.get_simulator_data_root("com.hpsleeper.HpSleeper")`.
     - Assert returned path exists on disk.
  5. Write test `test_search_token_in_storage`:
     - Get data root.
     - Search for a known string that should exist in app data (e.g., the bundle ID itself or "HpSleeper").
     - Assert `result["found"] is True`.
  6. Write test `test_verify_persistence_found`:
     - Call `persistence.verify_persistence(bundle_id="com.hpsleeper.HpSleeper", token="HpSleeper")`.
     - Assert `result["pass"] is True` and `result["level"] == "full"`.
  7. Write test `test_verify_persistence_not_found`:
     - Call `persistence.verify_persistence(bundle_id="com.hpsleeper.HpSleeper", token="NONEXISTENT_TOKEN_12345")`.
     - Assert `result["pass"] is False` and `result["level"] == "none"`.
  8. Write test `test_verify_persistence_with_format`:
     - Call `persistence.verify_persistence(bundle_id="com.hpsleeper.HpSleeper", token="HpSleeper", expected_format="HpSleeper")`.
     - Assert `result["pass"] is True`.
  9. Write test `test_persistence_via_bridge`:
     - Launch app, perform a known action (navigate to profile to ensure data is written), then verify persistence of the bundle ID in storage.
     - Terminate app after.
  10. Run with: `cd /Users/josh_folder/ios-harness-tool && python -m pytest tests/test_persistence_verification.py -v -s`
- **Post-conditions:**
  - Script exercises `ios_verify_persistence` (the 14th tool, plus indirect use of ios_launch_app and ios_get_source)
  - All 6 persistence tests pass
  - All 14 MCP tools have been covered across phases 2-4

### Phase 5 -- Multi-Simulator Parallel Run

- **Files:**
  - `/Users/josh_folder/ios-harness-tool/tests/test_parallel_simulators.py` (create)
- **Depends on:** Phase 2, Phase 3, Phase 4
- **Actions:**
  1. Create `test_parallel_simulators.py` with `@pytest.mark.integration`.
  2. Write a parametrized test `test_lifecycle_on_both_simulators` that runs the core lifecycle (check -> launch -> get_source -> terminate) against both `IOSBridgeClient(host="127.0.0.1", port=8100)` and `IOSBridgeClient(host="127.0.0.1", port=8101)`.
  3. Write a parametrized test `test_find_tabs_on_both_simulators` that launches the app, finds all 5 tab icons by accessibility id, and verifies they exist, running against both simulator bridges.
  4. Run with: `cd /Users/josh_folder/ios-harness-tool && python -m pytest tests/test_parallel_simulators.py -v -s`
- **Post-conditions:**
  - Both simulators successfully run the app and respond to WDA commands
  - Parallel execution works without interference

### Phase 6 -- Patch Missing Identifiers and Re-test

- **Files:**
  - Swift source files under `/Users/josh_folder/hp-sleeper-ui/HpSleeper/Views/` (potential modifications)
  - `/Users/josh_folder/ios-harness-tool/tests/test_interaction_navigation.py` (re-run)
- **Depends on:** Phase 3
- **Actions:**
  1. Analyze test output from Phase 3. Identify any tests that failed or were skipped because elements could not be found by accessibility id.
  2. For each missing identifier, locate the corresponding Swift view file under `/Users/josh_folder/hp-sleeper-ui/HpSleeper/Views/`.
  3. Add `.accessibilityIdentifier("descriptive-id")` modifier to the SwiftUI element. Use the identifier naming convention from the E2E.md document (kebab-case, descriptive).
  4. Rebuild the app for simulator:
     ```
     cd /Users/josh_folder/hp-sleeper-ui
     xcodebuild build -project HpSleeper.xcodeproj -scheme HpSleeper \
       -destination 'platform=iOS Simulator,id=7F4FF299-B44A-4F4B-BAA7-138575E89766' \
       -derivedDataPath build
     ```
  5. Re-install the app on both simulators.
  6. Re-run Phase 3 tests: `cd /Users/josh_folder/ios-harness-tool && python -m pytest tests/test_interaction_navigation.py -v -s`
  7. If still failing, iterate on identifier patches until all critical elements are findable.
- **Post-conditions:**
  - All Phase 3 tests pass (no skips for missing elements)
  - Any added identifiers are documented in the test output

### Phase 7 -- Final Evaluation Report

- **Files:**
  - `/Users/josh_folder/ios-harness-tool/docs/plans/utell-ios-integration-report.md` (create)
- **Depends on:** Phase 2, Phase 3, Phase 4, Phase 5, Phase 6
- **Actions:**
  1. Collect pass/fail counts from all test phases.
  2. Run the full test suite once more to confirm final state:
     ```
     cd /Users/josh_folder/ios-harness-tool && python -m pytest tests/test_integration_lifecycle.py tests/test_interaction_navigation.py tests/test_persistence_verification.py tests/test_parallel_simulators.py -v --tb=short
     ```
  3. Write the report to `docs/plans/utell-ios-integration-report.md` with the following sections:
     - **Summary**: Overall pass/fail counts, total tools tested (14), total tests written.
     - **Environment**: Simulator models, OS versions, WDA versions, ports used.
     - **Tool Coverage Matrix**: A table listing all 14 tools, which test file covers them, and pass/fail status.
     - **Identifier Coverage**: List of all accessibility identifiers discovered, which ones were pre-existing, which were patched.
     - **Multi-Simulator Results**: Pass/fail for each simulator.
     - **Known Issues**: Any WDA staleness, SwiftUI picker quirks, missing identifiers that could not be patched.
     - **Adaptation Assessment**: Overall rating (pass/partial/fail) of how well utell-ios MCP adapts to the hp-sleeper-ui project, with specific notes on friction points.
     - **Recommendations**: Suggested improvements to utell-ios for this project type.
- **Post-conditions:**
  - Report file exists and contains verifiable data
  - All test results are documented

## Forbidden

- Do NOT modify files in `/Users/josh_folder/ios-harness-tool/src/utell_ios/` (MCP source code)
- Do NOT modify existing test files in `/Users/josh_folder/ios-harness-tool/tests/` (test_bridge_client.py, test_persistence.py, test_server_tools.py, test_ui_parser.py)
- Do NOT modify any backend code under `/Users/josh_folder/hp-sleeper-ui/backend/`
- Do NOT remove or replace the existing `mobile-mcp` or `sleeper-app` entries in hp-sleeper-ui settings
- Do NOT modify watchOS code under `/Users/josh_folder/hp-sleeper-ui/HpSleeperWatch/`
- Do NOT introduce print() statements in Python test files (use pytest's capsys or logging)

## Test/verify command

```bash
# Individual phase verification
cd /Users/josh_folder/ios-harness-tool

# Phase 1: WDA health check
curl -s http://127.0.0.1:8100/status | python3 -m json.tool
curl -s http://127.0.0.1:8101/status | python3 -m json.tool

# Phases 2-6: Run all integration tests
python -m pytest tests/test_integration_lifecycle.py tests/test_interaction_navigation.py tests/test_persistence_verification.py tests/test_parallel_simulators.py -v --tb=short

# Phase 7: Full suite for report
python -m pytest tests/test_integration_lifecycle.py tests/test_interaction_navigation.py tests/test_persistence_verification.py tests/test_parallel_simulators.py -v --tb=short 2>&1 | tee /tmp/utell-final-results.txt
```

## Phase Dependency Graph

```
Phase 1 (MCP config + WDA setup)
  |
  +---> Phase 2 (Lifecycle tests) ----+
  |                                     |
  +---> Phase 3 (UI interaction) --+    |
  |                                 |    |
  +---> Phase 4 (Persistence) -----+    |
                                       | |
          Phase 5 (Parallel) <---------+ |
                                       | |
          Phase 6 (Patch IDs) <---------+
                                       |
          Phase 7 (Report) <-----------+
```

Phases 2, 3, 4 are independent of each other (all depend only on Phase 1) and can run in parallel.
Phase 5 depends on 2+3+4.
Phase 6 depends on 3 (specifically the failures from 3).
Phase 7 depends on everything.

## Risk Notes

1. **WDA build failure**: WebDriverAgent may fail to build on the first attempt if Xcode signing is not configured. The build command uses `-allowProvisioningUpdates` implicitly for simulator targets, but if it fails, the worker will need to open the WDA project in Xcode and manually select a signing team. This is the most likely blocker.

2. **WDA port conflict**: If something is already running on port 8100 or 8101, the WDA startup will fail. Workers should check with `lsof -i :8100` before starting.

3. **App not installed on secondary simulator**: The HpSleeper app needs to be built and installed on the second simulator before testing. The worker needs to locate the .app bundle from the primary simulator's build artifacts and install it on the secondary one, or rebuild for the secondary destination.

4. **SwiftUI picker long-press requirement**: The hp-sleeper-ui E2E guide notes that `.menu` style pickers need long press (500ms) to open. The utell-ios MCP does not currently expose a dedicated "long press" tool -- only `tap` and `swipe`. If the interaction tests need to test the appearance picker, the worker may need to use `tap_coordinates` with a workaround or skip that specific element.

5. **WDA accessibility tree staleness**: After page transitions, `get_source()` may return stale elements. The workaround from the E2E guide is to terminate and relaunch the app. Test scripts should account for this by re-launching before critical assertions.
