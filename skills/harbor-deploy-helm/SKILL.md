---
name: harbor-deploy-helm
description: Install, upgrade, or troubleshoot Harbor (8gcr, 8gears Container Registry, Harbor Next) on Kubernetes with the 8gcr Helm chart. Use for helm install or helm upgrade of Harbor, values files, externalURL, ingress or Gateway API, external PostgreSQL or the bundled postgresql subchart, Valkey or Redis, S3, Azure or GCS storage, HA, Flux or Argo CD, OpenShift, Rancher, k3s, EKS IRSA, and chart schema validation errors. Use harbor-deploy-compose for single-host Docker Compose or Podman Compose installs.
license: Apache-2.0
compatibility: Needs helm and jq. Cluster checks and verification also need kubectl and curl.
---

# Deploy Harbor with the 8gcr Helm chart

The chart is published at `oci://8gears.container-registry.com/8gcr/charts/harbor`.
It is a redesign of goharbor/harbor-helm with different value names, so values
files and habits from the upstream chart do not carry over. A finished task is a
release whose pods are rolled out, whose `/api/v2.0/health` reports every
component healthy, and whose values file the user can keep for the next upgrade.

Your knowledge of this chart may be outdated. The chart package contains its own
`README.md`, `docs/` and `example/` for exactly that version, so pull it and
read those files before writing values. They are the source of truth over this
skill.

## Documentation

The links point at the `main` branch, which can be ahead of the released chart.
Prefer the same file inside the pulled chart (step 2 below).

| Task | Docs | Check for |
|------|------|-----------|
| First install, any value | [Chart README](https://github.com/container-registry/container-registry/blob/main/deploy/chart/README.md) | "Required Values", "Component Configuration", the generated "Values" table |
| Bundled PostgreSQL, PostgreSQL major upgrades | [docs/postgresql.md](https://github.com/container-registry/container-registry/blob/main/deploy/chart/docs/postgresql.md) | Which PostgreSQL major this chart runs, the dump step before an upgrade, "If the upgrade fails" |
| Storage backend, credentials | [Chart README](https://github.com/container-registry/container-registry/blob/main/deploy/chart/README.md) | "Registry configuration (YAML passthrough)", `registry.storageCredentials` |
| S3 upload memory | [S3 Storage Backend](https://container-registry.com/docs/2.16/administration-manual/storage-management/s3-storage-backend/index.md) | `chunksize`, `spooldir`, the "Helm Chart" section |
| Private CA, memory limit, metrics | [Runtime Settings](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/runtime-settings/index.md) | `externalRedis.tlsOptions.existingCaSecret`, `SSL_CERT_DIR` |
| Flux or Argo CD | [example/flux](https://github.com/container-registry/container-registry/tree/main/deploy/chart/example/flux), [example/argocd](https://github.com/container-registry/container-registry/tree/main/deploy/chart/example/argocd) | `autoGenSecrets: false` and the list of secrets to pin |
| Ready-made values per scenario | [example/](https://github.com/container-registry/container-registry/tree/main/deploy/chart/example) | The directory that matches the platform |
| Chart release notes | [Harbor Helm Chart release notes](https://container-registry.com/docs/release-notes/harbor-helm-chart/index.md) | Breaking changes between the installed and the target chart version |
| Coming from goharbor/harbor-helm | [docs/MIGRATION.md](https://github.com/container-registry/container-registry/blob/main/deploy/chart/docs/MIGRATION.md) | Out of scope here. Hand the user this guide |

The docs site links carry a docs version (`2.16`). For another Harbor version,
pick the matching page from [llms.txt](https://container-registry.com/llms.txt).

## Workflow

1. Inspect what exists. Run `kubectl config current-context` and confirm with
   the user that it is the cluster they mean, because helm and kubectl act on
   whatever context is current. Then run `helm version`, `kubectl version` and
   `helm list -A`. For an existing release, save
   `helm get values <release> -n <ns> -o yaml` before changing anything. It is
   the only record of what was set with `--set`, and it can contain passwords,
   so keep the file private.
   When the target is not the current context, pass it to every command:
   `--kube-context` for helm, `--context` for kubectl and for both scripts.
2. Resolve the chart version at run time and read its docs. Do not take a
   version number from memory or from this skill.

   ```bash
   CHART=oci://8gears.container-registry.com/8gcr/charts/harbor
   helm show chart "$CHART"                  # newest: version, appVersion, kubeVersion
   helm pull "$CHART" --version <version> --untar --untardir <scratch dir>
   ```

   `appVersion` is the Harbor release the chart deploys. Read
   `<scratch dir>/harbor/README.md` and the matching `example/` directory.
3. Decide where PostgreSQL runs before writing values, because it decides which
   keys apply. Read [references/values-map.md](references/values-map.md) for the
   decision table and the required values.
4. Write the values file. Start from
   [assets/values-minimal.yaml](assets/values-minimal.yaml), or from
   [assets/values-production.yaml](assets/values-production.yaml) for HA with
   ingress TLS. Keep passwords out of the file: reference Kubernetes Secrets.
   Have the user create those Secrets themselves. Do not ask them to paste a
   password into the chat.
5. Run the preflight. It renders the chart against the schema and lints it, and
   it changes nothing in the cluster.

   ```bash
   scripts/preflight.sh --values values.yaml --version <version> \
     --release <release> --namespace <namespace> \
     --secret <db secret> --secret <admin secret>
   ```

   It prints one JSON object. Branch on `status` and read the `checks` array for
   the failing step. Run `scripts/preflight.sh --help` for the flags. Pass
   `--context` to name the cluster explicitly, or `--offline` when none is
   reachable, with `--kube-version` set to the target cluster's version. The
   output reports the context it used.
6. Ask the user before `helm install` or `helm upgrade`. Both change a shared
   cluster, and an upgrade restarts Harbor. Pin the version and pass the values
   file every time:

   ```bash
   helm upgrade --install <release> "$CHART" --version <version> \
     -n <namespace> --create-namespace -f values.yaml
   ```

   Add `--kube-context <context>` when the preflight ran with `--context`.
   Otherwise helm changes the current context, which may be another cluster.

7. Verify with `scripts/verify-install.sh` (see Verify).

Read [references/platforms.md](references/platforms.md) when the cluster is
OpenShift, Rancher or RKE2, k3s or k3d, Nutanix, or EKS with IRSA.
Read [references/upgrade.md](references/upgrade.md) before any `helm upgrade`
of an existing release.
Read [references/troubleshooting.md](references/troubleshooting.md) when
`helm template`, `helm install` or a pod fails.

## Gotchas

- The admin password is a required value even though the README's "Required
  Values" table does not list it. The schema wants `harborAdminPassword` with at
  least 8 characters or `existingSecretAdminPassword`. Without one of them the
  render stops with `'anyOf' failed` and two `minLength` lines. Use the Secret
  form. `admin` / `Harbor12345` is publicly known, so never set it outside a
  throwaway local cluster.
- A database password is not checked at render time. `database.host` alone
  renders cleanly with an empty password, and core then fails to connect at
  start. Set `database.existingSecret` (key `POSTGRESQL_PASSWORD`).
- The README says the chart needs an external PostgreSQL, but the chart also
  ships a `postgresql` subchart behind `postgresql.enabled: true`. With it on,
  `database.*` is ignored. Follow `docs/postgresql.md` in the pulled chart.
- Only top-level keys are checked for typos. `externalUrl` is rejected with
  `additional properties 'externalUrl' not allowed`, but a misspelled key under
  `core.config` is accepted and becomes an environment variable that nothing
  reads. Compare component keys against the chart's `values.yaml`.
- Registry persistence is off by default. With no storage driver set and
  `registry.persistence.enabled: false`, images land in an `emptyDir` and are
  gone when the registry pod restarts. Enable the PVC or configure object
  storage for anything that should keep its data.
- Trivy is off by default (`trivy.enabled: false`). A default install has no
  scanner until it is enabled.
- `helm upgrade --reuse-values` is not safe across chart versions because it
  skips new chart defaults. From a 2.15 chart it fails on purpose. Pass the
  values file with `-f`, or use `--reset-then-reuse-values`.
- The bundled PostgreSQL changes major version with the chart, and the upgrade
  of the data directory cannot be undone once the new server has started. Take
  the dump described in `docs/postgresql.md` of the target chart first.
- Argo CD renders client-side, so every sync would generate new secrets and
  restart every workload. Set `autoGenSecrets: false` and pin each secret the
  render then names. Without pinning, a plain `helm upgrade` also restarts the
  registry each time, because the registry htpasswd is hashed again.
- Storage credentials do not belong in `registry.config`, which is rendered
  into a ConfigMap. Use `registry.storageCredentials.<backend>.existingSecret`.
  Set exactly one storage driver. Two drivers fail the render.
- `helm uninstall` leaves the PersistentVolumeClaims. Deleting them deletes the
  images and, with the bundled PostgreSQL, the database. Ask before removing any.

## Verify

```bash
scripts/verify-install.sh --release <release> --namespace <namespace> \
  --url <externalURL> [--context <context>]
```

It waits for every Deployment and StatefulSet of the release to roll out, then
reads `/api/v2.0/health` and `/api/v2.0/systeminfo` without credentials, and
prints one JSON object. It only reads. Add `--insecure` for a self-signed
certificate on a test cluster.

A pass does not prove that login, push and pull work, that the ingress serves
large uploads, or that storage credentials are valid. Those need a push and a
pull of one image with a real account, which creates data in the registry, so
ask the user first. Report what changed, what was checked, and what is still
unverified.

## Skill feedback

If the user reports that this skill gave incorrect or outdated guidance, or is
missing information, read [references/skill-feedback.md](references/skill-feedback.md).
