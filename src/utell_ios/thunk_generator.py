"""Generate SwiftUI dynamic replacement thunk code for hot-reload."""

from __future__ import annotations

from utell_ios.swift_parser import PreviewBlock, SwiftViewInfo

REFRESH_SYMBOL = "axe_preview_refresh"

_THUNK_TEMPLATE = """\
import SwiftUI
{extra_imports}
@_private(sourceFile: "{source_file}") import {module_name}

struct _UtellPreviewWrapper: View {{
    var body: some View {{
    {view_body}
    }}
}}

import UIKit

@_cdecl("{refresh_symbol}")
public func _utellPreviewRefresh() {{
    let hc = UIHostingController(rootView: AnyView(_UtellPreviewWrapper()))
    for scene in UIApplication.shared.connectedScenes {{
        guard let ws = scene as? UIWindowScene else {{ continue }}
        guard let window = ws.windows.first else {{ continue }}
        window.rootViewController = hc
        window.makeKeyAndVisible()
        break
    }}
}}
"""


def generate_thunk(
    module_name: str,
    source_file_name: str,
    view_body_source: str,
    extra_imports: str = "",
) -> str:
    body = _indent_body(view_body_source)
    return _THUNK_TEMPLATE.format(
        module_name=module_name,
        source_file=source_file_name,
        view_body=body,
        extra_imports=extra_imports,
        refresh_symbol=REFRESH_SYMBOL,
    )


def generate_thunk_from_preview(
    module_name: str,
    preview: PreviewBlock,
    extra_imports: str = "",
) -> str:
    return generate_thunk(
        module_name=module_name,
        source_file_name=preview.source_file,
        view_body_source=preview.body,
        extra_imports=extra_imports,
    )


def generate_thunk_from_view(
    module_name: str,
    view: SwiftViewInfo,
    extra_imports: str = "",
) -> str:
    body = f"{view.struct_name}()"
    return generate_thunk(
        module_name=module_name,
        source_file_name=view.source_file,
        view_body_source=body,
        extra_imports=extra_imports,
    )


def _indent_body(body: str, spaces: int = 4) -> str:
    indent = " " * spaces
    lines = body.splitlines()
    return "\n".join(indent + line if line.strip() else line for line in lines)
