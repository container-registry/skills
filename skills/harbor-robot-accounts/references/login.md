# Logging in with a robot account

Sources, read on 2026-12-14:

- [Project Robot Accounts](https://container-registry.com/docs/2.16/user-manual/projects/configuration/project-robot-accounts/index.md),
  section "Name and Secret".
- [Create Project Robot Accounts](https://goharbor.io/docs/2.14.0/working-with-projects/project-configuration/create-robot-accounts/)
  in the upstream Harbor docs, section "Authenticate with a Project Robot
  Account".
- Logins on an 8gcr 2.16.1 test instance with podman and Helm 4. The docker
  commands take the same flags and were not run.

In every command the user name is the full robot name in single quotes, and
the secret comes from the file `scripts/robot.sh` wrote. Nothing below puts
the secret on a command line.

## docker or podman

```bash
docker login harbor.example.com -u 'robot$library+ci' --password-stdin < robot-secret
```

`podman login` takes the same arguments. Add `--authfile <path>` to keep the
login in a file of its own, which the pull secret step below can reuse.

Then test with the job's own operation:

```bash
docker pull harbor.example.com/library/app:1.0
```

## Helm

Charts are OCI artifacts in a project, so chart pushes need the same
`repository:pull` and `repository:push` as images.

```bash
helm registry login harbor.example.com -u 'robot$library+ci' --password-stdin < robot-secret
helm push app-1.0.0.tgz oci://harbor.example.com/library/charts
```

## Kubernetes pull secret

Build the secret from a login file, so the secret never appears in a command
or a manifest:

```bash
podman login harbor.example.com -u 'robot$library+pull' --password-stdin \
  --authfile ./harbor-auth.json < robot-secret

kubectl -n <namespace> create secret generic harbor-pull \
  --type=kubernetes.io/dockerconfigjson \
  --from-file=.dockerconfigjson=./harbor-auth.json

rm ./harbor-auth.json
```

With docker, `docker --config <dir> login ...` writes `<dir>/config.json`,
which works as the file as long as no credential helper is configured. A
credential helper stores the secret elsewhere and leaves the file without it.

Reference the secret from a pod or a service account as shown in
`assets/imagepullsecret.yaml` of this skill. Check with
`kubectl -n <namespace> describe pod <pod>`: an `ErrImagePull` event with
`unauthorized` points at the robot or its permissions.

A pull secret holds a static secret that expires with the robot. Renewing it
means refreshing the robot and recreating the secret. Where that is a burden,
the harbor-workload-identity-federation and harbor-credential-provider skills
cover pulls without stored secrets.

## CI systems

Store two values in the secret store of the CI system: the robot name and the
secret. Many CI systems expand `$` in variables and in YAML. If a login fails
with the right secret, print the length of the user name variable in the job
and compare it with the length of the real name.

## When login or push fails

| Message | Look at |
|---|---|
| `invalid username/password` or 401 at login | Name without prefix or project part, `$` expanded away, robot disabled or expired, secret from before a refresh |
| `unauthorized to access repository: <repo>, action: push` | The robot lacks `repository:push` for that project, or the path names another project |
| Push fails while checking or reusing a blob | The robot has `repository:push` without `repository:pull` |
| Login works, API call answers 403 | Registry permissions do not cover the REST API. See [permissions.md](permissions.md) |
