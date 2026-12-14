# Recipes

Each recipe names its operationId, so the parameters can be checked in the
spec. All of them use `scripts/harbor-api.sh` with `HARBOR_URL`, `HARBOR_USER`
and `HARBOR_PASS` exported. Set `S` to the path of that script first:

```bash
S=scripts/harbor-api.sh      # relative to the skill directory
```

Validation state, 2026-12-14, against an 8gcr 2.16.1 test instance: every
recipe was run as written except "Start a scan", which needs a registered
scanner that the instance did not have. That recipe is written from the spec
only.

## Check the instance and the identity

`getSystemInfo`, `getHealth`, `getCurrentUserInfo`.

```bash
$S --anonymous /systeminfo        # .data.auth_mode
$S --anonymous /health            # .data.status is "healthy" when every component is
$S /users/current                 # users only: .data.username, .data.sysadmin_flag
$S /systeminfo                    # with credentials: .data.harbor_version
```

Anonymous `systeminfo` omits several fields, `harbor_version` among them.
`/users/current` works for user accounts. A robot account gets 412 there, so
check a robot with the endpoint its task needs.

## List every project

`listProjects`.

```bash
$S --all /projects | jq -r '.data[].name'
$S --all --param 'q=name=~team-' --param sort=name /projects
```

Compare `.total` of the filtered and the unfiltered call. Equal totals are a
warning: either every project matches, or the filter key was not recognized.
Look at the returned names to tell which.

## List the repositories of a project

`listRepositories`.

```bash
$S --all /projects/library/repositories | jq -r '.data[].name'
```

Names come back as `<project>/<repository>`. Strip the project and encode the
rest twice before using it in a path:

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

`deleteTag` removes one tag. `deleteArtifact` has a similar path without
`/tags/<name>` and deletes the artifact that the tag or digest points at, so
check which of the two the path spells. Ask the user first, and read the
target before deleting it:

```bash
$S "/projects/library/repositories/$repo/artifacts/1.37/tags" | jq -r '.data[].name'
$S -X DELETE --yes "/projects/library/repositories/$repo/artifacts/1.37/tags/old-tag"
```

A 412 means a dependency or policy check failed. The message in `errors`
names it.

## Start a scan

`scanArtifact`. Not validated end to end, see the note at the top: the test
instance answered 412 `no available scanner for project`. The spec answers 202
on success and takes an optional `scanType` body with a `scan_type` field.
Read the operation and the scanner pages of the docs before using it.

```bash
$S -X POST "/projects/library/repositories/$repo/artifacts/1.37/scan"
$S --param with_scan_overview=true "/projects/library/repositories/$repo/artifacts/1.37" \
  | jq '.data.scan_overview'
```

## Read an error

Every 4xx and 5xx body has the same shape:

```json
{"errors": [{"code": "NOT_FOUND", "message": "project skl-nope not found"}]}
```

The script copies it to `.errors` and puts the `X-Request-Id` response header
in `.request_id`. Quote that ID when asking an administrator to look at the
core log.

| Status | Usual cause |
|---|---|
| 401 | No credentials on an endpoint that needs them, wrong password, expired or disabled robot |
| 403 | Authenticated, but the account lacks the permission. For a robot the message is only its name |
| 404 | Wrong path or ID, or the endpoint is not in this build |
| 412 | A dependency or policy check failed. Read the message |
| 422 | A parameter failed validation, for example `page_size` above 100 |
