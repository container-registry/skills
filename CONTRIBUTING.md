# Contributing

A skill points an agent at the right docs page and warns it about known mistakes. The docs stay the only copy of the facts.

## Rules

1. Link the docs page that owns a fact and say what to look for there.
2. Read a page before citing it and check it supports the guidance. A URL that resolves is not enough.
3. Link container-registry.com pages by their markdown route, ending in `index.md`, since not every agent negotiates content types. `https://container-registry.com/llms.txt` is the root index. The README and manifests use HTML routes because people read them.
4. Do not copy API signatures, limits, config keys or long examples from the docs. They go stale.
5. If the docs lack something a skill needs, say so in the pull request and get the docs fixed first. Do not fill the gap from memory.
6. Use public sources only: published docs, public repositories, upstream Harbor docs. No credentials, internal hostnames or customer data in skills, scripts, tests or eval fixtures.
7. Never write a Harbor, chart or image version into a skill. Tell the agent how to look it up. Docs URLs are the exception, see [skills/README.md](skills/README.md#docs-links).
8. A new or changed `description` comes with about 20 trigger queries in `evals/triggers.json`, half that should load the skill and half near-misses.

## Pull requests

Follow [skills/README.md](skills/README.md) and start from [templates/skill.md](templates/skill.md). Open one pull request per skill and state what it covers, the sources you read, what you validated and how, and what you could not validate.

## Checks

CI runs the tasks in [Taskfile.yml](Taskfile.yml) with [Task](https://taskfile.dev/):

```sh
task ci        # every offline check
task fix       # render skill-feedback.md copies and add missing README rows
task links     # external link check, needs lychee
task secrets   # credential scan, needs gitleaks
```

`task ci` needs [uv](https://docs.astral.sh/uv/), a GitHub CLI with `gh skill`, [Claude Code](https://code.claude.com/docs/en/overview) and [shellcheck](https://www.shellcheck.net/). No check calls a model or needs a login. CI pins the Claude Code version in `.github/workflows/validate.yml`; raise it in its own pull request.

| Task | Fails on |
|------|----------|
| `validate` | Frontmatter keys outside the spec, a bad or mismatched `name`, missing `license: Apache-2.0`, a description over 250 characters or without "Use for"/"Use when", `SKILL.md` over 50 lines, a "When to use" heading, a broken or too deep relative link, an unlinked file in `references/`, a container-registry.com link not ending in `/index.md` and not `/llms.txt`, a stale `skill-feedback.md`, a shell script without `.sh`, a missing or duplicate README row |
| `versions` | A missing `.claude-plugin/marketplace.json`, a manifest version that differs from `.claude-plugin/plugin.json`, a pushed tag that is not `v<version>` |
| `spec` | Anything `gh skill publish --dry-run` rejects |
| `plugin` | Anything `claude plugin validate . --strict` rejects |
| `shellcheck` | Any finding in a `*.sh` file |
| `test` | A failing test in `.github/scripts/tests/` or a skill's `tests/` |

`validate` warns without failing on: `SKILL.md` over 40 lines, a reference over 300 lines without a table of contents, no `evals/triggers.json`, `scripts/` without a test.

## Commits and releases

Use [Conventional Commits](https://www.conventionalcommits.org/) and sign off with `git commit -s` ([DCO](https://developercertificate.org/)).

A release is its own pull request that raises `version` in `.claude-plugin/plugin.json`. After merge, a maintainer tags the merge commit `v<version>`. CI fails on a tag that does not match.
