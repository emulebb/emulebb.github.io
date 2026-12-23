#!/usr/bin/env python3
"""Check a published Stable release and refresh the download page's file list."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile


REPOSITORY = "emulebb/emulebb-rust"
OUTPUT = Path(__file__).resolve().parents[1] / "content" / "stable-assets.json"


def github(path: str, *options: str) -> bytes:
    return subprocess.check_output(["gh", "api", "--method", "GET", f"repos/{REPOSITORY}/{path}", *options])


def read_snapshot(version: str, expected_digest: str | None = None) -> dict:
    """Check the public tag and complete inventory, including signing keys."""
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("version must be a numbered Stable version")
    if expected_digest is not None and not re.fullmatch(r"[0-9a-f]{64}", expected_digest):
        raise ValueError("expected a full lowercase manifest SHA-256")
    tag = f"rust-v{version}"
    prefix = f"emulebb-rust-v{version}-"
    name = prefix + "candidate-manifest.json"
    release = json.loads(github(f"releases/tags/{tag}"))
    identifier = release["id"]
    if (type(identifier) is not int or identifier <= 0 or release["tag_name"] != tag
            or release["draft"] is not False or release["prerelease"] is not False
            or release["immutable"] is not True or not release["published_at"]):
        raise ValueError(f"{tag} must be an immutable published Stable release")
    commit = json.loads(github(f"commits/refs/tags/{tag}"))["sha"]
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or commit != release["target_commitish"]:
        raise ValueError("release and tag refer to different commits")

    assets = release_assets(identifier)
    manifest = assets.pop(name, None)
    if not manifest or type(manifest["id"]) is not int or manifest["id"] <= 0:
        raise ValueError("missing candidate manifest")
    if expected_digest is not None and manifest["digest"] != "sha256:" + expected_digest:
        raise ValueError("public manifest differs from the selected publication")
    raw = github(f"releases/assets/{manifest['id']}", "-H", "Accept: application/octet-stream")
    if len(raw) != manifest["size"] or "sha256:" + hashlib.sha256(raw).hexdigest() != manifest["digest"]:
        raise ValueError("downloaded candidate manifest failed integrity checks")
    data = json.loads(raw)
    if (data["channel"] != "stable" or data["releaseVersion"] != version or data["platformProfile"] != "full"
            or data["source"]["emulebbRust"] != commit or data["workflow"]["workflowSha"] != commit
            or data["workflow"]["repository"] != REPOSITORY):
        raise ValueError("candidate manifest differs from the Stable tag or source")
    # Include non-versioned files in the comparison even though the hub uses a subset.
    records = data["artifacts"]
    if not isinstance(records, list) or not records or len(records) != len(assets):
        raise ValueError("incomplete or unexpected public release inventory")
    names = sorted([name, *assets])
    for row in records:
        asset = assets.pop(row["name"], None)
        if (asset is None or type(row["sizeBytes"]) is not int or asset["size"] != row["sizeBytes"]
                or asset["digest"] != "sha256:" + row["sha256"]):
            raise ValueError(f"public release differs from the manifest for {row['name']!r}")
    if not any(asset != name and asset.startswith(prefix) for asset in names):
        raise ValueError(f"{tag} contains no versioned assets")
    return {"tag": tag, "published_at": release["published_at"], "assets": names}


def release_assets(identifier: int) -> dict[str, dict]:
    """Read all pages of the release asset inventory, rejecting duplicate names."""
    pages = json.loads(github(f"releases/{identifier}/assets?per_page=100", "--paginate", "--slurp"))
    if not isinstance(pages, list) or not all(isinstance(page, list) for page in pages):
        raise ValueError("expected GitHub release asset pages")
    assets = {}
    for page in pages:
        for item in page:
            filename = item["name"]
            if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]*", filename) or filename in assets
                    or item["state"] != "uploaded" or type(item["size"]) is not int or item["size"] <= 0
                    or not re.fullmatch(r"sha256:[a-f0-9]{64}", item["digest"])):
                raise ValueError(f"invalid or repeated release asset {filename!r}")
            assets[filename] = item
    return assets


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="Published version, such as 0.1.0")
    parser.add_argument("--manifest-sha256", help="Expected manifest hash from the publication run")
    parser.add_argument("--check", action="store_true", help="Compare with the committed snapshot without writing")
    args = parser.parse_args()
    try:
        snapshot = read_snapshot(args.version, args.manifest_sha256)
        if args.check:
            if json.loads(OUTPUT.read_bytes()) != snapshot:
                raise ValueError("committed download inventory differs from the public release")
        else:
            with tempfile.TemporaryDirectory(dir=OUTPUT.parent) as scratch:
                pending = Path(scratch) / OUTPUT.name
                pending.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8", newline="\n")
                pending.replace(OUTPUT)
    except (KeyError, TypeError, ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    action = "Verified" if args.check else "Recorded"
    print(f"{action} {len(snapshot['assets'])} published assets for {snapshot['tag']}")


if __name__ == "__main__":
    main()
