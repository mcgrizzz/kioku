"""Compare two builds of Kioku.app (Xcode and Ninja): which files only one
has, how their Info.plists differ, and the executables' load commands
(libraries, rpaths, platform versions, entry point). Prints Markdown, for
the workflow's step summary.

Usage: python3 compare_apps.py <first Kioku.app> <second Kioku.app>
"""

from __future__ import annotations

import plistlib
import shutil
import struct
import subprocess
import sys
from pathlib import Path

LC_REQ_DYLD = 0x80000000
LC_SEGMENT_64 = 0x19
LC_LOAD_DYLIB = 0xC
LC_LOAD_WEAK_DYLIB = 0x18 | LC_REQ_DYLD
LC_REEXPORT_DYLIB = 0x1F | LC_REQ_DYLD
LC_RPATH = 0x1C | LC_REQ_DYLD
LC_MAIN = 0x28 | LC_REQ_DYLD
LC_BUILD_VERSION = 0x32
LC_CODE_SIGNATURE = 0x1D
NAMES = {
    LC_SEGMENT_64: "LC_SEGMENT_64",
    LC_LOAD_DYLIB: "LC_LOAD_DYLIB",
    LC_LOAD_WEAK_DYLIB: "LC_LOAD_WEAK_DYLIB",
    LC_REEXPORT_DYLIB: "LC_REEXPORT_DYLIB",
    LC_RPATH: "LC_RPATH",
    LC_MAIN: "LC_MAIN",
    LC_BUILD_VERSION: "LC_BUILD_VERSION",
    LC_CODE_SIGNATURE: "LC_CODE_SIGNATURE",
    0x2: "LC_SYMTAB",
    0xB: "LC_DYSYMTAB",
    0xE: "LC_LOAD_DYLINKER",
    0x1B: "LC_UUID",
    0x26: "LC_FUNCTION_STARTS",
    0x29: "LC_DATA_IN_CODE",
    0x2A: "LC_SOURCE_VERSION",
    0x22 | LC_REQ_DYLD: "LC_DYLD_INFO_ONLY",
    0x33 | LC_REQ_DYLD: "LC_DYLD_EXPORTS_TRIE",
    0x34 | LC_REQ_DYLD: "LC_DYLD_CHAINED_FIXUPS",
    0x2B: "LC_DYLIB_CODE_SIGN_DRS",
    0x30: "LC_LINKER_OPTION",
    0x2E: "LC_LINKER_OPTIMIZATION_HINT",
    0x2C: "LC_ENCRYPTION_INFO_64",
}


def version(v: int) -> str:
    return f"{v >> 16}.{(v >> 8) & 0xFF}.{v & 0xFF}"


def cstring(data: bytes, start: int, end: int) -> str:
    return data[start:end].split(b"\0", 1)[0].decode()


def macho(path: Path) -> dict:
    data = path.read_bytes()
    magic, _cpu, _sub, _type, ncmds, _size, _flags, _res = struct.unpack_from("<8I", data)
    if magic != 0xFEEDFACF:
        return {"error": f"not a thin 64-bit Mach-O (magic {magic:#x})"}
    info: dict = {"commands": {}, "dylibs": [], "rpaths": [], "size": len(data)}
    text_vmaddr = 0
    off = 32
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from("<2I", data, off)
        name = NAMES.get(cmd, hex(cmd))
        info["commands"][name] = info["commands"].get(name, 0) + 1

        if cmd in (LC_LOAD_DYLIB, LC_LOAD_WEAK_DYLIB, LC_REEXPORT_DYLIB):
            (name_off,) = struct.unpack_from("<I", data, off + 8)
            kind = {LC_LOAD_WEAK_DYLIB: " (weak)", LC_REEXPORT_DYLIB: " (reexport)"}.get(cmd, "")
            info["dylibs"].append(cstring(data, off + name_off, off + cmdsize) + kind)
        elif cmd == LC_RPATH:
            (path_off,) = struct.unpack_from("<I", data, off + 8)
            info["rpaths"].append(cstring(data, off + path_off, off + cmdsize))
        elif cmd == LC_BUILD_VERSION:
            platform, minos, sdk = struct.unpack_from("<3I", data, off + 8)
            info["build_version"] = f"platform {platform}, minos {version(minos)}, sdk {version(sdk)}"
        elif cmd == LC_MAIN:
            (info["entryoff"],) = struct.unpack_from("<Q", data, off + 8)
        elif cmd == LC_SEGMENT_64:
            segname = data[off + 8 : off + 24].split(b"\0", 1)[0].decode()
            (vmaddr,) = struct.unpack_from("<Q", data, off + 24)
            if segname == "__TEXT":
                text_vmaddr = vmaddr
        off += cmdsize
    if "entryoff" in info:
        info["entry"] = entry_symbol(path, text_vmaddr + info["entryoff"])
    return info


def entry_symbol(path: Path, address: int) -> str:
    nm = shutil.which("nm") or shutil.which("llvm-nm")
    if not nm:
        return f"{address:#x}"
    out = subprocess.run([nm, "-g", str(path)], capture_output=True, text=True, check=False).stdout
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 3 and int(parts[0], 16) == address:
            return f"{parts[2]} ({address:#x})"
    return f"{address:#x} (no global symbol)"


def files(app: Path) -> set[str]:
    return {str(p.relative_to(app)) for p in app.rglob("*") if p.is_file() or p.is_symlink()}


def listing(title: str, items: list[str], limit: int = 40) -> list[str]:
    out = [f"**{title}** ({len(items)})"]
    if items:
        out.append("```")
        out += items[:limit]
        if len(items) > limit:
            out.append(f"... and {len(items) - limit} more")
        out.append("```")
    return out


def main() -> None:
    a, b = Path(sys.argv[1]), Path(sys.argv[2])
    lines = [f"## {a} vs {b}", ""]

    fa, fb = files(a), files(b)
    lines += listing("Files only in the first", sorted(fa - fb))
    lines += listing("Files only in the second", sorted(fb - fa))
    lines.append("")

    pa = plistlib.loads((a / "Info.plist").read_bytes())
    pb = plistlib.loads((b / "Info.plist").read_bytes())
    diffs = []
    for key in sorted(set(pa) | set(pb)):
        if pa.get(key) != pb.get(key):
            diffs.append(f"{key}: {pa.get(key, '(missing)')!r} -> {pb.get(key, '(missing)')!r}")
    lines += listing("Info.plist differences", diffs, limit=100)
    lines.append("")

    ma = macho(a / pa["CFBundleExecutable"])
    mb = macho(b / pb["CFBundleExecutable"])
    rows = []
    for key in ("size", "build_version", "entry", "rpaths", "dylibs", "commands"):
        va, vb = ma.get(key), mb.get(key)
        mark = "" if va == vb else "  <-- differs"
        rows.append(f"{key}:{mark}\n  first:  {va}\n  second: {vb}")
    lines += listing("Executable", rows, limit=100)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
