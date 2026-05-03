# utell-ios

utell-ios is a lightweight MCP Server that gives AI agents the ability to control iOS simulators via WebDriverAgent. It enables live testing -- an AI agent can read the UI tree, interact with elements, and verify data persistence without touching the simulator manually. The server exposes 14 tools through the standard MCP protocol, making it directly usable from Claude Code, Cursor, and any other MCP-compatible client.

## Prerequisites

- **Python 3.10+**
- **WebDriverAgent** installed (one-time setup):

  ```bash
  git clone https://github.com/appium/WebDriverAgent.git ~/.utell-ios/WebDriverAgent
  cd ~/.utell-ios/WebDriverAgent
  ./Scripts/bootstrap.sh
  ```

- **iOS Simulator** running:

  ```bash
  xcrun simctl boot "iPhone 16"
  open -a Simulator
  ```

- **WebDriverAgent** running on the simulator. Launch it via Xcode or from the command line with an `xcodebuild test` command targeting the simulator.
- **ripgrep** (`rg`) -- required for persistence verification. Install with `brew install ripgrep`.

## Installation

```bash
pip install -e .
```

## Configuration

The server is configured through environment variables:

| Variable | Required | Default | Description |
|---|---|---|---|
| `UTELL_BUNDLE_ID` | Yes | -- | Your app's bundle identifier, e.g. `com.example.myapp` |
| `UTELL_WDA_HOST` | No | `127.0.0.1` | WebDriverAgent server host |
| `UTELL_WDA_PORT` | No | `8100` | WebDriverAgent server port |

## Running

```bash
UTELL_BUNDLE_ID=com.example.myapp utell-ios
```

The server communicates over stdio using the MCP protocol. It is not meant to be invoked directly by a user -- it is started automatically by an MCP client such as Claude Code or Cursor.

## MCP Tool Reference

| Tool | Parameters | Description |
|---|---|---|
| `ios_check_environment` | (none) | Check WebDriverAgent health and simulator readiness |
| `ios_launch_app` | (none) | Launch the app and create a WDA session |
| `ios_terminate_app` | (none) | Terminate the app and delete the session |
| `ios_get_source` | (none) | Get the UI accessibility tree with screen identifiers and semantic IDs |
| `ios_find_element` | `strategy`, `value` | Find a single UI element by locator strategy |
| `ios_find_elements` | `strategy`, `value` | Find multiple UI elements by locator strategy |
| `ios_tap` | `element_id` | Tap on an element |
| `ios_tap_coordinates` | `x`, `y` | Tap at specific screen coordinates |
| `ios_input_text` | `element_id`, `text`, `strategy?`, `value?` | Input text into an element (with stale-element re-find) |
| `ios_clear_text` | `element_id` | Clear text from an element |
| `ios_swipe` | `x1`, `y1`, `x2`, `y2`, `duration_ms?` | Perform a swipe gesture between two points |
| `ios_element_exists` | `identifier` | Check if an element exists in the UI tree |
| `ios_get_element_bounds` | `identifier` | Get center coordinates of an element |
| `ios_verify_persistence` | `token`, `expected_format?` | Verify data was persisted to the app's simulator storage |

### Parameter details

- **strategy** -- Locator strategy such as `accessibility id`, `xpath`, or `class name`.
- **value** -- The locator value to search for.
- **element_id** -- A WebDriverAgent element identifier (returned by `ios_find_element` or `ios_find_elements`).
- **identifier** -- An accessibility identifier or name present in the UI tree XML.
- **token** -- A raw string to search for in the app's data directory.
- **expected_format** -- An optional formatted version of the token. If provided, the server searches for the formatted version first and reports a partial match if only the raw token is found.
- **duration_ms** -- Swipe duration in milliseconds (default: 500).

## Integration with Claude Code

Add the following to `~/.claude.json` or your project's `.claude/settings.json`:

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

## Integration with Cursor

Add the following to `.cursor/mcp.json` in your project root:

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

## Quick Start Example

Here is how an AI agent would typically use these tools to test an app:

1. **Check environment** -- Call `ios_check_environment` to confirm WebDriverAgent is reachable and the simulator is ready.
2. **Launch app** -- Call `ios_launch_app` to start the app on the simulator.
3. **Read the UI** -- Call `ios_get_source` to retrieve the accessibility tree. Inspect the returned `screens` and `semantic_ids` to understand what is on screen.
4. **Find and interact** -- Use `ios_find_element` with an accessibility ID, then `ios_tap` the returned element. Or use `ios_tap_coordinates` if you know the position.
5. **Input text** -- Use `ios_input_text` to type into a text field. Provide `strategy` and `value` alongside `text` for automatic stale-element recovery.
6. **Verify persistence** -- Call `ios_verify_persistence` with a known token (e.g. a string you just typed) to confirm the app saved it to storage.
7. **Terminate** -- Call `ios_terminate_app` when done to clean up.

Ready-to-copy configuration files are available in the `examples/` directory.
