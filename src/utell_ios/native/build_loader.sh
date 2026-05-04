#!/bin/bash
# Compile the utell-loader dylib for iOS Simulator (arm64).
# Run once from the project root: bash src/utell_ios/native/build_loader.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SOURCE="$SCRIPT_DIR/loader.m"
OUTPUT="$SCRIPT_DIR/loader.dylib"

SDK_PATH=$(xcrun --sdk iphonesimulator --show-sdk-path)
SDK_VERSION=$(xcrun --sdk iphonesimulator --show-sdk-version)

echo "Compiling loader.m → loader.dylib"
echo "  SDK: $SDK_PATH (version $SDK_VERSION)"

clang -dynamiclib \
    -target arm64-apple-ios${SDK_VERSION}-simulator \
    -isysroot "$SDK_PATH" \
    -framework Foundation -framework UIKit \
    -lobjc \
    -o "$OUTPUT" \
    "$SOURCE"

codesign -f -s - "$OUTPUT"

echo "Done: $OUTPUT"
file "$OUTPUT"
