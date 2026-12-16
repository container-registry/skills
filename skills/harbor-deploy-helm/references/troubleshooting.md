# Troubleshooting the 8gcr Harbor chart

Match the message first, then read the linked section of the chart README in
the pulled chart package.

Sources: the error texts in the first table were produced with `helm template`
on chart package 2.2.2 and on `main` commit `f5387ea` of
[container-registry/container-registry](https://github.com/container-registry/container-registry/tree/main/deploy/chart)
on 2026-12-14. The other tables come from the chart README section
"Troubleshooting" and from `docs/postgresql.md`. No failing cluster was
reproduced for those. The exact wording can change between chart versions.

## Render and install errors

These stop `helm template`, `helm install` and `helm upgrade` before anything
reaches the cluster.

| Message contains | Cause | Fix |
|---|---|---|
| `'anyOf' failed` with `'/harborAdminPassword': minLength: got 0, want 8` | No admin password | Set `existingSecretAdminPassword`, or `harborAdminPassword` with 8 characters or more |
| `'/externalURL': '...' does not match pattern '^https?://.*$'` | `externalURL` has no scheme | Write the full URL with `https://` |
| `additional properties '<key>' not allowed` | Unknown top-level key, often a typo or a key from goharbor/harbor-helm | Compare with the chart's `values.yaml`. For upstream keys see `docs/MIGRATION-REFERENCE.md` |
| `database.host is required. Please set database.host in your values, or set postgresql.enabled=true.` | No database chosen | Pick a path in [values-map.md](values-map.md) |
| `Only one expose method can be enabled at a time` | Ingress is on by default and a second method was enabled | Set `ingress.enabled: false` next to `gateway` or `expose.*` |
| `registry.config.storage defines multiple drivers` | Two keys under `registry.config.storage` | Keep one driver |
| `autoGenSecrets is false: set <value> to a fixed value` | GitOps mode and a secret is not pinned yet | Pin the named value. The render names one at a time, so repeat until it passes. README "GitOps (Flux / Argo CD)" lists them all |
| `chart requires kubeVersion: ... which is incompatible with Kubernetes ...` | Cluster older than the chart's `kubeVersion` | Upgrade the cluster or pick a chart version that supports it |
| `'/<component>/autoscaling/maxReplicas': got null, want integer` | Autoscaling on without `maxReplicas` | Set it |
| `Upgrading from a harbor-next 2.15 chart with --reuse-values is not supported` | `--reuse-values` across chart versions | Pass `-f values.yaml` or `--reset-then-reuse-values` |

## Errors from the cluster during an upgrade

These come from the API server after the render passed, so the preflight does
not catch them. Check `helm status <release> -n <ns>` afterwards to see where
the release stands.

| Message contains | Cause | Fix |
|---|---|---|
| `spec.strategy.rollingUpdate: Forbidden` | Switching to `Recreate` on a release installed with server-side apply | README "Switching to Recreate fails": upgrade once with RollingUpdate, then switch |

## Pods that do not become ready

Start with `kubectl -n <ns> get pods` and the logs of the failing component:
`kubectl -n <ns> logs deploy/<release>-core`. With a release named `harbor` the
Deployments are `harbor-core`, `harbor-registry` and so on.

| Symptom | Likely cause | Check |
|---|---|---|
| core restarts, log shows a database connection error | Wrong `database.host`, credentials or `sslmode`, or the database is not up yet | The Secret named in `database.existingSecret` has the configured key (`database.existingSecretKey`, default `POSTGRESQL_PASSWORD`), or `database.password` is right, and the database accepts connections from the cluster |
| core or jobservice log shows a Redis connection error | Valkey not running, or wrong `externalRedis` settings | `kubectl -n <ns> get pods` for the valkey pod, README "External Redis" |
| Permission denied on a path | The containers run with a read-only root filesystem | README "Permission Denied Errors". Do not turn the security context off to get past it |
| Pods rejected on OpenShift | Fixed UIDs against the restricted SCC | [platforms.md](platforms.md), OpenShift |
| `postgresql-0` stays in `Init` after a chart upgrade | The PostgreSQL data upgrade failed or found an unexpected layout | Logs of the init container, then `docs/postgresql.md` in the target chart. Do not delete the PVC |
| TLS errors to S3, OIDC, LDAP or Redis with a private CA | The CA is not trusted by the components | `externalRedis.tlsOptions.existingCaSecret` mounts a CA for every outgoing TLS connection, see [Runtime Settings](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/runtime-settings/index.md) |

## Works, but not as expected

| Symptom | Cause | Fix |
|---|---|---|
| Every Argo CD sync restarts all pods | Secrets are generated on each client-side render | `autoGenSecrets: false` and pinned secrets |
| The registry restarts on every `helm upgrade` | The registry htpasswd is hashed with a new salt on each render | Pin `registry.credentials.htpasswdString` or `registry.credentials.existingSecret` |
| Images are gone after the registry pod restarted | No storage driver and `registry.persistence.enabled: false`, so an `emptyDir` | Enable the PVC or object storage. The lost images cannot be recovered |
| A rotated Secret has no effect | Pinned Secrets do not trigger a rollout | `kubectl rollout restart` after asking the user, or Reloader |
| `504` or `EOF` during a rolling upgrade behind a cloud load balancer | Requests reach a pod that is already stopping | README "Lifecycle hooks (preStop drain)" |
| A setting under `<component>.config` has no effect | Misspelled key. The chart does not validate these names | Compare with the Harbor setting name, then check the pod's environment |
| Large pushes fail through the ingress | Body size limit or timeout of the ingress controller or gateway | The default `nginx.ingress.kubernetes.io/proxy-body-size: "0"` annotation only helps ingress-nginx. For Gateway API see README "Gateway API Instead of Ingress" on `backendRequest` |
| No scanner in the UI | `trivy.enabled` is `false` by default | Enable it |

If none of this matches, collect `helm get values`, `kubectl get pods`, the
failing pod's `describe` output and logs, remove passwords and hostnames, and
show the user what you found before proposing a change.
