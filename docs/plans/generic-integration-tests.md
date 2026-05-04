# Plan: Generic Integration Tests

## Goal

Refactor the four utell-ios integration test files so they read app-specific configuration (bundle ID, accessibility identifiers, pixel coordinates, persistence token) from pytest fixtures and environment variables instead of hardcoding hp-sleeper values.

## Scope

- **In:**
  - Create `tests/conftest.py` with shared integration-test fixtures that read env vars
  - Modify `tests/test_integration_lifecycle.py` -- replace hardcoded `BUNDLE_ID`, `PRIMARY_HOST`, `PRIMARY_PORT`, `SECONDARY_HOST`, `SECONDARY_PORT`
  - Modify `tests/test_interaction_navigation.py` -- replace hardcoded `BUNDLE_ID`, `TAB_COORDS`, `TAB_ICON_IDS`, and all inline accessibility IDs (`"sign-in-dev"`, `"friend-search-field"`, `"appearance-picker"`, `"sign-out-button"`, individual tab IDs)
  - Modify `tests/test_parallel_simulators.py` -- replace hardcoded `BUNDLE_ID`, `"tab-home"`, `"login-screen"` identifiers
  - Modify `tests/test_persistence_verification.py` -- replace hardcoded `BUNDLE_ID`, `"HpSleeper"` token strings, module docstring
- **Out:**
  - Production code in `src/utell_ios/` -- no changes
  - Unit test files -- no changes
  - Test logic and semantics -- only parameterization, not what tests assert
  - `docs/plans/utell-ios-integration-test.md` -- left as-is (historical reference)

## Done when

- All 4 integration test files read app config from `conftest.py` fixtures instead of module-level constants
- `grep -ri "hpsleeper\|hp-sleeper\|HpSleeper" tests/ --include='*.py'` returns zero hits (no hp-sleeper strings in test source)
- Running `UTELL_BUNDLE_ID=com.hpsleeper.HpSleeper UTELL_INTEGRATION_TAB_COORDS='{"sleep":[40,816],"ranking":[121,816],"friends":[201,816],"messages":[282,816],"profile":[362,816]}' UTELL_INTEGRATION_TAB_IDS='["tab-home","tab-ranking","tab-friends","tab-messages","tab-profile"]' UTELL_INTEGRATION_LOGIN_ID=sign-in-dev UTELL_INTEGRATION_SEARCH_FIELD_ID=friend-search-field UTELL_INTEGRATION_PROFILE_ELEMENT_ID=appearance-picker UTELL_INTEGRATION_SIGNOUT_ID=sign-out-button UTELL_INTEGRATION_PERSISTENCE_TOKEN=HpSleeper UTELL_INTEGRATION_FOREGROUND_IDS='["tab-home","login-screen"]' python -m pytest -m integration` produces identical behavior to the current tests
- Integration tests skip with clear messages when `UTELL_BUNDLE_ID` is not set
- Existing unit tests (`python -m pytest tests/ -x --ignore=tests/test_integration_lifecycle.py --ignore=tests/test_interaction_navigation.py --ignore=tests/test_parallel_simulators.py --ignore=tests/test_persistence_verification.py`) still pass
- `python -m pytest tests/test_integration_lifecycle.py tests/test_interaction_navigation.py tests/test_parallel_simulators.py tests/test_persistence_verification.py --collect-only` succeeds (tests are collectible without env vars)

## Phases

### Phase 1 -- Create `tests/conftest.py` with shared integration fixtures

- **Files:**
  - `tests/conftest.py` (create)
- **Depends on:** none
- **Actions:**
  1. Create `tests/conftest.py`.
  2. Add a `pytest_configure` hook that registers the `integration` marker (avoids pytest warnings).
  3. Create fixture `integration_bundle_id` that reads `os.environ.get("UTELL_BUNDLE_ID")`. If empty/missing, the fixture still returns the value; individual tests that need it will check and skip. This mirrors how `server.py` uses the same env var name.
  4. Create fixture `integration_host` that reads `os.environ.get("UTELL_INTEGRATION_HOST", "127.0.0.1")`.
  5. Create fixture `integration_port` that reads `int(os.environ.get("UTELL_INTEGRATION_PORT", "8100"))`.
  6. Create fixture `integration_secondary_host` that reads `os.environ.get("UTELL_INTEGRATION_SECONDARY_HOST", "127.0.0.1")`.
  7. Create fixture `integration_secondary_port` that reads `int(os.environ.get("UTELL_INTEGRATION_SECONDARY_PORT", "8101"))`.
  8. Create fixture `integration_tab_coords` that reads `os.environ.get("UTELL_INTEGRATION_TAB_COORDS")` as a JSON string, parses it to `dict[str, tuple[int, int]]`. Default: `{}`. Example value: `'{"sleep":[40,816],"ranking":[121,816],"friends":[201,816],"messages":[282,816],"profile":[362,816]}'`.
  9. Create fixture `integration_tab_ids` that reads `os.environ.get("UTELL_INTEGRATION_TAB_IDS")` as a JSON string, parses to `list[str]`. Default: `[]`.
  10. Create fixture `integration_login_id` that reads `os.environ.get("UTELL_INTEGRATION_LOGIN_ID", "")`. Used for the dev-login button.
  11. Create fixture `integration_search_field_id` that reads `os.environ.get("UTELL_INTEGRATION_SEARCH_FIELD_ID", "")`. Used for the text-input test.
  12. Create fixture `integration_profile_element_id` that reads `os.environ.get("UTELL_INTEGRATION_PROFILE_ELEMENT_ID", "")`. Used for the element-exists test.
  13. Create fixture `integration_signout_id` that reads `os.environ.get("UTELL_INTEGRATION_SIGNOUT_ID", "")`. Used for get_element_bounds test.
  14. Create fixture `integration_persistence_token` that reads `os.environ.get("UTELL_INTEGRATION_PERSISTENCE_TOKEN", "")`. Used by persistence tests.
  15. Create fixture `integration_foreground_ids` that reads `os.environ.get("UTELL_INTEGRATION_FOREGROUND_IDS")` as a JSON string, parses to `tuple[str, ...]`. Default: `()`. Used by parallel simulator test to wait for UI. Example: `'["tab-home","login-screen"]'`.
  16. Create fixture `integration_require_app` (autouse=False, scoped to integration tests) that checks `integration_bundle_id` is non-empty; if empty, calls `pytest.skip("UTELL_BUNDLE_ID not set; skipping integration test")`. This fixture is opt-in -- tests that truly need the app will request it.
  17. Create fixture `bridge_primary(integration_bundle_id, integration_host, integration_port)` that instantiates `IOSBridgeClient` with those params, yields it, and calls `terminate_app()` in teardown if session exists.
  18. Create fixture `bridge_secondary(integration_bundle_id, integration_secondary_host, integration_secondary_port)` -- same pattern for the secondary simulator.
  19. Create fixture `bridge(integration_bundle_id, integration_host, integration_port)` -- single-simulator client for files that only need one (interaction_navigation, persistence_verification). Yields with teardown.
  20. Add module-level docstring explaining the env vars and providing the hp-sleeper example.
- **Post-conditions:**
  - `tests/conftest.py` exists and defines all fixtures listed above
  - `python -m pytest tests/ --collect-only` succeeds (no import errors)

### Phase 2 -- Refactor `tests/test_integration_lifecycle.py`

- **Files:**
  - `tests/test_integration_lifecycle.py` (modify)
- **Depends on:** Phase 1
- **Actions:**
  1. Remove the 5 module-level constants (`BUNDLE_ID`, `PRIMARY_HOST`, `PRIMARY_PORT`, `SECONDARY_HOST`, `SECONDARY_PORT`).
  2. Remove the local `bridge_primary` and `bridge_secondary` fixture definitions (they now come from conftest).
  3. Add `integration_require_app` as a fixture argument to every test function (first argument) to gate on `UTELL_BUNDLE_ID` being set.
  4. In `test_check_environment`, replace parametrize to use `integration_host`/`integration_port` fixtures instead of the removed constants. Since parametrize cannot use fixtures directly, restructure: use the conftest `bridge_primary` and `bridge_secondary` fixtures instead, or keep a small inline parametrize over `(host, port)` tuples read from `request.fixturenames`. Simplest approach: make this two tests -- `test_check_environment_primary(bridge_primary)` and `test_check_environment_secondary(bridge_secondary)` -- or use a single test with `bridge_primary` and `bridge_secondary` arguments. Alternatively, keep parametrize but read from module-level variables that are set from env vars in a helper. The cleanest pytest approach: create a helper function `_get_connection_params()` that reads from env and returns a dict, then parametrize from that. Concretely:
     ```python
     _PARAMS = _load_simulator_params()  # reads env vars at collection time
     @pytest.mark.parametrize(...)
     ```
     This avoids the fixture-in-parametrize issue entirely. Define `_load_simulator_params()` at module top that reads the same env vars the conftest fixtures would read. This is acceptable because these are simple string/int reads.
  5. In `test_launch_app`, change signature to `test_launch_app(integration_require_app, bridge_primary)`.
  6. In `test_get_source_after_launch`, change signature to `test_get_source_after_launch(integration_require_app, bridge_primary)`.
  7. In `test_terminate_app`, change signature to `test_terminate_app(integration_require_app, bridge_primary)`.
  8. In `test_lifecycle_full_cycle`, change signature to `test_lifecycle_full_cycle(integration_require_app, bridge_primary)`.
  9. Update module docstring to remove hp-sleeper reference.
- **Post-conditions:**
  - No `com.hpsleeper` or `HpSleeper` strings in this file
  - All tests use conftest fixtures for bundle ID and connection params
  - Tests skip when `UTELL_BUNDLE_ID` is unset

### Phase 3 -- Refactor `tests/test_interaction_navigation.py`

- **Files:**
  - `tests/test_interaction_navigation.py` (modify)
- **Depends on:** Phase 1
- **Actions:**
  1. Remove module-level constants `BUNDLE_ID`, `HOST`, `PORT`, `TAB_COORDS`, `TAB_ICON_IDS`.
  2. Remove local `bridge` fixture (now from conftest).
  3. Rewrite `launched_app` fixture to use `integration_bundle_id`, `integration_host`, `integration_port` from conftest instead of `BUNDLE_ID`/`HOST`/`PORT`.
  4. Rewrite `logged_in_app` fixture:
     - Use `integration_bundle_id`, `integration_host`, `integration_port` for `IOSBridgeClient` construction.
     - Replace hardcoded `"sign-in-dev"` with `integration_login_id` fixture. If `integration_login_id` is empty, skip the test (the fixture already provides empty string as default, so the test calling `find_element("accessibility id", login_id)` will naturally fail-to-find and the existing skip logic handles it).
     - Replace `TAB_COORDS["sleep"]` with `integration_tab_coords` fixture. Access by key `"sleep"` (or whichever default nav tab is configured). If the dict is empty, the test should skip.
  5. Update `test_find_element_by_accessibility_id`: Replace hardcoded `"tab-home"` with `integration_tab_ids[0]` (first tab). If `integration_tab_ids` is empty, skip.
  6. Update `test_tap_element`: Replace `"tab-ranking"` with `integration_tab_ids[1]` (second tab). If not enough tab IDs, skip.
  7. Update `test_tap_coordinates`: Replace `(362, 816)` with the "profile" entry from `integration_tab_coords`. If not present, skip.
  8. Update `test_element_exists_after_navigation`: Replace `(362, 816)` with profile coords from `integration_tab_coords`. Replace `"appearance-picker"` with `integration_profile_element_id`. If empty, skip.
  9. Update `test_get_element_bounds`: Replace `(362, 816)` with profile coords. Replace `"sign-out-button"` with `integration_signout_id`. If empty, skip.
  10. Update `test_input_and_clear_text`: Replace `(201, 816)` with friends coords from `integration_tab_coords`. Replace `"friend-search-field"` with `integration_search_field_id`. If empty, skip.
  11. Update `test_tab_navigation_full`: Replace `tab_order` list and `TAB_COORDS` lookup with `integration_tab_coords` iteration. If empty, skip.
  12. Update `test_find_all_tab_icons`: Replace `TAB_ICON_IDS` with `integration_tab_ids`. If empty, skip.
  13. Every test function that uses `logged_in_app` or `launched_app` must also request `integration_require_app` as its first fixture argument.
  14. Update module docstring to remove hp-sleeper reference.
  15. Remove the comment `# Correct accessibility identifiers from hp-sleeper-ui source.`
- **Post-conditions:**
  - No `hpsleeper`, `HpSleeper`, `hp-sleeper`, or hp-sleeper-specific IDs in this file
  - All app-specific values come from conftest fixtures
  - Tests skip gracefully when fixture values are empty/missing

### Phase 4 -- Refactor `tests/test_parallel_simulators.py`

- **Files:**
  - `tests/test_parallel_simulators.py` (modify)
- **Depends on:** Phase 1
- **Actions:**
  1. Remove module-level constants `BUNDLE_ID`, `PRIMARY_HOST`, `PRIMARY_PORT`, `SECONDARY_HOST`, `SECONDARY_PORT`.
  2. Remove local `bridge_primary` and `bridge_secondary` fixtures (now from conftest).
  3. Update `_activate_app` helper: change it to accept `bundle_id` as a parameter instead of reading `BUNDLE_ID`. Update the call site in `test_find_tabs_on_both_simulators`.
  4. Update `_is_app_foregrounded` helper: change it to accept `bundle_id` as a parameter instead of reading `BUNDLE_ID`. Update the call site.
  5. Update `_wait_for_ui`: no changes needed (it already takes `identifiers` as a parameter).
  6. In `test_lifecycle_on_both_simulators`:
     - Use `integration_bundle_id`, `integration_host`, `integration_secondary_host`, `integration_secondary_port` fixtures.
     - Restructure parametrize: read simulator params from env vars at collection time (same pattern as Phase 2), or refactor into two explicit sub-tests.
     - Add `integration_require_app` fixture.
  7. In `test_find_tabs_on_both_simulators`:
     - Use `integration_bundle_id` and `integration_foreground_ids` fixture.
     - Replace hardcoded `("tab-home", "login-screen")` with `integration_foreground_ids`.
     - Replace `ui_parser.element_exists(source, "tab-home")` and `"login-screen"` with iteration over `integration_foreground_ids`.
     - Add `integration_require_app` fixture.
  8. In `test_simultaneous_launch`:
     - Use conftest `bridge_primary` and `bridge_secondary` fixtures.
     - Add `integration_require_app` fixture.
  9. Update module docstring to remove hp-sleeper references.
- **Post-conditions:**
  - No `hpsleeper`, `HpSleeper`, `hp-sleeper`, `"tab-home"`, or `"login-screen"` in this file
  - All tests use conftest fixtures

### Phase 5 -- Refactor `tests/test_persistence_verification.py`

- **Files:**
  - `tests/test_persistence_verification.py` (modify)
- **Depends on:** Phase 1
- **Actions:**
  1. Remove module-level constants `BUNDLE_ID`, `HOST`, `PORT`.
  2. Remove local `bridge` fixture (now from conftest).
  3. Update `_resolve_data_root_for_port`: change to accept `bundle_id` as a parameter instead of using module constant. Update call site in `data_root` fixture.
  4. Update `data_root` fixture to use `integration_host`, `integration_port`, and `integration_bundle_id` fixtures.
  5. Update `bridge` fixture (or use conftest's `bridge` fixture) with `integration_bundle_id`, `integration_host`, `integration_port`.
  6. In `test_get_simulator_data_root`: use `integration_bundle_id` fixture instead of `BUNDLE_ID`. Add `integration_require_app`.
  7. In `test_search_token_in_storage`: replace `"HpSleeper"` with `integration_persistence_token` fixture. Add `integration_require_app`. If token is empty, skip.
  8. In `test_verify_persistence_found`: replace `BUNDLE_ID` with `integration_bundle_id`, replace `token="HpSleeper"` with `integration_persistence_token`. Add `integration_require_app`.
  9. In `test_verify_persistence_not_found`: replace `BUNDLE_ID` with `integration_bundle_id`. This test does NOT need the persistence token (it tests a nonexistent token). Add `integration_require_app`.
  10. In `test_verify_persistence_with_format`: replace `BUNDLE_ID`, `token="HpSleeper"`, `expected_format="HpSleeper"` with `integration_bundle_id` and `integration_persistence_token`. Add `integration_require_app`.
  11. In `test_persistence_via_bridge`: replace `BUNDLE_ID` and `token="HpSleeper"` with fixtures. Add `integration_require_app`.
  12. Update module docstring to reference a generic app, remove `HpSleeper`/`com.hpsleeper.HpSleeper`.
- **Post-conditions:**
  - No `hpsleeper`, `HpSleeper`, `hp-sleeper`, or `com.hpsleeper` in this file
  - All app-specific values come from conftest fixtures
  - Tests skip gracefully when env vars are unset

## Forbidden

- `src/utell_ios/` -- no modifications to production code
- Unit test files (`test_bridge_client.py`, `test_persistence.py`, `test_server_tools.py`, `test_ui_parser.py`, `test_screenshot.py`, `test_swift_parser.py`, `test_thunk_compiler.py`, `test_thunk_generator.py`, `test_preview_loader.py`) -- no modifications
- Test logic/semantics must not change -- only parameterization
- No `print()` statements in test files
- No `.venv311/` directory modifications

## Test/verify command

```bash
# 1. Verify no hp-sleeper strings remain in integration test source
grep -ri "hpsleeper\|hp-sleeper\|HpSleeper" tests/ --include='*.py'

# Expected: zero output

# 2. Verify unit tests still pass
python -m pytest tests/ -x --ignore=tests/test_integration_lifecycle.py --ignore=tests/test_interaction_navigation.py --ignore=tests/test_parallel_simulators.py --ignore=tests/test_persistence_verification.py -v

# 3. Verify integration tests are collectible (no import errors)
python -m pytest tests/test_integration_lifecycle.py tests/test_interaction_navigation.py tests/test_parallel_simulators.py tests/test_persistence_verification.py --collect-only

# 4. Verify integration tests skip when UTELL_BUNDLE_ID is unset
python -m pytest tests/test_integration_lifecycle.py tests/test_interaction_navigation.py tests/test_parallel_simulators.py tests/test_persistence_verification.py -v -m integration 2>&1 | grep -c "SKIP"
# Expected: all integration tests show SKIP

# 5. Full integration run with hp-sleeper env vars (requires simulators + WDA + app installed)
UTELL_BUNDLE_ID=com.hpsleeper.HpSleeper \
UTELL_INTEGRATION_TAB_COORDS='{"sleep":[40,816],"ranking":[121,816],"friends":[201,816],"messages":[282,816],"profile":[362,816]}' \
UTELL_INTEGRATION_TAB_IDS='["tab-home","tab-ranking","tab-friends","tab-messages","tab-profile"]' \
UTELL_INTEGRATION_LOGIN_ID=sign-in-dev \
UTELL_INTEGRATION_SEARCH_FIELD_ID=friend-search-field \
UTELL_INTEGRATION_PROFILE_ELEMENT_ID=appearance-picker \
UTELL_INTEGRATION_SIGNOUT_ID=sign-out-button \
UTELL_INTEGRATION_PERSISTENCE_TOKEN=HpSleeper \
UTELL_INTEGRATION_FOREGROUND_IDS='["tab-home","login-screen"]' \
python -m pytest tests/test_integration_lifecycle.py tests/test_interaction_navigation.py tests/test_parallel_simulators.py tests/test_persistence_verification.py -v -s
```
