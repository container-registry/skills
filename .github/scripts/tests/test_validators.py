"""Offline tests for validate_skills.py and check_versions.py.

Run from the repository root:
    uv run --with pyyaml python -m unittest discover -s .github/scripts/tests
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
REPO = SCRIPTS.parents[1]
sys.path.insert(0, str(SCRIPTS))

import check_versions  # noqa: E402
import validate_skills  # noqa: E402

README = """# Test

<!-- skills:start -->

| Skill | Useful for |
|-------|------------|

<!-- skills:end -->
"""

DESCRIPTION = (
    "Configure widgets in Harbor. Use for widget quotas and the widget API. "
    "Use harbor-other for gadgets."
)

BODY = """# Widgets in Harbor

Read [llms.txt](https://container-registry.com/llms.txt).

## Skill feedback

Read [references/skill-feedback.md](references/skill-feedback.md).
"""


class RepoCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "skills").mkdir()
        (self.root / "templates").mkdir()
        (self.root / "templates/skill-feedback.md").write_text(
            (REPO / "templates/skill-feedback.md").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        (self.root / "README.md").write_text(README, encoding="utf-8")

    def add_skill(
        self,
        name: str = "harbor-widgets",
        *,
        frontmatter: dict | None = None,
        body: str = BODY,
        fix: bool = True,
    ) -> Path:
        skill = self.root / "skills" / name
        skill.mkdir(parents=True)
        meta = {"name": name, "description": DESCRIPTION, "license": "Apache-2.0"}
        if frontmatter is not None:
            meta = frontmatter
        lines = ["---"]
        lines += [f"{key}: {json.dumps(value)}" for key, value in meta.items()]
        lines += ["---", "", body]
        (skill / "SKILL.md").write_text("\n".join(lines), encoding="utf-8")
        if fix:
            validate_skills.validate(self.root, fix=True)
        return skill

    def errors(self) -> list[str]:
        return [message for _, message in validate_skills.validate(self.root).errors]

    def assert_error(self, fragment: str) -> None:
        errors = self.errors()
        self.assertTrue(
            any(fragment in message for message in errors),
            f"expected an error containing {fragment!r}, got {errors}",
        )


class ValidateSkillsTest(RepoCase):
    def test_empty_repository_passes(self) -> None:
        self.assertEqual(self.errors(), [])

    def test_valid_skill_passes_after_fix(self) -> None:
        self.add_skill()
        self.assertEqual(self.errors(), [])
        readme = (self.root / "README.md").read_text(encoding="utf-8")
        self.assertIn(
            "| [harbor-widgets](skills/harbor-widgets/SKILL.md) | Configure widgets in Harbor |",
            readme,
        )

    def test_new_skill_without_fix_reports_generated_files(self) -> None:
        self.add_skill(fix=False)
        self.assert_error("skill-feedback.md is missing")
        self.assert_error("has no row in the skills table")

    def test_missing_skill_md(self) -> None:
        (self.root / "skills/harbor-empty").mkdir()
        self.assert_error("has no SKILL.md")

    def test_name_must_match_directory(self) -> None:
        self.add_skill(
            frontmatter={
                "name": "harbor-other",
                "description": DESCRIPTION,
                "license": "Apache-2.0",
            }
        )
        self.assert_error("must equal the directory name")

    def test_name_character_rules(self) -> None:
        for name in ("Harbor-Widgets", "harbor--widgets", "-harbor", "harbor_widgets"):
            with self.subTest(name=name):
                self.setUp()
                self.add_skill(name)
                self.assert_error("must use a-z, 0-9 and single hyphens")

    def test_name_length(self) -> None:
        self.add_skill("harbor-" + "a" * 60)
        self.assert_error("limit 64")

    def test_description_rules(self) -> None:
        cases = {
            "limit 1024": "Use for x. " + "a" * 1024,
            "must not contain `<` or `>`": "Configure <thing>. Use for widgets.",
            'needs a "Use for ..."': "Configure widgets in Harbor.",
        }
        for fragment, description in cases.items():
            with self.subTest(fragment=fragment):
                self.setUp()
                self.add_skill(
                    frontmatter={
                        "name": "harbor-widgets",
                        "description": description,
                        "license": "Apache-2.0",
                    }
                )
                self.assert_error(fragment)

    def test_license_required(self) -> None:
        self.add_skill(frontmatter={"name": "harbor-widgets", "description": DESCRIPTION})
        self.assert_error("needs `license: Apache-2.0`")

    def test_unknown_frontmatter_key(self) -> None:
        self.add_skill(
            frontmatter={
                "name": "harbor-widgets",
                "description": DESCRIPTION,
                "license": "Apache-2.0",
                "when_to_use": "always",
            }
        )
        self.assert_error("not in the Agent Skills spec: when_to_use")

    def test_allowed_tools_must_be_string(self) -> None:
        self.add_skill(
            frontmatter={
                "name": "harbor-widgets",
                "description": DESCRIPTION,
                "license": "Apache-2.0",
                "allowed-tools": ["Bash"],
            }
        )
        self.assert_error("`allowed-tools` must be a string")

    def test_missing_frontmatter(self) -> None:
        skill = self.add_skill()
        (skill / "SKILL.md").write_text(BODY, encoding="utf-8")
        self.assert_error("must start with YAML frontmatter")

    def test_line_limit(self) -> None:
        self.add_skill(body=BODY + "line\n" * 500)
        self.assert_error("limit 500")

    def test_soft_line_limit_is_a_warning(self) -> None:
        self.add_skill(body=BODY + "line\n" * 250)
        report = validate_skills.validate(self.root)
        self.assertEqual(report.errors, [])
        self.assertTrue(any("Aim for under 200" in m for _, m in report.warnings))

    def test_when_to_use_heading(self) -> None:
        self.add_skill(body=BODY + "\n## When to use this skill\n\nAlways.\n")
        self.assert_error("Trigger text belongs in `description`")

    def test_broken_link(self) -> None:
        self.add_skill(body=BODY + "\nRead [x](references/missing.md).\n")
        self.assert_error("broken link: references/missing.md")

    def test_link_inside_code_block_is_ignored(self) -> None:
        self.add_skill(body=BODY + "\n```\n[x](references/missing.md)\n```\n")
        self.assertEqual(self.errors(), [])

    def test_orphan_reference(self) -> None:
        skill = self.add_skill()
        (skill / "references/extra.md").write_text("# Extra\n", encoding="utf-8")
        self.assert_error("not linked from SKILL.md")

    def test_link_depth(self) -> None:
        skill = self.add_skill(body=BODY + "\nRun [x](scripts/lib/x.sh).\n", fix=False)
        (skill / "scripts/lib").mkdir(parents=True)
        (skill / "scripts/lib/x.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        self.assert_error("more than one level below the skill root")

    def test_link_outside_skill(self) -> None:
        self.add_skill(body=BODY + "\nSee [readme](../../README.md).\n")
        self.assert_error("link leaves the skill directory")

    def test_sibling_skill_link_is_allowed(self) -> None:
        self.add_skill("harbor-other")
        self.add_skill(body=BODY + "\n- [harbor-other](../harbor-other/SKILL.md)\n")
        self.assertEqual(self.errors(), [])

    def test_docs_link_needs_markdown_route(self) -> None:
        self.add_skill(body=BODY + "\n[docs](https://container-registry.com/docs/2.16/)\n")
        self.assert_error("docs link must use the markdown route")

    def test_docs_link_needs_index_md(self) -> None:
        self.add_skill(body=BODY + "\n[docs](https://container-registry.com/docs/2.16/page.md)\n")
        self.assert_error("docs link must use the markdown route")

    def test_docs_index_md_link_passes(self) -> None:
        self.add_skill(body=BODY + "\n[docs](https://container-registry.com/docs/2.16/x/index.md)\n")
        self.assertEqual(self.errors(), [])

    def test_registry_host_is_not_a_docs_link(self) -> None:
        self.add_skill(body=BODY + "\nPull from https://8gears.container-registry.com/8gcr/x\n")
        self.assertEqual(self.errors(), [])

    def test_feedback_drift(self) -> None:
        skill = self.add_skill()
        target = skill / "references/skill-feedback.md"
        target.write_text(target.read_text(encoding="utf-8") + "\nextra\n", encoding="utf-8")
        self.assert_error("differs from the template")

    def test_feedback_copy_names_the_skill(self) -> None:
        skill = self.add_skill()
        text = (skill / "references/skill-feedback.md").read_text(encoding="utf-8")
        self.assertIn("skill-feedback: harbor-widgets:", text)
        self.assertNotIn("{{skill}}", text)

    def test_shell_script_without_suffix(self) -> None:
        skill = self.add_skill()
        (skill / "scripts").mkdir()
        (skill / "scripts/probe").write_text("#!/usr/bin/env bash\n", encoding="utf-8")
        self.assert_error("need the .sh suffix")

    def test_shell_script_without_shebang(self) -> None:
        skill = self.add_skill()
        (skill / "scripts").mkdir()
        (skill / "scripts/probe.sh").write_text("echo hi\n", encoding="utf-8")
        self.assert_error("needs a shebang line")

    def test_triggers_shape(self) -> None:
        skill = self.add_skill()
        (skill / "evals").mkdir()
        (skill / "evals/triggers.json").write_text(
            json.dumps([{"query": "set a quota", "should_trigger": "yes"}]),
            encoding="utf-8",
        )
        self.assert_error("needs a string `query` and a boolean `should_trigger`")

    def test_triggers_unhashable_value(self) -> None:
        skill = self.add_skill()
        (skill / "evals").mkdir()
        (skill / "evals/triggers.json").write_text(
            json.dumps([{"query": "set a quota", "should_trigger": ["yes"]}]),
            encoding="utf-8",
        )
        self.assert_error("needs a string `query` and a boolean `should_trigger`")

    def test_name_with_trailing_newline(self) -> None:
        skill = self.add_skill()
        path = skill / "SKILL.md"
        text = path.read_text(encoding="utf-8")
        path.write_text(
            text.replace('name: "harbor-widgets"', 'name: "harbor-widgets\\n"'),
            encoding="utf-8",
        )
        self.assert_error("must use a-z, 0-9 and single hyphens")

    def test_duplicate_readme_row(self) -> None:
        self.add_skill()
        path = self.root / "README.md"
        row = "| [harbor-widgets](skills/harbor-widgets/SKILL.md) | Configure widgets in Harbor |"
        path.write_text(
            path.read_text(encoding="utf-8").replace(row, row + "\n" + row),
            encoding="utf-8",
        )
        self.assert_error("lists `harbor-widgets` more than once")

    def test_stale_readme_row(self) -> None:
        readme = README.replace(
            "|-------|------------|",
            "|-------|------------|\n| [harbor-gone](skills/harbor-gone/SKILL.md) | Gone |",
        )
        (self.root / "README.md").write_text(readme, encoding="utf-8")
        self.assert_error("lists `harbor-gone`, which has no directory")

    def test_fix_keeps_edited_rows(self) -> None:
        self.add_skill()
        path = self.root / "README.md"
        edited = path.read_text(encoding="utf-8").replace(
            "Configure widgets in Harbor |", "Hand-written summary |"
        )
        path.write_text(edited, encoding="utf-8")
        self.add_skill("harbor-other")
        text = path.read_text(encoding="utf-8")
        self.assertIn("Hand-written summary |", text)
        self.assertIn("[harbor-other]", text)
        self.assertEqual(self.errors(), [])


class CheckVersionsTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / ".claude-plugin").mkdir()
        self.write(".claude-plugin/plugin.json", {"name": "p", "version": "0.1.0"})
        self.write(
            ".claude-plugin/marketplace.json",
            {"name": "m", "plugins": [{"name": "p", "source": "./"}]},
        )

    def write(self, path: str, data: dict) -> None:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data), encoding="utf-8")

    def errors(self, tag: str | None = None) -> list[str]:
        return check_versions.check(self.root, tag, None)[0]

    def test_consistent(self) -> None:
        self.assertEqual(self.errors(), [])
        self.assertEqual(self.errors("v0.1.0"), [])

    def test_tag_mismatch(self) -> None:
        self.assertIn("Expected v0.1.0", self.errors("v0.2.0")[0])
        self.assertIn("Expected v0.1.0", self.errors("0.1.0")[0])

    def test_version_must_be_semver(self) -> None:
        self.write(".claude-plugin/plugin.json", {"name": "p", "version": "1.0"})
        self.assertIn("must be semver", self.errors()[0])

    def test_missing_version(self) -> None:
        self.write(".claude-plugin/plugin.json", {"name": "p"})
        self.assertIn("must be semver", self.errors()[0])

    def test_marketplace_entry_version(self) -> None:
        self.write(
            ".claude-plugin/marketplace.json",
            {"name": "m", "plugins": [{"name": "p", "source": "./", "version": "0.1.0"}]},
        )
        self.assertIn("remove `version` from the plugin entry", self.errors()[0])

    def test_marketplace_entry_name(self) -> None:
        self.write(
            ".claude-plugin/marketplace.json",
            {"name": "m", "plugins": [{"name": "q", "source": "./"}]},
        )
        self.assertIn("must equal the plugin name", self.errors()[0])

    def test_semver_rejects_trailing_newline(self) -> None:
        self.write(".claude-plugin/plugin.json", {"name": "p", "version": "0.1.0\n"})
        self.assertIn("must be semver", self.errors()[0])

    def test_missing_marketplace(self) -> None:
        (self.root / ".claude-plugin/marketplace.json").unlink()
        self.assertIn("marketplace.json: file is missing", self.errors()[0])

    def test_invalid_marketplace_reports_once(self) -> None:
        (self.root / ".claude-plugin/marketplace.json").write_text("{", encoding="utf-8")
        errors = self.errors()
        self.assertEqual(len(errors), 1)
        self.assertIn("invalid JSON", errors[0])

    def test_tag_from_github_environment(self) -> None:
        env = {"GITHUB_REF_TYPE": "tag", "GITHUB_REF_NAME": "v0.2.0"}
        self.assertEqual(check_versions.resolve_tag(None, env), "v0.2.0")
        self.assertEqual(check_versions.resolve_tag("v9.9.9", env), "v9.9.9")
        branch = {"GITHUB_REF_TYPE": "branch", "GITHUB_REF_NAME": "main"}
        self.assertIsNone(check_versions.resolve_tag(None, branch))

    def git(self, *args: str) -> None:
        subprocess.run(
            ["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@example.com",
             "-c", "commit.gpgsign=false", *args],
            check=True,
            capture_output=True,
        )

    def commit_skill_change(self) -> None:
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.git("switch", "-q", "-c", "work")
        (self.root / "skills/harbor-widgets").mkdir(parents=True)
        (self.root / "skills/harbor-widgets/SKILL.md").write_text("x\n", encoding="utf-8")

    def test_bump_notice_when_skills_change(self) -> None:
        self.commit_skill_change()
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "skill")
        errors, notices = check_versions.check(self.root, None, "main")
        self.assertEqual(errors, [])
        self.assertIn("version is still 0.1.0", notices[0])

    def test_no_bump_notice_after_version_change(self) -> None:
        self.commit_skill_change()
        self.write(".claude-plugin/plugin.json", {"name": "p", "version": "0.2.0"})
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "skill and release")
        self.assertEqual(check_versions.check(self.root, None, "main"), ([], []))

    def test_no_bump_notice_without_skill_change(self) -> None:
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.assertEqual(check_versions.check(self.root, None, "main"), ([], []))

    def test_unknown_base_is_a_notice(self) -> None:
        errors, notices = check_versions.check(self.root, None, "origin/none")
        self.assertEqual(errors, [])
        self.assertIn("could not diff against origin/none", notices[0])

    def test_other_manifest_mismatch(self) -> None:
        self.write(".codex-plugin/plugin.json", {"name": "p", "version": "0.2.0"})
        self.assertIn("differs from", self.errors()[0])


if __name__ == "__main__":
    unittest.main()
