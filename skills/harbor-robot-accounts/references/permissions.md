# Choosing robot permissions

Sources, read on 2026-12-14:

- [Manage System Robot Accounts](https://container-registry.com/docs/2.16/administration-manual/authentication-management/system-robot-accounts/manage-system-robot-accounts/index.md),
  sections "Available Robot Account Permissions" and "Escalation Rules".
- [Project Robot Accounts](https://container-registry.com/docs/2.16/user-manual/projects/configuration/project-robot-accounts/index.md),
  section "Robot Account Permissions".
- `validate` in
  [src/server/v2.0/handler/robot.go](https://github.com/container-registry/container-registry/blob/f5387ea/src/server/v2.0/handler/robot.go)
  (container-registry/container-registry, commit `f5387ea`).
- Robots created on an 8gcr 2.16.1 test instance. Rows marked "tested" were
  run there.

The full tables of resources and actions live on the two docs pages. Do not
work from a copy: `scripts/robot.sh permissions` returns the catalog of the
instance (`GET /api/v2.0/permissions`), with the lists `system` and `project`.
Only a system administrator sees the `system` list.

## How a permission is written

A permission is a `resource:action` pair inside a scope:

| Scope | `kind` | `namespace` | Who can hold it |
|---|---|---|---|
| One project | `project` | the project name | project and system robots |
| All projects | `project` | `*` | system robots |
| The instance | `system` | `/` | system robots |

A project robot takes exactly one project scope. A system robot takes any
number of project scopes plus an optional system scope. With
`scripts/robot.sh`, `--project` and `--access` build the project scopes and
`--system-access` builds the system scope.

A pair that is not in the catalog answers 400 `bad request permission`.

## Permissions by job

Start from the row, then check it against the catalog and test the job.

| Job | Scope | Permissions | State |
|---|---|---|---|
| Pull images or charts | project | `repository:pull` | tested with podman |
| Push images | project | `repository:pull`, `repository:push` | tested with podman |
| Push Helm charts as OCI artifacts | project | `repository:pull`, `repository:push` | tested with `helm push` |
| List repositories and artifacts through the API | project | `repository:list`, `artifact:list`, `artifact:read` | tested |
| List, add and remove tags through the API | project | `tag:list`, `tag:create`, `tag:delete` | tested |
| Delete artifacts through the API | project | `artifact:delete` | from the docs table. The tag permissions above did not allow it (403) |
| Start scans and read results | project | `scan:create`, `scan:read` | from the docs table, not tested |
| List all repositories with `/v2/_catalog` | system | `catalog:read` | tested |
| Create projects | system | `project:create`, `project:list` | from the docs table, not tested |
| Manage replication | system | `replication-policy:*` actions, `registry:*` actions, `replication:create` | from the docs table, not tested. Take the exact actions from the catalog |

`repository:push` without `repository:pull` is accepted by the API and then
fails at push time.

## Permissions to hand out with care

The docs flag these, and they are worth repeating to the user before granting
them:

- `member:create` and `member:update` let a robot assign any project role,
  including project admin. Only a system administrator, or a user holding
  every permission a project role can grant, may give them to a robot.
- `tag-retention:create` and `tag-retention:update` let a robot delete
  artifacts through a retention policy, without holding `artifact:delete`.
- A robot that covers all projects, or a name filter, also covers projects
  created later.
- `robot:create` lets a robot create robots, limited to its own permissions
  or narrower.

`robot:update` cannot be granted to a robot.

## When the request is refused

| Answer | Meaning |
|---|---|
| 400 `bad request permission: <res>:<act>` | The pair is not in the catalog for that scope |
| 400 `Project robot account cannot be assigned permissions for multiple projects` | Use a system robot |
| 400 `duration must be either -1(Never) or a positive integer` | `duration` is missing or 0 |
| 403 `permission escalation not allowed: you do not have <res>:<act>` | The caller lacks a permission it tries to grant |
| 404 `project <name> not found` | A project scope names a project that does not exist |
| 409 `robot account ... already exists` | The name is taken at that level |
