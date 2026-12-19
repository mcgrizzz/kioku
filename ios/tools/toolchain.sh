# Sourced by the iOS build scripts (after shared/versions.env), also those
# in shared/tools for their iOS targets: the tools of the machine the build
# runs on.
#   macOS: Xcode (xcrun) and Qt's macOS host tools
#   Linux: an iPhoneOS SDK copied out of Xcode (IOS_SDK; default: the newest
#          one xcross installed), LLVM's clang, ld64.lld and ar (LLVM_BIN),
#          Apple's cctools for ld -r, libtool, lipo, ... (CCTOOLS, cctools-port)
#          and Qt's Linux host tools. tools/linux/bin stands in for xcrun
#          (and plutil), so the scripts and the libraries' own build systems
#          work as on a Mac; its ios-clang is what xcrun -f clang finds.
#          Device builds only (no Simulator), unsigned only.
# Sets QT (deps/qt/<version>), QT_HOST (Qt's host tools), QT_CMAKE_ARGS (for
# qt-cmake) and APPLE_CMAKE_ARGS (compilers and archiver for plain CMake
# projects; none on macOS, where CMake finds Xcode's).
KIOKU_IOS=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
QT=$KIOKU_IOS/deps/qt/$QT_VERSION
case $(uname) in
Darwin)
    QT_HOST=$QT/macos
    APPLE_CMAKE_ARGS=()
    QT_CMAKE_ARGS=(-DQT_HOST_PATH="$QT_HOST" -DCMAKE_OSX_SYSROOT=iphoneos)
    ;;
Linux)
    QT_HOST=$QT/gcc_64
    export LLVM_BIN=${LLVM_BIN:-/usr/lib/llvm-21/bin}
    export CCTOOLS=${CCTOOLS:-/opt/cctools/bin}
    if [ -z "${IOS_SDK:-}" ]; then
        IOS_SDK=$(ls -d "$HOME"/.config/xcross/swift-sdks/*/Developer/Platforms/iPhoneOS.platform/Developer/SDKs/iPhoneOS*.sdk 2>/dev/null \
            | sort -V | tail -1)
    fi
    [ -f "${IOS_SDK:-}/SDKSettings.json" ] || {
        echo "no iPhoneOS SDK: set IOS_SDK to an iPhoneOS*.sdk copied from Xcode" >&2; exit 1; }
    [ -x "$CCTOOLS/arm64-apple-darwin-ld" ] || {
        echo "no cctools in $CCTOOLS (cctools-port, configured with --target=arm64-apple-darwin)" >&2; exit 1; }
    [ -x "$LLVM_BIN/ld64.lld" ] || { echo "no ld64.lld in $LLVM_BIN" >&2; exit 1; }
    export IOS_SDK
    case ":$PATH:" in
    *":$KIOKU_IOS/tools/linux/bin:"*) ;;
    *) export PATH=$KIOKU_IOS/tools/linux/bin:$PATH ;;
    esac
    APPLE_CMAKE_ARGS=(--no-warn-unused-cli
        -DCMAKE_C_COMPILER="$KIOKU_IOS/tools/linux/bin/ios-clang"
        -DCMAKE_CXX_COMPILER="$KIOKU_IOS/tools/linux/bin/ios-clang++"
        -DCMAKE_OBJC_COMPILER="$KIOKU_IOS/tools/linux/bin/ios-clang"
        -DCMAKE_OBJCXX_COMPILER="$KIOKU_IOS/tools/linux/bin/ios-clang++"
        -DCMAKE_AR="$LLVM_BIN/llvm-ar"
        -DCMAKE_RANLIB="$LLVM_BIN/llvm-ranlib"
        -DCMAKE_INSTALL_NAME_TOOL="$CCTOOLS/arm64-apple-darwin-install_name_tool")
    QT_CMAKE_ARGS=(-DQT_HOST_PATH="$QT_HOST" -DCMAKE_OSX_SYSROOT="$IOS_SDK" "${APPLE_CMAKE_ARGS[@]}")
    ;;
*)
    echo "iOS builds run on macOS or Linux" >&2; exit 1 ;;
esac
