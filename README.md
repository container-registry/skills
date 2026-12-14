# Container Registry skills

[Agent Skills](https://agentskills.io) for [Container Registry](https://container-registry.com/), the Harbor distribution also known as 8gcr and Harbor Next. Each skill tells a coding agent which page of the [Container Registry docs](https://container-registry.com/docs/) to read for a task, which mistakes to avoid, and how to verify the result.

Most of the guidance also applies to upstream [Harbor](https://goharbor.io/). Skills say where Container Registry differs.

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
| [harbor-api](skills/harbor-api/SKILL.md) | Calls, scripts and debugs the Harbor and 8gcr (8gears Container Registry) REST API v2.0 |
| [harbor-configure](skills/harbor-configure/SKILL.md) | Read, change, or troubleshoot settings of Harbor or 8gcr (8gears Container Registry) by API. Use for /configurations, feature toggles, auth mode, OIDC, LDAP, Active Directory, read-only mode, project creation, session timeout, CONFIG_OVERWRITE_JSON |
| [harbor-credential-provider](skills/harbor-credential-provider/SKILL.md) | Install, verify, debug, or remove the harbor-credential-provider kubelet plugin so Kubernetes pods pull images from Harbor or Container Registry (8gcr, 8gears Container Registry) with service account tokens instead of imagePullSecrets |
| [harbor-deploy-compose](skills/harbor-deploy-compose/SKILL.md) | Install, upgrade, or troubleshoot Harbor and 8gcr (8gears Container Registry) on one host with the 8gcr compose file |
| [harbor-deploy-helm](skills/harbor-deploy-helm/SKILL.md) | Installs, upgrades and troubleshoots Harbor or 8gcr (8gears Container Registry, Harbor Next) on Kubernetes with the 8gcr Helm chart |
| [harbor-robot-accounts](skills/harbor-robot-accounts/SKILL.md) | Create, scope, rotate and remove robot accounts in Harbor and 8gcr (8gears Container Registry) |
| [harbor-workload-identity-federation](skills/harbor-workload-identity-federation/SKILL.md) | Set up or debug secretless push and pull to 8gcr (8gears Container Registry) with Federated Robot Accounts, not in upstream Harbor |

<!-- skills:end -->

The table has one row per directory under `skills/`, and CI fails when the two disagree.

## Versions

The plugin version is the `version` field in [`.claude-plugin/plugin.json`](.claude-plugin/plugin.json). A release is a pull request that raises it, followed by a `v<version>` tag on the merge commit. Claude Code delivers an update only when that version changes, so merged skills reach plugin users with the next release. `npx skills` and `gh skill` install from the commit you ask for.

Skills do not carry Harbor or chart version numbers. They tell the agent to look the version up when it runs.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) for the rules and [skills/README.md](skills/README.md) for how to add a skill. Run `task ci` before opening a pull request.

## License

[Apache-2.0](LICENSE)
