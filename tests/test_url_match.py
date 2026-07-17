"""Unit tests for archive URL detection (no network)."""

from __future__ import annotations

import unittest

from google_factory_spider.utils import (
    classify_kind,
    is_allowed_host,
    is_binary_url,
    is_target_archive_url,
    parse_factory_filename,
    should_follow_html_link,
)


class TargetArchiveTests(unittest.TestCase):
    EXAMPLE = (
        "https://dl.google.com/dl/android/aosp/"
        "komodo-cp2a.260705.006.a1-factory-8b3396ac.zip"
    )

    def test_example_aosp_factory_url(self):
        self.assertTrue(is_target_archive_url(self.EXAMPLE))
        self.assertEqual(classify_kind(self.EXAMPLE), "aosp")

    def test_pixel_factory_url(self):
        url = (
            "https://dl.google.com/developers/android/vic/images/factory/"
            "oriole_beta-bp11.241210.004-factory-57395d1f.zip"
        )
        self.assertTrue(is_target_archive_url(url))
        self.assertEqual(classify_kind(url), "factory")

    def test_ota_url(self):
        url = (
            "https://dl.google.com/developers/android/vic/images/ota/"
            "oriole-ota-bp11.241210.004-abc12345.zip"
        )
        self.assertTrue(is_target_archive_url(url))
        self.assertEqual(classify_kind(url), "ota")

    def test_non_google_zip_rejected(self):
        self.assertFalse(
            is_target_archive_url(
                "https://example.com/files/komodo-cp2a.260705.006.a1-factory-8b3396ac.zip"
            )
        )

    def test_html_page_not_target(self):
        self.assertFalse(
            is_target_archive_url("https://developers.google.com/android/images")
        )

    def test_parse_filename(self):
        parsed = parse_factory_filename(
            "komodo-cp2a.260705.006.a1-factory-8b3396ac.zip"
        )
        self.assertEqual(parsed["device_codename"], "komodo")
        self.assertEqual(parsed["build_id"], "cp2a.260705.006.a1")
        self.assertEqual(parsed["kind"], "factory")
        self.assertEqual(parsed["file_hash"], "8b3396ac")


class HostAndFollowTests(unittest.TestCase):
    def test_allowed_subdomains(self):
        self.assertTrue(is_allowed_host("dl.google.com"))
        self.assertTrue(is_allowed_host("developers.google.com"))
        self.assertTrue(is_allowed_host("developer.android.com"))
        self.assertFalse(is_allowed_host("evil-google.com.attacker.example"))
        self.assertFalse(is_allowed_host("example.com"))

    def test_binary_detection(self):
        self.assertTrue(
            is_binary_url(
                "https://dl.google.com/dl/android/aosp/file.zip"
            )
        )
        self.assertFalse(is_binary_url("https://developers.google.com/android/images"))

    def test_should_follow_html_only(self):
        suffixes = ("google.com", "android.com")
        self.assertTrue(
            should_follow_html_link(
                "https://developers.google.com/android/images", suffixes
            )
        )
        self.assertFalse(
            should_follow_html_link(
                "https://dl.google.com/dl/android/aosp/"
                "komodo-cp2a.260705.006.a1-factory-8b3396ac.zip",
                suffixes,
            )
        )
        self.assertFalse(
            should_follow_html_link("https://example.com/page", suffixes)
        )


if __name__ == "__main__":
    unittest.main()
