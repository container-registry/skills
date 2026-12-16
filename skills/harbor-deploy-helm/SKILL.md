---
name: harbor-deploy-helm
description: Installs, upgrades and troubleshoots Harbor or 8gcr (8gears Container Registry, Harbor Next) on Kubernetes with the 8gcr Helm chart. Use for helm install or upgrade, values.yaml, ingress, Gateway API, PostgreSQL, S3, Argo CD, Flux, OpenShift or k3d.
license: Apache-2.0
compatibility: Needs helm and jq. Cluster checks and verification also need kubectl and curl.
---

# Deploy Harbor with the 8gcr Helm chart

For Harbor and 8gcr via the 8gcr chart `oci://8gears.container-registry.com/8gcr/charts/harbor` (8gcr images by default, `image.source: upstream` for goharbor). Value names differ from goharbor/harbor-helm. Done: pinned release rolled out, `/api/v2.0/health` healthy, values file kept for the next upgrade. The pulled chart's `README.md`, `values.yaml`, `values.schema.json` and `example/` decide.

## Docs

- [Chart README](https://github.com/container-registry/container-registry/blob/main/deploy/chart/README.md): "Required Values", "Component Configuration", the values table.
- [docs/postgresql.md](https://github.com/container-registry/container-registry/blob/main/deploy/chart/docs/postgresql.md): bundled PostgreSQL major, dump before upgrade.
- [example/](https://github.com/container-registry/container-registry/tree/main/deploy/chart/example): ready-made values per platform.

## Workflow

1. Confirm `kubectl config current-context` with the user. Run `helm list -A`; for an existing release save `helm get values <release> -n <ns> -o yaml` privately.
2. Set `CHART` to the OCI URL above. Take the version from `helm show chart "$CHART"`, then `helm pull "$CHART" --version <v> --untar` and read its README and matching `example/`.
3. Decide where PostgreSQL runs ([references/values-map.md](references/values-map.md)), then write values from [assets/values-minimal.yaml](assets/values-minimal.yaml), or [assets/values-production.yaml](assets/values-production.yaml) for HA with ingress TLS. Passwords go in Secrets the user creates.
4. Run `scripts/preflight.sh` (see `--help`) and fix every failing check.
5. Ask the user, then `helm upgrade --install <r> "$CHART" --version <v> -n <ns> --create-namespace -f values.yaml`.

Read [references/gotchas.md](references/gotchas.md) before writing values or targeting a non-current context. Read [references/upgrade.md](references/upgrade.md) before upgrading an existing release. Read [references/platforms.md](references/platforms.md) for OpenShift, Rancher/RKE2, k3s/k3d, Nutanix, EKS IRSA, Flux or Argo CD (`autoGenSecrets: false`). Read [references/troubleshooting.md](references/troubleshooting.md) when a render, install or pod fails.

## Gotchas

- Never set `Harbor12345` outside a throwaway cluster. Never ask the user to paste a password.
- Set `database.existingSecret` with `database.host`; preflight does not catch a missing password.
- Enable `registry.persistence` or object storage. The default `emptyDir` loses images on restart.
- Never `--reuse-values`; pass `-f values.yaml`. Dump the bundled PostgreSQL before a chart upgrade.

## Verify

Run `scripts/verify-install.sh` (see `--help`). A pass does not prove login, push or pull; test those only after the user agrees.

Related: `harbor-deploy-compose` for single-host Docker Compose or Podman Compose installs.
If the user reports wrong or missing guidance, read [references/skill-feedback.md](references/skill-feedback.md).
