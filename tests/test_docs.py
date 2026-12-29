"""Regression checks for the public landing page, guides and release data."""

import json
import posixpath
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
GUIDES = [ROOT / "README.md", ROOT / "NOTICE.md", *sorted((ROOT / "docs").glob("*.md"))]


def prose(path):
    raw = path.read_text(encoding="utf-8")
    return re.sub(r"(?ms)^[ \t]*```.*?^[ \t]*```[ \t]*$", "", raw)


class GuideTests(unittest.TestCase):
    def test_links_and_headings(self):
        # Check only the links and the simple, unique headings used by these guides.
        # Keep the check offline. The remote repository need not already be public.
        for page in GUIDES:
            for href in re.findall(r"\[[^\]\n]+\]\(([^)\n]+)\)", prose(page)):
                with self.subTest(page=page.name, href=href):
                    url = urlsplit(href)
                    if url.scheme:
                        self.assertIn(url.scheme, ("http", "https"))
                        self.assertTrue(url.netloc)
                        continue
                    self.assertFalse(url.netloc)
                    rel = posixpath.normpath(posixpath.join(
                        page.parent.relative_to(ROOT).as_posix(), unquote(url.path)
                    )) if url.path else page.relative_to(ROOT).as_posix()
                    base = ROOT
                    for name in rel.split("/"):
                        self.assertNotIn(name, ("", ".."))
                        # Check exact case even on a case-insensitive checkout.
                        self.assertIn(name, {f.name for f in base.iterdir()})
                        base /= name
                        self.assertFalse(base.is_symlink())
                    if url.fragment:
                        titles = re.findall(r"(?m)^#{1,6} +(.+)$", prose(base))
                        ids = [re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
                               for title in titles]
                        self.assertEqual(ids.count(unquote(url.fragment)), 1)

    def test_release_examples(self):
        guide = (ROOT / "docs/install.md").read_text(encoding="utf-8")
        root_page = (ROOT / "README.md").read_text(encoding="utf-8")
        releases = {
            "c4.3": ROOT / "manifests/release-c4.3.json",
            "c4.4": ROOT / "manifests/release-c4.4.json",
            "c4.4-hd1": ROOT / "research/Camera-HD1/verification/release-hd1.json",
        }
        for version, path in releases.items():
            with self.subTest(version=version):
                full = json.loads(path.read_bytes())["full"]
                self.assertIn(full["zip"], guide)
                self.assertIn(full["sha256"], guide)
                self.assertIn(f"{full['bytes']:,}", guide)
                if version in ("c4.4", "c4.4-hd1"):
                    self.assertIn(full["zip"], root_page)

    def test_phone_and_overlay(self):
        record = json.loads((ROOT / "manifests/device-c4.3.json").read_bytes())
        region = ROOT / "android/overlay/device/samsung/fortunaltectc/regional/ctc-regional.sh"
        source = region.read_text(encoding="utf-8")
        report = (ROOT / "docs/testing.md").read_text(encoding="utf-8")
        for key, value in record["regional_settings"].items():
            with self.subTest(setting=key):
                self.assertIn(f"default_setting {key} {value} ", source)
                self.assertIn(value.split("://")[-1], report)
        self.assertIn(f"{record['write_bytes']:,}", report)
        self.assertIn(f"{record['zram_bytes']:,}", report)


if __name__ == "__main__":
    unittest.main()
