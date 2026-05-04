"""Compile SwiftUI thunk code into a dylib for hot-reload injection."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class CompileResult:
    success: bool
    dylib_path: str | None = None
    stderr: str = ""


_cached_sdk_version: str | None = None
_cached_sdk_path: str | None = None


def get_simulator_sdk_version() -> str:
    global _cached_sdk_version
    if _cached_sdk_version is not None:
        return _cached_sdk_version
    result = subprocess.run(
        ["xcrun", "--sdk", "iphonesimulator", "--show-sdk-version"],
        capture_output=True, text=True, check=False,
    )
    _cached_sdk_version = result.stdout.strip() or "18.0"
    return _cached_sdk_version


def _get_simulator_sdk_path() -> str:
    global _cached_sdk_path
    if _cached_sdk_path is not None:
        return _cached_sdk_path
    result = subprocess.run(
        ["xcrun", "--sdk", "iphonesimulator", "--show-sdk-path"],
        capture_output=True, text=True, check=False,
    )
    _cached_sdk_path = result.stdout.strip()
    return _cached_sdk_path


def compile_thunk(
    thunk_source_path: str,
    output_dylib_path: str,
    build_products_dir: str,
    product_name: str,
    sdk_version: str = "",
) -> CompileResult:
    if not sdk_version:
        sdk_version = get_simulator_sdk_version()

    sdk_path = _get_simulator_sdk_path()

    cmd = [
        "xcrun", "swiftc",
        "-target", f"arm64-apple-ios{sdk_version}-simulator",
        "-sdk", sdk_path,
        "-emit-library",
        "-module-name", "thunk",
        "-o", output_dylib_path,
        thunk_source_path,
        "-I", build_products_dir,
        "-L", build_products_dir,
        "-Xfrontend", "-enable-private-imports",
        "-Xfrontend", "-enable-implicit-dynamic",
        "-Xfrontend", "-disable-previous-implementation-calls-in-dynamic-replacements",
        "-Xlinker", "-undefined",
        "-Xlinker", "suppress",
        "-Xlinker", "-flat_namespace",
    ]

    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        return CompileResult(success=False, stderr=result.stderr)

    codesign = subprocess.run(
        ["codesign", "-f", "-s", "-", output_dylib_path],
        capture_output=True, text=True, check=False,
    )
    if codesign.returncode != 0:
        return CompileResult(success=False, stderr=f"codesign failed: {codesign.stderr}")

    return CompileResult(success=True, dylib_path=output_dylib_path)
