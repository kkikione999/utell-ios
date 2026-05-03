我已对整个系统有了全面理解。这是详细的、可复用的指南。

---

# 在任意 iOS 项目中复用 Live-Test 自动化流程：完整实现指南

`★ Insight ─────────────────────────────────────`
这套系统的核心是 **WebDriverAgent (WDA) + 可访问性树 + 持久化验证** 的三层闭环。WDA 是苹果生态中唯一能从外部程序直接操控 iOS 应用 UI 的开源方案，不需要修改你的应用代码，也不需要 Appium 的重量级依赖。
`─────────────────────────────────────────────────`

---

## 第一步：安装 WebDriverAgent（一次性）

WDA 是整个系统的"遥控器"，它以 HTTP 服务器形式运行，你通过 REST API 操控模拟器上的 App。

```bash
# 1. 克隆 WDA 到固定位置
WDA_DIR="$HOME/.yourproject/WebDriverAgent"
git clone https://github.com/appium/WebDriverAgent.git "$WDA_DIR"

# 2. 执行 bootstrap（拉取依赖）
cd "$WDA_DIR" && ./Scripts/bootstrap.sh
```

**关键点**：WDA 不嵌入你的项目，它是独立工具。任何 iOS 项目都可以用同一份 WDA。

---

## 第二步：环境检查脚本

在每次测试前验证环境就绪。创建 `scripts/check_env.sh`：

```bash
#!/usr/bin/env bash
set -euo pipefail

WDA_HOST="${WDA_HOST:-127.0.0.1}"
WDA_PORT="${WDA_PORT:-8100}"

# 绕过本地代理的 curl 函数（避免代理干扰 WDA 通信）
no_proxy_curl() {
  env -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY \
    NO_PROXY=127.0.0.1,localhost,::1 \
    curl --noproxy '*' -fsS "$@"
}

echo "=== 1. 模拟器检查 ==="
booted="$(xcrun simctl list devices booted | grep 'Booted' || true)"
if [ -n "$booted" ]; then
  echo "✓ 模拟器已启动: $(echo "$booted" | head -1 | sed 's/^ *//')"
else
  echo "✗ 没有启动的模拟器"
  echo "  修复: xcrun simctl boot 'iPhone 16' && open -a Simulator"
  exit 1
fi

echo "=== 2. WDA 健康检查 ==="
if no_proxy_curl "http://$WDA_HOST:$WDA_PORT/status" >/dev/null 2>&1; then
  echo "✓ WDA 就绪: http://$WDA_HOST:$WDA_PORT/status"
else
  echo "✗ WDA 未就绪"
  echo "  修复: 运行 start_wda.sh"
  exit 1
fi

echo "=== 3. Xcode 工具链 ==="
xcodebuild -version | head -1
echo "✓ 环境检查通过"
```

`★ Insight ─────────────────────────────────────`
**代理绕过**是 WDA 使用中最常见的坑。如果你开了 VPN 或设置了 `HTTP_PROXY`，所有到 `127.0.0.1` 的请求可能被代理拦截，导致 WDA 连接失败。上面的 `no_proxy_curl` 函数确保本地流量直连。整个项目中所有 WDA 通信都需要这个处理。
`─────────────────────────────────────────────────`

---

## 第三步：WDA 启动脚本

创建 `scripts/start_wda.sh`：

```bash
#!/usr/bin/env bash
set -euo pipefail

WDA_DIR="${WDA_DIR:-$HOME/.yourproject/WebDriverAgent}"
WDA_HOST="${WDA_HOST:-127.0.0.1}"
WDA_PORT="${WDA_PORT:-8100}"

no_proxy_curl() {
  env -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY \
    NO_PROXY=127.0.0.1,localhost,::1 \
    curl --noproxy '*' -fsS "$@"
}

# 如果已经在运行，直接退出
if no_proxy_curl "http://$WDA_HOST:$WDA_PORT/status" >/dev/null 2>&1; then
  echo "✓ WDA 已在运行"
  exit 0
fi

# 获取已启动模拟器的 UDID
BOOTED_UDID="$(xcrun simctl list devices booted \
  | sed -n 's/.*(\([0-9A-F-]\{10,\}\)).*(Booted).*/\1/p' \
  | head -1)"

if [ -z "$BOOTED_UDID" ]; then
  echo "✗ 没有启动的模拟器"
  exit 1
fi

echo "启动 WDA，模拟器 UDID: $BOOTED_UDID"

# 后台启动 xcodebuild test（这会运行 WDA）
(
  cd "$WDA_DIR"
  env -u HTTP_PROXY -u HTTPS_PROXY -u HTTP_PROXY -u ALL_PROXY \
    xcodebuild \
      -project WebDriverAgent.xcodeproj \
      -scheme WebDriverAgentRunner \
      -destination "id=$BOOTED_UDID" \
      test
) &

# 等待 WDA 就绪（最多 180 秒）
for _ in $(seq 1 90); do
  if no_proxy_curl "http://$WDA_HOST:$WDA_PORT/status" >/dev/null 2>&1; then
    echo "✓ WDA 就绪"
    exit 0
  fi
  sleep 2
done

echo "✗ WDA 未在预期时间内就绪"
exit 1
```

---

## 第四步：Bridge Client（核心 Python 类）

这是你与 WDA 通信的客户端。**这个类是通用的**，不依赖任何特定 App。

创建 `harness/bridge_client.py`：

```python
"""通用 iOS WDA Bridge Client — 任何 iOS 项目都可复用"""

from __future__ import annotations

import json
import subprocess
import time
from typing import Any
from urllib import error, request
from urllib.parse import urlencode


class IOSBridgeClient:
    """WebDriverAgent HTTP 客户端"""

    def __init__(
        self,
        bundle_id: str,
        host: str = "127.0.0.1",
        port: int = 8100,
        timeout: int = 30,
    ) -> None:
        self.bundle_id = bundle_id
        self.host = host
        self.port = port
        self.timeout = timeout
        self.session_id: str | None = None

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    # ── HTTP 层 ──────────────────────────────────────

    def _urlopen(self, req: request.Request) -> Any:
        # 关键：绕过代理，直连 WDA
        if self.host in {"127.0.0.1", "localhost", "::1"}:
            opener = request.build_opener(request.ProxyHandler({}))
            return opener.open(req, timeout=self.timeout)
        return request.urlopen(req, timeout=self.timeout)

    def _request(self, method: str, endpoint: str, data: dict | None = None) -> dict:
        url = f"{self.base_url}{endpoint}"
        body = None
        headers = {"Accept": "application/json"}

        if data is not None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"

        try:
            req = request.Request(url, data=body, method=method, headers=headers)
            with self._urlopen(req) as resp:
                raw = resp.read().decode("utf-8")
                return {"status": "ok", "value": json.loads(raw) if raw else {}}
        except error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            return {"status": "error", "code": exc.code, "body": raw}
        except error.URLError as exc:
            return {"status": "error", "code": "connection", "body": str(exc.reason)}

    def _get(self, endpoint: str) -> dict:
        return self._request("GET", endpoint)

    def _post(self, endpoint: str, data: dict | None = None) -> dict:
        return self._request("POST", endpoint, data)

    def _delete(self, endpoint: str) -> dict:
        return self._request("DELETE", endpoint)

    # ── 会话管理 ──────────────────────────────────────

    def create_session(self) -> dict:
        resp = self._post("/session", {
            "capabilities": {
                "bundleId": self.bundle_id,
                "platformName": "iOS",
            }
        })
        if resp["status"] == "ok":
            sid = resp["value"].get("value", {}).get("sessionId")
            if not sid:
                # 有些 WDA 版本结构不同
                sid = resp["value"].get("sessionId")
            self.session_id = sid
        return resp

    def delete_session(self) -> dict:
        if not self.session_id:
            return {"status": "ok"}
        resp = self._delete(f"/session/{self.session_id}")
        self.session_id = None
        return resp

    def ensure_session(self) -> dict:
        if self.session_id:
            return {"status": "ok", "session_id": self.session_id}
        return self.create_session()

    # ── 运行时状态读取 ─────────────────────────────────

    def get_source(self) -> str:
        """获取完整 UI 可访问性树（XML 字符串）"""
        self.ensure_session()
        resp = self._get(f"/session/{self.session_id}/source")
        value = resp.get("value", {})
        # WDA 嵌套结构：value.value 或 value 直接是树
        if isinstance(value, dict) and "value" in value:
            return value["value"]
        return str(value)

    def health_check(self) -> dict:
        resp = self._get("/status")
        if resp["status"] != "ok":
            return {"ready": False, "error": resp.get("body")}
        value = resp.get("value", {})
        if isinstance(value, dict) and "value" in value:
            value = value["value"]
        return {"ready": value.get("ready", False), "state": value}

    # ── 元素查找 ──────────────────────────────────────

    def find_element(self, strategy: str, value: str) -> dict:
        """
        查找单个元素。

        strategy 可选:
          - "accessibility id"  → 用你 App 里设置的 accessibilityIdentifier
          - "class name"        → 如 "XCUIElementTypeButton"
          - "name"              → 用元素的 label/title
          - "xpath"             → XPath 表达式
          - "predicate"         → NSPredicate 字符串
          - "class chain"       → iOS 特有的类链选择器
        """
        self.ensure_session()
        resp = self._post(
            f"/session/{self.session_id}/element",
            {"using": strategy, "value": value},
        )
        if resp["status"] == "ok":
            elem = resp.get("value", {}).get("value", resp.get("value", {}))
            if isinstance(elem, dict):
                eid = elem.get("ELEMENT") or elem.get(
                    "element-6066-11e4-a52e-4f735466cecf"
                )
                if eid:
                    return {"status": "ok", "element_id": eid, "element": elem}
        return {"status": "error", "response": resp}

    def find_elements(self, strategy: str, value: str) -> dict:
        """查找多个元素，返回格式同 find_element 但是列表"""
        self.ensure_session()
        resp = self._post(
            f"/session/{self.session_id}/elements",
            {"using": strategy, "value": value},
        )
        if resp["status"] == "ok":
            elems = resp.get("value", {}).get("value", resp.get("value", []))
            if isinstance(elems, list):
                results = []
                for e in elems:
                    eid = e.get("ELEMENT") or e.get(
                        "element-6066-11e4-a52e-4f735466cecf"
                    )
                    results.append({"element_id": eid, "element": e})
                return {"status": "ok", "elements": results, "count": len(results)}
        return {"status": "error", "response": resp}

    # ── 交互操作 ──────────────────────────────────────

    def tap(self, element_id: str) -> dict:
        """点击指定元素"""
        self.ensure_session()
        return self._post(f"/session/{self.session_id}/element/{element_id}/click", {})

    def tap_coordinates(self, x: int, y: int) -> dict:
        """点击指定坐标"""
        self.ensure_session()
        return self._post(f"/session/{self.session_id}/actions", {
            "actions": [{
                "type": "pointer",
                "id": "finger1",
                "parameters": {"pointerType": "touch"},
                "actions": [
                    {"type": "pointerMove", "duration": 0, "x": x, "y": y},
                    {"type": "pointerDown", "button": 0},
                    {"type": "pause", "duration": 50},
                    {"type": "pointerUp", "button": 0},
                ],
            }]
        })

    def input_text(self, element_id: str, text: str) -> dict:
        """在元素中输入文本"""
        self.ensure_session()
        return self._post(
            f"/session/{self.session_id}/element/{element_id}/value",
            {"text": text, "value": list(text)},
        )

    def clear_text(self, element_id: str) -> dict:
        """清除元素文本"""
        self.ensure_session()
        return self._post(f"/session/{self.session_id}/element/{element_id}/clear", {})

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 500) -> dict:
        """滑动操作"""
        self.ensure_session()
        return self._post(f"/session/{self.session_id}/actions", {
            "actions": [{
                "type": "pointer",
                "id": "finger1",
                "parameters": {"pointerType": "touch"},
                "actions": [
                    {"type": "pointerMove", "duration": 0, "x": x1, "y": y1},
                    {"type": "pointerDown", "button": 0},
                    {"type": "pause", "duration": duration_ms},
                    {"type": "pointerMove", "duration": duration_ms, "x": x2, "y": y2},
                    {"type": "pointerUp", "button": 0},
                ],
            }]
        })

    # ── 应用生命周期 ──────────────────────────────────

    def launch_app(self) -> dict:
        """启动应用（simctl + WDA 会话）"""
        # 先用 simctl 启动（更可靠）
        subprocess.run(
            ["xcrun", "simctl", "launch", "booted", self.bundle_id],
            capture_output=True, text=True, check=False,
        )
        # 再建 WDA 会话
        if self.session_id:
            self.delete_session()
        return self.create_session()

    def terminate_app(self) -> dict:
        """终止应用"""
        subprocess.run(
            ["xcrun", "simctl", "terminate", "booted", self.bundle_id],
            capture_output=True, text=True, check=False,
        )
        return self.delete_session()

    # ── 会话自动恢复 ──────────────────────────────────

    def _retry_once_on_invalid_session(self, fn) -> dict:
        """WDA 会话过期时自动重建，重试一次"""
        resp = fn()
        body = str(resp).lower()
        if "invalid session id" in body or "session does not exist" in body:
            self.session_id = None
            self.create_session()
            resp = fn()
        return resp
```

`★ Insight ─────────────────────────────────────`
**`_retry_once_on_invalid_session`** 是生产环境中最关键的方法。WDA 会话会因为超时、App 崩溃、模拟器重启等原因失效。如果没有自动恢复，每次会话过期都需要手动重启整个测试流程。这个方法让系统具备自愈能力。

**`find_element` 返回的 `element_id`** 有两种 key 名：`ELEMENT`（旧版 WDA）和 `element-6066-11e4-a52e-4f735466cecf`（W3C 标准）。你的代码必须两个都检查。
`─────────────────────────────────────────────────`

---

## 第五步：在你的 App 中设置 Accessibility 标识

WDA 通过 iOS 的 Accessibility 系统来定位元素。你需要在 App 代码中给关键控件打标签：

**Flutter 项目**（用 Semantics widget）：
```dart
Semantics(
  identifier: 'login_button',        // ← 这就是 WDA 的 "accessibility id"
  child: ElevatedButton(
    onPressed: () => login(),
    child: Text('Login'),
  ),
)

Semantics(
  identifier: 'email_field',
  child: TextField(decoration: InputDecoration(labelText: 'Email')),
)

Semantics(
  identifier: 'home_screen',         // 标记整个屏幕
  child: HomeView(),
)
```

**SwiftUI 项目**：
```swift
Button("Login") { login() }
    .accessibilityIdentifier("login_button")

TextField("Email", text: $email)
    .accessibilityIdentifier("email_field")
```

**UIKit 项目**：
```swift
loginButton.accessibilityIdentifier = "login_button"
emailField.accessibilityIdentifier = "email_field"
```

`★ Insight ─────────────────────────────────────`
**用 `identifier` 而不是 `label` 来定位元素。** `label` 会随语言切换变化（"Login" → "登录"），而 `identifier` 是固定的、与语言无关的。这就是 Javis 项目中 `semantic_id` 优先于 `text` 的核心原因。这些 identifier 就构成了你 App 的"语义地图"。
`─────────────────────────────────────────────────`

---

## 第六步：构建 + 安装 + 启动（Build → Install → Launch）

创建 `scripts/build_and_install.sh`：

```bash
#!/usr/bin/env bash
set -euo pipefail

BUNDLE_ID="${1:?用法: $0 <bundle_id>}"

echo "=== 1. 编译 ==="
# Flutter 项目：
cd app && flutter build ios --simulator

# SwiftUI 项目（替换上面那行）：
# xcodebuild -scheme YourApp -destination 'platform=iOS Simulator,name=iPhone 16' build

echo "=== 2. 安装 ==="
xcrun simctl install booted build/ios/iphonesimulator/Runner.app
# SwiftUI: xcrun simctl install booted DerivedData/.../YourApp.app

echo "=== 3. 启动 ==="
xcrun simctl launch booted "$BUNDLE_ID"

echo "✓ 构建安装完成: $BUNDLE_ID"
```

---

## 第七步：读取运行时状态（可访问性树）

```python
"""读取并解析 UI 树的工具函数"""

import re


def get_source(bridge: IOSBridgeClient) -> str:
    """获取原始 UI 树 XML"""
    return bridge.get_source()


def find_screens(source_xml: str) -> list[str]:
    """从 UI 树中提取所有 screen 标识（基于 accessibilityIdentifier）"""
    return sorted(set(re.findall(r'screen\.([A-Za-z0-9_]+)', source_xml)))


def find_semantic_ids(source_xml: str) -> list[str]:
    """提取所有 semantic identifier"""
    # 匹配 accessibilityIdentifier 或 Semantics identifier
    return sorted(set(re.findall(
        r'identifier="([^"]+)"|name="([^"]+)"',
        source_xml
    )))


def element_exists(source_xml: str, identifier: str) -> bool:
    """检查指定 identifier 的元素是否存在"""
    return identifier in source_xml


def get_element_bounds(source_xml: str, identifier: str) -> tuple[int, int] | None:
    """获取元素的坐标中心点（用于坐标点击降级）"""
    pattern = rf'<.*?identifier="{identifier}".*?rect="{{x=(\d+).*?y=(\d+).*?width=(\d+).*?height=(\d+)"'
    match = re.search(pattern, source_xml)
    if not match:
        return None
    x, y, w, h = int(match.group(1)), int(match.group(2)), int(match.group(3)), int(match.group(4))
    return (x + w // 2, y + h // 2)
```

---

## 第八步：导航 + 交互（完整的操作循环）

```python
"""Live Test 操作层"""


def navigate_to_screen(bridge: IOSBridgeClient, target_screen: str) -> bool:
    """
    导航到目标屏幕。

    流程：读 UI 树 → 找导航入口 → 点击 → 验证到达
    """
    source = bridge.get_source()

    # 如果已在目标屏幕
    if target_screen in source:
        print(f"  ✓ 已在目标屏幕: {target_screen}")
        return True

    # 查找导航按钮（用 accessibility id）
    result = bridge.find_element("accessibility id", f"nav_{target_screen}")
    if result["status"] == "ok":
        bridge.tap(result["element_id"])
        time.sleep(1)

        # 验证是否到达
        source = bridge.get_source()
        if target_screen in source:
            print(f"  ✓ 导航成功: {target_screen}")
            return True

    print(f"  ✗ 导航失败: {target_screen}")
    return False


def exercise_with_token(
    bridge: IOSBridgeClient,
    field_id: str,
    token: str,
) -> bool:
    """
    用唯一 Token 执行输入操作。

    流程：找输入框 → 清除 → 输入 Token → 验证 UI 中出现 Token
    """
    # 1. 找输入框（每次操作前重新查找，避免 stale element）
    result = bridge.find_element("accessibility id", field_id)
    if result["status"] != "ok":
        print(f"  ✗ 找不到输入框: {field_id}")
        return False

    elem_id = result["element_id"]

    # 2. 清除并输入
    bridge.clear_text(elem_id)

    # 重新查找（清除操作可能使 element_id 失效）
    result = bridge.find_element("accessibility id", field_id)
    if result["status"] != "ok":
        print(f"  ✗ 重新查找失败: {field_id}")
        return False

    elem_id = result["element_id"]
    bridge.input_text(elem_id, token)
    time.sleep(0.5)

    # 3. 验证 UI 中出现 Token
    source = bridge.get_source()
    if token in source:
        print(f"  ✓ Token 输入成功: {token}")
        return True

    print(f"  ✗ Token 未出现在 UI 中")
    return False
```

`★ Insight ─────────────────────────────────────`
**"每次操作前重新查找元素"** 是 iOS 自动化中最容易忽略的规则。WDA 返回的 `element_id` 在以下操作后会失效：清除文本、切换焦点、页面滚动、键盘弹出。Javis 项目把这个原则写入了 SKILL.md 的核心规则：`Re-fetch text field elements before every tap, clear, and input`。
`─────────────────────────────────────────────────`

---

## 第九步：持久化验证（最终证据层）

这是区别于普通 UI 测试的关键步骤——到存储层去找数据。

```python
"""持久化验证工具"""

import subprocess


def get_simulator_data_root(bundle_id: str) -> str:
    """获取模拟器中 App 的数据存储根目录"""
    result = subprocess.run(
        ["xcrun", "simctl", "get_app_container", "booted", bundle_id, "data"],
        capture_output=True, text=True, check=False,
    )
    if result.returncode == 0:
        return result.stdout.strip()

    # 降级：手动构造路径
    booted_udid = subprocess.run(
        ["xcrun", "simctl", "list", "devices", "booted"],
        capture_output=True, text=True, check=False,
    )
    import re
    match = re.search(r'\(([0-9A-F-]{10,})\)', booted_udid.stdout)
    if match:
        udid = match.group(1)
        return f"$HOME/Library/Developer/CoreSimulator/Devices/{udid}/data"

    raise RuntimeError("无法确定模拟器数据目录")


def search_token_in_storage(data_root: str, token: str) -> dict:
    """
    在 App 存储中搜索 Token。

    用 ripgrep 搜索整个数据目录（包括 SQLite 二进制文件）。
    返回匹配结果和匹配类型。
    """
    result = subprocess.run(
        ["rg", "-a", "-F", "-n", token, data_root],
        capture_output=True, text=True, check=False,
    )

    if result.returncode != 0:
        return {"found": False, "matches": []}

    lines = result.stdout.strip().split("\n")
    return {
        "found": True,
        "matches": lines,
        "count": len(lines),
        "has_formatting": any(
            line.startswith(("# ", "## ", "- ", "* ")) or f"# {token}" in line
            for line in lines
        ),
    }


def verify_persistence(bundle_id: str, token: str, expected_format: str | None = None) -> dict:
    """
    完整的持久化验证。

    Args:
        bundle_id: App Bundle ID
        token: 原始 Token（如 "LIVEHEAD001"）
        expected_format: 期望的格式化形式（如 "# LIVEHEAD001"）

    Returns:
        验证结果字典
    """
    data_root = get_simulator_data_root(bundle_id)

    # 先搜格式化形式（如果有）
    if expected_format:
        formatted = search_token_in_storage(data_root, expected_format)
        if formatted["found"]:
            return {
                "pass": True,
                "level": "full",
                "detail": f"格式化 Token 找到: {expected_format}",
                "matches": formatted["matches"],
            }

    # 再搜原始 Token
    raw = search_token_in_storage(data_root, token)
    if raw["found"]:
        if expected_format:
            return {
                "pass": False,
                "level": "partial",
                "detail": f"原始 Token 找到但格式化未应用: {token}",
                "matches": raw["matches"],
            }
        return {
            "pass": True,
            "level": "full",
            "detail": f"Token 找到: {token}",
            "matches": raw["matches"],
        }

    return {
        "pass": False,
        "level": "none",
        "detail": f"Token 未找到: {token}",
        "matches": [],
    }
```

`★ Insight ─────────────────────────────────────`
**`rg -a -F`** 的三个参数各有深意：
- **`-a`**: 搜索二进制文件。SQLite 数据库是二进制格式，不用 `-a` 就搜不到。
- **`-F`**: 精确字符串匹配，不走正则。Token 通常包含特殊字符，正则可能误匹配。
- **`-n`**: 显示行号，方便定位到具体文件和位置。

这一步证明的不只是"UI 看起来对了"，而是"数据确实存进去了"。
`─────────────────────────────────────────────────`

---

## 第十步：完整工作流编排

把所有步骤串起来：

```python
"""完整的 Live Test 工作流 — 适用于任意 iOS 项目"""

import time
from harness.bridge_client import IOSBridgeClient
from harness.persistence import verify_persistence


# ── 配置（换成你自己的）──────────────────────────────

BUNDLE_ID = "com.yourcompany.yourapp"       # 你的 App Bundle ID
WDA_HOST = "127.0.0.1"
WDA_PORT = 8100

# 目标行为配置
TARGET_SCREEN = "home_screen"                # 目标页面的 accessibility ID
INPUT_FIELD_ID = "note_input"                # 输入框的 accessibility ID
SAVE_BUTTON_ID = "save_button"               # 保存按钮的 accessibility ID
TOKEN = "LIVEHEAD001"                        # 本次测试的唯一标记
EXPECTED_FORMAT = "# LIVEHEAD001"            # 存储后期望的格式


# ── Step 1: 环境确认 ────────────────────────────────

def step1_confirm_environment(bridge: IOSBridgeClient) -> bool:
    print("Step 1: 确认环境")
    health = bridge.health_check()
    if not health.get("ready"):
        print("  ✗ WDA 未就绪，请先运行 start_wda.sh")
        return False
    print("  ✓ WDA 就绪")
    return True


# ── Step 2: 构建安装（按需）─────────────────────────

def step2_install_build() -> bool:
    print("Step 2: 构建安装（跳过 — 假设已手动构建）")
    # 需要时取消注释：
    # import subprocess
    # subprocess.run(["bash", "scripts/build_and_install.sh", BUNDLE_ID], check=True)
    return True


# ── Step 3: 读取运行时状态 ─────────────────────────

def step3_read_runtime_state(bridge: IOSBridgeClient) -> str:
    print("Step 3: 读取运行时状态")
    source = bridge.get_source()
    if not source or len(source) < 100:
        print("  ✗ UI 树为空或异常")
        return ""
    print(f"  ✓ UI 树获取成功，长度: {len(source)}")
    return source


# ── Step 4: 导航到目标 ─────────────────────────────

def step4_navigate(bridge: IOSBridgeClient, target: str) -> bool:
    print(f"Step 4: 导航到 {target}")
    source = bridge.get_source()
    if target in source:
        print(f"  ✓ 已在目标: {target}")
        return True

    # 根据你的 App 的导航结构定制
    result = bridge.find_element("accessibility id", f"tab_{target}")
    if result["status"] == "ok":
        bridge.tap(result["element_id"])
        time.sleep(1)
        source = bridge.get_source()
        if target in source:
            print(f"  ✓ 导航成功: {target}")
            return True

    print(f"  ✗ 导航失败: {target}")
    return False


# ── Step 5: 执行变更 ──────────────────────────────

def step5_exercise(bridge: IOSBridgeClient) -> bool:
    print("Step 5: 执行变更")

    # 5a. 可见性检查：确认控件存在
    source = bridge.get_source()
    for aid in [INPUT_FIELD_ID, SAVE_BUTTON_ID]:
        if aid not in source:
            print(f"  ✗ 控件不存在: {aid}")
            return False
    print("  ✓ 所有目标控件存在")

    # 5b. 交互：输入 Token
    result = bridge.find_element("accessibility id", INPUT_FIELD_ID)
    if result["status"] != "ok":
        print(f"  ✗ 找不到输入框: {INPUT_FIELD_ID}")
        return False

    elem_id = result["element_id"]
    bridge.clear_text(elem_id)

    # 重新查找（避免 stale element）
    result = bridge.find_element("accessibility id", INPUT_FIELD_ID)
    elem_id = result["element_id"]
    bridge.input_text(elem_id, TOKEN)
    time.sleep(0.5)

    # 5c. 点击保存
    result = bridge.find_element("accessibility id", SAVE_BUTTON_ID)
    if result["status"] != "ok":
        print(f"  ✗ 找不到保存按钮: {SAVE_BUTTON_ID}")
        return False

    bridge.tap(result["element_id"])
    time.sleep(1)

    # 5d. 验证 UI 状态
    source = bridge.get_source()
    if TOKEN in source:
        print(f"  ✓ Token 出现在 UI 中: {TOKEN}")
        return True

    print("  ✗ Token 未出现在 UI 中")
    return False


# ── Step 6: 持久化验证 ─────────────────────────────

def step6_verify_persistence() -> dict:
    print("Step 6: 持久化验证")
    result = verify_persistence(BUNDLE_ID, TOKEN, EXPECTED_FORMAT)
    if result["pass"]:
        print(f"  ✓ 持久化通过: {result['detail']}")
    else:
        print(f"  ✗ 持久化失败: {result['detail']}")
    return result


# ── Step 7: 报告 ───────────────────────────────────

def step7_report(results: dict) -> None:
    print("\n" + "=" * 50)
    print("Run Summary")
    print("=" * 50)
    checks = ["env", "build", "runtime", "navigate", "exercise", "persistence"]
    passed = sum(1 for c in checks if results.get(c))
    failed = sum(1 for c in checks if not results.get(c))
    print(f"Pass: {passed}/{len(checks)}, Fail: {failed}/{len(checks)}")

    if all(results.values()):
        print("✓ 所有检查通过")
    else:
        failed_steps = [c for c in checks if not results.get(c)]
        print(f"✗ 失败步骤: {', '.join(failed_steps)}")


# ── 主流程 ────────────────────────────────────────

def run_live_test() -> None:
    print(f"Live Test: {BUNDLE_ID}\n")

    bridge = IOSBridgeClient(
        bundle_id=BUNDLE_ID,
        host=WDA_HOST,
        port=WDA_PORT,
    )

    results = {}

    # Step 1
    results["env"] = step1_confirm_environment(bridge)
    if not results["env"]:
        step7_report(results)
        return

    # Step 2
    results["build"] = step2_install_build()
    if not results["build"]:
        step7_report(results)
        return

    # Step 3
    source = step3_read_runtime_state(bridge)
    results["runtime"] = bool(source)
    if not results["runtime"]:
        step7_report(results)
        return

    # Step 4
    results["navigate"] = step4_navigate(bridge, TARGET_SCREEN)
    if not results["navigate"]:
        step7_report(results)
        return

    # Step 5
    results["exercise"] = step5_exercise(bridge)
    # 不 return：即使 UI 验证失败，仍尝试持久化检查

    # Step 6
    persist = step6_verify_persistence()
    results["persistence"] = persist["pass"]

    # Step 7
    step7_report(results)


if __name__ == "__main__":
    run_live_test()
```

---

## 文件结构总结

在任意 iOS 项目中复用这套机制，你需要创建的文件：

```
your_ios_project/
├── harness/
│   ├── bridge_client.py          # 第四步：WDA HTTP 客户端（通用，不需修改）
│   ├── selectors.py              # 第七步：UI 树解析工具（通用）
│   ├── persistence.py            # 第九步：持久化验证工具（通用）
│   └── live_test.py              # 第十步：工作流编排（按你的 App 定制）
├── scripts/
│   ├── check_env.sh              # 第二步：环境检查
│   ├── start_wda.sh              # 第三步：启动 WDA
│   └── build_and_install.sh      # 第六步：构建安装
└── (你的 App 代码，需加 accessibility identifier)
```

`★ Insight ─────────────────────────────────────`
**只有 `live_test.py` 需要按 App 定制**（改 `BUNDLE_ID`、`TARGET_SCREEN`、`INPUT_FIELD_ID` 等配置）。其他三个 Python 文件和三个 Shell 脚本在任何 iOS 项目中都通用。

移植到新项目的最小步骤：
1. 复制 `harness/` 和 `scripts/` 到新项目
2. 在 App 代码中给关键控件加 `accessibilityIdentifier`
3. 修改 `live_test.py` 顶部的配置常量
4. `bash scripts/start_wda.sh` → `python harness/live_test.py`
`─────────────────────────────────────────────────`