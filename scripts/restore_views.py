#!/usr/bin/env python3
"""Verify published wrapper outputs and optionally restore their original filenames."""
import argparse
import gzip
import hashlib
import json
import lzma
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "signoff" / "views.json"


def sha(stream):
    h = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(block)
    return h.hexdigest()


def verify(path, expected):
    with path.open("rb") as stream:
        if sha(stream) != expected:
            raise ValueError(f"Checksum mismatch for {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check the committed files only")
    args = parser.parse_args()
    entries = json.loads(MANIFEST.read_text(encoding="utf-8"))
    for path, info in entries.items():
        archive = ROOT / path
        if ROOT not in archive.resolve().parents:
            raise ValueError(path)
        verify(archive, info["sha256"])
    print("Verified", len(entries), "published files")
    if args.check:
        return
    for path, info in entries.items():
        if "unpacked_sha256" not in info:
            continue
        archive = ROOT / path
        dest = archive.with_suffix("")
        if dest.exists() or dest.is_symlink():
            if dest.is_symlink():
                raise ValueError(f"Refusing to replace link {dest}")
            verify(dest, info["unpacked_sha256"])
            continue
        reader = {".gz": gzip.open, ".xz": lzma.open}[archive.suffix]
        with tempfile.TemporaryDirectory(dir=dest.parent) as td:
            temp = Path(td) / dest.name
            with reader(archive, "rb") as src, temp.open("xb") as out:
                shutil.copyfileobj(src, out, 1024 * 1024)
            verify(temp, info["unpacked_sha256"])
            with temp.open("rb") as src, dest.open("xb") as out:
                shutil.copyfileobj(src, out, 1024 * 1024)
        print("Restored", dest.relative_to(ROOT))


if __name__ == "__main__":
    main()
