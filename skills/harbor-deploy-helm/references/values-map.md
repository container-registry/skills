# Values map for the 8gcr Harbor chart

Contents: required values, where PostgreSQL runs, how Harbor is exposed,
storage for images, component settings, other switches.

A short map of where things live in `values.yaml`, so the right section of the
chart README is found quickly. It is not a copy of the values table. The chart's
own `values.yaml` and `values.schema.json` decide, and they change between chart
versions.

Sources: `deploy/chart/README.md`, `values.yaml`, `values.schema.json` and
`docs/postgresql.md` in
[container-registry/container-registry](https://github.com/container-registry/container-registry/tree/main/deploy/chart),
read at `main` commit `f5387ea` and in the released chart package 2.2.2 on
2026-12-14. The render results below were observed with `helm template` on both.
Check them again when the chart version differs.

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
PostgreSQL major upgrades to chart upgrades, which
[upgrade.md](upgrade.md) covers.

For a throwaway local cluster the k3d example applies a plain PostgreSQL
Deployment next to Harbor: `example/k3d-local/README.md`.

## How Harbor is exposed

Exactly one method may be on. Ingress is on by default, so turn it off when
choosing another. Two at once fail the render with
`Only one expose method can be enabled at a time`.

| Method | Key |
|---|---|
| Ingress (default) | `ingress.*` |
| Gateway API HTTPRoute | `gateway.*`, README "Gateway API Instead of Ingress" |
| ClusterIP, NodePort, LoadBalancer Service | `expose.clusterIP`, `expose.nodePort`, `expose.loadBalancer` |
| OpenShift Route | `expose.route` |

`externalURL` has to be the URL clients use, scheme included. With
`ingress.hosts` empty the Ingress host is taken from `externalURL`.

With `ingress.tls` set and `ingress.autoGenCert` left at its default `true`, the
chart renders a self-signed Secret named `<fullname>-ingress-tls`: that is
`<release>-harbor-ingress-tls`, or `<release>-ingress-tls` when the release name
already contains `harbor`. Set `ingress.autoGenCert: false` when the certificate
comes from cert-manager or a Secret of your own.

## Storage for images

| Backend | Set | Credentials |
|---|---|---|
| PVC | `registry.persistence.enabled: true`, `size`, `storageClass` | none |
| S3 and compatible | `registry.config.storage.s3` | `registry.storageCredentials.s3.existingSecret`, or none with EKS IRSA |
| Azure Blob | `registry.config.storage.azure` | `registry.storageCredentials.azure.existingSecret` |
| GCS | `registry.config.storage.gcs` | `registry.storageCredentials.gcs.existingSecret`, or none with Workload Identity |

`registry.persistence.enabled` is `false` by default. With no driver and no PVC
the registry writes to an `emptyDir`. With object storage keep the PVC off.
`registry.config` takes the distribution `config.yml` schema as is. The README
section "Registry configuration (YAML passthrough)" has one example per backend.
For S3 upload memory (`chunksize`, `spooldir`) read the "Helm Chart" section of
[S3 Storage Backend](https://container-registry.com/docs/2.16/administration-manual/storage-management/s3-storage-backend/index.md).

## Component settings

README "Component Configuration" lists the keys the components share
(replicas, resources, probes, scheduling). How settings reach the process
differs per component. Check `values.yaml` of the pulled chart, because this
is where the README table and the chart disagree:

| Component | `config` | Other |
|---|---|---|
| `core`, `exporter` | Environment variables from a ConfigMap. Nested keys are joined with `_` and upper-cased | `secret` does the same from a Secret |
| `registry` | The distribution `config.yml`, passed through as YAML | `secret` holds environment variables such as storage credentials |
| `jobservice` | The jobservice `config.yml`, as YAML | `env` for environment variables, `secret` for secret ones |
| `portal` | None | `existingConfigMap` |

Every component takes `extraEnv`, raw `env` entries with `valueFrom`.

The chart does not check the names under `config` and `secret`. A setting that
seems to have no effect is usually a misspelled key here.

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
