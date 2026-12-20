"""Generate or check an immutable, content-addressed static UI bundle.

Keep the unversioned source files in docs/ for development and cached legacy
pages. Each new index references a unique directory containing the *entire*
CSS/ES module graph, so an older cached asset cannot be paired with new HTML.
No network access, third-party dependencies, or build step on Pages.
"""
import argparse
from hashlib import sha256
from pathlib import Path
import re

DOCS = Path(__file__).resolve().parents[1] / "docs"
NAMES = ("styles.css", "demo.mjs", "engine.mjs", "journal.mjs")


def fingerprint(files):
    digest = sha256()
    for name in NAMES:
        data = files[name]
        digest.update(name.encode("ascii") + b"\0" + len(data).to_bytes(8, "big") + data)
    return digest.hexdigest()[:20]


def read_sources(docs):
    return {name: (docs / name).read_bytes() for name in NAMES}


def rewrite_index(index, key):
    for attribute, filename in (("href", "styles.css"), ("src", "demo.mjs")):
        pattern = rf'{attribute}="(?:assets/[0-9a-f]{{20}}/)?{re.escape(filename)}"'
        index, count = re.subn(pattern, f'{attribute}="assets/{key}/{filename}"', index)
        if count != 1:
            raise ValueError(f"expected exactly one index reference for {filename}")
    return index


def bundle(docs=DOCS, *, write=False):
    files = read_sources(docs)
    key = fingerprint(files)
    dest = docs / "assets" / key
    index_path = docs / "index.html"
    original = index_path.read_text(encoding="utf-8")
    expected = rewrite_index(original, key)
    if not dest.exists():
        if not write:
            raise ValueError(f"bundle {key} missing: run python tools/bundle_ui.py --write")
        dest.mkdir(parents=True)
        for name, data in files.items():
            (dest / name).write_bytes(data)
    # An existing content-addressed path is immutable. Never repair/reuse its
    # contents silently; a mismatch is a release blocker.
    if sorted(p.name for p in dest.iterdir()) != sorted(NAMES):
        raise ValueError(f"bundle {key} has unexpected members")
    for name, data in files.items():
        if (dest / name).read_bytes() != data:
            raise ValueError(f"immutable bundle mismatch: {key}/{name}")
    if original != expected:
        if not write:
            raise ValueError("index bundle references are stale")
        index_path.write_text(expected, encoding="utf-8")
    return key


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="generate a new immutable bundle and update index")
    args = parser.parse_args()
    try:
        print(f"UI bundle {bundle(write=args.write)} verified")
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
