---
name: harbor-api
description: Calls, scripts and debugs the Harbor and 8gcr (8gears Container Registry) REST API v2.0. Use when scripting Harbor with curl, finding an endpoint, using swagger.yaml, paging with page_size, writing q= filters, or reading 401, 403 or 422 errors.
license: Apache-2.0
compatibility: Needs curl and jq. scripts/build-endpoint-index.py needs python3, plus PyYAML or uv for YAML specs.
---

# Harbor REST API v2.0

Applies to Harbor and 8gcr, which share `/api/v2.0`. 8gcr and its commercial extensions add endpoints missing from the public swagger.yaml, so the instance's `<HARBOR_URL>/swagger.json` wins over this skill. Done: right endpoint, proven identity, every page read, result re-checked.

## Docs

- [references/endpoints.md](references/endpoints.md): which operation does a task.
- [swagger.yaml](https://github.com/container-registry/container-registry/blob/main/api/v2.0/swagger.yaml): parameters and bodies by operationId.
- [references/query-syntax.md](references/query-syntax.md): `q`, `sort`, paging.
- [references/recipes.md](references/recipes.md): tested requests.
- [references/gotchas.md](references/gotchas.md): read when a call returns 403, 404, 412 or an unexpected list, or when using OIDC users.
- [Configure User Authentication](https://container-registry.com/docs/2.16/administration-manual/authentication-management/user-authentication/index.md): which credential works in which auth mode. Other versions: [llms.txt](https://container-registry.com/llms.txt).

## Workflow

1. Have the user export `HARBOR_URL`, `HARBOR_USER`, `HARBOR_PASS`. Never ask for a secret in chat.
2. Run `scripts/harbor-api.sh --anonymous /systeminfo`, then `/users/current` and `/systeminfo` with credentials.
3. Find the operation in endpoints.md (else the instance's `/swagger.json`), read its parameters in the spec, and call it with `scripts/harbor-api.sh` (see `--help`; `--all` for lists).
4. Ask before any write on a shared instance. `GET` and show the exact target before a `DELETE`.

## Gotchas

- No credentials still returns 200 with public objects only. Check `/users/current` first.
- An unknown `q` or `sort` key is ignored and the list returns unfiltered. Check `total` before acting.
- `page_size` defaults to 10; above 100 most lists return 422.
- A repository name with a slash is encoded twice: `a/b` becomes `a%252Fb`.

## Verify

Re-read after acting: `count` equals `total`, a `GET` after a write, a 404 after a delete. Report endpoints, account, changes, and what was not checked.

Related: [harbor-configure](../harbor-configure/SKILL.md) for settings and auth mode; `harbor-robot-accounts` for the account a script runs as.
If the user reports wrong or missing guidance, read [references/skill-feedback.md](references/skill-feedback.md).
