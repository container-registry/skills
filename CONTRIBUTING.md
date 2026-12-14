# Contributing

Keep skills small. A skill helps an agent find the right documentation page and avoid known mistakes, and the docs stay the only copy of the facts.

## Rules

1. Route to the docs. Link the page that owns a fact and say what to look for on it.
2. Read the page before you cite it and confirm it supports the guidance. A URL that resolves is not enough.
3. Link container-registry.com pages by their markdown route, which ends in `index.md`, because not every agent negotiates content types. `https://container-registry.com/llms.txt` is the root index. The README and the manifests use the HTML routes, since people read those.
4. Do not copy API signatures, limits, config keys or long examples that the docs own. They go stale with the next release.
5. If the docs lack what a skill needs, say so in the pull request and get the docs fixed first. Do not fill the gap from memory.
6. Use public sources only: the published docs, public repositories and upstream Harbor docs. Nothing from private repositories or internal notes. No credentials, internal hostnames or customer data in skills, scripts, tests or eval fixtures.
7. Never write a Harbor, chart or image version number into a skill. Tell the agent how to look it up. Docs URLs are the exception, because the docs site has no unversioned route. See [skills/README.md](skills/README.md#docs-links).
8. Every new or changed `description` comes with trigger queries in `evals/triggers.json`: about 20, half that should load the skill and half near-misses that should not.

## Adding or changing a skill

[skills/README.md](skills/README.md) has the steps, the layout of a skill folder and the checklist reviewers use. Start from [templates/skill.md](templates/skill.md).

Open one pull request per skill. In the description, state what the skill covers, the sources you read, what you validated and how, and what you could not validate.

## Checks

CI runs the tasks in [Taskfile.yml](Taskfile.yml). Run them locally with [Task](https://taskfile.dev/):

```sh
task ci        # every offline check
task fix       # render skill-feedback.md copies and add missing README rows
task links     # external link check, needs lychee
task secrets   # credential scan, needs gitleaks
```

`task ci` needs [uv](https://docs.astral.sh/uv/), a GitHub CLI recent enough to have `gh skill`, [Claude Code](https://code.claude.com/docs/en/overview) for `claude plugin validate`, and [shellcheck](https://www.shellcheck.net/). None of the checks calls a model or needs a login. CI pins the Claude Code version in `.github/workflows/validate.yml`. Raise it there in its own pull request.

| Task | Fails on |
|------|----------|
| `validate` | Frontmatter keys outside the Agent Skills spec, a `name` that breaks the naming rules or differs from its directory, a missing `license: Apache-2.0`, a description over 1024 characters or without a "Use for" or "Use when" sentence, a `SKILL.md` over 500 lines, a "When to use" heading in the body, a broken or too deep relative link, an unlinked file in `references/`, a container-registry.com link that does not end in `/index.md` and is not `/llms.txt`, a `skill-feedback.md` that differs from the template, a shell script without the `.sh` suffix, a skill without a README row, a duplicate README row |
| `versions` | A missing `.claude-plugin/marketplace.json`, a manifest whose version differs from `.claude-plugin/plugin.json`, or a pushed tag that is not `v<version>` |
| `spec` | Anything `gh skill publish --dry-run` rejects |
| `plugin` | Anything `claude plugin validate . --strict` rejects |
| `shellcheck` | Any shellcheck finding in a `*.sh` file |
| `test` | A failing test in `.github/scripts/tests/` or in a skill's `tests/` |

`validate` also prints warnings that do not fail the run: a `SKILL.md` over 200 lines, a reference over 300 lines without a table of contents, a skill without `evals/triggers.json`, and `scripts/` without a test.

## Commits

Use [Conventional Commits](https://www.conventionalcommits.org/) and sign off each commit with `git commit -s` ([DCO](https://developercertificate.org/)).

## Releases

A release is its own pull request that raises `version` in `.claude-plugin/plugin.json`. After it merges, a maintainer tags the merge commit `v<version>`. CI fails on a tag that does not match.
