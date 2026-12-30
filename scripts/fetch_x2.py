#!/usr/bin/env python3
"""Fetch or verify the X2 macro views pinned in docs/inputs.json."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def verify(data, expected, name):
    if hashlib.sha256(data).hexdigest() != expected:
        raise SystemExit(f"X2 checksum mismatch for {name}. Check docs/inputs.json and local edits.")


def fetch(repo, revision, views):
    # Read the Git objects directly to preserve binary data and LF line endings.
    with tempfile.TemporaryDirectory() as tmp:
        git = ["git", "-C", tmp]
        subprocess.run(git + ["init", "-q"], check=True)
        subprocess.run(git + ["fetch", "-q", "--no-tags", "--depth=1",
                              f"https://github.com/{repo}.git", revision], check=True)
        files = {}
        for path, info in views.items():
            source = info["upstream"]
            data = subprocess.check_output(git + ["cat-file", "blob", f"{revision}:{source}"])
            verify(data, info["sha256"], source)
            files[path] = data
        return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true", help="Verify local files offline")
    modes.add_argument("--ensure", action="store_true", help="Fetch only if files are missing")
    args = parser.parse_args()
    manifest = json.loads((ROOT / "docs/inputs.json").read_text(encoding="utf-8"))
    repo, revision = manifest["ip"].split("@")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise SystemExit("Expected owner/repository@full-commit in docs/inputs.json")

    views = manifest["views"]
    missing = []
    for path, info in views.items():
        dest = ROOT / path
        if dest.is_symlink() or ROOT not in dest.resolve().parents:
            raise SystemExit(f"Invalid X2 destination {path}")
        if not dest.is_file():
            missing.append(path)
        elif args.check or args.ensure:
            verify(dest.read_bytes(), info["sha256"], path)
    if args.check and missing:
        raise SystemExit(f"Missing X2 files: {', '.join(missing)}. Run python3 -B scripts/fetch_x2.py --ensure.")

    if missing or not (args.check or args.ensure):
        print(f"Fetching {repo}@{revision}", flush=True)
        # Validate the entire set before replacing any local file.
        files = fetch(repo, revision, views)
        for path, data in files.items():
            dest = ROOT / path
            if dest.is_file() and dest.read_bytes() == data:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
                staged = Path(tmp) / dest.name
                staged.write_bytes(data)
                staged.replace(dest)
    print(f"Verified {len(views)} X2 views from {repo}@{revision}")


if __name__ == "__main__":
    main()
