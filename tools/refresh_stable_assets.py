#!/usr/bin/env python3
"""Record the file names attached to a publicly released Stable Rust build."""

import argparse
import json
from pathlib import Path
import re
import subprocess


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="Published version, such as 0.1.0")
    version = parser.parse_args().version
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        parser.error("version must be a numbered Stable version")
    tag = f"rust-v{version}"
    release = json.loads(subprocess.check_output(
        ["gh", "release", "view", tag, "--repo", "emulebb/emulebb-rust",
         "--json", "tagName,isDraft,isPrerelease,publishedAt,assets"], encoding="utf-8",
    ))
    if (release["tagName"] != tag or release["isDraft"] or release["isPrerelease"]
            or not release["publishedAt"]):
        parser.error(f"{tag} must be a published Stable release")
    prefix = f"emulebb-rust-v{version}-"
    names = sorted(asset["name"] for asset in release["assets"]
                   if asset["name"].startswith(prefix))
    if not names or len(set(names)) != len(names):
        parser.error(f"{tag} must have a nonempty, unique list of release asset names")
    output = Path(__file__).resolve().parents[1] / "content" / "stable-assets.json"
    snapshot = {"tag": tag, "published_at": release["publishedAt"], "assets": names}
    output.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Recorded {len(names)} published assets for {tag}")


if __name__ == "__main__":
    main()
