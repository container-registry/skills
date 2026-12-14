---
name: harbor-robot-accounts
description: Create, scope, rotate, and remove robot accounts in Harbor (8gcr, 8gears Container Registry) for CI and automation. Use for system and project robot accounts, choosing the smallest permission set, robot secrets and refresh, expiry and duration, the robot$ name prefix, docker login or helm registry login with a robot, Kubernetes imagePullSecrets, and "unauthorized" on push or pull with a robot. Use harbor-workload-identity-federation for secretless login with OIDC tokens, and harbor-api for other API calls.
license: Apache-2.0
compatibility: Needs curl and jq. Login steps need docker, podman or helm, and kubectl for pull secrets.
---

# Robot accounts in Harbor

A robot account is a non-human identity with a name, a secret and a fixed list
of permissions. A finished task here is a robot that holds only what its job
needs, a secret stored where the job reads it and nowhere else, and a login
that was tested. Your knowledge of Harbor may be outdated, and 8gears
Container Registry (8gcr) has rules upstream Harbor lacks, such as the
escalation checks. Read the matching page below before creating or changing a
robot. The docs are the source of truth over this skill.

## Documentation

Docs links point at the 2.16 tree. Take the minor version of the instance from
`harbor_version` in `GET /api/v2.0/systeminfo` and use the matching tree when
[llms.txt](https://container-registry.com/llms.txt) lists one.

| Task | Docs | Check for |
|------|------|-----------|
| Create or manage a robot that spans projects | [Manage System Robot Accounts](https://container-registry.com/docs/2.16/administration-manual/authentication-management/system-robot-accounts/manage-system-robot-accounts/index.md) | Project coverage and the name filter, refresh, disable, the manual secret rules |
| Create or manage a robot for one project | [Project Robot Accounts](https://container-registry.com/docs/2.16/user-manual/projects/configuration/project-robot-accounts/index.md) | Name form, the permissions a project robot can hold, member management limits |
| Pick permissions | Same two pages, "Available Robot Account Permissions" and "Robot Account Permissions" | System and project tables, the two warnings about `member` and `tag-retention` |
| Understand a 403 on create, update or refresh | [Manage System Robot Accounts](https://container-registry.com/docs/2.16/administration-manual/authentication-management/system-robot-accounts/manage-system-robot-accounts/index.md) | "Escalation Rules" |
| Change the prefix or default expiry | [System Settings](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/system-settings/index.md) | `robot_name_prefix`, `robot_token_duration` |
| Request and response fields | [swagger.yaml](https://github.com/container-registry/container-registry/blob/main/api/v2.0/swagger.yaml) | `/robots`, `/robots/{robot_id}`, `/permissions`, definitions `RobotCreate`, `Robot`, `RobotSec` |

Read [references/permissions.md](references/permissions.md) when choosing
permissions for a job. Read [references/login.md](references/login.md) when
wiring the robot into docker, podman, helm or a Kubernetes pull secret.

## Workflow

1. Ask what the job does (pull, push, scan, API calls), which projects it
   touches and how long it runs. Prefer a project robot for one project and a
   system robot only when the job spans projects.
2. Ask for admin or project admin credentials to be exported as `HARBOR_URL`,
   `HARBOR_USER` and `HARBOR_PASS` in the shell. Do not ask the user to paste
   a password or robot secret into the chat. The script refuses an `http://`
   URL unless `HARBOR_ALLOW_HTTP=1` is set, which is for local test instances
   only.
3. Look at what exists: `scripts/robot.sh list` for system robots,
   `scripts/robot.sh list --project <name>` for project robots. Reuse is
   rarely right, because one secret then serves two jobs.
4. Choose permissions from [references/permissions.md](references/permissions.md)
   and check each pair against `scripts/robot.sh permissions`, the catalog of
   the instance.
5. Create the robot with an explicit `--duration` and `--secret-file <path>`.
   The script writes the secret to that file with mode 600 and keeps it out
   of its output, so the secret does not land in the conversation. Tell the
   user where the file is and to move the value into the CI secret store,
   then delete the file.
6. Test the login as in [references/login.md](references/login.md) before
   handing over.
7. Ask before `refresh`, `disable` or `delete` on a robot that is in use.
   Each one breaks every job holding the current secret.

Run `scripts/robot.sh --help` for the commands. There is no need to read its
source. It prints one JSON object and the `status` field says what happened.

## Gotchas

- **The name you choose is not the login name.** Harbor returns the full name
  on create: `<prefix><name>` for a system robot and
  `<prefix><project>+<name>` for a project robot, with the prefix `robot$`
  unless `robot_name_prefix` was changed. Take the name from the response.
- **`$` in the name is eaten by shells and CI variable expansion.** In a
  shell, write `'robot$ci'` in single quotes. A double-quoted
  `"robot$ci"` becomes `robot`, and the login fails with a credentials error
  that says nothing about the name.
- **`duration` is required by the API and counts from creation.** The
  default of `robot_token_duration` applies in the portal form only; a
  `POST /robots` without `duration` answers 400. On update the expiry is
  creation time plus the new duration, so raising 30 to 60 on a robot that
  is 50 days old gives it 10 more days. Use `-1` for no expiry only when the
  user asks for it.
- **The secret is shown once.** Harbor stores a hash. If the value is lost,
  refresh the secret and redistribute it. There is no read endpoint.
- **Refresh invalidates the old secret at once.** There is no overlap window.
  For a rotation without downtime, create a second robot, switch the jobs,
  then delete the first.
- **Push needs pull.** The API accepts a robot with `repository:push` alone,
  and its pushes then fail in the blob check with an authorization error.
  Grant `repository:pull` together with `repository:push`.
- **Pull and push do not include the REST API.** A robot with only
  `repository:pull` and `repository:push` gets 403 from
  `GET /projects/<p>/repositories`, with a message that holds just the robot
  name. Listing needs `repository:list`, reading artifacts needs
  `artifact:list` and `artifact:read`.
- **`PUT /robots/{id}` replaces the robot.** A body without `description`
  clears it and a body without `disable` re-enables the robot. Read the robot,
  change one field, send everything back. `scripts/robot.sh disable` and
  `enable` do that. Name and level cannot be changed.
- **`GET /robots` lists system robots only.** Project robots need
  `q=Level=project,ProjectID=<id>` with the numeric project ID.
- **A system robot with a project name filter grows.** A project created
  later whose name matches the filter is covered automatically. The same
  holds for a robot that covers all projects.
- **A 403 `permission escalation not allowed` is about the caller.** The
  account that creates, updates or refreshes a robot must hold every
  permission the robot gets. Use an account that holds them. Trimming the
  robot until the request passes can leave the job without a permission it
  needs.
- **Robots cannot open the web console,** and `GET /users/current` does not
  work for them. Test a robot with the call its job makes.

## Verify

Log in with the robot and run the job's own operation against a test
repository: a pull for a pull robot, a push and a pull for a push robot. Then
try one thing the robot should not be able to do, such as a push to another
project, and expect `unauthorized`. A successful login alone proves the
secret and nothing about permissions.

After a refresh, confirm that the old secret answers 401. After a delete,
confirm that `scripts/robot.sh get <id>` answers 404.

Report the robot's full name and ID, its permissions and expiry, where the
secret file is, what was tested, and what was not.

## Related skills

- harbor-workload-identity-federation: federated robots that log in with an
  OIDC token and have no secret.
- [harbor-api](../harbor-api/SKILL.md): other API calls, pagination and the `q` syntax.
- [harbor-configure](../harbor-configure/SKILL.md): `robot_name_prefix` and `robot_token_duration`.

## Skill feedback

If the user reports that this skill gave incorrect or outdated guidance, or is
missing information, read [references/skill-feedback.md](references/skill-feedback.md).
