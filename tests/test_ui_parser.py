"""Tests for the UI tree parsing utilities."""

from __future__ import annotations

import pytest

from utell_ios.ui_parser import (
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
