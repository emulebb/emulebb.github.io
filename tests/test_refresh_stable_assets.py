"""Only complete, immutable public releases can supply download links."""

import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


SPEC = importlib.util.spec_from_file_location("stable_assets", Path(__file__).parents[1] / "tools/refresh_stable_assets.py")
assets = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(assets)


class StableAssetTests(unittest.TestCase):
    def setUp(self):
        self.commit = "a" * 40
        self.release = {"tag_name": "rust-v1.2.3", "id": 11, "target_commitish": self.commit,
                        "immutable": True, "draft": False, "prerelease": False, "published_at": "2026-12-17T05:29:12Z"}
        self.files = ["emulebb-rust-v1.2.3-openbsd-arm64.tgz", "emulebb-rust-alpine-aarch64.rsa.pub"]
        self.data = {
            "releaseVersion": "1.2.3", "channel": "stable", "platformProfile": "full",
            "source": {"emulebbRust": self.commit},
            "workflow": {"repository": assets.REPOSITORY, "workflowSha": self.commit},
            "artifacts": [{"name": filename, "sizeBytes": 12, "sha256": "a" * 64} for filename in self.files],
        }
        self.manifest = {"id": 19, "name": "emulebb-rust-v1.2.3-candidate-manifest.json", "state": "uploaded"}
        self.seal()
        self.pages = [[self.manifest], [{"name": filename, "size": 12, "state": "uploaded",
                                        "digest": "sha256:" + "a" * 64} for filename in self.files]]
        reader = patch.object(assets.subprocess, "check_output", side_effect=self.read)
        self.api = reader.start()
        self.addCleanup(reader.stop)

    def seal(self):
        self.raw = json.dumps(self.data).encode()
        self.digest = hashlib.sha256(self.raw).hexdigest()
        self.manifest.update(size=len(self.raw), digest="sha256:" + self.digest)

    def read(self, command):
        self.assertEqual(command[:4], ["gh", "api", "--method", "GET"])
        endpoint, *args = command[4:]
        prefix = f"repos/{assets.REPOSITORY}/"
        if endpoint == prefix + "releases/tags/rust-v1.2.3":
            return json.dumps(self.release).encode()
        if endpoint == prefix + "commits/refs/tags/rust-v1.2.3":
            return json.dumps({"sha": self.commit}).encode()
        if endpoint == prefix + "releases/11/assets?per_page=100":
            self.assertEqual(args, ["--paginate", "--slurp"])
            return json.dumps(self.pages).encode()
        self.assertEqual(endpoint, prefix + "releases/assets/19")
        self.assertEqual(args, ["-H", "Accept: application/octet-stream"])
        return self.raw

    def test_reads_every_page_and_keeps_exact_key_names(self):
        snapshot = assets.read_snapshot("1.2.3", self.digest)
        self.assertEqual(snapshot["tag"], "rust-v1.2.3")
        self.assertEqual(snapshot["published_at"], self.release["published_at"])
        self.assertEqual(snapshot["assets"], sorted([*self.files, self.manifest["name"]]))

    def test_bad_version_and_digest_stop_before_github(self):
        for version, digest in (("nightly", None), ("1.2.3", "short")):
            with self.assertRaises(ValueError):
                assets.read_snapshot(version, digest)
        self.api.assert_not_called()

    def test_rejects_unpublished_wrong_or_mutable_release(self):
        for field, value in (("immutable", False), ("tag_name", "rust-v0.0.1"), ("draft", True),
                             ("published_at", None), ("prerelease", True), ("target_commitish", "b" * 40)):
            with self.subTest(field=field), patch.dict(self.release, {field: value}), self.assertRaises(ValueError):
                assets.read_snapshot("1.2.3")

    def test_rejects_partial_duplicate_and_mismatched_pages(self):
        for field, value in (("name", self.files[0]), ("state", "starting"), ("size", 13),
                             ("digest", "sha256:" + "b" * 64)):
            with self.subTest(field=field), patch.dict(self.pages[1][1], {field: value}), self.assertRaises(ValueError):
                assets.read_snapshot("1.2.3")
        self.pages.pop()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            assets.read_snapshot("1.2.3")

    def test_rejects_wrong_publication_tampering_and_cross_source_manifest(self):
        with self.assertRaisesRegex(ValueError, "selected publication"):
            assets.read_snapshot("1.2.3", "0" * 64)
        self.raw += b" "
        with self.assertRaisesRegex(ValueError, "integrity"):
            assets.read_snapshot("1.2.3")
        self.data["workflow"]["workflowSha"] = "b" * 40
        self.seal()
        with self.assertRaisesRegex(ValueError, "source"):
            assets.read_snapshot("1.2.3")

    def test_incomplete_read_and_check_mode_never_replace_snapshot(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("EMULEBB_WORKSPACE_OUTPUT_ROOT")) as temp:
            path = Path(temp) / "assets.json"
            path.write_bytes(b"{}")
            args = ["refresh", "1.2.3"]
            with (patch.object(assets, "OUTPUT", path), patch.object(sys, "argv", args),
                  contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO())):
                args.append("--check")
                with self.assertRaises(SystemExit):
                    assets.main()
                self.assertEqual(path.read_bytes(), b"{}")
                args.pop()
                assets.main()
                before = path.read_bytes()
                self.assertEqual(json.loads(before), assets.read_snapshot("1.2.3"))
                args.append("--check")
                assets.main()
                args.pop()
                self.pages.pop()
                with self.assertRaises(SystemExit):
                    assets.main()
                self.assertEqual(path.read_bytes(), before)
