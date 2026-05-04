"""Unit tests for thunk_generator module."""

from __future__ import annotations

from utell_ios.swift_parser import SwiftViewInfo
from utell_ios.thunk_generator import (
    generate_thunk,
    generate_thunk_from_view,
)


class TestGenerateThunk:

    def test_basic_thunk_generation(self):
        result = generate_thunk(
            module_name="MyApp",
            source_file_name="ContentView.swift",
            struct_name="ContentView",
            view_body_source='Text("Hello")',
        )
        assert "import SwiftUI" in result
        assert '@_private(sourceFile: "ContentView.swift") import MyApp' in result
        assert "extension ContentView" in result
        assert "@_dynamicReplacement(for: body)" in result
        assert "var _hotreload_body: some View" in result
        assert 'Text("Hello")' in result
        assert '@_cdecl("axe_preview_refresh")' in result

    def test_thunk_with_extra_imports(self):
        result = generate_thunk(
            module_name="MyApp",
            source_file_name="View.swift",
            struct_name="MyView",
            view_body_source='Text("")',
            extra_imports="import MyKit\nimport OtherModule",
        )
        assert "import MyKit" in result
        assert "import OtherModule" in result

    def test_thunk_from_view(self):
        view = SwiftViewInfo(
            struct_name="ProfileView",
            view_body='Text("Profile")',
            source_file="ProfileView.swift",
            conformances=("View",),
        )
        result = generate_thunk_from_view(
            module_name="MyApp",
            view=view,
        )
        assert '@_private(sourceFile: "ProfileView.swift") import MyApp' in result
        assert "extension ProfileView" in result
        assert '@_dynamicReplacement(for: body)' in result
        assert 'Text("Profile")' in result

    def test_thunk_has_layout_trigger_logic(self):
        result = generate_thunk(
            module_name="MyApp",
            source_file_name="View.swift",
            struct_name="TestView",
            view_body_source="EmptyView()",
        )
        assert "UIApplication.shared.connectedScenes" in result
        assert "UIWindowScene" in result
        assert "setNeedsLayout" in result
        assert "layoutIfNeeded" in result

    def test_thunk_uses_dynamic_replacement(self):
        result = generate_thunk(
            module_name="MyApp",
            source_file_name="Foo.swift",
            struct_name="FooView",
            view_body_source="Color.red",
        )
        assert "@_dynamicReplacement(for: body)" in result
        assert "extension FooView" in result
        assert "_hotreload_body" in result
