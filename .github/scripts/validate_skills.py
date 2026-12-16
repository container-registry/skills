#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Validate every skill under skills/ against the repository rules.

Usage:
    uv run .github/scripts/validate_skills.py [--root DIR] [--fix]

Checks, per skill directory:
    frontmatter   allowed keys, name rules, description rules, licence
    body          line limits, no "When to use" heading
    links         relative links resolve, stay one level deep, references/
                  files are linked from SKILL.md, container-registry.com links
                  end in /index.md or are /llms.txt
    feedback      references/skill-feedback.md matches templates/skill-feedback.md
    scripts       shell scripts carry a .sh suffix so shellcheck sees them
    evals         evals/triggers.json shape, when the file exists
Repository checks:
    README.md     the skills table has one row per skill directory

--fix rewrites the generated files (the feedback copies and the README table
rows) and then validates again.

Errors go to stderr and set exit status 1. Warnings never fail the run. Under
GitHub Actions both are printed as workflow annotations.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

import yaml

ALLOWED_KEYS = {
    "name",
    "description",
    "license",
    "compatibility",
    "metadata",
    "allowed-tools",
}
LICENSE = "Apache-2.0"
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
NAME_MAX = 64
# Stricter than the Agent Skills spec (1024 characters, 500 lines): every
# description loads on every turn, and a short SKILL.md keeps the steps in view.
DESCRIPTION_MAX = 250
COMPATIBILITY_MAX = 500
BODY_HARD_LIMIT = 50
BODY_SOFT_LIMIT = 40
REFERENCE_TOC_LIMIT = 300
TRIGGER_RE = re.compile(r"\buse (this skill )?(for|when)\b", re.IGNORECASE)
WHEN_HEADING_RE = re.compile(r"^#{1,6}\s+when to (use|load)\b", re.IGNORECASE)
DOCS_HOSTS = {"container-registry.com", "www.container-registry.com"}
FEEDBACK_TEMPLATE = Path("templates/skill-feedback.md")
FEEDBACK_FILE = Path("references/skill-feedback.md")
TABLE_START = "<!-- skills:start -->"
TABLE_END = "<!-- skills:end -->"
TABLE_HEADER = ["| Skill | Useful for |", "|-------|------------|"]

FENCE_RE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
LINK_RE = re.compile(r"\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
URL_RE = re.compile(r"https?://[^\s<>()\[\]\"'`]+")
SEPARATOR_RE = re.compile(r"^\|[\s:|-]+\|$")
ROW_RE = re.compile(r"^\|\s*\[?`?([a-z0-9-]+)`?\]?(?:\([^)]*\))?\s*\|")
SHELL_SHEBANG_RE = re.compile(r"^#!.*\b(sh|bash|dash|ksh|zsh)\b")


@dataclass
class Report:
    root: Path
    errors: list[tuple[Path | None, str]] = field(default_factory=list)
    warnings: list[tuple[Path | None, str]] = field(default_factory=list)

    def error(self, path: Path | None, message: str) -> None:
        self.errors.append((path, message))

    def warn(self, path: Path | None, message: str) -> None:
        self.warnings.append((path, message))

    def _rel(self, path: Path | None) -> str:
        if path is None:
            return ""
        try:
            return path.relative_to(self.root).as_posix()
        except ValueError:
            return path.as_posix()

    def emit(self) -> None:
        actions = os.environ.get("GITHUB_ACTIONS") == "true"
        for level, items in (("warning", self.warnings), ("error", self.errors)):
            for path, message in items:
                rel = self._rel(path)
                if actions:
                    location = f" file={rel}" if rel else ""
                    print(f"::{level}{location}::{message}")
                else:
                    prefix = f"{rel}: " if rel else ""
                    print(f"{level}: {prefix}{message}", file=sys.stderr)


def split_frontmatter(text: str) -> tuple[str | None, str]:
    """Return (frontmatter, body). Frontmatter is None when there is none."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            return "\n".join(lines[1:index]), "\n".join(lines[index + 1 :])
    return None, text


def strip_code(text: str) -> str:
    """Drop fenced blocks and inline code so examples are not read as links."""
    kept: list[str] = []
    fence: str | None = None
    for line in text.splitlines():
        match = FENCE_RE.match(line)
        if match:
            marker = match.group(1)
            if fence is None:
                fence = marker
            elif fence == marker:
                fence = None
            kept.append("")
            continue
        kept.append("" if fence else INLINE_CODE_RE.sub("", line))
    return "\n".join(kept)


def relative_links(text: str) -> list[str]:
    links = []
    for target in LINK_RE.findall(strip_code(text)):
        if target.startswith("#") or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target):
            continue
        links.append(target)
    return links


def external_urls(text: str) -> list[str]:
    return [url.rstrip(".,;:!?") for url in URL_RE.findall(strip_code(text))]


def skill_dirs(root: Path) -> list[Path]:
    base = root / "skills"
    if not base.is_dir():
        return []
    return sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith("."))


def check_frontmatter(report: Report, skill: Path, meta: object) -> dict:
    path = skill / "SKILL.md"
    if not isinstance(meta, dict):
        report.error(path, "frontmatter must be a YAML mapping")
        return {}

    extra = sorted(str(key) for key in set(meta) - ALLOWED_KEYS)
    if extra:
        report.error(
            path,
            f"frontmatter keys not in the Agent Skills spec: {', '.join(extra)}. "
            f"Allowed: {', '.join(sorted(ALLOWED_KEYS))}",
        )

    name = meta.get("name")
    if not isinstance(name, str) or not name:
        report.error(path, "frontmatter needs a non-empty string `name`")
    else:
        if len(name) > NAME_MAX:
            report.error(path, f"`name` is {len(name)} characters, limit {NAME_MAX}")
        if not NAME_RE.fullmatch(name):
            report.error(
                path,
                f"`name: {name}` must use a-z, 0-9 and single hyphens, "
                "with no leading or trailing hyphen",
            )
        if name != skill.name:
            report.error(path, f"`name: {name}` must equal the directory name `{skill.name}`")

    description = meta.get("description")
    if not isinstance(description, str) or not description.strip():
        report.error(path, "frontmatter needs a non-empty string `description`")
    else:
        description = description.strip()
        if len(description) > DESCRIPTION_MAX:
            report.error(
                path,
                f"`description` is {len(description)} characters, limit {DESCRIPTION_MAX}",
            )
        if "<" in description or ">" in description:
            report.error(path, "`description` must not contain `<` or `>`")
        if not TRIGGER_RE.search(description):
            report.error(
                path,
                '`description` needs a "Use for ..." or "Use when ..." sentence '
                "with the terms users type",
            )

    licence = meta.get("license")
    if licence is None:
        report.error(path, f"frontmatter needs `license: {LICENSE}`")
    elif licence != LICENSE:
        report.error(path, f"`license` must be `{LICENSE}`, found `{licence}`")

    compatibility = meta.get("compatibility")
    if compatibility is not None:
        if not isinstance(compatibility, str) or not compatibility.strip():
            report.error(path, "`compatibility` must be a non-empty string")
        elif len(compatibility) > COMPATIBILITY_MAX:
            report.error(
                path,
                f"`compatibility` is {len(compatibility)} characters, "
                f"limit {COMPATIBILITY_MAX}",
            )

    metadata = meta.get("metadata")
    if metadata is not None:
        if not isinstance(metadata, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in metadata.items()
        ):
            report.error(path, "`metadata` must map string keys to string values")

    tools = meta.get("allowed-tools")
    if tools is not None and not isinstance(tools, str):
        report.error(path, "`allowed-tools` must be a string, not a list")

    return meta


def check_body(report: Report, skill: Path, text: str, body: str) -> None:
    path = skill / "SKILL.md"
    count = len(text.splitlines())
    if count > BODY_HARD_LIMIT:
        report.error(
            path,
            f"SKILL.md has {count} lines, limit {BODY_HARD_LIMIT}. "
            "Move detail to references/",
        )
    elif count > BODY_SOFT_LIMIT:
        report.warn(
            path,
            f"SKILL.md has {count} lines. Aim for under {BODY_SOFT_LIMIT} "
            "and move detail to references/",
        )
    for line in strip_code(body).splitlines():
        if WHEN_HEADING_RE.match(line):
            report.error(
                path,
                f'remove the "{line.strip()}" section. Trigger text belongs in '
                "`description`, because the body loads only after the skill triggers",
            )


def check_links(report: Report, skill: Path, root: Path) -> None:
    skills_base = (root / "skills").resolve()
    skill_root = skill.resolve()
    sources = [skill / "SKILL.md"]
    references = skill / "references"
    if references.is_dir():
        for entry in sorted(references.iterdir()):
            if entry.is_dir():
                report.error(entry, "references/ must stay flat, without subdirectories")
            elif entry.suffix == ".md":
                sources.append(entry)

    linked_from_skill: set[Path] = set()
    for source in sources:
        if not source.is_file():
            continue
        text = source.read_text(encoding="utf-8")

        for target in relative_links(text):
            target_path = target.split("#", 1)[0].split("?", 1)[0]
            if not target_path:
                continue
            resolved = (source.parent / target_path).resolve()
            if not resolved.exists():
                report.error(source, f"broken link: {target}")
                continue
            if resolved.is_relative_to(skill_root):
                depth = len(resolved.relative_to(skill_root).parts)
                if depth > 2:
                    report.error(
                        source,
                        f"link goes more than one level below the skill root: {target}",
                    )
                if source.name == "SKILL.md" and source.parent == skill:
                    linked_from_skill.add(resolved)
            elif not (
                resolved.is_relative_to(skills_base)
                and resolved.name == "SKILL.md"
                and resolved.parent.parent == skills_base
            ):
                report.error(
                    source,
                    f"link leaves the skill directory: {target}. Only links to a "
                    "sibling skill's SKILL.md are allowed, because skills are "
                    "installed as standalone folders",
                )

        for url in external_urls(text):
            parsed = urlparse(url)
            if parsed.hostname in DOCS_HOSTS and not (
                parsed.path.endswith("/index.md") or parsed.path == "/llms.txt"
            ):
                report.error(
                    source,
                    f"docs link must use the markdown route (ending in index.md) "
                    f"or llms.txt: {url}",
                )

        if source.parent == references:
            count = len(text.splitlines())
            head = "\n".join(text.splitlines()[:40]).lower()
            if count > REFERENCE_TOC_LIMIT and "contents" not in head:
                report.warn(
                    source,
                    f"{count} lines. A reference over {REFERENCE_TOC_LIMIT} lines "
                    "should start with a table of contents",
                )

    if references.is_dir():
        for entry in sorted(references.iterdir()):
            if entry.is_file() and entry.resolve() not in linked_from_skill:
                report.error(
                    entry,
                    "not linked from SKILL.md. Link it with the condition for reading it",
                )


def render_feedback(template: str, name: str) -> str:
    return template.replace("{{skill}}", name)


def check_feedback(report: Report, skill: Path, root: Path, fix: bool) -> None:
    template_path = root / FEEDBACK_TEMPLATE
    if not template_path.is_file():
        report.error(template_path, "feedback template is missing")
        return
    expected = render_feedback(template_path.read_text(encoding="utf-8"), skill.name)
    target = skill / FEEDBACK_FILE
    actual = target.read_text(encoding="utf-8") if target.is_file() else None
    if actual == expected:
        return
    if fix:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(expected, encoding="utf-8")
        return
    state = "is missing" if actual is None else "differs from the template"
    report.error(
        target,
        f"{FEEDBACK_FILE.as_posix()} {state}. Run `task fix` to render it from "
        f"{FEEDBACK_TEMPLATE.as_posix()}",
    )


def check_scripts(report: Report, skill: Path) -> None:
    scripts = skill / "scripts"
    if not scripts.is_dir():
        return
    for entry in sorted(scripts.iterdir()):
        if not entry.is_file():
            continue
        try:
            first = entry.read_text(encoding="utf-8").split("\n", 1)[0]
        except UnicodeDecodeError:
            report.error(entry, "scripts/ must hold text files only")
            continue
        if entry.suffix == ".sh":
            if not first.startswith("#!"):
                report.error(entry, "shell script needs a shebang line")
        elif SHELL_SHEBANG_RE.match(first):
            report.error(entry, "shell scripts need the .sh suffix so shellcheck runs on them")
    tests = skill / "tests"
    if not tests.is_dir() or not any(tests.glob("test_*.py")):
        report.warn(
            scripts,
            "scripts/ has no offline test. Add tests/test_*.py next to it",
        )


def check_evals(report: Report, skill: Path) -> None:
    path = skill / "evals" / "triggers.json"
    if not path.is_file():
        report.warn(
            skill / "SKILL.md",
            "no evals/triggers.json. Add about 20 trigger queries with the description",
        )
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        report.error(path, f"invalid JSON: {exc}")
        return
    if not isinstance(data, list) or not data:
        report.error(path, "must be a non-empty JSON array")
        return
    for index, item in enumerate(data):
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("query"), str)
            or not item["query"].strip()
            or not isinstance(item.get("should_trigger"), bool)
        ):
            report.error(
                path,
                f"entry {index} needs a string `query` and a boolean `should_trigger`",
            )
    wanted = {
        item["should_trigger"]
        for item in data
        if isinstance(item, dict) and isinstance(item.get("should_trigger"), bool)
    }
    if wanted != {True, False}:
        report.warn(path, "include both queries that should trigger and near-misses")


def check_skill(report: Report, skill: Path, root: Path, fix: bool) -> dict:
    path = skill / "SKILL.md"
    if not path.is_file():
        report.error(skill, "directory under skills/ has no SKILL.md")
        return {}
    text = path.read_text(encoding="utf-8")
    raw, body = split_frontmatter(text)
    meta: dict = {}
    if raw is None:
        report.error(path, "SKILL.md must start with YAML frontmatter between `---` lines")
    else:
        try:
            meta = check_frontmatter(report, skill, yaml.safe_load(raw))
        except yaml.YAMLError as exc:
            report.error(path, f"frontmatter is not valid YAML: {exc}")
    check_body(report, skill, text, body)
    check_feedback(report, skill, root, fix)
    check_links(report, skill, root)
    check_scripts(report, skill)
    check_evals(report, skill)
    return meta


def first_sentence(description: object) -> str:
    if not isinstance(description, str):
        return ""
    text = " ".join(description.split())
    match = re.search(r"(?<=[a-z0-9)])\.\s", text)
    sentence = text[: match.start()] if match else text.rstrip(".")
    return sentence.replace("|", "\\|")


def check_readme(report: Report, root: Path, skills: dict[str, dict], fix: bool) -> None:
    path = root / "README.md"
    if not path.is_file():
        report.error(path, "README.md is missing")
        return
    lines = path.read_text(encoding="utf-8").splitlines()
    try:
        start = lines.index(TABLE_START)
        end = lines.index(TABLE_END)
    except ValueError:
        report.error(path, f"README.md needs a `{TABLE_START}` ... `{TABLE_END}` block")
        return
    if end < start:
        report.error(path, f"`{TABLE_END}` comes before `{TABLE_START}`")
        return

    rows: dict[str, str] = {}
    for line in lines[start + 1 : end]:
        if not line.strip() or line == TABLE_HEADER[0] or SEPARATOR_RE.match(line):
            continue
        match = ROW_RE.match(line)
        if match and match.group(1) in rows:
            report.error(path, f"skills table lists `{match.group(1)}` more than once")
        elif match:
            rows[match.group(1)] = line
        else:
            report.error(path, f"unreadable row in the skills table: {line}")

    missing = sorted(set(skills) - set(rows))
    stale = sorted(set(rows) - set(skills))
    if not missing and not stale:
        return
    if fix:
        for name in stale:
            del rows[name]
        for name in missing:
            summary = first_sentence(skills[name].get("description"))
            rows[name] = f"| [{name}](skills/{name}/SKILL.md) | {summary} |"
        block = [TABLE_START, "", *TABLE_HEADER, *(rows[n] for n in sorted(rows)), "", TABLE_END]
        lines[start : end + 1] = block
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return
    for name in missing:
        report.error(path, f"skill `{name}` has no row in the skills table. Run `task fix`")
    for name in stale:
        report.error(
            path,
            f"skills table lists `{name}`, which has no directory. Run `task fix`",
        )


def validate(root: Path, fix: bool = False) -> Report:
    root = root.resolve()
    report = Report(root)
    skills: dict[str, dict] = {}
    for skill in skill_dirs(root):
        skills[skill.name] = check_skill(report, skill, root, fix)
    check_readme(report, root, skills, fix)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate every skill under skills/ against the repository rules."
    )
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repository root")
    parser.add_argument(
        "--fix",
        action="store_true",
        help="rewrite the feedback copies and the README table rows, then validate",
    )
    args = parser.parse_args(argv)

    if args.fix:
        validate(args.root, fix=True)
    report = validate(args.root)
    report.emit()
    count = len(skill_dirs(args.root.resolve()))
    status = "failed" if report.errors else "passed"
    print(
        f"validate_skills: {status}, {count} skill(s), "
        f"{len(report.errors)} error(s), {len(report.warnings)} warning(s)"
    )
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())
