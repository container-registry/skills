#!/usr/bin/env python3
"""Check that the plugin version is consistent across manifests and tags.

Usage:
    python3 .github/scripts/check_versions.py [--root DIR] [--tag TAG] [--base REF]

The single source of the version is `version` in .claude-plugin/plugin.json.

Fails when:
    - that version is missing or is not semver
    - .claude-plugin/marketplace.json is missing, its entry for this plugin
      sets its own `version`, or the entry name differs from the plugin name
    - another agent manifest carries a different version
    - a tag is given (or the run is for a pushed tag) and it is not `v<version>`

With --base, prints a notice when skills/ changed against that ref and the
version did not. Claude Code delivers an update only when the version changes.

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

PLUGIN_MANIFEST = Path(".claude-plugin/plugin.json")
MARKETPLACE = Path(".claude-plugin/marketplace.json")
OTHER_MANIFESTS = [
    Path("plugin.json"),
    Path(".codex-plugin/plugin.json"),
    Path(".cursor-plugin/plugin.json"),
    Path(".antigravity-plugin/plugin.json"),
]
SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(-[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?(\+[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?\Z"
)


def load(path: Path, errors: list[str]) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except json.JSONDecodeError as exc:
        errors.append(f"{path}: invalid JSON: {exc}")
        return None
    if not isinstance(data, dict):
        errors.append(f"{path}: must be a JSON object")
        return None
    return data


def git(root: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return None
    return result.stdout if result.returncode == 0 else None


def check(root: Path, tag: str | None, base: str | None) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    notices: list[str] = []

    plugin = load(root / PLUGIN_MANIFEST, errors)
    if plugin is None:
        if not errors:
            errors.append(f"{PLUGIN_MANIFEST}: file is missing")
        return errors, notices

    version = plugin.get("version")
    if not isinstance(version, str) or not SEMVER_RE.match(version):
        errors.append(f"{PLUGIN_MANIFEST}: `version` must be semver, found {version!r}")
        return errors, notices

    known = len(errors)
    marketplace = load(root / MARKETPLACE, errors)
    if marketplace is None and len(errors) == known:
        errors.append(f"{MARKETPLACE}: file is missing")
    if marketplace is not None:
        entries = marketplace.get("plugins")
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict) or entry.get("source") not in ("./", "."):
                continue
            if "version" in entry:
                errors.append(
                    f"{MARKETPLACE}: remove `version` from the plugin entry. "
                    f"The version lives only in {PLUGIN_MANIFEST}"
                )
            if entry.get("name") != plugin.get("name"):
                errors.append(
                    f"{MARKETPLACE}: entry name {entry.get('name')!r} must equal "
                    f"the plugin name {plugin.get('name')!r}"
                )

    for path in OTHER_MANIFESTS:
        other = load(root / path, errors)
        if other is not None and "version" in other and other["version"] != version:
            errors.append(
                f"{path}: version {other['version']!r} differs from "
                f"{PLUGIN_MANIFEST} ({version})"
            )

    if tag is not None and tag != f"v{version}":
        errors.append(
            f"tag {tag} does not match {PLUGIN_MANIFEST} version {version}. "
            f"Expected v{version}"
        )

    if base:
        changed = git(root, "diff", "--name-only", f"{base}...HEAD", "--", "skills")
        if changed is None:
            notices.append(f"could not diff against {base}, skipped the bump notice")
        elif changed.strip():
            previous = git(root, "show", f"{base}:{PLUGIN_MANIFEST.as_posix()}")
            try:
                old = json.loads(previous).get("version") if previous else None
            except (json.JSONDecodeError, AttributeError):
                old = None
            if old == version:
                notices.append(
                    f"skills/ changed and the version is still {version}. Users "
                    "receive the change after a release pull request bumps "
                    f"`version` in {PLUGIN_MANIFEST}"
                )

    return errors, notices


def resolve_tag(tag: str | None, env: dict[str, str]) -> str | None:
    """Use the explicit tag, else the tag GitHub Actions is running for."""
    if tag is None and env.get("GITHUB_REF_TYPE") == "tag":
        return env.get("GITHUB_REF_NAME")
    return tag


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check that the plugin version is consistent across manifests and tags."
    )
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repository root")
    parser.add_argument(
        "--tag",
        help="tag to compare with the version. Defaults to the pushed tag under GitHub Actions",
    )
    parser.add_argument(
        "--base",
        help="git ref to compare skills/ against for the bump notice",
    )
    args = parser.parse_args(argv)

    tag = resolve_tag(args.tag, dict(os.environ))
    errors, notices = check(args.root.resolve(), tag, args.base)
    actions = os.environ.get("GITHUB_ACTIONS") == "true"
    for message in notices:
        print(f"::notice::{message}" if actions else f"notice: {message}")
    for message in errors:
        print(f"::error::{message}" if actions else f"error: {message}", file=sys.stderr)
    print(f"check_versions: {'failed' if errors else 'passed'}, {len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
