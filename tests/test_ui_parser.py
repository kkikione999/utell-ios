"""Tests for the UI tree parsing utilities."""

from __future__ import annotations

import pytest

from utell_ios.ui_parser import (
    SPRINGBOARD_IDENTIFIERS,
    analyze_accessibility,
    detect_foreground_app,
    element_exists,
    find_screens,
    find_semantic_ids,
    get_element_bounds,
)

# ---------------------------------------------------------------------------
# Sample XML fixtures
# ---------------------------------------------------------------------------

SAMPLE_XML = """\
<XCUIElementTypeApplication>
  <XCUIElementTypeWindow>
    <XCUIElementTypeOther name="screen.home">
      <XCUIElementTypeButton identifier="login_button" name="Login"
        rect="{{x=10, y=20, width=100, height=50}}" />
      <XCUIElementTypeStaticText identifier="welcome_label" name="Welcome" />
    </XCUIElementTypeOther>
  </XCUIElementTypeWindow>
  <XCUIElementTypeWindow>
    <XCUIElementTypeOther name="screen.settings">
      <XCUIElementTypeButton identifier="logout_button" name="Logout" />
    </XCUIElementTypeOther>
  </XCUIElementTypeWindow>
</XCUIElementTypeApplication>
"""

XML_WITH_BOUNDS = """\
<XCUIElementTypeApplication>
  <XCUIElementTypeButton identifier="submit_btn" name="Submit" rect="{x=20, y=40, width=200, height=100}" />
</XCUIElementTypeApplication>
"""

XML_NO_BOUNDS = """\
<XCUIElementTypeApplication>
  <XCUIElementTypeButton identifier="missing_btn" name="Missing" />
</XCUIElementTypeApplication>
"""

XML_BOUNDS_BY_NAME = """\
<XCUIElementTypeApplication>
  <XCUIElementTypeButton name="Submit" rect="{x=20, y=40, width=200, height=100}" />
</XCUIElementTypeApplication>
"""


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestFindScreens:
    def test_find_screens(self) -> None:
        result = find_screens(SAMPLE_XML)
        assert "home" in result
        assert "settings" in result


class TestFindSemanticIds:
    def test_find_semantic_ids(self) -> None:
        result = find_semantic_ids(SAMPLE_XML)
        identifiers = [pair for pair in result if pair[0] != ""]
        id_values = [pair[0] for pair in identifiers]
        assert "login_button" in id_values
        assert "welcome_label" in id_values


class TestElementExists:
    def test_element_exists_true(self) -> None:
        assert element_exists(SAMPLE_XML, "login_button") is True

    def test_element_exists_false(self) -> None:
        assert element_exists(SAMPLE_XML, "nonexistent_element") is False


class TestGetElementBounds:
    def test_get_element_bounds(self) -> None:
        # rect: x=20, y=40, w=200, h=100 => center (20+100, 40+50) = (120, 90)
        result = get_element_bounds(XML_WITH_BOUNDS, "submit_btn")
        assert result is not None
        assert result == (120, 90)

    def test_get_element_bounds_not_found(self) -> None:
        result = get_element_bounds(XML_NO_BOUNDS, "nonexistent")
        assert result is None

    def test_get_element_bounds_by_name(self) -> None:
        """Elements with only name (no identifier) should be findable."""
        result = get_element_bounds(XML_BOUNDS_BY_NAME, "Submit")
        assert result is not None
        assert result == (120, 90)


# ---------------------------------------------------------------------------
# Accessibility analysis fixtures
# ---------------------------------------------------------------------------

PARTIAL_COVERAGE_XML = """\
<XCUIElementTypeApplication>
  <XCUIElementTypeWindow>
    <XCUIElementTypeOther name="screen.login">
      <XCUIElementTypeButton name="Login" />
      <XCUIElementTypeTextField name="Email" />
      <XCUIElementTypeSecureTextField />
      <XCUIElementTypeButton />
    </XCUIElementTypeOther>
  </XCUIElementTypeWindow>
</XCUIElementTypeApplication>
"""

FULL_COVERAGE_XML = """\
<XCUIElementTypeApplication>
  <XCUIElementTypeButton name="Button 1" />
  <XCUIElementTypeTextField name="Field 1" />
</XCUIElementTypeApplication>
"""

NO_INTERACTIVE_XML = """\
<XCUIElementTypeApplication>
  <XCUIElementTypeStaticText name="Title" />
  <XCUIElementTypeImage name="Logo" />
</XCUIElementTypeApplication>
"""

NON_ASCII_XML = """\
<XCUIElementTypeApplication>
  <XCUIElementTypeButton />
  <XCUIElementTypeTextField name="邮箱" />
</XCUIElementTypeApplication>
"""


# ---------------------------------------------------------------------------
# Accessibility analysis tests
# ---------------------------------------------------------------------------


class TestAnalyzeAccessibility:
    def test_partial_coverage(self) -> None:
        result = analyze_accessibility(PARTIAL_COVERAGE_XML)
        assert result["total_interactive"] == 4
        assert result["with_identifier"] == 2
        assert result["coverage_percent"] == 50
        assert len(result["missing"]) == 2

    def test_missing_element_suggestions(self) -> None:
        result = analyze_accessibility(PARTIAL_COVERAGE_XML)
        missing = result["missing"]
        # SecureTextField (no name) and Button (no name)
        ids = [m["suggested_id"] for m in missing]
        assert "set_accessibility_id_for_securefield" in ids
        assert "set_accessibility_id_for_btn" in ids

        for m in missing:
            assert "swiftui" in m
            assert "uikit" in m
            assert ".accessibilityIdentifier(" in m["swiftui"]
            assert ".accessibilityIdentifier =" in m["uikit"]

    def test_full_coverage(self) -> None:
        result = analyze_accessibility(FULL_COVERAGE_XML)
        assert result["coverage_percent"] == 100
        assert result["missing"] == []

    def test_no_interactive_elements(self) -> None:
        result = analyze_accessibility(NO_INTERACTIVE_XML)
        assert result["total_interactive"] == 0
        assert result["coverage_percent"] == 0
        assert result["missing"] == []

    def test_non_ascii_name_falls_back(self) -> None:
        result = analyze_accessibility(NON_ASCII_XML)
        assert result["total_interactive"] == 2
        assert result["with_identifier"] == 1
        missing = result["missing"]
        assert len(missing) == 1
        # Button with no name or label gets actionable fallback
        assert missing[0]["suggested_id"] == "set_accessibility_id_for_btn"

    def test_self_closing_elements(self) -> None:
        xml = '<XCUIElementTypeButton name="OK" />'
        result = analyze_accessibility(xml)
        assert result["total_interactive"] == 1
        assert result["with_identifier"] == 1
        assert result["missing"] == []

    def test_label_used_as_fallback_name(self) -> None:
        xml = '<XCUIElementTypeSwitch label="Dark Mode" />'
        result = analyze_accessibility(xml)
        # label is used as fallback for name, so element is covered
        assert result["with_identifier"] == 1
        assert result["missing"] == []

    def test_deduplication_of_suggestions(self) -> None:
        xml = """\
<XCUIElementTypeApplication>
  <XCUIElementTypeButton />
  <XCUIElementTypeButton />
  <XCUIElementTypeButton />
</XCUIElementTypeApplication>
"""
        result = analyze_accessibility(xml)
        assert result["total_interactive"] == 3
        assert len(result["missing"]) == 1
        assert result["missing"][0]["suggested_id"] == "set_accessibility_id_for_btn"

    def test_guidance_field_present(self) -> None:
        xml = """\
<XCUIElementTypeApplication>
  <XCUIElementTypeButton />
  <XCUIElementTypeSwitch name="Dark Mode" />
</XCUIElementTypeApplication>
"""
        result = analyze_accessibility(xml)
        missing = result["missing"]
        assert len(missing) == 1
        assert "guidance" in missing[0]
        assert "accessibilityIdentifier" in missing[0]["guidance"]


# ---------------------------------------------------------------------------
# Foreground detection tests
# ---------------------------------------------------------------------------


class TestDetectForegroundApp:
    def test_returns_app_name(self) -> None:
        xml = '<XCUIElementTypeApplication name="MyApp"><XCUIElementTypeWindow /></XCUIElementTypeApplication>'
        assert detect_foreground_app(xml) == "MyApp"

    def test_returns_springboard(self) -> None:
        xml = '<XCUIElementTypeApplication name="SpringBoard"><XCUIElementTypeWindow /></XCUIElementTypeApplication>'
        assert detect_foreground_app(xml) == "SpringBoard"

    def test_returns_none_for_empty_xml(self) -> None:
        assert detect_foreground_app("") is None

    def test_returns_none_when_no_name(self) -> None:
        xml = '<XCUIElementTypeApplication><XCUIElementTypeWindow /></XCUIElementTypeApplication>'
        assert detect_foreground_app(xml) is None


class TestSpringboardIdentifiers:
    def test_springboard_in_identifiers(self) -> None:
        assert "SpringBoard" in SPRINGBOARD_IDENTIFIERS
        assert "com.apple.springboard" in SPRINGBOARD_IDENTIFIERS
