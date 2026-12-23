#!/usr/bin/env python3
"""Render the static eMuleBB pages from Jinja2 templates and structured copy."""

from __future__ import annotations

import argparse
import datetime as dt
import difflib
import json
import os
import posixpath
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape


SITE_BASE_URL = "https://emulebb.org"
DOCS_SITE_URL = f"{SITE_BASE_URL}/emulebb-tooling"
PICO_CDN = "https://cdn.jsdelivr.net/npm/@picocss/pico@2/css/pico.classless.min.css"
GA_MEASUREMENT_ID = "G-8G02C2WFEB"
RUST_RELEASES_URL = "https://github.com/emulebb/emulebb-rust/releases"
RUST_REPOSITORY_URL = "https://github.com/emulebb/emulebb-rust"
# The names below describe supported file layouts. A link is rendered only
# when the complete filename appears in the published asset listing.
PACKAGE_GROUPS = (
    ("Desktop and mobile", (
        ("windows", "Windows", (("x64 ZIP", "windows-x64.zip"), ("ARM64 ZIP", "windows-arm64.zip"),
                                ("Scoop manifest", "scoop.json"))),
        ("windows-32-bit", "Windows 10 (32-bit)", (("x86 ZIP", "windows-x86.zip"),)),
        ("macos", "macOS", (("Apple Silicon DMG", "macos-arm64.dmg"),
                            ("Intel DMG", "macos-x64.dmg"), ("Universal DMG", "macos-universal2.dmg"))),
        ("android", "Android and Android TV", (("Universal APK", "android-universal.apk"),
                                               ("ARM64 shell", "android-arm64-v8a.tar.zst"),
                                               ("x64 shell", "android-x86_64.tar.zst"))),
    )),
    ("Linux and routers", (
        ("linux", "Debian and Ubuntu", (("x64 DEB", "linux-amd64.deb"), ("ARM64 DEB", "linux-arm64.deb"))),
        ("linux-rpm", "Fedora and RPM distributions", (("x64 RPM", "linux-x86_64.rpm"), ("ARM64 RPM", "linux-aarch64.rpm"))),
        ("linux-appimage", "Portable Linux", (("x64 AppImage", "linux-x86_64.AppImage"),
                                              ("ARM64 AppImage", "linux-aarch64.AppImage"),
                                              ("x64 musl archive", "linux-amd64-musl.tar.zst"),
                                              ("ARM64 musl archive", "linux-arm64-musl.tar.zst"))),
        ("linux-arch", "Arch Linux", (("x64 package", "linux-x86_64-arch.pkg.tar.zst"),
                                      ("ARM64 package", "linux-aarch64-arch.pkg.tar.zst"))),
        ("linux-alpine", "Alpine Linux", (("x64 APK", "linux-x86_64-alpine.apk"),
                                         ("x64 signing key", "emulebb-rust-alpine-x86_64.rsa.pub"),
                                         ("ARM64 APK", "linux-aarch64-alpine.apk"),
                                         ("ARM64 signing key", "emulebb-rust-alpine-aarch64.rsa.pub"))),
        ("linux-on-ibm-z", "IBM Z", (("s390x archive", "linux-s390x-gnu.tar.zst"),)),
        ("loongarch", "LoongArch", (("loong64 archive", "linux-loong64-gnu.tar.zst"),)),
        ("openwrt", "OpenWrt", (("x64 APK", "linux-x86_64-openwrt.apk"),
                                ("ARM64 APK", "linux-aarch64-openwrt.apk"))),
    )),
    ("BSD", (
        ("freebsd", "FreeBSD", (("x64 package", "freebsd-x64.pkg"), ("ARM64 package", "freebsd-arm64.pkg"))),
        ("netbsd", "NetBSD", (("x64 archive", "netbsd-x64.tgz"), ("ARM64 archive", "netbsd-arm64.tgz"))),
        ("openbsd", "OpenBSD", (("x64 archive", "openbsd-x64.tgz"), ("ARM64 archive", "openbsd-arm64.tgz"))),
        ("dragonfly", "DragonFly BSD", (("x64 package", "dragonfly-x64.pkg"),)),
    )),
    ("Containers and NAS", (
        ("docker", "Docker Compose", (("Compose bundle", "compose.zip"),)),
        ("nas", "Generic NAS", (("NAS Compose bundle", "nas-compose.zip"),)),
        ("synology", "Synology DSM", (("x64 SPK", "synology-dsm-amd64.spk"), ("ARM64 SPK", "synology-dsm-arm64.spk"))),
        ("qnap", "QNAP QTS", (("x64 QPKG", "qnap-qts-amd64.qpkg"), ("ARM64 QPKG", "qnap-qts-arm64.qpkg"))),
    )),
)
PACKAGE_SETUP_PAGES = {
    "linux-rpm": "linux", "linux-appimage": "linux", "linux-arch": "linux", "linux-alpine": "linux",
    "synology": "nas", "qnap": "nas",
}
PLATFORM_PACKAGE_SECTIONS = {
    "android-tv": "android", "nvidia-shield": "android", "fire-tv": "android", "raspberry-pi": "linux-appimage",
}
MFC_RELEASES_URL = "https://github.com/emulebb/emulebb/releases"
COMMUNITY_RELEASES_URL = "https://github.com/irwir/eMule/releases/"
DEFAULT_PUBLIC_PRESENCE_CONTRACT = (
    Path(__file__).resolve().parents[2] / "emulebb-tooling" / "manifests" / "public-presence.v1.json"
)
STATIC_SITE_PATHS = (
    Path("assets"),
    Path("install.ps1"),
    Path("install.ps1.sha256"),
    Path("styles.css"),
    Path("suite-manifest.json"),
)
LOCALIZED_DYNAMIC_RELEASE_PATTERN = re.compile(
    r"\bBeta\s*[23]\b|\b\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?\b|nightl",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PageSpec:
    """Static routing metadata for one generated page."""

    key: str
    hreflang: str
    html_lang: str
    directory: str
    priority: str
    language_label: str

    @property
    def output_path(self) -> Path:
        if self.directory:
            return Path(self.directory) / "index.html"
        return Path("index.html")

    @property
    def url(self) -> str:
        if self.directory:
            return f"{SITE_BASE_URL}/{self.directory}/"
        return f"{SITE_BASE_URL}/"

    @property
    def stylesheet_href(self) -> str:
        return f"{relative_prefix(self)}styles.css"

    @property
    def favicon_href(self) -> str:
        return f"{relative_prefix(self)}assets/brand/emulebb-favicon.ico"

    @property
    def direction(self) -> str:
        """Use the established writing direction without altering translated copy."""
        return "rtl" if self.html_lang.split("-")[0] in {"ar", "fa", "he", "ug"} else "ltr"


def relative_prefix(page: PageSpec) -> str:
    """Return the relative URL prefix from a generated page to the site root."""

    if not page.directory:
        return ""
    return f"{posixpath.relpath('.', page.directory)}/"


PAGES = (
    PageSpec("en", "en", "en", "", "1.0", "English"),
    PageSpec("ar_ae", "ar-AE", "ar-AE", "ar-ae", "0.8", "العربية"),
    PageSpec("eu", "eu", "eu", "eu", "0.8", "Euskara"),
    PageSpec("bg", "bg", "bg", "bg", "0.8", "Български"),
    PageSpec("ca", "ca", "ca", "ca", "0.8", "Català"),
    PageSpec("cs", "cs", "cs", "cs", "0.8", "Čeština"),
    PageSpec("da", "da", "da", "da", "0.8", "Dansk"),
    PageSpec("el", "el", "el", "el", "0.8", "Ελληνικά"),
    PageSpec("es", "es", "es", "es", "0.8", "Español"),
    PageSpec("ast", "ast", "ast", "ast", "0.8", "Asturianu"),
    PageSpec("et", "et", "et", "et", "0.8", "Eesti"),
    PageSpec("fa", "fa", "fa", "fa", "0.8", "فارسی"),
    PageSpec("fi", "fi", "fi", "fi", "0.8", "Suomi"),
    PageSpec("br", "br", "br", "br", "0.8", "Brezhoneg"),
    PageSpec("pt_br", "pt-BR", "pt-BR", "pt-br", "0.8", "Português (Brasil)"),
    PageSpec("pt_pt", "pt-PT", "pt-PT", "pt-pt", "0.8", "Português (Portugal)"),
    PageSpec("gl", "gl", "gl", "gl", "0.8", "Galego"),
    PageSpec("he", "he", "he", "he", "0.8", "עברית"),
    PageSpec("hu", "hu", "hu", "hu", "0.8", "Magyar"),
    PageSpec("it", "it", "it", "it", "0.8", "Italiano"),
    PageSpec("ja", "ja", "ja", "ja", "0.8", "日本語"),
    PageSpec("ko", "ko", "ko", "ko", "0.8", "한국어"),
    PageSpec("lt", "lt", "lt", "lt", "0.8", "Lietuvių"),
    PageSpec("lv", "lv", "lv", "lv", "0.8", "Latviešu"),
    PageSpec("mt", "mt", "mt", "mt", "0.8", "Malti"),
    PageSpec("nb", "nb", "nb", "nb", "0.8", "Norsk bokmål"),
    PageSpec("ru", "ru", "ru", "ru", "0.8", "Русский"),
    PageSpec("de", "de", "de", "de", "0.8", "Deutsch"),
    PageSpec("fr", "fr", "fr", "fr", "0.8", "Français"),
    PageSpec("pl", "pl", "pl", "pl", "0.8", "Polski"),
    PageSpec("nl", "nl", "nl", "nl", "0.8", "Nederlands"),
    PageSpec("nn", "nn", "nn", "nn", "0.8", "Norsk nynorsk"),
    PageSpec("ro", "ro", "ro", "ro", "0.8", "Română"),
    PageSpec("sl", "sl", "sl", "sl", "0.8", "Slovenščina"),
    PageSpec("sq", "sq", "sq", "sq", "0.8", "Shqip"),
    PageSpec("sv", "sv", "sv", "sv", "0.8", "Svenska"),
    PageSpec("tr", "tr", "tr", "tr", "0.8", "Türkçe"),
    PageSpec("uk", "uk", "uk", "uk", "0.8", "Українська"),
    PageSpec("ug_cn", "ug-CN", "ug-CN", "ug-cn", "0.8", "ئۇيغۇرچە"),
    PageSpec("ca_valencia", "ca-ES-valencia", "ca-ES-valencia", "ca-valencia", "0.8", "Valencià"),
    PageSpec("ca_valencia_racv", "ca-ES-valencia-x-racv", "ca-ES-valencia-x-racv", "ca-valencia-racv", "0.8", "Valencià RACV"),
    PageSpec("vi", "vi", "vi", "vi", "0.8", "Tiếng Việt"),
    PageSpec("zh_cn", "zh-CN", "zh-CN", "zh-cn", "0.8", "简体中文"),
    PageSpec("zh_tw", "zh-TW", "zh-TW", "zh-tw", "0.8", "繁體中文"),
)
LANGUAGE_PAGE = PageSpec("languages", "en", "en", "languages", "0.7", "Languages")
DOWNLOADS_PAGE = PageSpec("downloads", "en", "en", "downloads", "0.9", "Downloads")
ANDROID_PAGE = PageSpec("android", "en", "en", "android", "0.9", "Android")
RUST_REDIRECT_PATH = Path("rust") / "index.html"
FAQ_LOCALE_KEYS = ("en", "it", "es", "pt_br", "pt_pt", "fr", "de", "pl", "nl", "ru", "tr", "uk", "ko", "ar_ae", "zh_cn", "ja")
FAQ_PAGE_BY_KEY = {
    page.key: PageSpec(
        page.key,
        page.hreflang,
        page.html_lang,
        "faq" if page.key == "en" else f"{page.directory}/faq",
        "0.8",
        page.language_label,
    )
    for page in PAGES
    if page.key in FAQ_LOCALE_KEYS
}
FAQ_PAGES = tuple(FAQ_PAGE_BY_KEY[key] for key in FAQ_LOCALE_KEYS)
ENGLISH_FAQ_PAGE = FAQ_PAGE_BY_KEY["en"]

STOCK_LOCALE_TEXT_FILE = Path("content") / "stock-locales.json"
LOCALIZED_COPY_FILE = Path("content") / "locales.json"
LANGUAGE_GROUPS = (
    ("English", ("en",)),
    (
        "Europe",
        (
            "eu",
            "bg",
            "ca",
            "cs",
            "da",
            "de",
            "el",
            "es",
            "ast",
            "et",
            "fi",
            "br",
            "fr",
            "gl",
            "hu",
            "it",
            "lt",
            "lv",
            "mt",
            "nb",
            "nl",
            "nn",
            "pl",
            "pt_br",
            "pt_pt",
            "ro",
            "ru",
            "sl",
            "sq",
            "sv",
            "tr",
            "uk",
            "ca_valencia",
            "ca_valencia_racv",
        ),
    ),
    ("Middle East", ("ar_ae", "fa", "he")),
    ("Asia", ("ja", "ko", "ug_cn", "vi", "zh_cn", "zh_tw")),
)


def c(span: str, h3: str, p: str) -> dict[str, str]:
    """Make a content card."""

    return {"span": span, "h3": h3, "p": p}


def s(eyebrow: str, h2: str, p: str = "") -> dict[str, Any]:
    """Make a section heading."""

    return {"eyebrow": eyebrow, "h2": h2, "p": p}


CONTENT: dict[str, dict[str, Any]] = {
    "en": {
        "title": "eMuleBB Rust | Active eD2K/Kad beta",
        "meta_description": "eMuleBB Rust is the active eD2K/Kad beta.",
        "og_title": "eMuleBB Rust | Active eD2K/Kad beta",
        "og_description": "Get the newest dated eMuleBB Rust nightly.",
        "structured_description": "eMuleBB Rust is the active eD2K/Kad beta.",
        "nav_label": "Primary navigation",
        "project_links_label": "Project links",
        "product_summary_label": "eMuleBB product summary",
        "footer_links_label": "Footer links",
    }
}


DOC_SECTION_COPY = {'en': ('Documentation', 'Guides, API, and release notes')}


MENU_COPY = {'en': {'label': 'Menu', 'open_label': 'Open primary navigation', 'close_label': 'Close primary navigation'}}


LANGUAGE_LINK_COPY = {'en': 'Languages'}


RUST_GUIDES_URL = f"{DOCS_SITE_URL}/products/emulebb-rust"
FIRST_LAUNCH_URL = f"{RUST_GUIDES_URL}/reference/GUIDE-GETTING-STARTED/"
FAQ_LINKS = {
    "network": f"{FIRST_LAUNCH_URL}#connect-and-check-reachability",
    "sharing": f"{FIRST_LAUNCH_URL}#share-a-folder-and-inspect-its-files",
    "downloads": f"{FIRST_LAUNCH_URL}#search-download-and-share",
    "controllers": f"{RUST_GUIDES_URL}/api/GUIDE-API-CONSUMERS/",
    "product": f"{RUST_GUIDES_URL}/",
}

FAQ_TESTING_ANSWERS = {
    "en": "Choose the newest dated eMuleBB Rust nightly from GitHub Releases for current testing.",
    "it": "Per i download di eMuleBB Rust, consulta la pagina GitHub Releases.",
    "es": "Para descargar eMuleBB Rust, consulta la página GitHub Releases.",
    "pt_br": "Para baixar o eMuleBB Rust, consulte a página GitHub Releases.",
    "pt_pt": "Para transferir o eMuleBB Rust, consulte a página GitHub Releases.",
    "fr": "Pour télécharger eMuleBB Rust, consultez la page GitHub Releases.",
    "de": "Downloads für eMuleBB Rust findest du auf der GitHub-Releases-Seite.",
    "pl": "Pliki eMuleBB Rust są dostępne na stronie GitHub Releases.",
    "nl": "Downloads voor eMuleBB Rust staan op de GitHub Releases-pagina.",
    "ru": "Загрузки eMuleBB Rust доступны на странице GitHub Releases.",
    "tr": "eMuleBB Rust indirmeleri GitHub Releases sayfasındadır.",
    "uk": "Завантаження eMuleBB Rust доступні на сторінці GitHub Releases.",
    "ko": "eMuleBB Rust 다운로드는 GitHub Releases 페이지에서 확인하세요.",
    "ar_ae": "تتوفر تنزيلات eMuleBB Rust في صفحة GitHub Releases.",
    "zh_cn": "eMuleBB Rust 下载位于 GitHub Releases 页面。",
    "ja": "eMuleBB Rust のダウンロードは GitHub Releases ページにあります。",
}


def faq_item(question: str, answer: str, doc_title: str, doc_href: str) -> dict[str, str]:
    """Make a FAQ entry."""

    return {"question": question, "answer": answer, "doc_title": doc_title, "doc_href": doc_href}


FAQ_CONTENT: dict[str, dict[str, Any]] = {
    "en": {
        "title": "FAQ | eMuleBB Rust",
        "meta_description": "Short answers for eMule users who want to try eMuleBB for binding, sharing, upload slots, Kad, REST, and stable 0.7.3.",
        "og_title": "FAQ | eMule broadband edition",
        "og_description": "Quick eMuleBB answers for eMule users moving to the broadband edition.",
        "nav_label": "FAQ navigation",
        "eyebrow": "FAQ",
        "h1": "Common eMule questions, answered for eMuleBB",
        "lead": "Short answers for users who want the classic eMule workflow with better broadband control, safer networking, and clearer release proof.",
        "home_label": "Home",
        "docs_label": "Docs",
        "faq_label": "FAQ",
        "github_label": "GitHub",
        "languages_label": "Languages",
        "read_more": "Read more",
        "items": [
            faq_item("How do I bind eMule to an interface or VPN?", "eMuleBB can bind P2P traffic to a named interface or local address, and it can block startup when the target is missing. Keep your VPN kill switch, firewall, and WebServer/REST bind policy separate.", "Network guide", FAQ_LINKS["network"]),
            faq_item("How do I share my library in eMule?", "eMuleBB keeps the familiar Shared Files model: add curated roots, keep Temp out of shares, use stable paths, and let hashing finish before scaling up.", "Sharing guide", FAQ_LINKS["sharing"]),
            faq_item("How do I limit upload slots in eMule?", "eMuleBB adds a finite broadband upload-slot target, weak-slot recycling, and practical diagnostics so fast lines stay useful without flooding the queue.", "Downloads and search guide", FAQ_LINKS["downloads"]),
            faq_item("Is eMuleBB a protocol fork of eMule?", "No. eMuleBB keeps stock-compatible eD2K and Kad behavior as the default, then improves local limits, automation, diagnostics, and release discipline around it.", "Product guide", FAQ_LINKS["product"]),
            faq_item("Where can I download eMuleBB Rust?", FAQ_TESTING_ANSWERS["en"], "eMuleBB Rust releases", RUST_RELEASES_URL),
            faq_item("How do I keep eMule WebServer or REST safe?", "eMuleBB treats WebServer and REST as trusted-controller surfaces. Enable them only when needed, bind deliberately, use an API key, and avoid broad exposure.", "Controllers and REST guide", FAQ_LINKS["controllers"]),
            faq_item("How do I use eMule with Kad and servers?", "eMuleBB keeps classic server, global, and Kad search workflows. Start with trusted server lists, bootstrap Kad deliberately, and diagnose Low ID or firewalled Kad before changing many settings.", "Network guide", FAQ_LINKS["network"]),
            faq_item("How do I handle large shared libraries in eMule?", "eMuleBB is built for large libraries: add roots gradually, use long-path capable Windows setups, review share-ignore rules, and let startup cache work settle.", "Sharing guide", FAQ_LINKS["sharing"]),
            faq_item("Can I automate eMule with external tools?", "Yes. eMuleBB exposes an authenticated JSON REST API for trusted local controllers while keeping native transfer and sharing semantics in the desktop app.", "Controllers and REST guide", FAQ_LINKS["controllers"]),
        ],
    },
    "it": {
        "title": "Domande frequenti | eMuleBB Rust",
        "meta_description": "Trova i download di eMuleBB Rust e scopri come condividere grandi raccolte, usare Kad e configurare la connessione e l’API REST.",
        "og_title": "FAQ | eMule broadband edition",
        "og_description": "Risposte rapide eMuleBB per utenti eMule.",
        "nav_label": "Navigazione FAQ",
        "eyebrow": "FAQ",
        "h1": "Domande comuni su eMule, risposte per eMuleBB",
        "lead": "Risposte brevi per chi vuole il flusso classico di eMule con migliore controllo broadband, rete piu sicura e prove di rilascio chiare.",
        "home_label": "Home",
        "docs_label": "Documentazione",
        "faq_label": "FAQ",
        "github_label": "GitHub",
        "languages_label": "Lingue",
        "read_more": "Approfondisci",
        "items": [
            faq_item("Come collego eMule a un'interfaccia o a una VPN?", "eMuleBB puo vincolare il traffico P2P a un'interfaccia o indirizzo locale e bloccare l'avvio se il target manca. Tieni separati kill switch VPN, firewall e binding WebServer/REST.", "Guida rete", FAQ_LINKS["network"]),
            faq_item("Come condivido la mia libreria in eMule?", "eMuleBB conserva il modello Shared Files: aggiungi radici curate, tieni Temp fuori dalle condivisioni, usa percorsi stabili e lascia finire l'hashing.", "Guida condivisione", FAQ_LINKS["sharing"]),
            faq_item("Come limito gli slot di upload in eMule?", "eMuleBB aggiunge un target finito di slot upload, riciclo degli slot deboli e diagnostica utile per sfruttare linee veloci senza saturare la coda.", "Guida download e ricerca", FAQ_LINKS["downloads"]),
            faq_item("eMuleBB e un fork di protocollo di eMule?", "No. eMuleBB mantiene compatibili eD2K e Kad stock, migliorando limiti locali, automazione, diagnostica e disciplina di rilascio.", "Guida prodotto", FAQ_LINKS["product"]),
            faq_item("Dove posso scaricare eMuleBB Rust?", FAQ_TESTING_ANSWERS["it"], "eMuleBB Rust releases", RUST_RELEASES_URL),
            faq_item("Come tengo sicuri WebServer o REST di eMule?", "eMuleBB tratta WebServer e REST come superfici per controller fidati. Abilitali solo quando servono, configura il bind, usa una API key ed evita esposizione ampia.", "Guida controller e REST", FAQ_LINKS["controllers"]),
            faq_item("Come uso eMule con Kad e server?", "eMuleBB conserva server, ricerca globale e Kad. Parti da liste server fidate, avvia Kad con cura e diagnostica Low ID o Kad firewalled prima di cambiare troppe opzioni.", "Guida rete", FAQ_LINKS["network"]),
            faq_item("Come gestisco grandi librerie condivise in eMule?", "eMuleBB e pensato per grandi librerie: aggiungi radici gradualmente, usa Windows con long paths, rivedi share-ignore e lascia stabilizzare la cache di avvio.", "Guida condivisione", FAQ_LINKS["sharing"]),
            faq_item("Posso automatizzare eMule con strumenti esterni?", "Si. eMuleBB espone una REST API JSON autenticata per controller locali fidati, mantenendo semantica nativa di trasferimenti e condivisioni nell'app desktop.", "Guida controller e REST", FAQ_LINKS["controllers"]),
        ],
    },
    "es": {
        "title": "Preguntas frecuentes | eMuleBB Rust",
        "meta_description": "Resuelve dudas sobre eMuleBB Rust: descarga el programa, comparte colecciones grandes y configura la red, Kad y el acceso mediante REST.",
        "og_title": "FAQ | eMule broadband edition",
        "og_description": "Respuestas rapidas de eMuleBB para usuarios de eMule.",
        "nav_label": "Navegacion FAQ",
        "eyebrow": "FAQ",
        "h1": "Preguntas comunes de eMule, respondidas para eMuleBB",
        "lead": "Respuestas breves para usar el flujo clasico de eMule con mejor control de banda ancha, red mas segura y pruebas de release claras.",
        "home_label": "Inicio",
        "docs_label": "Documentacion",
        "faq_label": "FAQ",
        "github_label": "GitHub",
        "languages_label": "Idiomas",
        "read_more": "Leer mas",
        "items": [
            faq_item("Como vinculo eMule a una interfaz o VPN?", "eMuleBB puede vincular el trafico P2P a una interfaz o direccion local y bloquear el arranque si falta el destino. Mantén aparte el kill switch VPN, firewall y bind de WebServer/REST.", "Guia de red", FAQ_LINKS["network"]),
            faq_item("Como comparto mi biblioteca en eMule?", "eMuleBB conserva el modelo Shared Files: agrega raices cuidadas, deja Temp fuera de las compartidas, usa rutas estables y espera a que termine el hashing.", "Guia de comparticion", FAQ_LINKS["sharing"]),
            faq_item("Como limito los slots de subida en eMule?", "eMuleBB agrega un objetivo finito de slots de subida, reciclaje de slots debiles y diagnostico practico para aprovechar lineas rapidas sin inundar la cola.", "Guia de descargas y busqueda", FAQ_LINKS["downloads"]),
            faq_item("eMuleBB es un fork de protocolo de eMule?", "No. eMuleBB mantiene eD2K y Kad compatibles con el comportamiento stock, y mejora limites locales, automatizacion, diagnostico y disciplina de release.", "Guia del producto", FAQ_LINKS["product"]),
            faq_item("¿Dónde puedo descargar eMuleBB Rust?", FAQ_TESTING_ANSWERS["es"], "eMuleBB Rust releases", RUST_RELEASES_URL),
            faq_item("Como mantengo seguro WebServer o REST de eMule?", "eMuleBB trata WebServer y REST como superficies para controladores confiables. Activalos solo cuando haga falta, configura el bind, usa API key y evita exponerlos ampliamente.", "Guia de controladores y REST", FAQ_LINKS["controllers"]),
            faq_item("Como uso eMule con Kad y servidores?", "eMuleBB conserva servidores, busqueda global y Kad. Empieza con listas confiables, arranca Kad con cuidado y diagnostica Low ID o Kad firewalled antes de tocar muchas opciones.", "Guia de red", FAQ_LINKS["network"]),
            faq_item("Como manejo bibliotecas compartidas grandes en eMule?", "eMuleBB esta preparado para bibliotecas grandes: agrega raices gradualmente, usa Windows con long paths, revisa share-ignore y deja asentarse la cache de inicio.", "Guia de comparticion", FAQ_LINKS["sharing"]),
            faq_item("Puedo automatizar eMule con herramientas externas?", "Si. eMuleBB ofrece una REST API JSON autenticada para controladores locales confiables, manteniendo la semantica nativa de transferencias y comparticion en la app desktop.", "Guia de controladores y REST", FAQ_LINKS["controllers"]),
        ],
    },
    "pt_br": {
        "title": "Perguntas frequentes | eMuleBB Rust",
        "meta_description": "Encontre os downloads do eMuleBB Rust e tire dúvidas sobre o compartilhamento de grandes coleções, o uso do Kad e a configuração da rede.",
        "og_title": "FAQ | eMule broadband edition",
        "og_description": "Respostas rapidas do eMuleBB para usuarios do eMule.",
        "nav_label": "Navegacao FAQ",
        "eyebrow": "FAQ",
        "h1": "Perguntas comuns sobre eMule, respondidas para eMuleBB",
        "lead": "Respostas curtas para usar o fluxo classico do eMule com melhor controle de banda larga, rede mais segura e provas de release claras.",
        "home_label": "Inicio",
        "docs_label": "Docs",
        "faq_label": "FAQ",
        "github_label": "GitHub",
        "languages_label": "Idiomas",
        "read_more": "Leia mais",
        "items": [
            faq_item("Como vinculo o eMule a uma interface ou VPN?", "O eMuleBB pode vincular o trafego P2P a uma interface ou endereco local e bloquear a inicializacao quando o alvo falta. Mantenha kill switch VPN, firewall e bind WebServer/REST separados.", "Guia de rede", FAQ_LINKS["network"]),
            faq_item("Como compartilho minha biblioteca no eMule?", "O eMuleBB mantem o modelo Shared Files: adicione raizes selecionadas, deixe Temp fora do compartilhamento, use caminhos estaveis e espere o hashing terminar.", "Guia de compartilhamento", FAQ_LINKS["sharing"]),
            faq_item("Como limito os slots de upload no eMule?", "O eMuleBB adiciona alvo finito de slots de upload, reciclagem de slots fracos e diagnosticos praticos para aproveitar links rapidos sem lotar a fila.", "Guia de downloads e busca", FAQ_LINKS["downloads"]),
            faq_item("O eMuleBB e um fork de protocolo do eMule?", "Nao. O eMuleBB mantem eD2K e Kad compativeis com o comportamento stock e melhora limites locais, automacao, diagnosticos e disciplina de release.", "Guia do produto", FAQ_LINKS["product"]),
            faq_item("Onde posso baixar o eMuleBB Rust?", FAQ_TESTING_ANSWERS["pt_br"], "eMuleBB Rust releases", RUST_RELEASES_URL),
            faq_item("Como mantenho seguros WebServer ou REST do eMule?", "O eMuleBB trata WebServer e REST como superficies para controladores confiaveis. Ative apenas quando precisar, configure bind, use API key e evite exposicao ampla.", "Guia de controladores e REST", FAQ_LINKS["controllers"]),
            faq_item("Como uso eMule com Kad e servidores?", "O eMuleBB mantem servidores, busca global e Kad. Comece com listas confiaveis, inicialize Kad com cuidado e diagnostique Low ID ou Kad firewalled antes de mudar muita coisa.", "Guia de rede", FAQ_LINKS["network"]),
            faq_item("Como lidar com grandes bibliotecas compartilhadas no eMule?", "O eMuleBB foi feito para bibliotecas grandes: adicione raizes aos poucos, use Windows com long paths, revise share-ignore e deixe a cache de inicio estabilizar.", "Guia de compartilhamento", FAQ_LINKS["sharing"]),
            faq_item("Posso automatizar o eMule com ferramentas externas?", "Sim. O eMuleBB expoe uma REST API JSON autenticada para controladores locais confiaveis, mantendo a semantica nativa de transferencias e compartilhamento no app desktop.", "Guia de controladores e REST", FAQ_LINKS["controllers"]),
        ],
    },
    "fr": {
        "title": "Questions fréquentes | eMuleBB Rust",
        "meta_description": "Trouvez les téléchargements d’eMuleBB Rust et apprenez à partager de grandes collections, à utiliser Kad et à configurer le réseau.",
        "og_title": "FAQ | eMule broadband edition",
        "og_description": "Reponses rapides eMuleBB pour utilisateurs eMule.",
        "nav_label": "Navigation FAQ",
        "eyebrow": "FAQ",
        "h1": "Questions courantes eMule, reponses pour eMuleBB",
        "lead": "Des reponses courtes pour garder le flux eMule classique avec un meilleur controle broadband, une exposition reseau plus claire et des preuves de release.",
        "home_label": "Accueil",
        "docs_label": "Docs",
        "faq_label": "FAQ",
        "github_label": "GitHub",
        "languages_label": "Langues",
        "read_more": "Lire la suite",
        "items": [
            faq_item("Comment lier eMule a une interface ou a un VPN?", "eMuleBB peut lier le trafic P2P a une interface ou adresse locale et bloquer le demarrage si la cible manque. Gardez kill switch VPN, pare-feu et bind WebServer/REST separes.", "Guide reseau", FAQ_LINKS["network"]),
            faq_item("Comment partager ma bibliotheque dans eMule?", "eMuleBB garde le modele Shared Files: ajoutez des racines choisies, gardez Temp hors des partages, utilisez des chemins stables et laissez le hachage finir.", "Guide partage", FAQ_LINKS["sharing"]),
            faq_item("Comment limiter les slots d'upload dans eMule?", "eMuleBB ajoute une cible finie de slots d'upload, le recyclage des slots faibles et des diagnostics utiles pour exploiter les lignes rapides sans noyer la file.", "Guide telechargements et recherche", FAQ_LINKS["downloads"]),
            faq_item("eMuleBB est-il un fork de protocole d'eMule?", "Non. eMuleBB garde eD2K et Kad compatibles avec le comportement stock, puis ameliore limites locales, automatisation, diagnostics et discipline de release.", "Guide produit", FAQ_LINKS["product"]),
            faq_item("Où télécharger eMuleBB Rust ?", FAQ_TESTING_ANSWERS["fr"], "eMuleBB Rust releases", RUST_RELEASES_URL),
            faq_item("Comment securiser WebServer ou REST d'eMule?", "eMuleBB traite WebServer et REST comme des surfaces pour controleurs de confiance. Activez-les seulement si besoin, liez-les explicitement, utilisez une API key et evitez l'exposition large.", "Guide controleurs et REST", FAQ_LINKS["controllers"]),
            faq_item("Comment utiliser eMule avec Kad et les serveurs?", "eMuleBB conserve serveurs, recherche globale et Kad. Commencez avec des listes fiables, amorcez Kad proprement et diagnostiquez Low ID ou Kad firewalled avant de trop changer.", "Guide reseau", FAQ_LINKS["network"]),
            faq_item("Comment gerer de grandes bibliotheques partagees dans eMule?", "eMuleBB vise les grandes bibliotheques: ajoutez les racines graduellement, utilisez Windows avec long paths, revoyez share-ignore et laissez la cache de demarrage se stabiliser.", "Guide partage", FAQ_LINKS["sharing"]),
            faq_item("Puis-je automatiser eMule avec des outils externes?", "Oui. eMuleBB expose une REST API JSON authentifiee pour des controleurs locaux de confiance, tout en gardant la semantique native dans l'app desktop.", "Guide controleurs et REST", FAQ_LINKS["controllers"]),
        ],
    },
    "de": {
        "title": "Häufige Fragen | eMuleBB Rust",
        "meta_description": "Finde eMuleBB Rust zum Download und erfahre, wie du große Dateisammlungen freigibst, Kad einrichtest und den Netzwerkzugriff steuerst.",
        "og_title": "FAQ | eMule broadband edition",
        "og_description": "Schnelle eMuleBB-Antworten fuer eMule-Nutzer.",
        "nav_label": "FAQ-Navigation",
        "eyebrow": "FAQ",
        "h1": "Haeufige eMule-Fragen, beantwortet fuer eMuleBB",
        "lead": "Kurze Antworten fuer den klassischen eMule-Workflow mit besserer Breitbandkontrolle, klarer Netzwerkexposition und nachvollziehbarer Release-Pruefung.",
        "home_label": "Start",
        "docs_label": "Doku",
        "faq_label": "FAQ",
        "github_label": "GitHub",
        "languages_label": "Sprachen",
        "read_more": "Mehr lesen",
        "items": [
            faq_item("Wie binde ich eMule an ein Interface oder VPN?", "eMuleBB kann P2P-Verkehr an ein Interface oder eine lokale Adresse binden und den Start blockieren, wenn das Ziel fehlt. VPN-Kill-Switch, Firewall und WebServer/REST-Bind bleiben getrennt.", "Network Guide", FAQ_LINKS["network"]),
            faq_item("Wie teile ich meine Bibliothek in eMule?", "eMuleBB behaelt das bekannte Shared-Files-Modell: kuratierte Wurzeln hinzufuegen, Temp nicht teilen, stabile Pfade nutzen und Hashing auslaufen lassen.", "Sharing Guide", FAQ_LINKS["sharing"]),
            faq_item("Wie begrenze ich Upload-Slots in eMule?", "eMuleBB fuegt ein endliches Upload-Slot-Ziel, Recycling schwacher Slots und praktische Diagnose hinzu, damit schnelle Leitungen nutzbar bleiben ohne die Queue zu fluten.", "Downloads and Search Guide", FAQ_LINKS["downloads"]),
            faq_item("Ist eMuleBB ein Protokoll-Fork von eMule?", "Nein. eMuleBB haelt eD2K und Kad stock-kompatibel und verbessert darum herum lokale Limits, Automatisierung, Diagnose und Release-Disziplin.", "Product Guide", FAQ_LINKS["product"]),
            faq_item("Wo kann ich eMuleBB Rust herunterladen?", FAQ_TESTING_ANSWERS["de"], "eMuleBB Rust releases", RUST_RELEASES_URL),
            faq_item("Wie halte ich eMule WebServer oder REST sicher?", "eMuleBB behandelt WebServer und REST als Oberflaechen fuer vertrauenswuerdige Controller. Nur bei Bedarf aktivieren, bewusst binden, API key nutzen und breite Exposition vermeiden.", "Controllers and REST Guide", FAQ_LINKS["controllers"]),
            faq_item("Wie nutze ich eMule mit Kad und Servern?", "eMuleBB behaelt Server, globale Suche und Kad. Starte mit vertrauenswuerdigen Serverlisten, bootstrappe Kad bewusst und diagnostiziere Low ID oder Kad firewalled vor grossen Aenderungen.", "Network Guide", FAQ_LINKS["network"]),
            faq_item("Wie betreibe ich grosse Freigabe-Bibliotheken in eMule?", "eMuleBB ist fuer grosse Bibliotheken gedacht: Wurzeln schrittweise hinzufuegen, Windows mit long paths nutzen, share-ignore pruefen und Startup-Cache stabilisieren lassen.", "Sharing Guide", FAQ_LINKS["sharing"]),
            faq_item("Kann ich eMule mit externen Tools automatisieren?", "Ja. eMuleBB bietet eine authentifizierte JSON REST API fuer vertrauenswuerdige lokale Controller und behaelt native Transfer- und Share-Semantik in der Desktop-App.", "Controllers and REST Guide", FAQ_LINKS["controllers"]),
        ],
    },
    "pl": {
        "title": "Najczęstsze pytania | eMuleBB Rust",
        "meta_description": "Dowiedz się, skąd pobrać eMuleBB Rust, jak udostępniać duże zbiory plików, korzystać z Kad i konfigurować połączenie sieciowe.",
        "og_title": "FAQ | eMule broadband edition",
        "og_description": "Szybkie odpowiedzi eMuleBB dla uzytkownikow eMule.",
        "nav_label": "Nawigacja FAQ",
        "eyebrow": "FAQ",
        "h1": "Popularne pytania o eMule, odpowiedzi dla eMuleBB",
        "lead": "Krotkie odpowiedzi dla osob, ktore chca klasycznego eMule z lepsza kontrola lacza, bezpieczniejsza siecia i jasnym procesem wydania.",
        "home_label": "Start",
        "docs_label": "Dokumentacja",
        "faq_label": "FAQ",
        "github_label": "GitHub",
        "languages_label": "Jezyki",
        "read_more": "Czytaj wiecej",
        "items": [
            faq_item("Jak przypiac eMule do interfejsu albo VPN?", "eMuleBB moze przypiac ruch P2P do interfejsu lub lokalnego adresu i zablokowac start, gdy cel znika. Kill switch VPN, firewall i bind WebServer/REST trzymaj osobno.", "Przewodnik sieciowy", FAQ_LINKS["network"]),
            faq_item("Jak udostepnic biblioteke w eMule?", "eMuleBB zachowuje model Shared Files: dodawaj wybrane katalogi, trzymaj Temp poza udostepnianiem, uzywaj stalych sciezek i poczekaj na zakonczenie hashowania.", "Przewodnik udostepniania", FAQ_LINKS["sharing"]),
            faq_item("Jak ograniczyc sloty uploadu w eMule?", "eMuleBB dodaje skonczony cel slotow uploadu, odzyskiwanie slabych slotow i praktyczna diagnostyke, aby szybkie lacza pomagaly bez zalewania kolejki.", "Przewodnik pobierania i wyszukiwania", FAQ_LINKS["downloads"]),
            faq_item("Czy eMuleBB jest forkiem protokolu eMule?", "Nie. eMuleBB zachowuje zgodne eD2K i Kad, a dookola nich poprawia lokalne limity, automatyzacje, diagnostyke i dyscypline wydan.", "Przewodnik produktu", FAQ_LINKS["product"]),
            faq_item("Skąd pobrać eMuleBB Rust?", FAQ_TESTING_ANSWERS["pl"], "eMuleBB Rust releases", RUST_RELEASES_URL),
            faq_item("Jak zabezpieczyc WebServer albo REST w eMule?", "eMuleBB traktuje WebServer i REST jako powierzchnie dla zaufanych kontrolerow. Wlaczaj je tylko w razie potrzeby, ustaw bind, uzyj API key i unikaj szerokiej ekspozycji.", "Przewodnik kontrolerow i REST", FAQ_LINKS["controllers"]),
            faq_item("Jak uzywac eMule z Kad i serwerami?", "eMuleBB zachowuje serwery, wyszukiwanie globalne i Kad. Zacznij od zaufanych list, ostroznie bootstrapuj Kad i diagnozuj Low ID lub Kad firewalled przed duzymi zmianami.", "Przewodnik sieciowy", FAQ_LINKS["network"]),
            faq_item("Jak obslugiwac duze biblioteki udostepniane w eMule?", "eMuleBB jest przygotowany na duze biblioteki: dodawaj katalogi stopniowo, uzywaj Windows z long paths, sprawdz share-ignore i pozwol ustabilizowac cache startowy.", "Przewodnik udostepniania", FAQ_LINKS["sharing"]),
            faq_item("Czy moge automatyzowac eMule zewnetrznymi narzedziami?", "Tak. eMuleBB udostepnia uwierzytelniona JSON REST API dla zaufanych lokalnych kontrolerow, zachowujac natywna semantyke transferow i udostepniania w aplikacji desktop.", "Przewodnik kontrolerow i REST", FAQ_LINKS["controllers"]),
        ],
    },
    "nl": {
        "title": "Veelgestelde vragen | eMuleBB Rust",
        "meta_description": "Vind downloads voor eMuleBB Rust en lees hoe je grote bestandscollecties deelt, Kad gebruikt en de netwerktoegang instelt.",
        "og_title": "FAQ | eMule broadband edition",
        "og_description": "Snelle eMuleBB-antwoorden voor eMule-gebruikers.",
        "nav_label": "FAQ-navigatie",
        "eyebrow": "FAQ",
        "h1": "Veelgestelde eMule-vragen, beantwoord voor eMuleBB",
        "lead": "Korte antwoorden voor de klassieke eMule-werkwijze met betere breedbandcontrole, duidelijkere netwerkgrenzen en releasebewijs.",
        "home_label": "Home",
        "docs_label": "Docs",
        "faq_label": "FAQ",
        "github_label": "GitHub",
        "languages_label": "Talen",
        "read_more": "Lees meer",
        "items": [
            faq_item("Hoe bind ik eMule aan een interface of VPN?", "eMuleBB kan P2P-verkeer aan een interface of lokaal adres binden en starten blokkeren als het doel ontbreekt. Houd VPN kill switch, firewall en WebServer/REST-bind apart.", "Netwerkgids", FAQ_LINKS["network"]),
            faq_item("Hoe deel ik mijn bibliotheek in eMule?", "eMuleBB houdt het bekende Shared Files-model: voeg gekozen roots toe, houd Temp buiten shares, gebruik stabiele paden en laat hashing afronden.", "Deelgids", FAQ_LINKS["sharing"]),
            faq_item("Hoe beperk ik uploadslots in eMule?", "eMuleBB voegt een eindig uploadslotdoel, recycling van zwakke slots en praktische diagnostiek toe zodat snelle lijnen nuttig blijven zonder de wachtrij te overspoelen.", "Downloads en zoekgids", FAQ_LINKS["downloads"]),
            faq_item("Is eMuleBB een protocolfork van eMule?", "Nee. eMuleBB houdt eD2K en Kad stock-compatibel en verbetert daaromheen lokale limieten, automatisering, diagnostiek en release-discipline.", "Productgids", FAQ_LINKS["product"]),
            faq_item("Waar kan ik eMuleBB Rust downloaden?", FAQ_TESTING_ANSWERS["nl"], "eMuleBB Rust releases", RUST_RELEASES_URL),
            faq_item("Hoe houd ik eMule WebServer of REST veilig?", "eMuleBB behandelt WebServer en REST als oppervlakken voor vertrouwde controllers. Zet ze alleen aan wanneer nodig, bind bewust, gebruik een API key en voorkom brede blootstelling.", "Controllers en REST-gids", FAQ_LINKS["controllers"]),
            faq_item("Hoe gebruik ik eMule met Kad en servers?", "eMuleBB houdt servers, globale zoekactie en Kad. Begin met vertrouwde serverlijsten, bootstrap Kad bewust en diagnoseer Low ID of Kad firewalled voordat je veel wijzigt.", "Netwerkgids", FAQ_LINKS["network"]),
            faq_item("Hoe beheer ik grote gedeelde bibliotheken in eMule?", "eMuleBB is gemaakt voor grote bibliotheken: voeg roots geleidelijk toe, gebruik Windows met long paths, controleer share-ignore en laat de startcache stabiliseren.", "Deelgids", FAQ_LINKS["sharing"]),
            faq_item("Kan ik eMule automatiseren met externe tools?", "Ja. eMuleBB biedt een geauthenticeerde JSON REST API voor vertrouwde lokale controllers en houdt native transfer- en deelgedrag in de desktop-app.", "Controllers en REST-gids", FAQ_LINKS["controllers"]),
        ],
    },
    "ru": {
        "title": "Часто задаваемые вопросы | eMuleBB Rust",
        "meta_description": "Узнайте, где скачать eMuleBB Rust, как делиться большими коллекциями файлов, настраивать сеть и пользоваться Kad.",
        "og_title": "FAQ | eMule broadband edition",
        "og_description": "Быстрые ответы eMuleBB для пользователей eMule.",
        "nav_label": "Навигация FAQ",
        "eyebrow": "FAQ",
        "h1": "Частые вопросы по eMule, ответы для eMuleBB",
        "lead": "Короткие ответы для тех, кто хочет классический рабочий процесс eMule с лучшим broadband-контролем, понятной сетью и проверяемыми релизами.",
        "home_label": "Главная",
        "docs_label": "Документация",
        "faq_label": "FAQ",
        "github_label": "GitHub",
        "languages_label": "Языки",
        "read_more": "Подробнее",
        "items": [
            faq_item("Как привязать eMule к интерфейсу или VPN?", "eMuleBB может привязать P2P-трафик к интерфейсу или локальному адресу и заблокировать старт, если цель недоступна. VPN kill switch, firewall и WebServer/REST bind держите отдельно.", "Network guide", FAQ_LINKS["network"]),
            faq_item("Как расшарить библиотеку в eMule?", "eMuleBB сохраняет модель Shared Files: добавляйте выбранные корни, не шарьте Temp, используйте стабильные пути и дождитесь окончания hashing.", "Sharing guide", FAQ_LINKS["sharing"]),
            faq_item("Как ограничить upload slots в eMule?", "eMuleBB добавляет конечную цель upload slots, переработку слабых слотов и полезную диагностику, чтобы быстрый канал не превращался в хаос очереди.", "Downloads and search guide", FAQ_LINKS["downloads"]),
            faq_item("eMuleBB является protocol fork eMule?", "Нет. eMuleBB сохраняет совместимое поведение eD2K и Kad, а вокруг него улучшает локальные лимиты, automation, диагностику и дисциплину релизов.", "Product guide", FAQ_LINKS["product"]),
            faq_item("Где скачать eMuleBB Rust?", FAQ_TESTING_ANSWERS["ru"], "eMuleBB Rust releases", RUST_RELEASES_URL),
            faq_item("Как безопасно включить eMule WebServer или REST?", "eMuleBB считает WebServer и REST поверхностями для доверенных контроллеров. Включайте их только при необходимости, задавайте bind, используйте API key и не открывайте широко.", "Controllers and REST guide", FAQ_LINKS["controllers"]),
            faq_item("Как использовать eMule с Kad и серверами?", "eMuleBB сохраняет серверы, global search и Kad. Начните с доверенных списков серверов, аккуратно bootstrap Kad и диагностируйте Low ID или Kad firewalled до массовых изменений.", "Network guide", FAQ_LINKS["network"]),
            faq_item("Как работать с большой общей библиотекой в eMule?", "eMuleBB рассчитан на большие библиотеки: добавляйте корни постепенно, используйте Windows с long paths, проверяйте share-ignore и дайте startup cache стабилизироваться.", "Sharing guide", FAQ_LINKS["sharing"]),
            faq_item("Можно ли автоматизировать eMule внешними инструментами?", "Да. eMuleBB предоставляет authenticated JSON REST API для доверенных локальных контроллеров, сохраняя native transfer и sharing semantics в desktop app.", "Controllers and REST guide", FAQ_LINKS["controllers"]),
        ],
    },
    "uk": {
        "title": "Поширені запитання | eMuleBB Rust",
        "meta_description": "Дізнайтеся, де завантажити eMuleBB Rust, як ділитися великими колекціями файлів, користуватися Kad і налаштовувати мережу.",
        "og_title": "FAQ | eMule broadband edition",
        "og_description": "Швидкі відповіді eMuleBB для користувачів eMule.",
        "nav_label": "Навігація FAQ",
        "eyebrow": "FAQ",
        "h1": "Поширені питання про eMule, відповіді для eMuleBB",
        "lead": "Короткі відповіді для тих, хто хоче класичний процес eMule з кращим broadband-контролем, чіткішою мережею та перевіреними релізами.",
        "home_label": "Головна",
        "docs_label": "Документація",
        "faq_label": "FAQ",
        "github_label": "GitHub",
        "languages_label": "Мови",
        "read_more": "Докладніше",
        "items": [
            faq_item("Як прив'язати eMule до інтерфейсу або VPN?", "eMuleBB може прив'язати P2P-трафік до інтерфейсу або локальної адреси й заблокувати старт, якщо ціль недоступна. VPN kill switch, firewall і WebServer/REST bind тримайте окремо.", "Network guide", FAQ_LINKS["network"]),
            faq_item("Як поділитися бібліотекою в eMule?", "eMuleBB зберігає модель Shared Files: додавайте вибрані корені, не діліться Temp, використовуйте стабільні шляхи й дочекайтеся завершення hashing.", "Sharing guide", FAQ_LINKS["sharing"]),
            faq_item("Як обмежити upload slots в eMule?", "eMuleBB додає скінченну ціль upload slots, переробку слабких слотів і корисну діагностику, щоб швидкий канал не перевантажував чергу.", "Downloads and search guide", FAQ_LINKS["downloads"]),
            faq_item("Чи є eMuleBB protocol fork від eMule?", "Ні. eMuleBB зберігає сумісну поведінку eD2K і Kad, а навколо неї покращує локальні ліміти, automation, діагностику та дисципліну релізів.", "Product guide", FAQ_LINKS["product"]),
            faq_item("Де завантажити eMuleBB Rust?", FAQ_TESTING_ANSWERS["uk"], "eMuleBB Rust releases", RUST_RELEASES_URL),
            faq_item("Як безпечно використовувати eMule WebServer або REST?", "eMuleBB розглядає WebServer і REST як поверхні для довірених контролерів. Увімкніть лише за потреби, задайте bind, використовуйте API key і не відкривайте широко.", "Controllers and REST guide", FAQ_LINKS["controllers"]),
            faq_item("Як використовувати eMule з Kad і серверами?", "eMuleBB зберігає сервери, global search і Kad. Почніть із довірених списків серверів, обережно bootstrap Kad і діагностуйте Low ID або Kad firewalled перед масовими змінами.", "Network guide", FAQ_LINKS["network"]),
            faq_item("Як працювати з великою спільною бібліотекою в eMule?", "eMuleBB розрахований на великі бібліотеки: додавайте корені поступово, використовуйте Windows з long paths, перевіряйте share-ignore і дайте startup cache стабілізуватися.", "Sharing guide", FAQ_LINKS["sharing"]),
            faq_item("Чи можна автоматизувати eMule зовнішніми інструментами?", "Так. eMuleBB надає authenticated JSON REST API для довірених локальних контролерів, зберігаючи native transfer і sharing semantics у desktop app.", "Controllers and REST guide", FAQ_LINKS["controllers"]),
        ],
    },
    "zh_cn": {
        "title": "常见问题 | eMuleBB Rust",
        "meta_description": "查找 eMuleBB Rust 的下载入口，了解如何共享大量文件、使用 Kad，以及配置网络连接和 REST API。",
        "og_title": "FAQ | eMule broadband edition",
        "og_description": "面向 eMule 用户的 eMuleBB 快速问答。",
        "nav_label": "FAQ 导航",
        "eyebrow": "FAQ",
        "h1": "常见 eMule 问题，按 eMuleBB 来回答",
        "lead": "给想保留经典 eMule 工作流、同时获得更好宽带控制、更清晰网络边界和发布证据的用户。",
        "home_label": "首页",
        "docs_label": "文档",
        "faq_label": "FAQ",
        "github_label": "GitHub",
        "languages_label": "语言",
        "read_more": "阅读更多",
        "items": [
            faq_item("如何把 eMule 绑定到接口或 VPN?", "eMuleBB 可以把 P2P 流量绑定到指定接口或本地地址，也可以在目标缺失时阻止启动。VPN kill switch、防火墙和 WebServer/REST bind 应单独配置。", "网络指南", FAQ_LINKS["network"]),
            faq_item("如何在 eMule 中共享我的资料库?", "eMuleBB 保留 Shared Files 模型：添加经过整理的根目录，不共享 Temp，使用稳定路径，并等待 hashing 完成。", "共享指南", FAQ_LINKS["sharing"]),
            faq_item("如何限制 eMule 的上传槽?", "eMuleBB 增加有限的上传槽目标、弱槽回收和实用诊断，让高速线路更有用，同时避免队列失控。", "下载和搜索指南", FAQ_LINKS["downloads"]),
            faq_item("eMuleBB 是 eMule 的协议分叉吗?", "不是。eMuleBB 默认保持 eD2K 和 Kad 的 stock 兼容行为，只在本地限制、自动化、诊断和发布纪律上改进。", "产品指南", FAQ_LINKS["product"]),
            faq_item("在哪里下载 eMuleBB Rust？", FAQ_TESTING_ANSWERS["zh_cn"], "eMuleBB Rust releases", RUST_RELEASES_URL),
            faq_item("如何保证 eMule WebServer 或 REST 安全?", "eMuleBB 把 WebServer 和 REST 视为可信控制器接口。只在需要时启用，明确 bind，使用 API key，并避免大范围暴露。", "控制器和 REST 指南", FAQ_LINKS["controllers"]),
            faq_item("如何在 eMule 中使用 Kad 和服务器?", "eMuleBB 保留服务器、global search 和 Kad 工作流。先使用可信服务器列表，谨慎 bootstrap Kad，并在大量改设置前诊断 Low ID 或 Kad firewalled。", "网络指南", FAQ_LINKS["network"]),
            faq_item("如何处理 eMule 的大型共享库?", "eMuleBB 面向大型资料库：逐步添加根目录，使用支持 long paths 的 Windows，检查 share-ignore，并让 startup cache 稳定下来。", "共享指南", FAQ_LINKS["sharing"]),
            faq_item("可以用外部工具自动化 eMule 吗?", "可以。eMuleBB 提供经过认证的 JSON REST API 给可信本地控制器，同时把原生传输和共享语义保留在桌面应用中。", "控制器和 REST 指南", FAQ_LINKS["controllers"]),
        ],
    },
    "ja": {
        "title": "よくある質問 | eMuleBB Rust",
        "meta_description": "eMuleBB Rust のダウンロード先や、大量のファイルの共有、Kad の使い方、ネットワークと REST API の設定を解説します。",
        "og_title": "FAQ | eMule broadband edition",
        "og_description": "eMule ユーザー向け eMuleBB クイックFAQ。",
        "nav_label": "FAQ ナビゲーション",
        "eyebrow": "FAQ",
        "h1": "よくある eMule の質問を eMuleBB 向けに回答",
        "lead": "クラシックな eMule の操作感を保ちながら、よりよい broadband 制御、明確なネットワーク設定、検証されたリリースを使いたい人向けです。",
        "home_label": "ホーム",
        "docs_label": "ドキュメント",
        "faq_label": "FAQ",
        "github_label": "GitHub",
        "languages_label": "言語",
        "read_more": "詳しく読む",
        "items": [
            faq_item("eMule をインターフェイスや VPN に bind するには?", "eMuleBB は P2P トラフィックを指定インターフェイスまたはローカルアドレスに bind でき、対象がない場合は起動を止められます。VPN kill switch、firewall、WebServer/REST bind は別管理です。", "ネットワークガイド", FAQ_LINKS["network"]),
            faq_item("eMule でライブラリを共有するには?", "eMuleBB は Shared Files モデルを保ちます。整理した root を追加し、Temp は共有せず、安定したパスを使い、hashing 完了を待ちます。", "共有ガイド", FAQ_LINKS["sharing"]),
            faq_item("eMule の upload slots を制限するには?", "eMuleBB は有限の upload slot 目標、弱い slot の再利用、実用的な診断を追加し、高速回線をキュー崩壊なしに活かします。", "ダウンロードと検索ガイド", FAQ_LINKS["downloads"]),
            faq_item("eMuleBB は eMule のプロトコル fork ですか?", "いいえ。eMuleBB は eD2K と Kad の stock 互換動作を保ち、その周囲でローカル制限、自動化、診断、リリース規律を改善します。", "製品ガイド", FAQ_LINKS["product"]),
            faq_item("eMuleBB Rust はどこでダウンロードできますか？", FAQ_TESTING_ANSWERS["ja"], "eMuleBB Rust releases", RUST_RELEASES_URL),
            faq_item("eMule WebServer や REST を安全に保つには?", "eMuleBB は WebServer と REST を信頼済み controller 向けの surface として扱います。必要な時だけ有効化し、明示的に bind し、API key を使い、広い公開は避けます。", "Controllers and REST guide", FAQ_LINKS["controllers"]),
            faq_item("eMule で Kad とサーバーを使うには?", "eMuleBB は server、global search、Kad の流れを保ちます。信頼できる server list から始め、Kad を慎重に bootstrap し、Low ID や Kad firewalled を先に診断します。", "ネットワークガイド", FAQ_LINKS["network"]),
            faq_item("eMule の大きな共有ライブラリを扱うには?", "eMuleBB は大きなライブラリ向けです。root を段階的に追加し、long paths 対応 Windows を使い、share-ignore を確認し、startup cache が落ち着くのを待ちます。", "共有ガイド", FAQ_LINKS["sharing"]),
            faq_item("外部ツールで eMule を自動化できますか?", "はい。eMuleBB は信頼済みローカル controller 向けに認証付き JSON REST API を提供し、転送と共有の native semantics は desktop app に残します。", "Controllers and REST guide", FAQ_LINKS["controllers"]),
        ],
    },
    "pt_pt": {
        "title": "Perguntas frequentes | eMuleBB Rust",
        "meta_description": "Saiba onde descarregar o eMuleBB Rust, como partilhar grandes coleções de ficheiros, usar o Kad e configurar a ligação à rede.",
        "og_title": "FAQ | eMule broadband edition",
        "og_description": "Respostas rápidas do eMuleBB para utilizadores eMule.",
        "nav_label": "Navegação das FAQ",
        "eyebrow": "FAQ",
        "h1": "Perguntas comuns sobre eMule, respondidas para o eMuleBB",
        "lead": "Respostas curtas para quem quer o fluxo clássico do eMule com melhor controlo de banda larga, rede mais segura e provas de release mais claras.",
        "home_label": "Início",
        "docs_label": "Documentação",
        "faq_label": "FAQ",
        "github_label": "GitHub",
        "languages_label": "Idiomas",
        "read_more": "Saber mais",
        "items": [
            faq_item("Como ligo o eMule a uma interface ou VPN?", "O eMuleBB pode vincular o tráfego P2P a uma interface ou endereço local e bloquear o arranque se o destino faltar. Mantenha o kill switch da VPN, a firewall e o bind do WebServer/REST separados.", "Guia de rede", FAQ_LINKS["network"]),
            faq_item("Como partilho a minha biblioteca no eMule?", "O eMuleBB mantém o modelo Shared Files: adicione raízes selecionadas, mantenha a Temp fora das partilhas, use caminhos estáveis e deixe o hashing terminar antes de crescer.", "Guia de partilha", FAQ_LINKS["sharing"]),
            faq_item("Como limito os slots de upload no eMule?", "O eMuleBB acrescenta um alvo finito de slots de upload em banda larga, reciclagem de slots fracos e diagnósticos práticos para que ligações rápidas continuem úteis sem inundar a fila.", "Guia de transferências e pesquisa", FAQ_LINKS["downloads"]),
            faq_item("O eMuleBB é um fork de protocolo do eMule?", "Não. O eMuleBB mantém o comportamento eD2K e Kad compatível com o stock por omissão e melhora os limites locais, a automação, os diagnósticos e a disciplina de release à sua volta.", "Guia do produto", FAQ_LINKS["product"]),
            faq_item("Onde posso transferir o eMuleBB Rust?", FAQ_TESTING_ANSWERS["pt_pt"], "eMuleBB Rust releases", RUST_RELEASES_URL),
            faq_item("Como mantenho o WebServer ou o REST do eMule seguros?", "O eMuleBB trata o WebServer e o REST como superfícies para controladores de confiança. Ative-os apenas quando necessário, faça bind deliberadamente, use uma API key e evite exposição ampla.", "Guia de controladores e REST", FAQ_LINKS["controllers"]),
            faq_item("Como uso o eMule com Kad e servidores?", "O eMuleBB mantém os fluxos clássicos de servidor, pesquisa global e Kad. Comece com listas de servidores de confiança, faça bootstrap do Kad deliberadamente e diagnostique Low ID ou Kad com firewall antes de mudar muitas opções.", "Guia de rede", FAQ_LINKS["network"]),
            faq_item("Como lido com grandes bibliotecas partilhadas no eMule?", "O eMuleBB foi feito para grandes bibliotecas: adicione raízes gradualmente, use Windows com long paths, reveja as regras de share-ignore e deixe a cache de arranque assentar.", "Guia de partilha", FAQ_LINKS["sharing"]),
            faq_item("Posso automatizar o eMule com ferramentas externas?", "Sim. O eMuleBB expõe uma REST API JSON autenticada para controladores locais de confiança, mantendo a semântica nativa de transferências e partilha na aplicação de ambiente de trabalho.", "Guia de controladores e REST", FAQ_LINKS["controllers"]),
        ],
    },
    "tr": {
        "title": "Sık sorulan sorular | eMuleBB Rust",
        "meta_description": "eMuleBB Rust’ı nereden indireceğinizi, büyük dosya koleksiyonlarını nasıl paylaşacağınızı ve Kad ile ağ ayarlarını nasıl yapacağınızı öğrenin.",
        "og_title": "FAQ | eMule broadband edition",
        "og_description": "eMule kullanıcıları için hızlı eMuleBB yanıtları.",
        "nav_label": "SSS gezinmesi",
        "eyebrow": "SSS",
        "h1": "eMuleBB için yanıtlanan yaygın eMule soruları",
        "lead": "Klasik eMule iş akışını daha iyi geniş bant denetimi, daha güvenli ağ ve daha net sürüm kanıtıyla isteyen kullanıcılara kısa yanıtlar.",
        "home_label": "Ana sayfa",
        "docs_label": "Dokümanlar",
        "faq_label": "SSS",
        "github_label": "GitHub",
        "languages_label": "Diller",
        "read_more": "Daha fazla oku",
        "items": [
            faq_item("eMule'yi bir arabirime veya VPN'e nasıl bind ederim?", "eMuleBB, P2P trafiğini adlandırılmış bir arabirime veya yerel adrese bind edebilir ve hedef yoksa başlatmayı engelleyebilir. VPN kill switch'inizi, güvenlik duvarınızı ve WebServer/REST bind politikanızı ayrı tutun.", "Ağ kılavuzu", FAQ_LINKS["network"]),
            faq_item("eMule'de kütüphanemi nasıl paylaşırım?", "eMuleBB tanıdık Shared Files modelini korur: özenle seçilmiş kökler ekleyin, Temp'i paylaşımların dışında tutun, kararlı yollar kullanın ve büyütmeden önce hashing'in bitmesini bekleyin.", "Paylaşım kılavuzu", FAQ_LINKS["sharing"]),
            faq_item("eMule'de yükleme yuvalarını nasıl sınırlandırırım?", "eMuleBB, sınırlı bir geniş bant yükleme yuvası hedefi, zayıf yuva geri dönüşümü ve pratik tanılama ekler; böylece hızlı hatlar kuyruğu boğmadan yararlı kalır.", "İndirme ve arama kılavuzu", FAQ_LINKS["downloads"]),
            faq_item("eMuleBB, eMule'nin bir protokol fork'u mu?", "Hayır. eMuleBB stok uyumlu eD2K ve Kad davranışını varsayılan olarak korur, ardından çevresindeki yerel sınırları, otomasyonu, tanılamayı ve sürüm disiplinini geliştirir.", "Ürün kılavuzu", FAQ_LINKS["product"]),
            faq_item("eMuleBB Rust’ı nereden indirebilirim?", FAQ_TESTING_ANSWERS["tr"], "eMuleBB Rust releases", RUST_RELEASES_URL),
            faq_item("eMule WebServer veya REST'i nasıl güvende tutarım?", "eMuleBB, WebServer ve REST'i güvenilir denetleyici yüzeyleri olarak ele alır. Yalnızca gerektiğinde etkinleştirin, bilinçli bind yapın, bir API key kullanın ve geniş erişimden kaçının.", "Denetleyiciler ve REST kılavuzu", FAQ_LINKS["controllers"]),
            faq_item("eMule'yi Kad ve sunucularla nasıl kullanırım?", "eMuleBB klasik sunucu, küresel ve Kad arama iş akışlarını korur. Güvenilir sunucu listeleriyle başlayın, Kad'ı bilinçli olarak bootstrap edin ve çok ayar değiştirmeden önce Low ID veya güvenlik duvarı arkasındaki Kad'ı teşhis edin.", "Ağ kılavuzu", FAQ_LINKS["network"]),
            faq_item("eMule'de büyük paylaşılan kütüphaneleri nasıl yönetirim?", "eMuleBB büyük kütüphaneler için yapılmıştır: kökleri kademeli ekleyin, uzun yol destekli Windows kurulumları kullanın, share-ignore kurallarını gözden geçirin ve başlangıç önbelleğinin yerleşmesini bekleyin.", "Paylaşım kılavuzu", FAQ_LINKS["sharing"]),
            faq_item("eMule'yi harici araçlarla otomatikleştirebilir miyim?", "Evet. eMuleBB, güvenilir yerel denetleyiciler için kimliği doğrulanmış bir JSON REST API sunarken aktarım ve paylaşımın yerel semantiğini masaüstü uygulamasında tutar.", "Denetleyiciler ve REST kılavuzu", FAQ_LINKS["controllers"]),
        ],
    },
    "ko": {
        "title": "자주 묻는 질문 | eMuleBB Rust",
        "meta_description": "eMuleBB Rust 다운로드부터 대규모 파일 공유, Kad 사용법, 네트워크와 REST API 설정까지 자주 묻는 질문을 확인하세요.",
        "og_title": "FAQ | eMule broadband edition",
        "og_description": "eMule 사용자를 위한 빠른 eMuleBB 답변.",
        "nav_label": "FAQ 내비게이션",
        "eyebrow": "FAQ",
        "h1": "eMuleBB를 위해 답한 일반적인 eMule 질문",
        "lead": "더 나은 광대역 제어, 더 안전한 네트워킹, 더 명확한 릴리스 증거와 함께 클래식한 eMule 워크플로를 원하는 사용자를 위한 짧은 답변.",
        "home_label": "홈",
        "docs_label": "문서",
        "faq_label": "FAQ",
        "github_label": "GitHub",
        "languages_label": "언어",
        "read_more": "더 읽기",
        "items": [
            faq_item("eMule을 인터페이스나 VPN에 어떻게 bind하나요?", "eMuleBB는 P2P 트래픽을 지정된 인터페이스나 로컬 주소에 bind할 수 있고, 대상이 없으면 시작을 막을 수 있습니다. VPN 킬 스위치, 방화벽, WebServer/REST bind 정책은 따로 유지하세요.", "네트워크 가이드", FAQ_LINKS["network"]),
            faq_item("eMule에서 라이브러리를 어떻게 공유하나요?", "eMuleBB는 익숙한 Shared Files 모델을 유지합니다. 정리된 루트를 추가하고, Temp는 공유에서 빼고, 안정적인 경로를 사용하며, 규모를 키우기 전에 hashing이 끝나게 두세요.", "공유 가이드", FAQ_LINKS["sharing"]),
            faq_item("eMule에서 업로드 슬롯을 어떻게 제한하나요?", "eMuleBB는 한정된 광대역 업로드 슬롯 목표, 약한 슬롯 재활용, 실용적인 진단을 추가하여 빠른 회선이 큐를 넘치게 하지 않으면서 유용하게 유지되도록 합니다.", "다운로드 및 검색 가이드", FAQ_LINKS["downloads"]),
            faq_item("eMuleBB는 eMule의 프로토콜 포크인가요?", "아니요. eMuleBB는 스톡 호환 eD2K 및 Kad 동작을 기본으로 유지하고, 그 주위에서 로컬 한계, 자동화, 진단, 릴리스 규율을 개선합니다.", "제품 가이드", FAQ_LINKS["product"]),
            faq_item("eMuleBB Rust는 어디에서 다운로드할 수 있나요?", FAQ_TESTING_ANSWERS["ko"], "eMuleBB Rust releases", RUST_RELEASES_URL),
            faq_item("eMule WebServer나 REST를 어떻게 안전하게 유지하나요?", "eMuleBB는 WebServer와 REST를 신뢰된 컨트롤러 표면으로 다룹니다. 필요할 때만 활성화하고, 의도적으로 bind하고, API key를 사용하며, 광범위한 노출을 피하세요.", "컨트롤러 및 REST 가이드", FAQ_LINKS["controllers"]),
            faq_item("eMule을 Kad 및 서버와 함께 어떻게 사용하나요?", "eMuleBB는 클래식한 서버, 글로벌, Kad 검색 워크플로를 유지합니다. 신뢰할 수 있는 서버 목록으로 시작하고, Kad를 의도적으로 bootstrap하며, 많은 설정을 바꾸기 전에 Low ID나 방화벽 뒤의 Kad를 진단하세요.", "네트워크 가이드", FAQ_LINKS["network"]),
            faq_item("eMule에서 큰 공유 라이브러리를 어떻게 다루나요?", "eMuleBB는 큰 라이브러리를 위해 만들어졌습니다. 루트를 점진적으로 추가하고, 긴 경로를 지원하는 Windows 설정을 사용하고, share-ignore 규칙을 검토하며, 시작 캐시 작업이 안정되게 두세요.", "공유 가이드", FAQ_LINKS["sharing"]),
            faq_item("외부 도구로 eMule을 자동화할 수 있나요?", "네. eMuleBB는 신뢰된 로컬 컨트롤러를 위한 인증된 JSON REST API를 제공하면서 전송과 공유의 네이티브 시맨틱을 데스크톱 앱에 유지합니다.", "컨트롤러 및 REST 가이드", FAQ_LINKS["controllers"]),
        ],
    },
    "ar_ae": {
        "title": "الأسئلة الشائعة | eMuleBB Rust",
        "meta_description": "إجابات عن تنزيل eMuleBB Rust وإعداد مشاركة الملفات، وربط الاتصال بواجهة شبكة، واستخدام Kad وواجهة REST.",
        "og_title": "FAQ | eMule broadband edition",
        "og_description": "إجابات eMuleBB سريعة لمستخدمي eMule.",
        "nav_label": "تنقل الأسئلة الشائعة",
        "eyebrow": "الأسئلة الشائعة",
        "h1": "أسئلة eMule الشائعة، مُجابة لأجل eMuleBB",
        "lead": "إجابات قصيرة لمن يريد سير عمل eMule الكلاسيكي مع تحكم أفضل في النطاق العريض وشبكة أكثر أمانًا وأدلة إصدار أوضح.",
        "home_label": "الرئيسية",
        "docs_label": "الوثائق",
        "faq_label": "الأسئلة الشائعة",
        "github_label": "GitHub",
        "languages_label": "اللغات",
        "read_more": "اقرأ المزيد",
        "items": [
            faq_item("كيف أربط eMule بواجهة أو VPN؟", "يستطيع eMuleBB ربط حركة P2P بواجهة مُسمّاة أو عنوان محلي، ويمكنه منع بدء التشغيل عند غياب الهدف. أبقِ مفتاح إيقاف VPN وجدار الحماية وسياسة ربط WebServer/REST منفصلة.", "دليل الشبكة", FAQ_LINKS["network"]),
            faq_item("كيف أشارك مكتبتي في eMule؟", "يحافظ eMuleBB على نموذج Shared Files المألوف: أضف جذورًا منسّقة، وأبقِ Temp خارج المشاركات، واستخدم مسارات ثابتة، ودع الـ hashing ينتهي قبل التوسّع.", "دليل المشاركة", FAQ_LINKS["sharing"]),
            faq_item("كيف أحدّ من خانات الرفع في eMule؟", "يضيف eMuleBB هدفًا محدودًا لخانات الرفع عريض النطاق، وإعادة تدوير الخانات الضعيفة، وتشخيصًا عمليًا حتى تبقى الخطوط السريعة مفيدة دون إغراق الطابور.", "دليل التنزيل والبحث", FAQ_LINKS["downloads"]),
            faq_item("هل eMuleBB تفرّع بروتوكول من eMule؟", "لا. يحافظ eMuleBB على سلوك eD2K وKad المتوافق مع الأصل افتراضيًا، ثم يحسّن الحدود المحلية والأتمتة والتشخيص وانضباط الإصدار حوله.", "دليل المنتج", FAQ_LINKS["product"]),
            faq_item("أين يمكنني تنزيل eMuleBB Rust؟", FAQ_TESTING_ANSWERS["ar_ae"], "eMuleBB Rust releases", RUST_RELEASES_URL),
            faq_item("كيف أبقي WebServer أو REST في eMule آمنًا؟", "يتعامل eMuleBB مع WebServer وREST كأسطح لمتحكمات موثوقة. فعّلها عند الحاجة فقط، واربط عن قصد، واستخدم مفتاح API، وتجنّب الكشف الواسع.", "دليل المتحكمات وREST", FAQ_LINKS["controllers"]),
            faq_item("كيف أستخدم eMule مع Kad والخوادم؟", "يحافظ eMuleBB على سير عمل البحث عبر الخادم والبحث العام وKad. ابدأ بقوائم خوادم موثوقة، وقم بـ bootstrap لـ Kad عن قصد، وشخّص Low ID أو Kad خلف جدار الحماية قبل تغيير إعدادات كثيرة.", "دليل الشبكة", FAQ_LINKS["network"]),
            faq_item("كيف أتعامل مع المكتبات المشتركة الكبيرة في eMule؟", "صُمِّم eMuleBB للمكتبات الكبيرة: أضف الجذور تدريجيًا، واستخدم إعدادات Windows داعمة للمسارات الطويلة، وراجع قواعد share-ignore، ودع عمل ذاكرة بدء التشغيل يستقر.", "دليل المشاركة", FAQ_LINKS["sharing"]),
            faq_item("هل يمكنني أتمتة eMule بأدوات خارجية؟", "نعم. يعرض eMuleBB واجهة JSON REST API مصادَقًا عليها للمتحكمات المحلية الموثوقة مع إبقاء دلالات النقل والمشاركة الأصلية في تطبيق سطح المكتب.", "دليل المتحكمات وREST", FAQ_LINKS["controllers"]),
        ],
    },
}


def load_localized_copy(root: Path) -> dict[str, dict[str, Any]]:
    """Load fully curated localized page copy from structured JSON."""

    path = root / LOCALIZED_COPY_FILE
    return json.loads(path.read_text(encoding="utf-8"))


def load_public_presence_contract(path: Path) -> dict[str, Any]:
    """Load the validated public-presence contract needed by the site renderer."""

    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        raise ValueError(f"unsupported public-presence contract: {path}")
    for key in ("release_channels", "repositories", "compatibility_references"):
        records = payload.get(key)
        if not isinstance(records, list) or not records or not all(isinstance(record, dict) for record in records):
            raise ValueError(f"public-presence contract field {key!r} must be a non-empty object array")
    if not isinstance(payload.get("installer"), dict) or not isinstance(payload.get("historical_bundle_note"), str):
        raise ValueError("public-presence contract must define installer and historical_bundle_note")
    return payload


def rust_product(contract: dict[str, Any]) -> dict[str, str]:
    """Return the Rust product record, with a schema-v1 transition fallback."""

    required = (
        "key",
        "repository_key",
        "display_name",
        "lifecycle_label",
        "published_version",
        "development_target",
        "development_eta",
        "testing_summary",
        "nightly_url",
        "release_url",
        "docs_url",
        "issues_url",
    )
    products = contract.get("products")
    if products is not None:
        if not isinstance(products, list) or not products or not all(
            isinstance(record, dict) for record in products
        ):
            raise ValueError("public-presence contract field 'products' must be a non-empty object array")
        product = next(
            (record for record in products if record.get("key") == "emulebb-rust"),
            None,
        )
        if product is None:
            raise ValueError("public-presence contract must define the emulebb-rust product")
        missing = [key for key in required if not isinstance(product.get(key), str) or not product[key].strip()]
        if missing:
            raise ValueError(f"emulebb-rust product is missing required fields: {', '.join(missing)}")
        return product

    channel = next(
        channel for channel in contract["release_channels"] if channel["key"] == "rust-nightly"
    )
    return {
        "key": "emulebb-rust",
        "repository_key": "emulebb-rust",
        "display_name": "eMuleBB Rust",
        "lifecycle_label": "Active beta",
        "published_version": "0.1.0-beta.2",
        "development_target": "Beta 3",
        "development_eta": "Beta 3 is expected after a few more weeks of implementation and stabilization.",
        "testing_summary": "Repeatedly tested on live eD2K/Kad networks.",
        "nightly_url": channel["download_url"],
        "release_url": RUST_RELEASES_URL,
        "docs_url": f"{DOCS_SITE_URL}/products/emulebb-rust/",
        "issues_url": f"{RUST_REPOSITORY_URL}/issues",
    }


def public_repository_links(contract: dict[str, Any]) -> list[dict[str, str]]:
    """Return current repository and compatibility cards from the shared contract."""

    records = [*contract["repositories"], *contract["compatibility_references"]]
    return [
        {"href": record["url"], "title": record["name"], "text": record["role"]}
        for record in records
    ]


def make_evergreen_locale_content(record: dict[str, Any]) -> dict[str, Any]:
    """Build one focused translated homepage without release-cycle copy."""

    summary = record["summary"]
    return {
        "title": record["title"],
        "meta_description": record.get("description", summary),
        "og_title": record["title"],
        "og_description": record.get("description", summary),
        "structured_description": summary,
        "nav_label": record["nav_label"],
        "project_links_label": record["product_summary_label"],
        "product_summary_label": record["product_summary_label"],
        "footer_links_label": record["footer_links_label"],
        "nav": [{"label": label} for label in record["nav"]],
        "intro": summary,
        "platform_links": record.get("platform_links"),
        "why": {
            **s(record["nav"][0], "eMuleBB", summary),
            "cards": [c("eD2K · Kad", "eMuleBB", summary)],
        },
    }


def apply_localized_copy(root: Path) -> None:
    """Merge frozen evergreen locale records into the render tables."""

    for key, record in load_localized_copy(root).items():
        CONTENT[key] = make_evergreen_locale_content(record)
        DOC_SECTION_COPY[key] = tuple(record["doc_section"])
        MENU_COPY[key] = record["menu"]
        LANGUAGE_LINK_COPY[key] = record["language_link"]


def load_stock_locale_text(root: Path) -> dict[str, dict[str, Any]]:
    """Load stock-language page copy from structured JSON."""

    path = root / STOCK_LOCALE_TEXT_FILE
    return json.loads(path.read_text(encoding="utf-8"))


def make_stock_locale_content(t: dict[str, Any]) -> dict[str, Any]:
    """Build minimal evergreen homepage copy from one stock-language record."""

    record = {
        "title": t["title"],
        "summary": t["intro"],
        "nav_label": t["open"],
        "product_summary_label": "eMuleBB",
        "footer_links_label": t["lang"],
        "nav": [t["nav"][0], t["nav"][1], t["nav"][2], t["nav"][3], t["nav"][5], t["nav"][6]],
        "doc_section": [t["nav"][3], t["docs"]],
    }
    return make_evergreen_locale_content(record)


def ensure_stock_locale_content(root: Path) -> None:
    """Merge JSON-backed stock-language content into the render tables."""

    apply_localized_copy(root)
    stock_text = load_stock_locale_text(root)
    page_keys = {page.key for page in PAGES}
    missing = (page_keys - set(CONTENT)) - set(stock_text)
    extra = set(stock_text) - page_keys
    if missing or extra:
        raise SystemExit(f"stock locale JSON mismatch; missing={sorted(missing)}, extra={sorted(extra)}")

    for key, text in stock_text.items():
        CONTENT[key] = make_stock_locale_content(text)
        DOC_SECTION_COPY[key] = (text["nav"][3], text["docs"])
        MENU_COPY[key] = {"label": text["menu"], "open_label": text["open"], "close_label": text["close"]}
        LANGUAGE_LINK_COPY[key] = text["lang"]


def apply_faq_product_copy() -> None:
    """Normalize current product-lane metadata across localized FAQ copy."""

    for faq in FAQ_CONTENT.values():
        faq["og_title"] = faq["title"]
        faq["og_description"] = faq["meta_description"]


def prepare_english_faq(routes: dict[str, Any], summary: str, *, stable: bool) -> None:
    """Refresh canonical adoption answers while preserving every translated value."""
    user, develop = routes["use"], routes["develop"]
    FAQ_CONTENT["en"].update({
        "title": "eMuleBB Rust FAQ | Downloads, setup and updates",
        "og_title": "eMuleBB Rust FAQ",
        "meta_description": (
            "Set up the eMuleBB Rust daemon for eD2K and Kad. Choose a package, open the browser console "
            "and configure unattended downloads and sharing."
        ),
        "og_description": "Practical answers for using and developing with the eMuleBB Rust client.",
        "h1": "Using eMuleBB Rust",
        "lead": (
            "Set up the eMule daemon for unattended eD2K and Kad transfers. "
            "A daemon, sometimes misspelled “demon”, is a program that runs in the background."
        ),
        "items": [
            faq_item(
                "What is eMuleBB Rust?",
                f"The universal eMule daemon. {summary}",
                "First-launch guide", user["url"],
            ),
            faq_item(
                "Which package should I download?",
                ("Choose the Stable release for everyday use. "
                 if stable else "Choose a release for Windows, Linux, macOS, Android or Linux containers. ")
                + "Match the package name to your operating system and CPU. "
                "For Android 9 and later, choose the signed -android-universal.apk for ARM64, ARMv7 or x86_64. "
                "Start its foreground service manually.",
                "Download eMuleBB Rust", DOWNLOADS_PAGE.url,
            ),
            faq_item(
                "How do I open the browser console?",
                "On Android, start the daemon in the app, then use Copy API key and Open WebUI. "
                "For a direct launch, open http://127.0.0.1:20017/ on the daemon host and use rest.api_key from emulebb-rust-settings.toml. "
                "Keep the packaged WebUI files together and follow the guide for the writable profile path and key setup.",
                "Package and startup notes", user["downloads_url"],
            ),
            faq_item("How do networking and interface settings work?", "Review server/Kad status, the chosen P2P interface and TCP/UDP reachability. REST control and P2P routing are separate; a loopback console does not imply offline networking or guarantee VPN safety.", "Network setup", user["url"]),
            faq_item("How do I share files?", "Add deliberately chosen folder roots, review ignore patterns, and let recursive scanning and hashing finish. Sharing is managed as monitored folder trees. Add roots gradually rather than exposing an entire home directory.", "Sharing workflow", user["url"]),
            faq_item("Can I automate the client?", "Yes. Authenticated /api/v1 requests use the X-API-Key header and the documented REST contract. Use the API consumer guide for requests and error handling. The persistent eD2K/Kad indexer and Arr adapters are later roadmap phases.", "REST API guide", develop["api_url"]),
            faq_item(
                "What should I preserve before an update?",
                "Stop the daemon and back up your profile, downloads and current executable. "
                "A supported update keeps saved settings and backs up the database and any existing "
                "bootstrap TOML before a required migration. To go back, restore the matching backup "
                "and executable manually. Android restricts access to the app’s private files.",
                "Update and recovery instructions", f"{FIRST_LAUNCH_URL}#shutdown-updates-and-rollback",
            ),
            faq_item("How do I check a download?", "Compare the package's SHA-256 checksum with the checksum published for that release. GitHub Actions builds and tests the release packages.", "Build and test runs", f"{RUST_REPOSITORY_URL}/actions"),
            faq_item("How can I contribute or get help?", "Use the repository that owns the affected code when reporting a reproducible problem. Contributors can start with the supported workspace, focused tests, API tools or documentation. Review private diagnostic bundles before sharing any evidence.", "Contributor and support guide", develop["url"]),
        ],
    })


def platform_catalog(root: Path) -> dict[str, Any]:
    """Load the English platform guides in navigation and sitemap order."""
    return json.loads((root / "content" / "platforms.json").read_text(encoding="utf-8"))


def platform_pages(catalog: dict[str, Any]) -> tuple[PageSpec, ...]:
    """Map platform slugs to their public routes."""
    return tuple(PageSpec(slug, "en", "en", slug, "0.9", item["heading"])
                 for slug, item in catalog.items())


def prepare_focused_content(root: Path, contract: dict[str, Any]) -> None:
    """Build the four-block homepage content for every supported locale."""

    ensure_stock_locale_content(root)
    apply_faq_product_copy()
    product = rust_product(contract)
    channels = {channel["key"]: channel for channel in contract["release_channels"]}
    rust_channel = channels["rust-nightly"]
    stable_channel = channels.get("rust-stable")
    repositories = {repository["key"]: repository for repository in contract["repositories"]}
    routes = contract.get("reader_routes") or {
        "use": {"label": "Use eMuleBB Rust", "url": product["docs_url"], "downloads_url": RUST_RELEASES_URL},
        "develop": {"label": "Develop with eMuleBB Rust", "url": rust_channel["contributing_url"],
                    "api_url": product["docs_url"] + "api/"},
    }
    download_hub = routes["use"].get("download_hub_url", DOWNLOADS_PAGE.url)
    discover = routes.get("discover") or {
        "label": "Compare clients",
        "url": f"{DOCS_SITE_URL}/reference/ED2K-PROJECT-INVENTORY/",
    }
    prepare_english_faq(routes, contract["organization"]["summary"], stable=stable_channel is not None)
    platforms = platform_catalog(root)
    localized = json.loads((root / "content" / "daemon-locales.json").read_text(encoding="utf-8"))
    if set(localized) != {page.key for page in PAGES if page.key != "en"}:
        raise ValueError("Daemon copy must cover every existing non-English homepage")
    for locale, copy in localized.items():
        for field in ("overview", "operation", "getting_started"):
            paragraph = copy.get(field)
            if not isinstance(paragraph, str) or not paragraph.strip():
                raise ValueError(f"Daemon copy for {locale!r} needs a non-empty {field!r} paragraph")

    for page in PAGES:
        content = CONTENT[page.key]
        content["menu"] = MENU_COPY[page.key]
        content["languages_link_label"] = LANGUAGE_LINK_COPY[page.key]
        content["product_docs_url"] = product["docs_url"]
        faq_href = FAQ_PAGE_BY_KEY.get(page.key, ENGLISH_FAQ_PAGE).url

        if page.key == "en":
            content.update(
                {
                    "title": "eMuleBB Rust — The universal eMule daemon for Android, Windows and Linux",
                    "meta_description": (
                        "Run the eMuleBB Rust daemon on Android, Windows, Linux or macOS. Share large libraries over "
                        "eD2K and Kad and manage unattended downloads from a browser."
                    ),
                    "og_title": "eMuleBB Rust | The universal eMule daemon",
                    "og_description": contract["organization"]["summary"],
                    "structured_description": contract["organization"]["summary"],
                    "software_version": product["published_version"] if stable_channel else None,
                    "nav": [
                        {"href": download_hub, "label": "Downloads"},
                        {"href": routes["use"]["url"], "label": "Get started"},
                        {"href": discover["url"], "label": discover["label"]},
                        {"id": "proof", "label": "Capabilities"},
                        {"id": "repos", "label": "Repositories"},
                        {"href": faq_href, "label": "FAQ"},
                    ],
                    "hero": {
                        "eyebrow": "eMuleBB Rust",
                        "h1": "The universal eMule daemon",
                        "lead": (
                            "eMuleBB Rust is a headless eD2K and Kad client for unattended downloads and long-running sharing. "
                            "Keep a large file library on a supported Android device, Raspberry Pi, NAS, or Linux on IBM Z. "
                            "Use your browser to find files and manage transfers while the daemon runs in the background."
                        ),
                        "install": "Download",
                        "primary_href": download_hub,
                        "source": "Get started",
                        "secondary_href": routes["use"]["url"],
                        "panel_kicker": "Downloads",
                        "panel_h2": "Packages for your system",
                        "panel_p": (f'{stable_channel["description"]} Choose a dated Nightly to test upcoming changes.'
                                    if stable_channel else rust_channel["description"]),
                        "signals": [
                            "Signed APK for Android 9 and later",
                            "Windows, Linux and macOS packages",
                            "SHA-256 checksums and provenance",
                        ],
                    },
                    "proof": {
                        **s("What eMuleBB Rust does", "Search, download and keep sharing",
                            "Headless means the daemon runs without a desktop window. Downloads and shared folders stay "
                            "on the device running it. Open the embedded WebUI from that device or another browser on "
                            "the same network, or automate the same work with the authenticated REST API."),
                        "cards": [
                            c(
                                "Browser control",
                                "Search and manage transfers",
                                "Use the embedded browser operations console to search eD2K and Kad, add downloads and monitor uploads.",
                            ),
                            c(
                                "Automation",
                                "Work against a documented REST API",
                                "Use authenticated requests, explicit responses and documented errors to connect your own scripts and tools.",
                            ),
                            c(
                                "Sharing and seeding",
                                "Keep your library available",
                                "Keep completed files available to peers. The daemon bounds concurrent file work and lets the WebUI page through large lists while files hash and transfers continue.",
                            ),
                            c(
                                "Large libraries",
                                "Stress-tested with 50,000 and 100,000 shared files",
                                "Linux tests exercised hashing, verified transfers, Kad activity, and restart recovery. "
                                "The 50,000-file run used one CPU and 512 MiB with no swap. The 100,000-file run used 1 GiB.",
                            ),
                            c(
                                "Release engineering",
                                "Check exactly what you install",
                                '<a href="https://github.com/emulebb/emulebb-rust/actions">GitHub Actions</a> runs CI, builds '
                                "and tests packages before publication. Releases provide SHA-256 "
                                "checksums and software bills of materials (SBOMs) for the artifacts that publish them.",
                            ),
                            c(
                                "Maintenance",
                                "Keep dependencies visible",
                                '<a href="https://github.com/emulebb/emulebb-rust/blob/main/.github/dependabot.yml">Dependabot</a> '
                                "opens dependency update pull requests. GitHub CI and CodeQL help review "
                                "changes. The same daemon and WebUI ship across platforms.",
                            ),
                        ],
                    },
                    "docs": {
                        **s("Downloads and setup", "Download eMuleBB Rust for your platform",
                            "Choose the device that will run the daemon, then pick the package for its operating system "
                            "and CPU. GitHub Releases lists the available packages and SHA-256 checksums."),
                        "download": {"href": download_hub, "label": "See all downloads"},
                        "platform_groups": [
                            {
                                "title": title,
                                "platforms": [
                                    {"href": f"{SITE_BASE_URL}/{slug}/",
                                     "title": item["download_label"], "text": item["download_detail"]}
                                    for slug, item in platforms.items() if item["download_group"] == group
                                ],
                            }
                            for group, title in (
                                ("mobile", "Phones and TV"),
                                ("desktop", "Desktop and Linux"),
                                ("servers", "Servers, NAS and routers"),
                            )
                        ],
                        "links": [
                            {
                                "href": routes["use"]["downloads_url"],
                                "title": "Platform and installation guide",
                                "text": "Match package filenames to your device and find installation and update instructions.",
                            },
                            {
                                "href": discover["url"],
                                "title": discover["label"],
                                "text": "Browse eD2K and Kad clients, servers, controllers, and project history.",
                            },
                            {
                                "href": routes["use"]["url"],
                                "title": "Launch and use the daemon",
                                "text": "First launch, API-key login, networking, sharing and update precautions.",
                            },
                            {
                                "href": routes["develop"]["api_url"],
                                "title": "Make your first API request",
                                "text": "Authentication, canonical OpenAPI, responses and compatibility.",
                            },
                            {
                                "href": routes["develop"]["url"],
                                "title": "Contribute to eMuleBB Rust",
                                "text": "Repository roles, supported workspace commands, tests and review.",
                            },
                            {
                                "href": f'{product["docs_url"].rstrip("/")}/#roadmap',
                                "title": "Roadmap",
                                "text": "Follow Client qualification and the planned Indexer and Arr phases.",
                            },
                        ],
                    },
                    "repos": {
                        **s("Source and engineering", "Repositories"),
                        "links": [
                            {
                                "href": repositories[key]["url"],
                                "title": repositories[key]["name"],
                                "text": repositories[key]["role"],
                            }
                            for key in ("emulebb-rust", "emulebb-tooling", "emulebb-build", "emulebb-build-tests")
                        ],
                    },
                }
            )
            content["maintenance"] = {
                "href": f"{DOCS_SITE_URL}/history/MFC-ARCHIVE/",
                "label": "eMuleBB MFC Windows archive",
            }
            continue

        copy = localized[page.key]
        summary = copy["summary"]
        nav_labels = [item["label"] for item in content["nav"]]
        title = f'{copy["heading"]} | eMuleBB Rust'
        description = copy.get("description", f'{summary} {copy["usage"]}')
        content.update(title=title, meta_description=description, og_title=title,
                       og_description=description, structured_description=summary)
        content["nav"] = [
            {"href": RUST_RELEASES_URL, "label": "GitHub Releases", "class": "nav-download"},
            {"id": "proof", "label": nav_labels[1]},
            {"id": "docs", "label": nav_labels[3]},
            {"id": "repos", "label": nav_labels[-1]},
            {"href": faq_href, "label": "FAQ"},
        ]
        content["hero"] = {
            "eyebrow": "eMuleBB Rust",
            "h1": copy["heading"],
            "lead": summary,
            "detail": copy["overview"],
            "install": "GitHub Releases",
            "primary_href": RUST_RELEASES_URL,
            "source": nav_labels[3],
            "secondary_href": product["docs_url"],
            "panel_kicker": "eMuleBB Rust",
            "panel_h2": copy["platform_title"],
            "panel_p": copy["platforms"],
            "signals": [],
        }
        content["proof"] = {
            **s("", nav_labels[1], copy["usage"]),
            "detail": copy["operation"],
            "cards": [],
        }
        content["docs"] = {
            **s("", nav_labels[3], copy["setup"]),
            "detail": copy["getting_started"],
            "links": [
                {"href": ANDROID_PAGE.url, "title": "Android"},
                {"href": f"{SITE_BASE_URL}/windows-32-bit/", "title": "Windows 10 · x86"},
                {"href": RUST_RELEASES_URL, "title": "GitHub Releases"},
                {"href": routes["use"]["downloads_url"], "title": nav_labels[3]},
            ],
        }
        content["repos"] = {
            **s(nav_labels[-1], "eMuleBB"),
            "links": [
                {"href": RUST_REPOSITORY_URL, "title": "emulebb-rust", "text": "eD2K · Kad"},
                {"href": "https://github.com/emulebb", "title": "eMuleBB", "text": "GitHub"},
            ],
        }
        serialized = json.dumps(content, ensure_ascii=False)
        if LOCALIZED_DYNAMIC_RELEASE_PATTERN.search(serialized):
            raise SystemExit(f"localized homepage {page.key!r} contains release-cycle copy")


def to_namespace(value: Any) -> Any:
    """Recursively convert dictionaries so templates can use attribute access."""

    if isinstance(value, dict):
        return SimpleNamespace(**{key: to_namespace(item) for key, item in value.items()})
    if isinstance(value, list):
        return [to_namespace(item) for item in value]
    return value


def alternates() -> list[dict[str, str]]:
    """Return reciprocal hreflang alternates for generated pages."""

    result = [{"hreflang": page.hreflang, "url": page.url} for page in PAGES]
    result.append({"hreflang": "x-default", "url": f"{SITE_BASE_URL}/"})
    return result


def faq_alternates() -> list[dict[str, str]]:
    """Return reciprocal hreflang alternates for FAQ pages."""

    result = [{"hreflang": page.hreflang, "url": page.url} for page in FAQ_PAGES]
    result.append({"hreflang": "x-default", "url": ENGLISH_FAQ_PAGE.url})
    return result


def relative_prefix(page: PageSpec) -> str:
    """Return the relative prefix from a generated page to the site root."""

    if not page.directory:
        return ""
    return "../" * len(page.directory.split("/"))


def relative_page_href(source: PageSpec, target: PageSpec) -> str:
    """Return a relative URL from one generated page to another page."""

    source_directory = source.directory or "."
    target_directory = target.directory or "."
    relative = posixpath.relpath(target_directory, source_directory)
    return "./" if relative == "." else f"{relative}/"


def language_groups() -> list[dict[str, Any]]:
    """Return grouped language links for the selector page."""

    by_key = {page.key: page for page in PAGES}
    groups = []
    for label, keys in LANGUAGE_GROUPS:
        groups.append(
            {
                "label": label,
                "links": [
                    {
                        "href": relative_page_href(LANGUAGE_PAGE, by_key[key]),
                        "label": by_key[key].language_label,
                        "hreflang": by_key[key].hreflang,
                    }
                    for key in keys
                ],
            }
        )
    return groups


def environment(root: Path) -> Environment:
    """Create the Jinja2 environment for site rendering."""

    return Environment(
        loader=FileSystemLoader(root / "templates"),
        autoescape=select_autoescape(("html", "j2")),
        trim_blocks=False,
        lstrip_blocks=False,
    )


def render_rust_redirect() -> str:
    """Render the no-index compatibility redirect for the retired Rust URL."""

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta content="width=device-width, initial-scale=1" name="viewport"/>
<meta content="noindex,follow" name="robots"/>
<meta content="0; url=../" http-equiv="refresh"/>
<link href="{SITE_BASE_URL}/" rel="canonical"/>
<title>eMuleBB Rust moved</title>
</head>
<body>
<p>eMuleBB Rust is now presented on the <a href="../">eMuleBB homepage</a>.</p>
</body>
</html>
"""


def render_sitemap(platforms: tuple[PageSpec, ...]) -> str:
    """Render sitemap.xml from the canonical page table."""

    lines = ['<?xml version="1.0" encoding="UTF-8"?>']
    lines.append('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">')
    for page in (*PAGES, LANGUAGE_PAGE, DOWNLOADS_PAGE, *FAQ_PAGES, *platforms):
        lines.extend(
            [
                "  <url>",
                f"    <loc>{page.url}</loc>",
                "    <changefreq>weekly</changefreq>",
                f"    <priority>{page.priority}</priority>",
                "  </url>",
            ]
        )
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def published_package_groups(root: Path, version: str | None, guide_url: str) -> list[dict[str, Any]]:
    """Use only assets listed for the exact Stable release selected by the contract."""
    path = root / "content" / "stable-assets.json"
    if version is None or not path.is_file():
        return []
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    tag = f"rust-v{version}"
    if snapshot["tag"] != tag:
        return []
    assets = set(snapshot["assets"])
    prefix = f"emulebb-rust-v{version}-"
    download_base = f"{RUST_RELEASES_URL}/download/{tag}"

    def links(candidates: tuple[tuple[str, str], ...]) -> list[dict[str, str]]:
        result = []
        for label, suffix in candidates:
            # Alpine keys have stable filenames inside each versioned release.
            filename = suffix if suffix.startswith("emulebb-rust-") else prefix + suffix
            if filename in assets:
                result.append({"title": label, "href": f"{download_base}/{filename}"})
        return result

    return [
        {"title": group, "packages": [
            {"id": key, "title": title,
             "setup": f"{guide_url}#bsd-native-packages" if group == "BSD"
             else f"{SITE_BASE_URL}/{PACKAGE_SETUP_PAGES.get(key, key)}/",
             "assets": links(candidates)}
            for key, title, candidates in rows
        ]}
        for group, rows in PACKAGE_GROUPS
    ]


def render_outputs(root: Path, contract: dict[str, Any]) -> dict[Path, str]:
    """Render every generated file into an in-memory path map."""

    prepare_focused_content(root, contract)
    env = environment(root)
    home = env.get_template("home.html.j2")
    languages = env.get_template("languages.html.j2")
    faq = env.get_template("faq.html.j2")
    alt = alternates()
    faq_alt = faq_alternates()
    home_pages = {page.key: page for page in PAGES}
    branding = to_namespace(contract["branding"]) if contract.get("branding") else None
    outputs: dict[Path, str] = {}
    for page in PAGES:
        outputs[page.output_path] = home.render(
            site_base_url=SITE_BASE_URL,
            pico_cdn=PICO_CDN,
            ga_measurement_id=GA_MEASUREMENT_ID,
            page=page,
            content=to_namespace(CONTENT[page.key]),
            alternates=alt,
            language_href=relative_page_href(page, LANGUAGE_PAGE),
            brand=branding,
            asset_prefix=relative_prefix(page),
        )
    for page in FAQ_PAGES:
        content = dict(FAQ_CONTENT[page.key])
        content["menu"] = MENU_COPY.get(page.key, MENU_COPY["en"])
        home_page = home_pages[page.key]
        nav = [
            {"href": home_page.url, "label": content["home_label"]},
            {"href": RUST_RELEASES_URL, "label": "Rust releases"},
            {"href": page.url, "label": content["faq_label"]},
            {"href": DOCS_SITE_URL + "/", "label": content["docs_label"]},
            {"href": f"{SITE_BASE_URL}/languages/", "label": content["languages_label"]},
            {"href": "https://github.com/emulebb", "label": content["github_label"]},
        ]
        outputs[page.output_path] = faq.render(
            site_base_url=SITE_BASE_URL,
            pico_cdn=PICO_CDN,
            ga_measurement_id=GA_MEASUREMENT_ID,
            page=page,
            content=to_namespace(content),
            alternates=faq_alt,
            nav=to_namespace(nav),
            home_href=home_page.url,
            brand=branding,
            asset_prefix=relative_prefix(page),
        )
    outputs[RUST_REDIRECT_PATH] = render_rust_redirect()
    outputs[LANGUAGE_PAGE.output_path] = languages.render(
        site_base_url=SITE_BASE_URL,
        pico_cdn=PICO_CDN,
        ga_measurement_id=GA_MEASUREMENT_ID,
        page=LANGUAGE_PAGE,
        groups=language_groups(),
        brand=branding,
        asset_prefix=relative_prefix(LANGUAGE_PAGE),
    )
    catalog = platform_catalog(root)
    platform_routes = platform_pages(catalog)
    platform_nav = [
        {**item, "href": item.get("href") or f'{SITE_BASE_URL}/#{item["id"]}'}
        for item in CONTENT["en"]["nav"]
    ]
    channels = {channel["key"]: channel for channel in contract["release_channels"]}
    stable = channels.get("rust-stable")
    version = rust_product(contract)["published_version"] if stable else None
    if version is not None and not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Published Stable version must be a numbered release")
    downloads = {
        "title": "Downloads for Windows, Linux, macOS, Android and BSD",
        "description": "Download the Stable eMuleBB Rust daemon for Windows, Linux, macOS, Android, BSD, and NAS. Find setup guides and earlier Nightly builds.",
        "menu": MENU_COPY["en"],
        "nav_label": CONTENT["en"]["nav_label"],
        "nav": platform_nav,
        "release_url": (
            f'{stable["download_url"].rstrip("/")}/tag/rust-v{version}'
            if stable else channels["rust-nightly"]["download_url"]
        ),
        "version": version,
        "nightly_url": channels["rust-nightly"]["download_url"],
        "getting_started_url": CONTENT["en"]["hero"]["secondary_href"],
        "guide_url": contract.get("reader_routes", {}).get("use", {}).get(
            "downloads_url", f"{DOCS_SITE_URL}/products/emulebb-rust/reference/GUIDE-DOWNLOADS-PLATFORMS/"
        ),
    }
    downloads["package_groups"] = published_package_groups(root, version, downloads["guide_url"])
    outputs[DOWNLOADS_PAGE.output_path] = env.get_template("downloads.html.j2").render(
        site_base_url=SITE_BASE_URL, pico_cdn=PICO_CDN, ga_measurement_id=GA_MEASUREMENT_ID,
        page=DOWNLOADS_PAGE, content=to_namespace(downloads), brand=branding,
        asset_prefix=relative_prefix(DOWNLOADS_PAGE),
    )
    guide = env.get_template("platform.html.j2")
    for page in platform_routes:
        item = catalog[page.key]
        context = {
            **item,
            "menu": MENU_COPY["en"],
            "nav_label": CONTENT["en"]["nav_label"],
            "nav": platform_nav,
            "release_url": RUST_RELEASES_URL,
            "downloads_url": f"{DOWNLOADS_PAGE.url}#package-{PLATFORM_PACKAGE_SECTIONS.get(page.key, page.key)}"
            if downloads["package_groups"] else DOWNLOADS_PAGE.url,
            "guide_url": f'{DOCS_SITE_URL}/products/emulebb-rust/reference/GUIDE-DOWNLOADS-PLATFORMS/#{item["docs"]}',
            "external_setup_url": item.get("external_setup_url"),
            "related": [{"href": f"{SITE_BASE_URL}/{slug}/", "label": catalog[slug]["heading"]}
                        for slug in item["related"]],
        }
        outputs[page.output_path] = guide.render(
            site_base_url=SITE_BASE_URL, pico_cdn=PICO_CDN, ga_measurement_id=GA_MEASUREMENT_ID,
            page=page, content=to_namespace(context), brand=branding,
            asset_prefix=relative_prefix(page),
        )
    outputs[Path("sitemap.xml")] = render_sitemap(platform_routes)
    outputs[Path("robots.txt")] = (
        "User-agent: *\nAllow: /\n\n"
        f"Sitemap: {SITE_BASE_URL}/sitemap.xml\n"
        f"Sitemap: {DOCS_SITE_URL}/sitemap.xml\n"
    )
    return outputs


def write_outputs(root: Path, outputs: dict[Path, str], check: bool) -> int:
    """Write rendered files or fail when generated output differs."""

    failures = 0
    for relative, rendered in outputs.items():
        path = root / relative
        current = path.read_text(encoding="utf-8") if path.exists() else ""
        if current == rendered:
            continue
        if check:
            failures += 1
            print(f"{relative} is out of date", file=sys.stderr)
            diff = difflib.unified_diff(
                current.splitlines(),
                rendered.splitlines(),
                fromfile=f"{relative} (current)",
                tofile=f"{relative} (rendered)",
                lineterm="",
            )
            for line in list(diff)[:120]:
                print(line, file=sys.stderr)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(rendered, encoding="utf-8", newline="\n")
        print(f"rendered {relative}")
    return 1 if failures else 0


def prepare_staging_root(source_root: Path, output_root: Path, workspace_output_root: Path | None) -> None:
    """Create one new site child under the inherited external output boundary.

    Existing destinations and redirected descendants are refused before writes;
    staging never removes a caller-supplied directory.
    """
    inherited_output = os.environ.get("EMULEBB_WORKSPACE_OUTPUT_ROOT", "")
    inherited_workspace = os.environ.get("EMULEBB_WORKSPACE_ROOT", "")
    if not inherited_output or not inherited_workspace:
        raise ValueError("External staging requires inherited workspace and output roots")
    boundary, workspace = Path(inherited_output), Path(inherited_workspace)
    if (not boundary.is_absolute() or not workspace.is_absolute() or not boundary.is_dir()
            or not workspace.is_dir() or workspace_output_root is None or not workspace_output_root.is_absolute()
            or workspace_output_root.resolve() != boundary.resolve()):
        raise ValueError("--workspace-output-root must identify the existing inherited output root")
    if boundary.resolve().is_relative_to(workspace.resolve()):
        raise ValueError("Workspace output must be outside the source workspace")
    if not source_root.resolve().is_relative_to(workspace.resolve()):
        raise ValueError("Selected Pages source must belong to the inherited source workspace")
    if not output_root.is_absolute():
        raise ValueError("--output-root requires an absolute external site child")
    try:
        parts = output_root.relative_to(boundary).parts
    except ValueError as error:
        raise ValueError("--output-root must stay below the inherited output root") from error
    if (len(parts) != 4 or parts[:2] != ("artifacts", "public-presence") or parts[-1] != "site"
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", parts[2]) is None):
        raise ValueError("Staging requires OUTPUT/artifacts/public-presence/<unique-run>/site")
    candidate = boundary
    for part in parts:
        candidate /= part
        if candidate.is_symlink() or candidate.is_junction():
            raise ValueError("Staging descendants must not redirect through links or junctions")
    if output_root.exists():
        raise ValueError("Staging destination already exists; select a new owned run")
    if not output_root.resolve().is_relative_to(boundary.resolve()):
        raise ValueError("Staging destination escapes the inherited output boundary")
    # WHY: validation must never erase prior evidence or a source checkout.
    # Exclusive creation of a fresh bounded site replaces recursive cleanup.
    output_root.mkdir(parents=True, exist_ok=False)


def copy_static_site_files(source_root: Path, output_root: Path) -> None:
    """Copy the bounded non-generated public files into a staged site artifact."""

    for relative_path in STATIC_SITE_PATHS:
        source = source_root / relative_path
        destination = output_root / relative_path
        if source.is_dir():
            shutil.copytree(source, destination)
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse render command arguments."""

    parser = argparse.ArgumentParser(description="Render the eMuleBB static pages.")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--contract", type=Path, default=DEFAULT_PUBLIC_PRESENCE_CONTRACT)
    parser.add_argument("--capabilities", action="store_true", help="Print supported protocols without rendering or writing.")
    parser.add_argument("--workspace-output-root", type=Path, help="Explicit inherited external output boundary.")
    parser.add_argument("--output-root", type=Path, help="Stage a new OUTPUT/artifacts/public-presence/<run>/site child.")
    parser.add_argument("--lastmod", help="Legacy renderer argument. Sitemap dates are omitted.")
    parser.add_argument("--check", action="store_true", help="Fail if generated files differ.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Render or check the generated static pages."""

    args = parse_args(argv)
    if args.capabilities:
        print(json.dumps({"schema": "emulebb.pages.renderer-capabilities/1",
                          "outputStaging": {"protocol": 1, "boundary": "workspace-output", "sourceWrites": False},
                          "check": True}, sort_keys=True))
        return 0
    try:
        if args.lastmod is not None:
            dt.date.fromisoformat(args.lastmod)
    except ValueError as exc:
        raise SystemExit(f"--lastmod must be an ISO date, got {args.lastmod!r}") from exc
    root = args.root.resolve()
    try:
        contract = load_public_presence_contract(args.contract.resolve())
        if args.output_root and args.check:
            raise ValueError("--check and --output-root cannot be combined")
        if args.workspace_output_root and not args.output_root:
            raise ValueError("--workspace-output-root requires --output-root")
        output_root = root
        if args.output_root:
            output_root = args.output_root
            prepare_staging_root(root, output_root, args.workspace_output_root)
            copy_static_site_files(root, output_root)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"render error: {exc}", file=sys.stderr)
        return 1
    outputs = render_outputs(root, contract)
    return write_outputs(output_root, outputs, args.check)


if __name__ == "__main__":
    raise SystemExit(main())
