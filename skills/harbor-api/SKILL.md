---
name: harbor-api
description: Call, script, or debug the Harbor REST API v2.0 (Harbor, 8gcr, 8gears Container Registry). Use when scripting Harbor with curl, finding which endpoint does a task, generating a client from swagger.yaml, listing or filtering projects, repositories, artifacts and tags, paginating with page and page_size, writing q= filters and sort, or reading 401, 403 and 422 API errors. Use harbor-configure for system settings and authentication mode, and harbor-robot-accounts for robot credentials.
license: Apache-2.0
compatibility: Needs curl and jq. scripts/build-endpoint-index.py needs python3, plus PyYAML or uv for YAML specs.
---

# Harbor REST API v2.0

Harbor and 8gears Container Registry (8gcr) expose one REST API under
`/api/v2.0`, described by a Swagger 2.0 spec. A finished task here is a request
that hits the right endpoint with the right identity, returns every page, and
was checked against the instance. Your knowledge of the Harbor API may be
outdated, and 8gcr adds endpoints that upstream Harbor does not have. Read the
spec of the instance you are calling before writing a request. The spec is the
source of truth over this skill.

## Documentation

Docs links point at the 2.16 tree. Take the minor version of the instance from
`harbor_version` in `GET /api/v2.0/systeminfo` and use the matching tree when
[llms.txt](https://container-registry.com/llms.txt) lists one.

| Task | Source | Check for |
|------|--------|-----------|
| Find the endpoint for a task | [references/endpoints.md](references/endpoints.md) | Tag, method, path and operationId of all operations in the public spec |
| Read parameters, bodies and response codes | [swagger.yaml](https://github.com/container-registry/container-registry/blob/main/api/v2.0/swagger.yaml), or `<HARBOR_URL>/swagger.json` on the instance | The operation by its operationId, the `definitions` it references, shared `parameters` |
| Filter, sort and page a list | [references/query-syntax.md](references/query-syntax.md) | The five `q` patterns, `sort`, `page`, `page_size`, `X-Total-Count` |
| Copy a working request | [references/recipes.md](references/recipes.md) | Identity check, listing, artifacts by tag, tag delete, scan, health |
| Which credential works in which auth mode | [Configure User Authentication](https://container-registry.com/docs/2.16/administration-manual/authentication-management/user-authentication/index.md) | "Credentials for the API and Command Line" |
| OIDC users calling the API | [Configure OIDC Authentication](https://container-registry.com/docs/2.16/administration-manual/authentication-management/user-authentication/oidc-authentication/configure-oidc-authentication/index.md) | "CLI Secret Validity": the short list of calls a CLI secret may make |
| Session cookies and 403 on writes | [Browser Session and Cross-Origin Protection](https://container-registry.com/docs/2.16/administration-manual/authentication-management/browser-session-and-cross-origin-protection/index.md) | "Cross-Origin Request Protection" |
| Browse the API in a browser | [HTTP Security and Webhook Egress](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/http-security-and-webhook-egress/index.md) | "API Documentation Page": `/devcenter-api-2.0` and the `API_DOCS_ENABLE` switch |

## Workflow

1. Ask for the base URL and for credentials to be exported as `HARBOR_URL`,
   `HARBOR_USER` and `HARBOR_PASS` in the shell. Do not ask the user to paste a
   password or robot secret into the chat, and do not write one into a file or
   a command line. The script refuses an `http://` URL unless
   `HARBOR_ALLOW_HTTP=1` is set, because the credentials would travel
   unencrypted. Set it for local test instances only.
2. Check reachability and identity before anything else:
   `scripts/harbor-api.sh --anonymous /systeminfo` for the auth mode, then
   `scripts/harbor-api.sh /users/current` to prove the credentials work, and
   `scripts/harbor-api.sh /systeminfo` with credentials for `harbor_version`,
   which the anonymous answer leaves out. A robot account is not a user: `/users/current` answers 412 for it
   (observed on 2.16.1). For a robot, call the endpoint the task needs and
   read the status.
3. Find the endpoint in [references/endpoints.md](references/endpoints.md).
   If the task is not there, the instance may still have it: fetch
   `<HARBOR_URL>/swagger.json` and search that.
4. Read the operation in the spec for its parameters and body. Do not guess
   field names from memory.
5. Call it with `scripts/harbor-api.sh`. Run it with `--help` first; there is
   no need to read its source. Use `--all` for lists, `--param` for query
   parameters so they are URL-encoded, and branch on the `status` field of the
   JSON it prints.
6. Ask the user before any `POST`, `PUT`, `PATCH` or `DELETE` on an instance
   that other people use. Before a `DELETE`, `GET` the exact target and show
   it to the user. The script refuses `DELETE` without `--yes`, which only
   makes the delete a deliberate step. It does not check that a `GET` came
   first.

Plain curl works the same way. Keep the password out of the arguments, for
example with `curl -K -` reading `user = "name:secret"` from stdin, as the
script does.

## Gotchas

- **A request without credentials can answer 200.** The spec allows anonymous
  calls (`security` lists `basic` and an empty requirement), and list
  endpoints then return public objects only. A script with an empty password
  variable gets a short list and no error. Prove the identity with
  `GET /users/current` first. Wrong credentials answer 401.
- **An unknown key in `q` or `sort` is ignored, and the list comes back
  unfiltered.** Observed on 8gcr 2.16.1: `q=nosuchfield=1` on `/projects`
  returned every project with status 200. Check `X-Total-Count` against what
  you expect before acting on a filtered list, above all before deleting from
  it.
- **`page_size` defaults to 10 and stops at 100 on most lists.** A larger
  value answers 422. One audit log list allows up to 10000; the spec states
  the maximum per operation. Loop on `page` until you hold `X-Total-Count` items, or use
  `--all`.
- **Repository names with a slash are URL-encoded twice in the path.** The
  spec gives `a/b -> a%2Fb -> a%252Fb` for `{repository_name}`. The project
  is a separate path segment and is not part of `{repository_name}`.
- **A project named with digits is read as an ID.** Where the path takes
  `{project_name_or_id}`, send the header `X-Is-Resource-Name: true` to force
  a name.
- **Use Basic authentication, not a portal session.** Requests that carry a
  logged-in `sid` session cookie fall under the cross-origin rule: a `POST`,
  `PUT` or `DELETE` is refused with 403 unless `Sec-Fetch-Site` or `Origin`
  shows the same origin. Requests to `/api/` without a session cookie are not
  checked. When a script that reuses a browser session gets 403 on a write,
  suspect this rule before the account's permissions.
- **In OIDC mode a user's CLI secret reaches only a few endpoints.** It works
  for the calls a CLI or a replication makes, and other calls need a web
  session. Use a robot account or the built-in `admin` for automation there.
- **The public spec is not the instance's spec.** `swagger.yaml` on `main`
  describes the next release, and builds with commercial features serve more
  paths. On the 2.16.1 test instance `/swagger.json` listed 150 paths against
  141 in the repository file. When a path from the index answers 404, compare
  with `/swagger.json` before assuming a typo.
- **`q` is not the glob syntax of retention and replication rules.** `**`,
  `?` and `{a,b}` patterns belong to rule filters. `q` uses `k=v`, `k=~v`,
  ranges and space-separated lists.
- **`/api/v2.0/docs` is off by default.** The ReDoc page needs
  `API_DOCS_ENABLE=true` on core. The Swagger UI at `/devcenter-api-2.0` is
  always served by the portal.

## Verify

A request is correct when the script prints `"status":"ok"` and the data
matches a second, independent read: a `count` equal to `total` for lists, a
`GET` of the object after a write, a 404 after a delete. An `ok` on a list
does not prove the filter was applied or that the caller could see private
objects, so compare `total` with and without the filter and confirm the
identity.

`GET /ping` proves only that the API process answers. `GET /health` reports
each component. Neither needs credentials, so neither proves that a login
works.

Report which endpoints were called, with which account, what changed, and
what was not checked.

## Regenerating the endpoint index

[references/endpoints.md](references/endpoints.md) is generated. To rebuild it
for the instance in front of you, save `<HARBOR_URL>/swagger.json` and run
`python3 scripts/build-endpoint-index.py swagger.json --source "<host>, <date>"`
and redirect the output to the file. For the repository's YAML spec, run the
same command through `uv run`, which installs the YAML parser.
`python3 scripts/build-endpoint-index.py swagger.json --check references/endpoints.md`
exits 1 when the committed file is stale.

## Related skills

- [harbor-configure](../harbor-configure/SKILL.md): system settings, authentication mode and feature toggles
  through `/configurations` and `/features`.
- harbor-robot-accounts: creating the robot account a script should run as,
  and its permissions.

## Skill feedback

If the user reports that this skill gave incorrect or outdated guidance, or is
missing information, read [references/skill-feedback.md](references/skill-feedback.md).
