---
name: harbor-robot-accounts
description: Create, scope, rotate and remove robot accounts in Harbor and 8gcr (8gears Container Registry). Use for system or project robots, robot$ names, permissions, secret refresh, expiry, docker or helm login, imagePullSecrets, and unauthorized errors.
license: Apache-2.0
compatibility: Needs curl and jq. Login steps need docker, podman or helm, and kubectl for pull secrets.
---

# Robot accounts in Harbor

Applies to Harbor and 8gcr; 8gcr adds escalation checks on create, update and refresh. Done means a robot with only the permissions its job needs, its secret only in the job's secret store, and a tested login.

## Docs

- [Manage System Robot Accounts](https://container-registry.com/docs/2.16/administration-manual/authentication-management/system-robot-accounts/manage-system-robot-accounts/index.md): coverage, refresh, permissions, "Escalation Rules".
- [Project Robot Accounts](https://container-registry.com/docs/2.16/user-manual/projects/configuration/project-robot-accounts/index.md): name form, project permissions.
- [llms.txt](https://container-registry.com/llms.txt): same pages for the instance's version (`GET /api/v2.0/systeminfo`).

## Workflow

1. Ask what the job does, which projects it touches and how long it runs. Use a project robot for one project; a system robot only across projects. Create a new robot per job.
2. Have the user export `HARBOR_URL`, `HARBOR_USER`, `HARBOR_PASS` (admin or project admin). Never ask them to paste a password or secret into the chat.
3. Run `scripts/robot.sh --help`, then `list [--project <name>]`. Pick permissions from [references/permissions.md](references/permissions.md); check each against `scripts/robot.sh permissions`.
4. Create with an explicit `--duration` and `--secret-file <path>`. Tell the user to move the secret into the CI store and delete the file. Wire and test the login with [references/login.md](references/login.md).
5. Ask before `refresh`, `disable` or `delete` on a robot in use.

## Gotchas

- Log in with the full name Harbor returns (`robot$<project>+<name>` or `robot$<name>`), in single quotes.
- `duration` is required and counts from creation, also on update. Use `-1` only when asked.
- The secret is shown once; refresh revokes the old one at once. Rotate by creating a second robot, switching jobs, deleting the first.
- Grant `repository:pull` with `repository:push`. REST calls need their own permissions (`repository:list`, `artifact:read`).
- A system robot on all projects or a name filter also covers projects created later.
- 403 `permission escalation not allowed`: use a caller that holds every granted permission; do not trim the robot.

## Verify

Run the job's own operation with the robot, then one it must not do and expect `unauthorized`. Robots cannot use `GET /users/current`. After a refresh the old secret must answer 401.

Related: [harbor-api](../harbor-api/SKILL.md) for other API calls, [harbor-configure](../harbor-configure/SKILL.md) for `robot_name_prefix` and `robot_token_duration`. Secretless OIDC login: `harbor-workload-identity-federation` (Federated Robot Accounts, commercial 8gcr extension).
If the user reports wrong or missing guidance, read [references/skill-feedback.md](references/skill-feedback.md).
