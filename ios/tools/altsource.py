"""Write an AltStore-format source (apps.json) for an unsigned Kioku .ipa.

SideStore, AltStore and LiveContainer (3.7+) add it as a source: the app shows
up in their store and updates are offered when the first entry of `versions`
differs from the installed app's version or build.

SideStore checks the downloaded .ipa against the entry and refuses it on a
mismatch, so everything is read from the built app and the file itself:
version and buildVersion (CFBundleShortVersionString, CFBundleVersion),
size, sha256, and the Info.plist's NS...UsageDescription keys
(appPermissions.privacy). The .ipa is unsigned, so it has no entitlements.

Usage: python3 altsource.py <Kioku.app> <ipa> <download url> <out.json>
Env: SOURCE_URL (the source's own URL), ICON_URL, WEBSITE, NOTES (what changed)
"""

from __future__ import annotations

import hashlib
import json
import os
import plistlib
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

PRIVACY = re.compile(r"^NS\w*UsageDescription$")

DESCRIPTION = (
    "Anki desktop on iPhone and iPad (Kioku), built from JSchoreels/anki: "
    "the FSRS-7 and RWKV schedulers, Dynamic Desired Retention and Session "
    "Preview. Add-ons work as on desktop."
)


def source(app: Path, ipa: Path, download_url: str, env: dict[str, str]) -> dict:
    info = plistlib.loads((app / "Info.plist").read_bytes())
    data = ipa.read_bytes()
    bundle_id = info["CFBundleIdentifier"]
    version = {
        "version": info["CFBundleShortVersionString"],
        "buildVersion": info["CFBundleVersion"],
        "date": datetime.fromtimestamp(ipa.stat().st_mtime, timezone.utc)
        .replace(microsecond=0)
        .isoformat(),
        # the workflow cuts the notes at a byte count, maybe inside a character
        "localizedDescription": env.get("NOTES", "")
        .encode("utf-8", "surrogateescape")
        .decode("utf-8", "ignore"),
        "downloadURL": download_url,
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    if "MinimumOSVersion" in info:
        version["minOSVersion"] = info["MinimumOSVersion"]
    out = {
        "name": "Kioku RWKV",
        "identifier": f"{bundle_id}.rwkv.source",
        "subtitle": "Anki with FSRS-7 and RWKV",
        "description": DESCRIPTION,
        "tintColor": "#2557D6",
        "apps": [
            {
                "name": "Kioku RWKV",
                "bundleIdentifier": bundle_id,
                "developerName": "Kioku and JSchoreels/anki contributors",
                "subtitle": "Anki desktop with FSRS-7 and RWKV",
                "localizedDescription": DESCRIPTION,
                "tintColor": "#2557D6",
                "category": "utilities",
                "versions": [version],
                "appPermissions": {
                    "entitlements": [],
                    "privacy": {k: v for k, v in sorted(info.items()) if PRIVACY.match(k)},
                },
            }
        ],
        "news": [],
    }
    for key, var in (("sourceURL", "SOURCE_URL"), ("website", "WEBSITE")):
        if env.get(var):
            out[key] = env[var]
    if env.get("ICON_URL"):
        out["iconURL"] = out["apps"][0]["iconURL"] = env["ICON_URL"]
    return out


def main() -> None:
    app, ipa, download_url, dest = sys.argv[1:5]
    doc = source(Path(app), Path(ipa), download_url, dict(os.environ))
    Path(dest).write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    v = doc["apps"][0]["versions"][0]
    print(f"{dest}: {doc['apps'][0]['bundleIdentifier']} {v['version']} ({v['buildVersion']}), "
          f"{v['size']} bytes, privacy: {', '.join(doc['apps'][0]['appPermissions']['privacy'])}")


if __name__ == "__main__":
    main()
