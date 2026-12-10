"""The AltStore-format source (ios/tools/altsource.py) describes the .ipa the
way SideStore checks it after downloading: an entry whose version, build,
size, sha256 or privacy keys differ from the app makes it refuse to install."""

from __future__ import annotations

import hashlib
import json
import os
import plistlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ios" / "tools"))

import altsource  # noqa: E402

INFO = {
    "CFBundleIdentifier": "io.ankidesk.kioku",
    "CFBundleShortVersionString": "26.11",
    "CFBundleVersion": "17",
    "MinimumOSVersion": "17.0",
    "NSMicrophoneUsageDescription": "Add-ons can record.",
    "NSLocationWhenInUseUsageDescription": "Background.",
    "NSLocationDefaultAccuracyReduced": True,
    "UIBackgroundModes": ["location"],
}


def _app(tmp: Path) -> tuple[Path, Path]:
    app = tmp / "Kioku.app"
    app.mkdir()
    (app / "Info.plist").write_bytes(plistlib.dumps(INFO, fmt=plistlib.FMT_BINARY))
    ipa = tmp / "Kioku-RWKV.ipa"
    ipa.write_bytes(b"PK\x03\x04 not really a zip")
    return app, ipa


def test_entry_matches_the_app_and_file(tmp_path: Path) -> None:
    app, ipa = _app(tmp_path)
    doc = altsource.source(app, ipa, "https://example.invalid/Kioku-RWKV.ipa", {"ICON_URL": "https://example.invalid/i.png"})
    entry = doc["apps"][0]
    assert entry["bundleIdentifier"] == "io.ankidesk.kioku"
    assert entry["iconURL"] == doc["iconURL"] == "https://example.invalid/i.png"
    v = entry["versions"][0]
    assert (v["version"], v["buildVersion"], v["minOSVersion"]) == ("26.11", "17", "17.0")
    assert v["size"] == ipa.stat().st_size
    assert v["sha256"] == hashlib.sha256(ipa.read_bytes()).hexdigest()
    assert v["date"].endswith("+00:00")
    # only the usage descriptions; the .ipa is unsigned, so no entitlements
    assert entry["appPermissions"] == {
        "entitlements": [],
        "privacy": {
            "NSLocationWhenInUseUsageDescription": "Background.",
            "NSMicrophoneUsageDescription": "Add-ons can record.",
        },
    }


def test_notes_cut_inside_a_character(tmp_path: Path) -> None:
    app, ipa = _app(tmp_path)
    out = tmp_path / "apps.json"
    env = {k.encode(): v.encode() for k, v in os.environ.items()}
    # "…" cut after its first byte, as the workflow's head -c can
    env[b"NOTES"] = "Fixes…".encode()[:-2]
    subprocess.run(
        [sys.executable, "-I", str(ROOT / "ios" / "tools" / "altsource.py"), str(app), str(ipa), "u", str(out)],
        check=True,
        env=env,
        capture_output=True,
    )
    notes = json.loads(out.read_text())["apps"][0]["versions"][0]["localizedDescription"]
    assert notes == "Fixes"
