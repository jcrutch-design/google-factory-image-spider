"""URL classification helpers for Google factory-image discovery.

These functions are pure and unit-tested so crawl policy stays predictable:
we record matching archive URLs and never schedule full-body downloads for them.
"""

from __future__ import annotations

import re
from typing import Iterable, Optional
from urllib.parse import unquote, urlparse

# Hosts we are allowed to crawl HTML pages on (not necessarily serve the ZIPs).
# Subdomain match is handled by is_allowed_host().
DEFAULT_ALLOWED_DOMAIN_SUFFIXES: tuple[str, ...] = (
    "google.com",
    "googleapis.com",
    "android.com",
    "gvt1.com",
    "gstatic.com",
)

# Extensions we never request as full page downloads (record only).
BINARY_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".zip",
        ".gz",
        ".tgz",
        ".tar",
        ".bz2",
        ".7z",
        ".rar",
        ".img",
        ".bin",
        ".exe",
        ".apk",
        ".ipa",
        ".dmg",
        ".iso",
        ".deb",
        ".rpm",
        ".msi",
        ".cab",
        ".xz",
        ".zst",
        ".pack",
        ".dat",
        ".pdf",  # large docs; still skip body downloads
        ".mp4",
        ".webm",
        ".mkv",
        ".mov",
        ".mp3",
        ".wav",
        ".ogg",
        ".flac",
        ".woff",
        ".woff2",
        ".ttf",
        ".otf",
        ".eot",
        ".ico",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".svg",
        ".avif",
    }
)

# Primary match: Android factory / AOSP / OTA style archives on Google hosts.
# Example:
#   https://dl.google.com/dl/android/aosp/komodo-cp2a.260705.006.a1-factory-8b3396ac.zip
DEFAULT_TARGET_URL_RE = re.compile(
    r"""
    ^https?://
    (?P<host>[\w.-]+\.(?:google\.com|googleapis\.com|gvt1\.com|android\.com))
    (?P<path>/[^\s"'<>#]*)
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Filename patterns that identify the archives we care about.
FACTORY_FILENAME_RE = re.compile(
    r"""
    ^
    (?P<codename>[a-z0-9_]+)
    -
    (?P<build>[a-z0-9._]+)
    -
    (?P<kind>factory|ota)
    -
    (?P<hash>[0-9a-f]{6,16})
    \.zip$
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Broader path heuristics (still .zip only by default for target items).
AOSP_PATH_RE = re.compile(
    r"/dl/android/aosp/[^?\s\"'<>]+\.zip$",
    re.IGNORECASE,
)
FACTORY_PATH_RE = re.compile(
    r"(?:/factory/|/images/factory/)[^?\s\"'<>]+\.zip$",
    re.IGNORECASE,
)
OTA_PATH_RE = re.compile(
    r"(?:/ota/|/images/ota/|[-_]ota[-_])[^?\s\"'<>]*\.zip$",
    re.IGNORECASE,
)

# Absolute http(s) URLs embedded in HTML / text (conservative character class).
ABSOLUTE_URL_RE = re.compile(
    r"""https?://[^\s"'<>\\]+""",
    re.IGNORECASE,
)


def normalize_url(url: str) -> str:
    """Strip fragments and common trailing junk from extracted URLs."""
    url = (url or "").strip()
    if not url:
        return ""
    # Drop fragment and trailing punctuation often glued in HTML.
    url = url.split("#", 1)[0]
    url = url.rstrip(").,;\"'")
    return url


def hostname(url: str) -> str:
    """Return lowercase hostname or empty string."""
    try:
        return (urlparse(url).hostname or "").lower()
    except Exception:
        return ""


def is_allowed_host(
    host: str,
    allowed_suffixes: Iterable[str] = DEFAULT_ALLOWED_DOMAIN_SUFFIXES,
) -> bool:
    """True if host is exactly an allowed domain or a subdomain of one."""
    host = (host or "").lower().rstrip(".")
    if not host:
        return False
    for suffix in allowed_suffixes:
        suffix = suffix.lower().lstrip(".")
        if host == suffix or host.endswith("." + suffix):
            return True
    return False


def path_extension(url: str) -> str:
    """Return lowercase path extension including the dot, or empty string."""
    path = unquote(urlparse(url).path or "")
    # Ignore query-only paths.
    if "." not in path.rsplit("/", 1)[-1]:
        return ""
    return "." + path.rsplit(".", 1)[-1].lower()


def is_binary_url(url: str, extra_extensions: Iterable[str] = ()) -> bool:
    """True if the URL path looks like a non-HTML binary asset."""
    ext = path_extension(url)
    if not ext:
        return False
    extras = {e.lower() if e.startswith(".") else f".{e.lower()}" for e in extra_extensions}
    return ext in BINARY_EXTENSIONS or ext in extras


def is_target_archive_url(url: str, custom_re: Optional[re.Pattern[str]] = None) -> bool:
    """True if URL is a factory/OTA/AOSP-style archive we want to catalog.

    Matching is intentionally focused on the user's example class of links:
    Google-hosted ZIP factory/OTA/AOSP images — not every zip on the internet.
    """
    url = normalize_url(url)
    if not url.lower().startswith(("http://", "https://")):
        return False

    host = hostname(url)
    if not is_allowed_host(host, ("google.com", "googleapis.com", "gvt1.com", "android.com")):
        return False

    if path_extension(url) != ".zip":
        return False

    path = unquote(urlparse(url).path or "")
    filename = path.rsplit("/", 1)[-1]

    if custom_re is not None and custom_re.search(url):
        return True

    if FACTORY_FILENAME_RE.match(filename):
        return True
    if AOSP_PATH_RE.search(path):
        return True
    if FACTORY_PATH_RE.search(path):
        return True
    if OTA_PATH_RE.search(path):
        return True
    # Explicit product paths used by Google for Pixel factory images.
    if re.search(r"/android/.+/images/(factory|ota)/", path, re.I):
        return True
    if re.search(r"/dl/android/", path, re.I) and "factory" in filename.lower():
        return True
    if re.search(r"/dl/android/", path, re.I) and "ota" in filename.lower():
        return True

    return False


def classify_kind(url: str) -> str:
    """Heuristic kind label for an archive URL."""
    path = unquote(urlparse(url).path or "").lower()
    filename = path.rsplit("/", 1)[-1]
    if "aosp" in path:
        return "aosp"
    if "factory" in filename or "/factory/" in path:
        return "factory"
    if "ota" in filename or "/ota/" in path:
        return "ota"
    return "other"


def parse_factory_filename(filename: str) -> dict[str, Optional[str]]:
    """Parse classic Pixel/AOSP factory/OTA filename fields when possible."""
    filename = unquote(filename or "")
    m = FACTORY_FILENAME_RE.match(filename)
    if not m:
        return {
            "device_codename": None,
            "build_id": None,
            "kind": None,
            "file_hash": None,
        }
    return {
        "device_codename": m.group("codename").lower(),
        "build_id": m.group("build"),
        "kind": m.group("kind").lower(),
        "file_hash": m.group("hash").lower(),
    }


def extract_urls_from_text(text: str) -> list[str]:
    """Find absolute http(s) URLs in free text / HTML source."""
    if not text:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for match in ABSOLUTE_URL_RE.finditer(text):
        url = normalize_url(match.group(0))
        if url and url not in seen:
            seen.add(url)
            found.append(url)
    return found


def should_follow_html_link(url: str, allowed_suffixes: Iterable[str]) -> bool:
    """Whether a link is a candidate HTML page for further crawling."""
    url = normalize_url(url)
    if not url.lower().startswith(("http://", "https://")):
        return False
    if is_binary_url(url):
        return False
    if is_target_archive_url(url):
        return False
    host = hostname(url)
    return is_allowed_host(host, allowed_suffixes)
