"""Enforce cache-coherent Pages assets at each reviewed commit."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from html.parser import HTMLParser

from tools.bundle_ui import DOCS, NAMES, bundle, fingerprint, read_sources


class UIBundleTests(unittest.TestCase):
    def test_checked_in_bundle_and_index_are_consistent(self):
        key = bundle()
        self.assertEqual(key, fingerprint(read_sources(DOCS)))
        index = (DOCS / "index.html").read_text()
        self.assertIn(f'href="assets/{key}/styles.css"', index)
        self.assertIn(f'src="assets/{key}/demo.mjs"', index)

    def test_changed_source_generates_new_path_preserving_previous_bundle(self):
        with TemporaryDirectory() as directory:
            docs = Path(directory)
            for name in NAMES:
                (docs / name).write_bytes((DOCS / name).read_bytes())
            (docs / "index.html").write_text('<link href="styles.css"><script src="demo.mjs"></script>')
            first = bundle(docs, write=True)
            original = (docs / "assets" / first / "styles.css").read_bytes()
            (docs / "styles.css").write_bytes(original + b"\n/* next release */\n")
            with self.assertRaises(ValueError):
                bundle(docs)
            second = bundle(docs, write=True)
            self.assertNotEqual(first, second)
            self.assertEqual((docs / "assets" / first / "styles.css").read_bytes(), original)
            self.assertEqual(bundle(docs), second)

    def test_immutable_bundle_tamper_is_rejected(self):
        with TemporaryDirectory() as directory:
            docs = Path(directory)
            for name in NAMES:
                (docs / name).write_bytes((DOCS / name).read_bytes())
            (docs / "index.html").write_text('<link href="styles.css"><script src="demo.mjs"></script>')
            key = bundle(docs, write=True)
            (docs / "assets" / key / "demo.mjs").write_bytes(b"// modified")
            for write in (False, True):
                with self.assertRaises(ValueError):
                    bundle(docs, write=write)

    def test_root_entry_is_fixed_relative_and_works_without_script(self):
        class Entry(HTMLParser):
            def __init__(self):
                super().__init__()
                self.refresh = []
                self.links = []
                self.elements = []
            def handle_starttag(self, tag, attrs):
                self.elements.append(tag)
                attrs = dict(attrs)
                if tag == "meta" and attrs.get("http-equiv", "").lower() == "refresh":
                    self.refresh.append(attrs.get("content"))
                if tag == "a":
                    self.links.append(attrs.get("href"))
        entry = Entry()
        entry.feed((DOCS.parent / "index.html").read_text())
        self.assertEqual(entry.refresh, ["0; url=./docs/"])
        self.assertEqual(entry.links, ["./docs/"])
        self.assertFalse(set(entry.elements) & {"script", "iframe", "form", "base", "object", "link"})
