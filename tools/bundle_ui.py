"""Generate/check immutable UI assets, keeping legacy bundles for cached pages."""
import argparse
from hashlib import sha256
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
NAMES = ("styles.css", "demo.mjs", "engine.mjs", "journal.mjs", "scanner.mjs", "workbench.mjs", "monitor.mjs")


def fingerprint(files):
    digest = sha256()
    for name in NAMES:
        data = files[name]
        digest.update(name.encode("ascii") + b"\0" + len(data).to_bytes(8, "big") + data)
    return digest.hexdigest()[:20]


def read_sources(project):
    return {name: (project / "ui" / name).read_bytes() for name in NAMES}


def rewrite(index, attribute, filename, prefix, key):
    pattern = rf'{attribute}="(?:{prefix}assets/[0-9a-f]{{20}}/)?{re.escape(filename)}"'
    index, count = re.subn(pattern, f'{attribute}="{prefix}assets/{key}/{filename}"', index)
    if count != 1:
        raise ValueError(f"expected exactly one reference for {filename}")
    return index


def bundle(project=ROOT, *, write=False):
    files = read_sources(project)
    key = fingerprint(files)
    dest = project / "docs" / "assets" / key
    index_path = project / "index.html"
    docs_path = project / "docs" / "index.html"
    originals = [p.read_text(encoding="utf-8") for p in (index_path, docs_path)]
    expected = [rewrite(rewrite(originals[0], "href", "styles.css", "docs/", key),
                        "src", "demo.mjs", "docs/", key),
                rewrite(originals[1], "href", "styles.css", "", key)]
    if not dest.exists():
        if not write:
            raise ValueError(f"bundle {key} missing: run python tools/bundle_ui.py --write")
        dest.mkdir(parents=True)
        for name, data in files.items():
            (dest / name).write_bytes(data)
    if sorted(p.name for p in dest.iterdir()) != sorted(NAMES):
        raise ValueError(f"bundle {key} has unexpected members")
    for name, data in files.items():
        if (dest / name).read_bytes() != data:
            raise ValueError(f"immutable bundle mismatch: {key}/{name}")
    for path, before, after in zip((index_path, docs_path), originals, expected):
        if before != after:
            if not write:
                raise ValueError("index bundle references are stale")
            path.write_text(after, encoding="utf-8")
    return key


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="generate a new immutable bundle")
    args = parser.parse_args()
    try:
        print(f"UI bundle {bundle(write=args.write)} verified")
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
