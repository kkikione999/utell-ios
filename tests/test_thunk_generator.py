"""Unit tests for thunk_generator module."""

from __future__ import annotations

from utell_ios.swift_parser import PreviewBlock, SwiftViewInfo
from utell_ios.thunk_generator import (
    generate_thunk,
    generate_thunk_from_preview,
    generate_thunk_from_view,
)


class TestGenerateThunk:

    def test_basic_thunk_generation(self):
        result = generate_thunk(
            module_name="MyApp",
            source_file_name="ContentView.swift",
            view_body_source='Text("Hello")',
        )
        assert 'import SwiftUI' in result
        assert '@_private(sourceFile: "ContentView.swift") import MyApp' in result
        assert "struct _UtellPreviewWrapper: View" in result
        assert 'Text("Hello")' in result
        assert '@_cdecl("axe_preview_refresh")' in result
        assert "UIHostingController" in result

    def test_thunk_with_extra_imports(self):
        result = generate_thunk(
            module_name="MyApp",
            source_file_name="View.swift",
            view_body_source="Text(\"\")",
            extra_imports="import MyKit\nimport OtherModule",
        )
        assert "import MyKit" in result
        assert "import OtherModule" in result

    def test_thunk_from_preview(self):
        preview = PreviewBlock(name="Test", body="ContentView()", source_file="Main.swift")
        result = generate_thunk_from_preview(
            module_name="MyApp",
            preview=preview,
        )
        assert '@_private(sourceFile: "Main.swift") import MyApp' in result
        assert "ContentView()" in result

    def test_thunk_from_view(self):
        view = SwiftViewInfo(
            struct_name="ProfileView",
            view_body="Text(\"Profile\")",
            source_file="ProfileView.swift",
            conformances=("View",),
        )
        result = generate_thunk_from_view(
            module_name="MyApp",
            view=view,
        )
        assert '@_private(sourceFile: "ProfileView.swift") import MyApp' in result
        assert "ProfileView()" in result

    def test_thunk_has_window_swap_logic(self):
        result = generate_thunk(
            module_name="MyApp",
            source_file_name="View.swift",
            view_body_source="EmptyView()",
        )
        assert "UIApplication.shared.connectedScenes" in result
        assert "UIWindowScene" in result
        assert "rootViewController" in result
