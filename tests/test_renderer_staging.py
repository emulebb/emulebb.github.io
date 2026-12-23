"""The manager can validate and stage Pages without modifying source or old evidence."""
import contextlib
import copy
import html
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("pages_renderer", Path(__file__).parents[1] / "tools/render_pages.py")
renderer = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = renderer
SPEC.loader.exec_module(renderer)


class RendererStagingTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(dir=os.environ.get("EMULEBB_WORKSPACE_OUTPUT_ROOT"))
        self.addCleanup(self.scratch.cleanup)
        self.base = Path(self.scratch.name)
        self.workspace = self.base / "workspace"
        self.source = self.workspace / "pages"
        self.output = self.base / "output"
        self.source.mkdir(parents=True)
        self.output.mkdir()
        self.site = self.output / "artifacts/public-presence/test-run/site"
        environment = patch.dict(os.environ, {"EMULEBB_WORKSPACE_ROOT": str(self.workspace),
                                             "EMULEBB_WORKSPACE_OUTPUT_ROOT": str(self.output)})
        environment.start()
        self.addCleanup(environment.stop)

    def test_capability_probe_requires_no_environment_or_source_reads(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(renderer, "load_public_presence_contract", side_effect=AssertionError("source read")):
            captured = io.StringIO()
            with contextlib.redirect_stdout(captured):
                self.assertEqual(renderer.main(["--capabilities"]), 0)
        self.assertEqual(json.loads(captured.getvalue()), {
            "schema": "emulebb.pages.renderer-capabilities/1",
            "outputStaging": {"protocol": 1, "boundary": "workspace-output", "sourceWrites": False}, "check": True})
        self.assertFalse(self.site.exists())

    def test_new_external_site_is_created_without_replacing_existing_evidence(self):
        self.site.parent.mkdir(parents=True)
        evidence = self.site.parent / "source-receipt.json"
        evidence.write_text("retained", encoding="utf-8")
        renderer.prepare_staging_root(self.source, self.site, self.output)
        self.assertTrue(self.site.is_dir())
        with self.assertRaisesRegex(ValueError, "already exists"):
            renderer.prepare_staging_root(self.source, self.site, self.output)
        self.assertEqual(evidence.read_text(encoding="utf-8"), "retained")

    def test_root_source_relative_and_wrong_boundary_paths_are_rejected(self):
        for destination, boundary in ((self.output, self.output), (self.source / ".local/site", self.output),
                                      (Path(".local/site"), self.output), (self.site, self.base)):
            with self.subTest(destination=destination), self.assertRaises(ValueError):
                renderer.prepare_staging_root(self.source, destination, boundary)
        self.assertFalse(self.site.exists())
        self.assertFalse((self.source / ".local").exists())

    def test_redirected_run_parent_is_refused_before_creating_any_site(self):
        redirected = self.base / "redirected"
        redirected.mkdir()
        self.site.parent.parent.mkdir(parents=True)
        try:
            self.site.parent.symlink_to(redirected, target_is_directory=True)
        except OSError as error:
            self.skipTest(f"Host cannot create this isolated directory symlink: {error}")
        with self.assertRaisesRegex(ValueError, "redirect"):
            renderer.prepare_staging_root(self.source, self.site, self.output)
        self.assertFalse((redirected / "site").exists())

    def test_source_drift_check_never_writes_rendered_content(self):
        page = self.source / "index.html"
        page.write_text("original", encoding="utf-8")
        with patch.object(renderer, "load_public_presence_contract", return_value={}), patch.object(renderer, "render_outputs", return_value={Path("index.html"): "different"}):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(renderer.main(["--root", str(self.source), "--check"]), 1)
        self.assertEqual(page.read_text(encoding="utf-8"), "original")
        self.assertFalse(self.site.exists())

    def test_stable_download_hub_pins_published_release_and_keeps_locales_evergreen(self):
        root = Path(__file__).resolve().parents[1]
        contract = renderer.load_public_presence_contract(renderer.DEFAULT_PUBLIC_PRESENCE_CONTRACT)
        version = renderer.rust_product(contract)["published_version"]
        tag = f"rust-v{version}"
        snapshot = json.loads((root / "content/stable-assets.json").read_text(encoding="utf-8"))
        self.assertEqual(snapshot["tag"], tag)
        output = renderer.render_outputs(root, contract)
        english = output[Path("index.html")]
        self.assertIn(f'"softwareVersion": "{version}"', english)
        self.assertIn("eMuleBB MFC Windows archive", english)
        self.assertNotRegex(output[Path("languages/index.html")], r'<link\b[^>]*hreflang=')
        self.assertNotIn("<lastmod>", output[Path("sitemap.xml")])
        downloads_path = Path("downloads/index.html")
        downloads = output[downloads_path]
        self.assertIn('href="https://emulebb.org/downloads/">Download</a>', english)
        self.assertIn('rel="canonical"', downloads)
        self.assertIn('href="https://emulebb.org/downloads/" rel="canonical"', downloads)
        self.assertIn(f"{renderer.RUST_RELEASES_URL}/tag/{tag}", downloads)
        self.assertIn(f'href="{renderer.RUST_RELEASES_URL}">Browse release history on GitHub</a>', downloads)
        self.assertNotRegex(downloads, r"<(?:select|details)\b")
        downloads_base = f"{renderer.RUST_RELEASES_URL}/download/"
        links = set(re.findall(rf'href="{re.escape(downloads_base)}([^"]+)"', downloads))
        self.assertLessEqual(links, {f"{tag}/{asset}" for asset in snapshot["assets"]})
        for suffix in ("freebsd-arm64.pkg", "synology-dsm-amd64.spk", "qnap-qts-arm64.qpkg", "scoop.json"):
            self.assertIn(f"{tag}/emulebb-{tag}-{suffix}", links)
        for cpu in ("x86_64", "aarch64"):
            self.assertIn(f"{tag}/emulebb-rust-alpine-{cpu}.rsa.pub", links)
        docker = output[Path("docker/index.html")]
        self.assertIn('href="https://github.com/emulebb/emulebb-rust/pkgs/container/emulebb-rust"', docker)
        self.assertIn("ghcr.io/emulebb/emulebb-rust", docker)
        nas = output[Path("nas/index.html")]
        self.assertIn("/GUIDE-DOWNLOADS-PLATFORMS/#native-nas-packages", nas)
        for text in ("Synology DSM .spk", "QNAP QTS .qpkg", "First launch with Compose", "still need testing"):
            self.assertIn(text, nas)
        arm64 = f"emulebb-{tag}-openbsd-arm64.tgz"
        self.assertEqual(f"{tag}/{arm64}" in links, arm64 in snapshot["assets"])
        for cpu in ("x64", "arm64"):
            self.assertIn(f"{tag}/emulebb-{tag}-macos-{cpu}.dmg", links)
        universal = f"emulebb-{tag}-macos-universal2.dmg"
        self.assertEqual(f"{tag}/{universal}" in links, universal in snapshot["assets"])
        self.assertIn("GUIDE-GETTING-STARTED/#shutdown-updates-and-rollback", output[Path("faq/index.html")])
        self.assertIn('href="https://emulebb.org/downloads/#package-windows">Find my package</a>',
                      output[Path("windows/index.html")])
        self.assertIn('href="https://emulebb.org/downloads/#package-android">Find my package</a>',
                      output[Path("android-tv/index.html")])
        for path, html in output.items():
            if path != downloads_path:
                self.assertNotIn(f"{renderer.RUST_RELEASES_URL}/tag/", html, path)
            self.assertNotIn(f"{renderer.RUST_RELEASES_URL}/latest", html, path)
        for page in renderer.FAQ_PAGES:
            if page.key != "en":
                self.assertNotIn("FAQ | eMule broadband edition", output[page.output_path])
        self.assertIn("https://emule-today.pages.dev/emule-on-android/", output[Path("android-tv/index.html")])
        self.assertIn("https://emule-today.pages.dev/emule-on-fire-tv/", output[Path("fire-tv/index.html")])
        self.assertIn("https://emule-today.pages.dev/emule-on-nvidia-shield/", output[Path("nvidia-shield/index.html")])

    def test_package_links_require_both_the_selected_release_and_a_published_asset(self):
        snapshot = self.source / "content/stable-assets.json"
        snapshot.parent.mkdir()
        asset = "emulebb-rust-v1.2.3-openbsd-arm64.tgz"
        snapshot.write_text(json.dumps({"tag": "rust-v1.2.3", "assets": [asset]}), encoding="utf-8")
        groups = renderer.published_package_groups(self.source, "1.2.3", "https://example.org/")
        links = [item["href"] for group in groups for package in group["packages"] for item in package["assets"]]
        self.assertEqual(links, [f"{renderer.RUST_RELEASES_URL}/download/rust-v1.2.3/{asset}"])
        self.assertEqual(renderer.published_package_groups(self.source, "1.2.4", "https://example.org/"), [])

    def test_combined_mac_download_requires_its_own_published_dmg(self):
        snapshot = self.source / "content/stable-assets.json"
        snapshot.parent.mkdir()
        intel, apple, combined = [f"emulebb-rust-v1.2.3-macos-{cpu}.dmg" for cpu in ("x64", "arm64", "universal2")]
        for assets in ([intel, apple], [intel, apple, combined]):
            with self.subTest(assets=assets):
                snapshot.write_text(json.dumps({"tag": "rust-v1.2.3", "assets": assets}), encoding="utf-8")
                groups = renderer.published_package_groups(self.source, "1.2.3", "https://example.org/")
                links = [item["href"] for group in groups for package in group["packages"] for item in package["assets"]]
                self.assertCountEqual(links, [f"{renderer.RUST_RELEASES_URL}/download/rust-v1.2.3/{a}" for a in assets])

    def test_shared_render_preserves_all_locales_and_non_english_faq_values(self):
        root = Path(__file__).resolve().parents[1]
        inputs = {name: (root / name).read_bytes() for name in ("content/locales.json", "content/stock-locales.json")}
        renderer.apply_faq_product_copy()
        frozen = {key: copy.deepcopy(value) for key, value in renderer.FAQ_CONTENT.items() if key != "en"}
        contract = renderer.load_public_presence_contract(renderer.DEFAULT_PUBLIC_PRESENCE_CONTRACT)
        outputs = renderer.render_outputs(root, contract)
        self.assertEqual(len(renderer.PAGES), 44)
        self.assertEqual(len(renderer.FAQ_PAGES), 16)
        self.assertEqual(len(outputs), 79)
        locale_copy = json.loads((root / "content" / "daemon-locales.json").read_text(encoding="utf-8"))
        for page in renderer.PAGES:
            if page.key == "en":
                continue
            rendered = outputs[page.output_path]
            for field, section in (
                ("overview", '<section class="hero">'),
                ("operation", '<section class="section proof" id="proof">'),
                ("getting_started", '<section class="section docs" id="docs">'),
            ):
                with self.subTest(locale=page.key, field=field):
                    paragraph = locale_copy[page.key][field]
                    content = rendered.partition(section)[2].partition("</section>")[0]
                    self.assertIn(f"<p>{paragraph}</p>", html.unescape(content))
        platforms = renderer.platform_catalog(root)
        self.assertEqual(len(platforms), 14)
        home = outputs[Path("index.html")]
        downloads = home.partition('<table class="platform-downloads"')[2].partition("</table>")[0]
        self.assertEqual(downloads.count('scope="rowgroup"'), 3)
        platform_titles = []
        platform_descriptions = []
        for slug, item in platforms.items():
            with self.subTest(platform=slug):
                page = outputs[Path(slug) / "index.html"]
                self.assertIn(f'<link href="https://emulebb.org/{slug}/" rel="canonical"/>', page)
                self.assertIn('id="primary-nav"', page)
                self.assertIn('href="https://github.com/emulebb/emulebb-rust/releases"', page)
                self.assertIn(f"<loc>https://emulebb.org/{slug}/</loc>", outputs[Path("sitemap.xml")])
                self.assertEqual(downloads.count(f'href="https://emulebb.org/{slug}/"'), 1)
                self.assertIn(f'GUIDE-DOWNLOADS-PLATFORMS/#{item["docs"]}">Full setup guide</a>', page)
                self.assertNotIn("/releases/tag/", page)
                self.assertNotIn("/releases/download/", page)
                visible = html.unescape(page.partition("<main")[2].partition("</main>")[0])
                for field in ("lead", "compatibility", "usage", "operation"):
                    self.assertIn(f">{item[field]}</p>", visible)
                title = f'{item["title"]} | eMuleBB Rust'
                self.assertIn(f"<title>{html.escape(title)}</title>", page)
                self.assertIn(item["description"], html.unescape(page))
                platform_titles.append(title)
                platform_descriptions.append(item["description"])
        self.assertEqual(len(set(platform_titles)), len(platforms))
        self.assertEqual(len(set(platform_descriptions)), len(platforms))
        android = outputs[Path("android/index.html")]
        self.assertIn('<link href="https://emulebb.org/android/" rel="canonical"/>', android)
        self.assertIn('href="https://emulebb.org/downloads/#package-android">Find my package</a>', android)
        self.assertNotIn("/releases/download/", android)
        self.assertIn("Sitemap: https://emulebb.org/sitemap.xml", outputs[Path("robots.txt")])
        self.assertIn("Sitemap: https://emulebb.org/emulebb-tooling/sitemap.xml", outputs[Path("robots.txt")])
        self.assertEqual({key: value for key, value in renderer.FAQ_CONTENT.items() if key != "en"}, frozen)
        self.assertEqual({name: (root / name).read_bytes() for name in inputs}, inputs)
        faq = outputs[Path("faq/index.html")]
        self.assertIn('href="https://emulebb.org/downloads/">Download</a>', home)
        self.assertIn('href="https://emulebb.org/downloads/">See all downloads</a>', home)
        self.assertIn("Contribute to eMuleBB Rust", home)
        self.assertIn("The universal eMule daemon", home)
        self.assertIn("large libraries over eD2K and Kad", home)
        self.assertIn('href="https://emulebb.org/emulebb-tooling/products/emulebb-rust/#roadmap"', home)
        self.assertIn("Signed APK for Android 9 and later", home)
        self.assertNotIn("historical downloads", home.lower())
        self.assertIn("signed -android-universal.apk for ARM64, ARMv7 or x86_64", faq)
        self.assertIn("How do I check a download?", faq)
        self.assertIn("Compare the package&#39;s SHA-256 checksum", faq)
        self.assertEqual(faq.count("“demon”"), 1)
        self.assertNotIn("experimental", faq.lower())
        descriptions = []
        for page in (*renderer.PAGES, *renderer.FAQ_PAGES):
            with self.subTest(page=page.output_path):
                match = re.search(r'<meta content="([^"]+)" name="description"/>', outputs[page.output_path])
                self.assertIsNotNone(match)
                description = html.unescape(match[1])
                self.assertIn("eMuleBB Rust", description)
                self.assertNotEqual(description, renderer.FAQ_TESTING_ANSWERS.get(page.key))
                descriptions.append(description)
        self.assertEqual(len(descriptions), len(set(descriptions)))
        for directory, language in (("de", "de"), ("zh-cn", "zh-CN"), ("ru", "ru"), ("es", "es"), ("pt-br", "pt-BR")):
            with self.subTest(directory=directory):
                localized = outputs[Path(directory) / "index.html"]
                self.assertIn(f'<html lang="{language}"', localized)
                self.assertIn(f'<link href="https://emulebb.org/{directory}/" rel="canonical"/>', localized)
                self.assertIn('href="https://emulebb.org/android/"', localized)
                self.assertIn('href="https://emulebb.org/windows-32-bit/"', localized)
                self.assertNotIn("/releases/tag/", localized)
