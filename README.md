# Container Registry skills

[Agent Skills](https://agentskills.io) for [Container Registry](https://container-registry.com/), the Harbor distribution also known as 8gcr and Harbor Next. Each skill tells a coding agent which page of the [Container Registry docs](https://container-registry.com/docs/) to read for a task, which mistakes to avoid, and how to verify the result.

Most of the guidance also applies to upstream [Harbor](https://goharbor.io/). Skills say where Container Registry differs.

## Install

Claude Code:

```
/plugin marketplace add container-registry/skills
/plugin install container-registry@container-registry
```

Claude Code 2.1.275 and later can do both with `/plugin install container-registry --marketplace container-registry/skills`. Skills then load when a request matches, or run as `/container-registry:<skill-name>`.

[`npx skills`](https://github.com/vercel-labs/skills) installs into the agent it detects. `-a` picks the agent (`codex`, `cursor`, `opencode`), `-s` picks one skill:

```sh
npx skills add container-registry/skills
npx skills add container-registry/skills -a codex -s <skill-name>
```

The GitHub CLI has [`gh skill`](https://cli.github.com/manual/gh_skill): `gh skill install container-registry/skills`. See `gh skill install --help` for `--agent` values.

To install by hand, copy folders from `skills/` into your agent's skill directory. Use the same path without `~/` for a single project.

| Agent | Skill directory | Docs |
|-------|-----------------|------|
| Claude Code | `~/.claude/skills/` | [docs](https://code.claude.com/docs/en/skills) |
| Codex | `~/.agents/skills/` | [docs](https://developers.openai.com/codex/skills) |
| Cursor | `~/.agents/skills/` or `~/.cursor/skills/` | [docs](https://cursor.com/docs/skills) |
| OpenCode | `~/.agents/skills/` or `~/.config/opencode/skills/` | [docs](https://opencode.ai/docs/skills) |

## Skills

<!-- skills:start -->

| Skill | Useful for |
|-------|------------|
| [harbor-api](skills/harbor-api/SKILL.md) | Calls, scripts and debugs the Harbor and 8gcr (8gears Container Registry) REST API v2.0 |
| [harbor-configure](skills/harbor-configure/SKILL.md) | Read, change, or troubleshoot settings of Harbor or 8gcr (8gears Container Registry) by API. Use for /configurations, feature toggles, auth mode, OIDC, LDAP, Active Directory, read-only mode, project creation, session timeout, CONFIG_OVERWRITE_JSON |
| [harbor-credential-provider](skills/harbor-credential-provider/SKILL.md) | Installs, verifies, debugs and removes the harbor-credential-provider kubelet plugin so Kubernetes pods pull from Harbor or 8gcr with service account tokens |
| [harbor-deploy-compose](skills/harbor-deploy-compose/SKILL.md) | Install, upgrade, or troubleshoot Harbor and 8gcr (8gears Container Registry) on one host with the 8gcr compose file |
| [harbor-deploy-helm](skills/harbor-deploy-helm/SKILL.md) | Installs, upgrades and troubleshoots Harbor or 8gcr (8gears Container Registry, Harbor Next) on Kubernetes with the 8gcr Helm chart |
| [harbor-robot-accounts](skills/harbor-robot-accounts/SKILL.md) | Create, scope, rotate and remove robot accounts in Harbor and 8gcr (8gears Container Registry) |
| [harbor-workload-identity-federation](skills/harbor-workload-identity-federation/SKILL.md) | Set up or debug secretless push and pull to 8gcr (8gears Container Registry) with Federated Robot Accounts, not in upstream Harbor |

<!-- skills:end -->

CI fails when this table and the folders under `skills/` disagree.

## Versions

The plugin version is `version` in [`.claude-plugin/plugin.json`](.claude-plugin/plugin.json). Claude Code delivers an update only when it changes, so merged skills reach plugin users with the next release. `npx skills` and `gh skill` install whatever commit you ask for.

Skills carry no Harbor or chart version numbers. They tell the agent to look the version up.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and [skills/README.md](skills/README.md). Run `task ci` before opening a pull request.

## License

[Apache-2.0](LICENSE)
