#!/usr/bin/env python3
"""Verify and refresh the pinned public-apis catalog snapshot."""

from __future__ import annotations

import argparse
import datetime
import hashlib
import pathlib
import re
import sys
import urllib.request
from collections.abc import Callable

ROOT = pathlib.Path(__file__).resolve().parents[1]
CATALOG = ROOT / "catalog" / "README.md"
EXPECTED_BLOB_SHA = ROOT / "catalog" / "EXPECTED_BLOB_SHA"
UPSTREAM_BLOB_SHA = ROOT / "catalog" / "UPSTREAM_BLOB_SHA"
DOCS = (ROOT / "SKILL.md", ROOT / "README.md")
DEFAULT_URL = "https://raw.githubusercontent.com/public-apis/public-apis/master/README.md"
COMMUNITY_HEADING = "# Try Public APIs for free"
SNAPSHOT_NOTE = (
    "> Bundled snapshot date: {date} (upstream public-apis/public-apis master). "
    "Fields are upstream claims, not live verification."
)


def git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def replace_sha256_in_docs(root: pathlib.Path, old: str, new: str) -> list[pathlib.Path]:
    changed = []
    if not old or old == new:
        return changed
    for rel in ("SKILL.md", "README.md"):
        path = root / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        if old in text:
            path.write_text(text.replace(old, new), encoding="utf-8")
            changed.append(path)
    return changed


def replace_upstream_blob_in_readme(root: pathlib.Path, old: str, new: str) -> None:
    if not old or old == new:
        return
    path = root / "README.md"
    if path.is_file():
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace(old, new), encoding="utf-8")


def normalize_catalog(data: bytes, snapshot_date: str) -> bytes:
    text = data.decode("utf-8")
    heading_index = text.find(COMMUNITY_HEADING)
    if heading_index < 0:
        raise ValueError(f"upstream catalog is missing {COMMUNITY_HEADING!r}")
    community_intro = text[heading_index:]
    return (
        SNAPSHOT_NOTE.format(date=snapshot_date) + "\n\n" + community_intro
    ).encode("utf-8")


def check(root: pathlib.Path = ROOT) -> list[str]:
    problems: list[str] = []
    catalog = root / "catalog" / "README.md"
    expected_file = root / "catalog" / "EXPECTED_BLOB_SHA"
    upstream_file = root / "catalog" / "UPSTREAM_BLOB_SHA"
    if not catalog.is_file():
        return ["catalog snapshot missing"]
    if not expected_file.is_file():
        return ["catalog EXPECTED_BLOB_SHA missing"]
    if not upstream_file.is_file():
        return ["catalog UPSTREAM_BLOB_SHA missing"]
    data = catalog.read_bytes()
    expected = expected_file.read_text(encoding="utf-8").strip()
    actual_blob = git_blob_sha(data)
    if actual_blob != expected:
        problems.append(
            f"catalog git blob mismatch: expected {expected}, got {actual_blob}"
        )
    digest = sha256_hex(data)
    for rel in ("SKILL.md", "README.md"):
        path = root / rel
        if not path.is_file():
            problems.append(f"{rel} missing")
        elif digest not in path.read_text(encoding="utf-8"):
            problems.append(f"{rel} missing current sha256 {digest}")
    upstream_blob = upstream_file.read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[0-9a-f]{40}", upstream_blob):
        problems.append("catalog UPSTREAM_BLOB_SHA is not a 40-character git blob SHA")
    readme = root / "README.md"
    if readme.is_file() and f"Upstream catalog git blob: `{upstream_blob}`" not in readme.read_text(encoding="utf-8"):
        problems.append(f"README.md missing current upstream git blob {upstream_blob}")
    return problems


def fetch_url(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read()


def refresh(
    root: pathlib.Path = ROOT,
    expected_blob_sha: str = "",
    fetcher: Callable[[str], bytes] = fetch_url,
    url: str = DEFAULT_URL,
    write: bool = True,
    snapshot_date: str | None = None,
) -> dict[str, object]:
    upstream_data = fetcher(url)
    upstream_blob = git_blob_sha(upstream_data)
    if snapshot_date is None:
        snapshot_date = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    data = normalize_catalog(upstream_data, snapshot_date)
    blob = git_blob_sha(data)
    digest = sha256_hex(data)
    report: dict[str, object] = {
        "blob_sha": upstream_blob,
        "snapshot_blob_sha": blob,
        "sha256": digest,
        "written": False,
        "status": "verified",
    }
    if expected_blob_sha and upstream_blob != expected_blob_sha:
        report["status"] = "drift"
        return report
    if not write:
        return report
    catalog = root / "catalog" / "README.md"
    old_digest = sha256_hex(catalog.read_bytes()) if catalog.is_file() else ""
    upstream_file = root / "catalog" / "UPSTREAM_BLOB_SHA"
    old_upstream_blob = upstream_file.read_text(encoding="utf-8").strip() if upstream_file.is_file() else ""
    catalog.write_bytes(data)
    (root / "catalog" / "EXPECTED_BLOB_SHA").write_text(blob + "\n", encoding="utf-8")
    upstream_file.write_text(upstream_blob + "\n", encoding="utf-8")
    replace_sha256_in_docs(root, old_digest, digest)
    replace_upstream_blob_in_readme(root, old_upstream_blob, upstream_blob)
    readme = root / "README.md"
    if readme.is_file() and f"Upstream catalog git blob: `{upstream_blob}`" not in readme.read_text(encoding="utf-8"):
        text = readme.read_text(encoding="utf-8")
        text = re.sub(
            r"(?m)^- Upstream catalog git blob: `[^`]+`$",
            f"- Upstream catalog git blob: `{upstream_blob}`",
            text,
        )
        readme.write_text(text, encoding="utf-8")
    report["status"] = "updated"
    report["written"] = True
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "refresh"))
    parser.add_argument("--root", type=pathlib.Path, default=ROOT)
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument(
        "--expected-blob-sha",
        default="",
        help="required for refresh writes; refuses unexpected upstream bytes",
    )
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = args.root.expanduser().resolve()
    if args.command == "check":
        problems = check(root)
        if problems:
            for problem in problems:
                print(f"FAIL: {problem}", file=sys.stderr)
            return 1
        print(f"OK: catalog and docs consistent ({sha256_hex((root / 'catalog' / 'README.md').read_bytes())})")
        return 0
    report = refresh(
        root=root,
        expected_blob_sha=args.expected_blob_sha,
        url=args.url,
        write=not args.dry_run,
    )
    print(report)
    return 1 if report["status"] == "drift" else 0


if __name__ == "__main__":
    raise SystemExit(main())
