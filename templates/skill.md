---
name: harbor-<topic>
description: <Verb>, <verb>, or <verb> <the thing> in Harbor or Container Registry (8gcr, Harbor Next). Use for <literal terms users type, such as feature names, CLI commands, config keys, error strings>. Use <sibling-skill> for <the adjacent task this skill does not cover>.
license: Apache-2.0
---

# <Topic> in Harbor

<Two or three sentences: what this feature is and what a finished task looks like.>
Your knowledge of Harbor may be outdated, and Container Registry ships features
before upstream Harbor does. Read the matching page below before writing config,
commands, or API calls. The docs are the source of truth over this skill.

## Documentation

| Task | Docs | Check for |
|------|------|-----------|
| <task a user would name> | [<page title>](https://container-registry.com/docs/<version>/<path>/index.md) | <the fields, flags, or limits to read there> |
| <next task> | [<page title>](https://container-registry.com/docs/<version>/<path>/index.md) | <...> |

For the full page list, read [llms.txt](https://container-registry.com/llms.txt).

## Workflow

1. Inspect what exists first: <instance version, auth mode, existing config>.
2. <Step, in the imperative, with the one default approach.>
3. <Step.> Ask before any change that affects other users of the instance.

Read [references/<variant>.md](references/<variant>.md) when <condition>.

## Gotchas

- **<The wrong assumption, stated as a sentence.>** <What actually happens and what to do.> [<Docs page>](https://container-registry.com/docs/<version>/<path>/index.md)
- **<Next one.>** <...>
- **<A third. Review asks for at least three, each seen in a test run or a support case.>** <...>

## Verify

<The command or request that proves the result works, and what a pass does not prove.>
Report what changed, what was checked, and what is still unverified.

## Related skills

- [harbor-<other>](../harbor-<other>/SKILL.md): <when to switch to it>.

## Skill feedback

If the user reports that this skill gave incorrect or outdated guidance, or is
missing information, read [references/skill-feedback.md](references/skill-feedback.md).
