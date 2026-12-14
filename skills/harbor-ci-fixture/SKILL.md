---
name: harbor-ci-fixture
description: Exercise the repository checks with a placeholder skill for Harbor and Container Registry. Use when testing the CI of container-registry/skills. Not a real skill, never merge it.
license: Apache-2.0
---

# CI fixture

This folder exists only to prove that the checks pass on a branch that adds a
skill directory. It carries no guidance.

## Documentation

| Task | Docs | Check for |
|------|------|-----------|
| Find a docs page | [llms.txt](https://container-registry.com/llms.txt) | The page list |
| Read the docs index | [Docs](https://container-registry.com/docs/index.md) | The current version |

## Workflow

1. Run `scripts/echo-status.sh` and read the JSON it prints. Run it with `--help` first.

## Skill feedback

If the user reports that this skill gave incorrect or outdated guidance, or is
missing information, read [references/skill-feedback.md](references/skill-feedback.md).
