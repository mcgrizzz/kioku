#!/bin/bash
# Generate the PyQt6 binding sources for iOS and the CMake fragment that builds them.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
source "$ROOT/../shared/versions.env"
# Regenerating rewrites every source file and forces a full rebuild, so skip
# it when nothing that goes into it changed.
STAMP=$ROOT/build/pyqt6-gen/.inputs
INPUTS=$(cat "$0" "$ROOT/../shared/versions.env" "$ROOT/patches/"*.patch | shasum)
if [ -f "$STAMP" ] && [ "$(cat "$STAMP")" = "$INPUTS" ] && [ -f "$ROOT/cmake/pyqt6.cmake" ]; then
    exit 0
fi
source "$ROOT/tools/toolchain.sh"
cd "$ROOT/deps/sdist/pyqt6-$PYQT6_VERSION"
rm -rf "$ROOT/build/pyqt6-gen"
mkdir -p "$ROOT/cmake" "$ROOT/build"
if [ "$(uname)" = Linux ]; then
    # qmake's iOS mkspec asks /usr/bin/xcode-select and /usr/bin/xcrun for
    # these unless they are set (the compilers: else clang++ from PATH, the
    # host's); it finds this file above its build folder
    cat > "$ROOT/build/.qmake.stash" <<STASH
QMAKE_XCODE_DEVELOPER_PATH = $(cd "$IOS_SDK/../../../.." && pwd)
QMAKE_XCODE_VERSION = 26.0
QMAKE_MAC_SDK.iphoneos.Path = $IOS_SDK
QMAKE_MAC_SDK.iphoneos.PlatformPath = $(xcrun --show-sdk-platform-path)
QMAKE_MAC_SDK.iphoneos.SDKVersion = $(xcrun --show-sdk-version)
QMAKE_MAC_SDK.macx-ios-clang.iphoneos.QMAKE_CC = $(xcrun -f clang)
QMAKE_MAC_SDK.macx-ios-clang.iphoneos.QMAKE_CXX = $(xcrun -f clang++)
QMAKE_MAC_SDK.macx-ios-clang.iphoneos.QMAKE_LINK = $(xcrun -f clang++)
QMAKE_MAC_SDK.macx-ios-clang.iphoneos.QMAKE_LINK_SHLIB = $(xcrun -f clang++)
QMAKE_MAC_SDK.macx-ios-clang.iphoneos.QMAKE_LINK_C = $(xcrun -f clang)
QMAKE_MAC_SDK.macx-ios-clang.iphoneos.QMAKE_LINK_C_SHLIB = $(xcrun -f clang)
STASH
fi
"$ROOT/.venv/bin/sip-build" --no-make --confirm-license --no-tools \
    --abi-version "$("$ROOT/../shared/tools/sip_abi.sh" "$ROOT/deps/sdist/pyqt6_sip-$PYQT6_SIP_VERSION")" \
    --no-designer-plugin --no-qml-plugin --no-dbus-python \
    --qmake "$ROOT/deps/qt/$QT_VERSION/ios/bin/qmake" \
    --build-dir "$ROOT/build/pyqt6-gen" \
    --enable QtCore --enable QtGui --enable QtWidgets --enable QtNetwork --enable QtSvg \
    --disabled-feature PyQt_DTLS --disabled-feature PyQt_Process \
    --disabled-feature PyQt_Vulkan --disabled-feature PyQt_XCB --disabled-feature PyQt_Wayland \
    "$@"
"$ROOT/.venv/bin/python" "$ROOT/../shared/tools/gen_pyqt_cmake.py" "$ROOT/build/pyqt6-gen" "$ROOT/cmake/pyqt6.cmake"
echo "$INPUTS" > "$STAMP"
