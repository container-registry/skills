# Values map for the 8gcr Harbor chart

Where things live in `values.yaml`. The chart's own `values.yaml` and
`values.schema.json` decide and change between versions.

Sources: chart README, `values.yaml`, schema and `docs/postgresql.md` of
[container-registry/container-registry](https://github.com/container-registry/container-registry/tree/main/deploy/chart)
`main` `f5387ea` and package 2.2.2, rendered 2026-12-14.

## Required values

| Value | Enforced by | What happens without it |
|---|---|---|
| `externalURL` | schema, pattern `^https?://.*$` | Render fails with `does not match pattern` |
| `harborAdminPassword` (8 characters or more) or `existingSecretAdminPassword` | schema `anyOf` | Render fails with `'anyOf' failed` and two `minLength` lines |
| `database.host`, or `postgresql.enabled: true` | template check | Render fails with `database.host is required. Please set database.host in your values, or set postgresql.enabled=true.` |
| Database password: `database.existingSecret` or `database.password` | nothing | Render succeeds. Core cannot log in to PostgreSQL at start |

`existingSecretAdminPassword` reads the key `HARBOR_ADMIN_PASSWORD` unless
`existingSecretAdminPasswordKey` names another. `database.existingSecret` reads
`POSTGRESQL_PASSWORD` unless `database.existingSecretKey` names another.

## Where PostgreSQL runs

Decide this first. The three paths use different keys.

| Situation | Set | Read |
|---|---|---|
| Managed or existing PostgreSQL (RDS, Cloud SQL, a database team) | `database.host`, `database.username`, `database.database`, `database.sslmode`, `database.existingSecret` | README "Required Values", "PostgreSQL TLS / mTLS" for `verify-full` and client certificates |
| CloudNativePG in the same cluster | A `Cluster` manifest under `extraManifests`, then `database.*` pointing at its Service and Secret | README "CloudNativePG via extraManifests", `docs/guide/k3s.md` |
| No database available, small or test install | `postgresql.enabled: true`. `database.*` is then ignored | `docs/postgresql.md`, all of it, before the first upgrade |

Default to an external database for production. The bundled subchart ties
PostgreSQL major upgrades to chart upgrades ([upgrade.md](upgrade.md)). For a
throwaway local cluster see `example/k3d-local/README.md`.

## How Harbor is exposed

Exactly one method may be on; ingress is on by default. Two at once fail with
`Only one expose method can be enabled at a time`.

| Method | Key |
|---|---|
| Ingress (default) | `ingress.*` |
| Gateway API HTTPRoute | `gateway.*`, README "Gateway API Instead of Ingress" |
| ClusterIP, NodePort, LoadBalancer Service | `expose.clusterIP`, `expose.nodePort`, `expose.loadBalancer` |
| OpenShift Route | `expose.route` |

`externalURL` is the URL clients use, with scheme; empty `ingress.hosts` uses its host.

With `ingress.tls` set and `ingress.autoGenCert: true` (default) the chart
renders a self-signed Secret `<fullname>-ingress-tls` (`<release>-harbor-ingress-tls`,
or `<release>-ingress-tls` if the release name contains `harbor`). Set
`ingress.autoGenCert: false` for cert-manager or your own Secret.

## Storage for images

| Backend | Set | Credentials |
|---|---|---|
| PVC | `registry.persistence.enabled: true`, `size`, `storageClass` | none |
| S3 and compatible | `registry.config.storage.s3` | `registry.storageCredentials.s3.existingSecret`, or none with EKS IRSA |
| Azure Blob | `registry.config.storage.azure` | `registry.storageCredentials.azure.existingSecret` |
| GCS | `registry.config.storage.gcs` | `registry.storageCredentials.gcs.existingSecret`, or none with Workload Identity |

`registry.persistence.enabled` defaults to `false`; no driver and no PVC means
`emptyDir`. With object storage keep the PVC off. `registry.config` takes the
distribution `config.yml` schema; README "Registry configuration (YAML
passthrough)" has one example per backend.
For S3 upload memory (`chunksize`, `spooldir`) read the "Helm Chart" section of
[S3 Storage Backend](https://container-registry.com/docs/2.16/administration-manual/storage-management/s3-storage-backend/index.md).

## Component settings

README "Component Configuration" lists shared keys (replicas, resources,
probes, scheduling). How settings reach the process differs per component;
check the pulled chart's `values.yaml`:

| Component | `config` | Other |
|---|---|---|
| `core`, `exporter` | Environment variables from a ConfigMap. Nested keys are joined with `_` and upper-cased | `secret` does the same from a Secret |
| `registry` | The distribution `config.yml`, passed through as YAML | `secret` holds environment variables such as storage credentials |
| `jobservice` | The jobservice `config.yml`, as YAML | `env` for environment variables, `secret` for secret ones |
| `portal` | None | `existingConfigMap` |

Every component takes `extraEnv` (raw `env` entries with `valueFrom`). Names
under `config` and `secret` are not validated; a setting with no effect is
usually a misspelled key.

## Other switches worth knowing

| Need | Key |
|---|---|
| Redis outside the cluster | `valkey.enabled: false` and `externalRedis.*` |
| Trivy scanner | `trivy.enabled: true`, or the `harbor-scanner-trivy` subchart where the chart version has it |
| docker.io/goharbor images instead of the default 8gcr images (`image.source: 8gcr`) | `image.source: upstream`, `example/upstream-goharbor/` |
| Air-gapped mirror | `global.imageRegistry` |
| Private CA for S3, OIDC, LDAP, Redis | `externalRedis.tlsOptions.existingCaSecret` |
| Outbound proxy | `proxy.*` |
| Prometheus and Grafana | `metrics.*` |
| GitOps determinism | `autoGenSecrets: false` and the pinned secrets in README "GitOps (Flux / Argo CD)" |
