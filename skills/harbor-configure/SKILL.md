---
name: harbor-configure
description: Read, change, or troubleshoot settings of Harbor or 8gcr (8gears Container Registry) by API. Use for /configurations, feature toggles, auth mode, OIDC, LDAP, Active Directory, read-only mode, project creation, session timeout, CONFIG_OVERWRITE_JSON.
license: Apache-2.0
compatibility: Needs curl and jq. scripts/build-config-keys.py needs python3, plus PyYAML or uv for YAML specs.
---

# Configuring a running Harbor

Applies to Harbor and 8gcr. `/api/v2.0/features`, the default project and the commercial section of the toggles are 8gcr additions, and commercial features need a license. Settings live in configuration keys (`/api/v2.0/configurations`), feature toggles (`/api/v2.0/features`), or core environment variables the API cannot change. Done means a change in the right place, read back from the instance, sent only after the user agreed.

## Docs

- [System Settings](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/system-settings/index.md): key of each field, defaults, default project rules.
- [Optional Features](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/optional-features/index.md): feature keys, environment variables, "Effective State and Locks".
- [references/docs.md](references/docs.md): read for authentication (OIDC, LDAP, UAA), audit log, runtime and session pages.
- [llms.txt](https://container-registry.com/llms.txt): pages for the instance's version (`harbor_version` in `/api/v2.0/systeminfo`).

## Workflow

1. Have the user export `HARBOR_URL`, `HARBOR_USER`, `HARBOR_PASS` (system admin). Never ask for secrets in chat; pass secret settings as `KEY=@path`.
2. Read first: `scripts/harbor-config.sh get` and `scripts/harbor-config.sh features` (`--help` lists commands). Do not print raw `GET /configurations`; it can hold secrets.
3. Locate the key: in `get` it is a configuration key, in `features` a toggle (read [references/features.md](references/features.md)). Find others in [references/config-keys.md](references/config-keys.md), else read [references/deployment-settings.md](references/deployment-settings.md).
4. Plan with `set KEY=VALUE` or `feature-set KEY true|false`, or `diff file.json` and `set --file file.json`. Without `--apply` nothing is sent.
5. Show the plan and ask before `--apply`; settings act on every user at once. Before an auth mode switch read [references/auth-oidc.md](references/auth-oidc.md) or [references/auth-ldap.md](references/auth-ldap.md).

## Gotchas

- From 2.16 a feature key sent to `/configurations` answers 400 `is a feature toggle` (on 2.15 it belongs there).
- The auth mode switches only while no users besides `admin` exist. Put deleting users to the user; ping the provider first.
- `"editable": false` means an environment variable or `CONFIG_OVERWRITE_JSON` locks it. Change it in the deployment.
- Read-only mode blocks every push, tag and delete. Agree a window and switch it off afterwards.
- Read [references/gotchas.md](references/gotchas.md) for write-only secrets, OIDC scopes, default project and robot prefix.

## Verify

`applied` proves the value is stored, not the behaviour. Check one dependent effect: `GET /api/v2.0/systeminfo` with credentials (`auth_mode`, `read_only`, `features`), a test push, or a sign-in in a private window. Report keys changed (old and new), what was tested, and what was not.

Related: [harbor-deploy-helm](../harbor-deploy-helm/SKILL.md) and [harbor-deploy-compose](../harbor-deploy-compose/SKILL.md) for install-time values and environment variables. `harbor-robot-accounts` covers robots, `harbor-api` other endpoints.
If the user reports wrong or missing guidance, read [references/skill-feedback.md](references/skill-feedback.md).
