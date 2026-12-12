"""Reformat the JSON files in data/, scripts/ and tests/ in the layout that problemdb.write_json produces.

    uv run python scripts/format_json.py            # rewrite files that are not formatted
    uv run python scripts/format_json.py --check    # only list them; exit code 1 if any

Files are parsed and dumped again, so the content, the key order and every LaTeX backslash stay as they are.
A file that does not parse, or that repeats a key, is reported and left untouched.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import problemdb as db

PATTERNS = ("data/**/*.json", "scripts/*.json", "tests/**/*.json")


def formatted(data: object) -> str:
    """The same layout as problemdb.write_json."""
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def targets(paths: list[Path]) -> list[Path]:
    if paths:
        found = []
        for path in paths:
            found += sorted(path.rglob("*.json")) if path.is_dir() else [path]
        return found
    return sorted({path for pattern in PATTERNS for path in db.ROOT.glob(pattern)})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="files or folders; default: data/, scripts/ and tests/",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="list unformatted files without changing them",
    )
    args = parser.parse_args(argv)
    changed, broken, files = [], [], targets(args.paths)
    for path in files:
        try:
            old = path.read_text(encoding="utf-8")
            new = formatted(db.load_json(path))
        except (ValueError, UnicodeDecodeError) as error:
            broken.append(f"{path}: {error}")
            continue
        if old != new:
            changed.append(path)
            if not args.check:
                path.write_text(new, encoding="utf-8")
    for line in broken:
        print(f"ERROR  {line}")
    verb = "would reformat" if args.check else "reformatted"
    for path in changed:
        print(
            f"{verb}  {path.relative_to(db.ROOT) if path.is_relative_to(db.ROOT) else path}"
        )
    print(f"{len(files)} file(s): {len(changed)} {verb}, {len(broken)} unreadable")
    return 1 if broken or (args.check and changed) else 0


if __name__ == "__main__":
    sys.exit(main())
