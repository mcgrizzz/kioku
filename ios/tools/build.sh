#!/bin/bash
# Build Kioku for iOS devices from a clean checkout:
# dependencies → Rust core → PyQt6 sources → site-packages → Xcode build.
#
#   KIOKU_TEAM=<Apple team id> tools/build.sh   signed build for your devices
#   tools/build.sh                              unsigned; also writes
#                                               build/Kioku-<version>-unsigned.ipa
#                                               for sideloading tools to re-sign
#   KIOKU_GENERATOR=ninja tools/build.sh        unsigned, built with Ninja
#                                               instead of Xcode (CMakeLists.txt);
#                                               the only way on Linux, where
#                                               tools/toolchain.sh stands in for
#                                               Xcode (an iPhoneOS SDK in IOS_SDK)
# Env: KIOKU_VERSION, KIOKU_BUILD (default: Anki's version, 1),
#      KIOKU_BUNDLE_ID, KIOKU_DISPLAY_NAME (Ninja: the name under the icon),
#      KIOKU_DEV_BUILD=1 (allow the dev command channel; run_device.sh sets it)
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
source "$ROOT/../shared/versions.env"
VERSION=${KIOKU_VERSION:-$ANKI_PY_VERSION}
BUILD_NUMBER=${KIOKU_BUILD:-1}
TEAM=${KIOKU_TEAM:-}
source "$ROOT/tools/toolchain.sh"
if [ "$(uname)" = Linux ] && [ "${KIOKU_GENERATOR:-xcode}" != ninja ]; then
    echo "on Linux: KIOKU_GENERATOR=ninja (no Xcode)" >&2
    exit 1
fi

"$ROOT/tools/fetch_deps.sh"
"$ROOT/tools/build_qt_plugin.sh"
"$ROOT/tools/build_qt_gui.sh"
"$ROOT/tools/build_rust.sh" aarch64-apple-ios
"$ROOT/tools/gen_pyqt.sh" > /dev/null
"$ROOT/../shared/tools/prepare_site.sh" "$ROOT/.venv/bin/python" "$ROOT/deps/sdist" "$ROOT/build/site"
"$ROOT/../shared/tools/build_pymupdf.sh" ios > "$ROOT/build/pymupdf.log" 2>&1 || {
    tail -30 "$ROOT/build/pymupdf.log"; exit 1; }
rsync -a "$ROOT/../build/pymupdf/ios/site/" "$ROOT/build/site/"
"$ROOT/../shared/tools/build_programs.sh" ios > "$ROOT/build/programs.log" 2>&1 || {
    tail -30 "$ROOT/build/programs.log"; exit 1; }
rsync -a --delete "$ROOT/../build/programs/data/" "$ROOT/build/site/kioku_programs_data/"
# Python packages with native code (numpy, Pillow, cryptography, lxml, ...)
"$ROOT/../shared/tools/build_wheels.sh" ios > "$ROOT/build/wheels.log" 2>&1 || {
    tail -30 "$ROOT/build/wheels.log"; exit 1; }
rsync -a "$ROOT/../build/wheels/ios/site/" "$ROOT/build/site/"

if [ "${KIOKU_GENERATOR:-xcode}" = ninja ]; then
    [ -z "$TEAM" ] || { echo "KIOKU_GENERATOR=ninja builds unsigned only" >&2; exit 1; }
    "$ROOT/../shared/tools/cmake_fresh.sh" "$ROOT/build/ninja" "$QT/ios"
    "$QT/ios/bin/qt-cmake" -S "$ROOT" -B "$ROOT/build/ninja" -G Ninja \
        -DCMAKE_BUILD_TYPE=Release "${QT_CMAKE_ARGS[@]}" -DCMAKE_OSX_ARCHITECTURES=arm64 \
        -DCMAKE_OSX_DEPLOYMENT_TARGET=17.0 \
        -DKIOKU_VERSION="$VERSION" -DKIOKU_BUILD="$BUILD_NUMBER" \
        -DKIOKU_BUNDLE_ID="${KIOKU_BUNDLE_ID:-io.ankidesk.kioku}" \
        -DKIOKU_DISPLAY_NAME="${KIOKU_DISPLAY_NAME:-Kioku}" > "$ROOT/build/ninja-cmake.log" || {
        tail -40 "$ROOT/build/ninja-cmake.log"; exit 1; }
    cmake --build "$ROOT/build/ninja" > "$ROOT/build/ninja.log" 2>&1 || {
        grep -E 'error:|FAILED|^ld: |ld64.lld: |Undefined' -A3 "$ROOT/build/ninja.log" | head -60
        exit 1
    }
    APP=$(find "$ROOT/build/ninja" -maxdepth 2 -name Kioku.app -type d | head -1)
    [ -n "$APP" ] || { echo "no Kioku.app in build/ninja" >&2; exit 1; }
else
    "$ROOT/../shared/tools/cmake_fresh.sh" "$ROOT/build/xcode-dev" "$QT/ios"
    "$QT/ios/bin/qt-cmake" -S "$ROOT" -B "$ROOT/build/xcode-dev" -G Xcode \
        -DQT_HOST_PATH="$QT/macos" -DCMAKE_OSX_SYSROOT=iphoneos -DCMAKE_OSX_ARCHITECTURES=arm64 \
        -DKIOKU_TEAM="$TEAM" -DKIOKU_VERSION="$VERSION" -DKIOKU_BUILD="$BUILD_NUMBER" \
            -DKIOKU_BUNDLE_ID="${KIOKU_BUNDLE_ID:-io.ankidesk.kioku}" > /dev/null

    cd "$ROOT/build/xcode-dev"
    if [ -n "$TEAM" ]; then
        SIGNING=(-allowProvisioningUpdates)
    else
        SIGNING=(CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY=)
    fi
    xcodebuild -project Kioku.xcodeproj -target Kioku -configuration Release \
        -sdk iphoneos -arch arm64 "${SIGNING[@]}" > "$ROOT/build/xcode-dev.log" 2>&1 || {
        grep -E 'error:|^ld: |Undefined' "$ROOT/build/xcode-dev.log" | sort -u | head -40
        exit 1
    }
    APP=$ROOT/build/xcode-dev/Release-iphoneos/Kioku.app
fi
echo "Built $APP"
echo "$APP" > "$ROOT/build/app-path"

if [ -z "$TEAM" ]; then
    rm -rf "$ROOT/build/ipa" && mkdir -p "$ROOT/build/ipa/Payload"
    cp -R "$APP" "$ROOT/build/ipa/Payload/"
    IPA=$ROOT/build/Kioku-$VERSION-unsigned.ipa
    (cd "$ROOT/build/ipa" && rm -f "$IPA" && zip -qry "$IPA" Payload)
    echo "Packaged $IPA"
fi
