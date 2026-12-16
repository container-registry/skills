# Container Registry skills

[Agent Skills](https://agentskills.io) for Harbor and [8gears Container Registry](https://container-registry.com/), the Harbor distribution also known as 8gcr and Harbor Next. Each skill tells a coding agent which page of the [Container Registry docs](https://container-registry.com/docs/) to read for a task, which mistakes to avoid, and how to verify the result.

## Harbor and 8gears Container Registry

The skills cover upstream [Harbor](https://goharbor.io/) and 8gears Container Registry (8gcr). 8gcr is a distribution of Harbor built by Harbor maintainers and contributors at 8gears, with the same API and clients as Harbor. Source, releases, the Helm chart and the compose file live in [container-registry/container-registry](https://github.com/container-registry/container-registry).

8gcr is Apache 2.0, with optional commercial extensions that need a license when enabled, such as Federated Robot Accounts and Package Repositories (beta). Other beta features, such as Model Sync from Hugging Face, are free for the community to test and improve. The repository README marks which features are commercial and which are beta.

Each skill says which product it applies to and where 8gcr differs from Harbor.

## Installing

### Claude Code

Add this repository as a plugin marketplace and install the plugin:

```
/plugin marketplace add container-registry/skills
/plugin install container-registry@container-registry
```

Claude Code 2.1.275 and later can do both in one step:

```
/plugin install container-registry --marketplace container-registry/skills
```

Skills are then available as `/container-registry:<skill-name>` and load on their own when a request matches.

### npx skills

The [`npx skills`](https://github.com/vercel-labs/skills) CLI installs into the agent it detects. Pass `-a` to choose one, for example `codex`, `cursor` or `opencode`, and `-s` to install a single skill:

```sh
npx skills add container-registry/skills
npx skills add container-registry/skills -a codex -s <skill-name>
```

### GitHub CLI

[`gh skill`](https://cli.github.com/manual/gh_skill) ships with recent releases of the GitHub CLI. Run `gh skill install --help` for the supported `--agent` values:

```sh
gh skill install container-registry/skills
```

### Clone and copy

A skill is a plain folder. Clone this repository and copy the folders you want from `skills/` into the directory your agent reads:

| Agent | Skill directory | Docs |
|-------|-----------------|------|
| Claude Code | `~/.claude/skills/` | [docs](https://code.claude.com/docs/en/skills) |
| Codex | `~/.agents/skills/` | [docs](https://developers.openai.com/codex/skills) |
| Cursor | `~/.agents/skills/` or `~/.cursor/skills/` | [docs](https://cursor.com/docs/skills) |
| OpenCode | `~/.agents/skills/` or `~/.config/opencode/skills/` | [docs](https://opencode.ai/docs/skills) |

Use the same path without `~/` inside a project to install for that project only.

## Skills

Agents load a skill when a request matches its description. Each row links to the skill's `SKILL.md`.

<!-- skills:start -->

| Skill | Useful for |
|-------|------------|
| [harbor-deploy-helm](skills/harbor-deploy-helm/SKILL.md) | Installs, upgrades and troubleshoots Harbor or 8gcr (8gears Container Registry, Harbor Next) on Kubernetes with the 8gcr Helm chart |

<!-- skills:end -->

The table has one row per directory under `skills/`, and CI fails when the two disagree.

## Versions

The plugin version is the `version` field in [`.claude-plugin/plugin.json`](.claude-plugin/plugin.json). A release is a pull request that raises it, followed by a `v<version>` tag on the merge commit. Claude Code delivers an update only when that version changes, so merged skills reach plugin users with the next release. `npx skills` and `gh skill` install from the commit you ask for.

Skills do not carry Harbor or chart version numbers. They tell the agent to look the version up when it runs.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) for the rules and [skills/README.md](skills/README.md) for how to add a skill. Run `task ci` before opening a pull request.

## License

[Apache-2.0](LICENSE)
