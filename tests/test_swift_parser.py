"""Unit tests for swift_parser module."""

from __future__ import annotations

import pytest

from utell_ios.swift_parser import (
    ParsedFile,
    PreviewBlock,
    SwiftViewInfo,
    parse_source,
)


class TestFindViewStructs:

    def test_simple_view_struct(self):
        src = """
import SwiftUI

struct ContentView: View {
    var body: some View {
        Text("Hello")
    }
}
"""
        result = parse_source(src, "ContentView.swift")
        assert len(result.views) == 1
        assert result.views[0].struct_name == "ContentView"
        assert 'Text("Hello")' in result.views[0].view_body
        assert result.views[0].source_file == "ContentView.swift"

    def test_multiple_view_structs(self):
        src = """
struct HeaderView: View {
    var body: some View {
        Text("Header")
    }
}

struct FooterView: View {
    var body: some View {
        Text("Footer")
    }
}
"""
        result = parse_source(src)
        assert len(result.views) == 2
        names = [v.struct_name for v in result.views]
        assert "HeaderView" in names
        assert "FooterView" in names

    def test_non_view_struct_ignored(self):
        src = """
struct UserModel {
    var name: String
    var age: Int
}
"""
        result = parse_source(src)
        assert len(result.views) == 0

    def test_nested_braces_in_body(self):
        src = """
struct ContentView: View {
    var body: some View {
        VStack {
            if true {
                Text("Yes")
            } else {
                Text("No")
            }
        }
    }
}
"""
        result = parse_source(src)
        assert len(result.views) == 1
        assert "VStack" in result.views[0].view_body
        assert "Text(\"No\")" in result.views[0].view_body

    def test_view_with_multiple_conformances(self):
        src = """
struct ProfileView: View, Equatable {
    var body: some View {
        Text("Profile")
    }
}
"""
        result = parse_source(src)
        assert len(result.views) == 1
        assert result.views[0].struct_name == "ProfileView"


class TestFindPreviewBlocks:

    def test_unnamed_preview(self):
        src = """
#Preview {
    ContentView()
}
"""
        result = parse_source(src)
        assert len(result.previews) == 1
        assert result.previews[0].name is None
        assert "ContentView()" in result.previews[0].body

    def test_named_preview(self):
        src = '''
#Preview("Dark Mode") {
    ContentView()
        .preferredColorScheme(.dark)
}
'''
        result = parse_source(src)
        assert len(result.previews) == 1
        assert result.previews[0].name == "Dark Mode"

    def test_multiple_previews(self):
        src = '''
#Preview("Light") {
    ContentView()
}

#Preview("Dark") {
    ContentView()
        .preferredColorScheme(.dark)
}
'''
        result = parse_source(src)
        assert len(result.previews) == 2

    def test_preview_with_nested_braces(self):
        src = """
#Preview {
    NavigationStack {
        VStack {
            Text("A")
            Text("B")
        }
    }
}
"""
        result = parse_source(src)
        assert len(result.previews) == 1
        assert "NavigationStack" in result.previews[0].body

    def test_no_previews(self):
        src = """
struct ContentView: View {
    var body: some View {
        Text("Hello")
    }
}
"""
        result = parse_source(src)
        assert len(result.previews) == 0


class TestFindImports:

    def test_extract_imports(self):
        src = """
import SwiftUI
import Foundation
import MyKit
"""
        result = parse_source(src)
        assert "SwiftUI" in result.imports
        assert "Foundation" in result.imports
        assert "MyKit" in result.imports

    def test_no_imports(self):
        result = parse_source("let x = 1")
        assert len(result.imports) == 0


class TestCommentsStripped:

    def test_single_line_comments_ignored(self):
        src = """
// import Foo
struct ContentView: View {
    // var unused: Int
    var body: some View {
        Text("Hi") // inline comment
    }
}
"""
        result = parse_source(src)
        assert len(result.views) == 1
        assert "Foo" not in str(result.imports)

    def test_block_comments_ignored(self):
        src = """
/* This is a comment
   struct FakeView: View { } */
struct RealView: View {
    var body: some View {
        Text("Real")
    }
}
"""
        result = parse_source(src)
        assert len(result.views) == 1
        assert result.views[0].struct_name == "RealView"
