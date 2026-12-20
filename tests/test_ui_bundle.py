"""Enforce versioned assets at both project routes."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from html.parser import HTMLParser
from tools.bundle_ui import ROOT, NAMES, bundle, fingerprint, read_sources


def make_fixture(project):
    (project / "ui").mkdir()
    (project / "docs").mkdir()
    for name in NAMES:
        (project / "ui" / name).write_bytes((ROOT / "ui" / name).read_bytes())
    (project / "index.html").write_text('<link href="styles.css"><script src="demo.mjs"></script>')
    (project / "docs" / "index.html").write_text('<link href="styles.css">')


class UIBundleTests(unittest.TestCase):
    def test_checked_in_bundle_and_both_pages_are_consistent(self):
        key = bundle()
        self.assertEqual(key, fingerprint(read_sources(ROOT)))
        index = (ROOT / "index.html").read_text()
        docs = (ROOT / "docs/index.html").read_text()
        self.assertIn(f'href="docs/assets/{key}/styles.css"', index)
        self.assertIn(f'src="docs/assets/{key}/demo.mjs"', index)
        self.assertIn(f'href="assets/{key}/styles.css"', docs)
        self.assertTrue((ROOT / "docs/assets/dc135e3babfa0df5317e/demo.mjs").exists())

    def test_changed_source_generates_new_path_preserving_previous_bundle(self):
        with TemporaryDirectory() as directory:
            project = Path(directory)
            make_fixture(project)
            first = bundle(project, write=True)
            original = (project / "docs/assets" / first / "styles.css").read_bytes()
            (project / "ui/styles.css").write_bytes(original + b"\n/* next release */\n")
            with self.assertRaises(ValueError):
                bundle(project)
            second = bundle(project, write=True)
            self.assertNotEqual(first, second)
            self.assertEqual((project / "docs/assets" / first / "styles.css").read_bytes(), original)
            self.assertEqual(bundle(project), second)

    def test_immutable_bundle_tamper_is_rejected(self):
        with TemporaryDirectory() as directory:
            project = Path(directory)
            make_fixture(project)
            key = bundle(project, write=True)
            (project / "docs/assets" / key / "demo.mjs").write_bytes(b"// modified")
            for write in (False, True):
                with self.assertRaises(ValueError):
                    bundle(project, write=write)

    def test_root_is_dashboard_docs_are_documentation_with_reciprocal_links(self):
        class Entry(HTMLParser):
            def __init__(self):
                super().__init__()
                self.links = []
                self.refresh = []
                self.ids = []
            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if tag == "meta" and attrs.get("http-equiv", "").lower() == "refresh":
                    self.refresh.append(attrs.get("content"))
                if tag == "a":
                    self.links.append(attrs.get("href"))
                if "id" in attrs:
                    self.ids.append(attrs["id"])
        app, docs = Entry(), Entry()
        app.feed((ROOT / "index.html").read_text())
        docs.feed((ROOT / "docs/index.html").read_text())
        self.assertFalse(app.refresh or docs.refresh)
        self.assertIn("./docs/", app.links)
        self.assertIn("../", docs.links)
        for element in ["replay-view","journal-view","scanner-view","monitor-view","tutorial-view"]:
            self.assertIn(element, app.ids)
            self.assertNotIn(element, docs.ids)
