# Recipes

Each recipe names its operationId for lookup in the spec. Export `HARBOR_URL`,
`HARBOR_USER`, `HARBOR_PASS`, then from the skill directory: `S=scripts/harbor-api.sh`.

Validated 2026-12-14 on an 8gcr 2.16.1 test instance, except two spec-only
parts: "Start a scan" (no scanner registered) and double encoding of nested
repository names (the instance also accepted single encoding).

## Check the instance and the identity

`getSystemInfo`, `getHealth`, `getCurrentUserInfo`.
```bash
$S --anonymous /systeminfo        # .data.auth_mode
$S --anonymous /health            # .data.status is "healthy" when every component is
$S /users/current                 # users only: .data.username, .data.sysadmin_flag
$S /systeminfo                    # with credentials: .data.harbor_version
```

Anonymous `systeminfo` omits `harbor_version` and other fields. A robot gets
412 from `/users/current`; check it with the endpoint its task needs.

## List every project

`listProjects`.
```bash
$S --all /projects | jq -r '.data[].name'
$S --all --param 'q=name=~team-' --param sort=name /projects
```

Equal `.total` with and without the filter is a warning: every project
matched, or the key was ignored. Check the returned names.

## List the repositories of a project

`listRepositories`.
```bash
$S --all /projects/library/repositories | jq -r '.data[].name'
```

Names come back as `<project>/<repository>`. Strip the project, encode the rest twice:
```bash
repo=$(jq -rn --arg r 'nested/app' '$r | @uri | @uri')    # nested%252Fapp
```

## Find the artifact behind a tag

`listArtifacts`, `getArtifact`.
```bash
$S --param 'q=tags=1.37' --param with_tag=true \
  "/projects/library/repositories/$repo/artifacts" \
  | jq '.data[] | {digest, tags: [.tags[].name]}'
$S "/projects/library/repositories/$repo/artifacts/1.37"   # reference: tag or digest
```

## List the tags of an artifact

`listTags`.
```bash
$S --all "/projects/library/repositories/$repo/artifacts/1.37/tags" | jq -r '.data[].name'
```

## Delete one tag

`deleteTag`. `deleteArtifact` has the same path without `/tags/<name>` and
deletes the whole artifact, so check the path. Ask the user, read the target first:

```bash
$S "/projects/library/repositories/$repo/artifacts/1.37/tags" | jq -r '.data[].name'
$S -X DELETE --yes "/projects/library/repositories/$repo/artifacts/1.37/tags/old-tag"
```

A 412 means a dependency or policy check failed; `errors` names it.

## Start a scan

`scanArtifact`. Spec-only: the test instance answered 412 `no available
scanner for project`. Success is 202; optional body `{"scan_type": ...}`.

```bash
$S -X POST "/projects/library/repositories/$repo/artifacts/1.37/scan"
$S --param with_scan_overview=true "/projects/library/repositories/$repo/artifacts/1.37" \
  | jq '.data.scan_overview'
```

## Read an error

Every 4xx and 5xx body looks like
`{"errors": [{"code": "NOT_FOUND", "message": "project skl-nope not found"}]}`.

The script puts it in `.errors` and `X-Request-Id` in `.request_id`; quote
that ID when asking an admin to check the core log.

| Status | Usual cause |
|---|---|
| 401 | No credentials on an endpoint that needs them, wrong password, expired or disabled robot |
| 403 | Authenticated, but the account lacks the permission. For a robot the message is only its name |
| 404 | Wrong path or ID, or the endpoint is not in this build |
| 412 | A dependency or policy check failed. Read the message |
| 422 | A parameter failed validation, for example `page_size` above 100 |
