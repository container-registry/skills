# Gotchas for the 8gcr Harbor chart

The chart's `README.md`, `values.yaml` and `values.schema.json` decide. `scripts/preflight.sh` reports schema and render errors, so they are not repeated here.

## Chart

- Value names differ from goharbor/harbor-helm. For migration, hand the user [docs/MIGRATION.md](https://github.com/container-registry/container-registry/blob/main/deploy/chart/docs/MIGRATION.md).
- Default images are 8gcr (`image.source: 8gcr`). `image.source: upstream` switches to docker.io/goharbor.
- Doc links track `main`. Prefer the file in the pulled chart. For another Harbor version use [llms.txt](https://container-registry.com/llms.txt).

## Cluster

- Confirm `kubectl config current-context` with the user. For any other cluster pass `--kube-context` to helm and `--context` to kubectl and both scripts.
- `helm get values` output can hold passwords: `chmod 600`, keep out of git.
- Ask before `helm install`, `helm upgrade`, `helm uninstall` or deleting a PVC. PVCs hold the images and the bundled database.

## Values

- Never set `Harbor12345` outside a throwaway local cluster. Never ask the user to paste a secret; reference Secrets they create.
- Set `database.existingSecret` with `database.host`. An empty database password renders and fails at runtime.
- `postgresql.enabled: true` ignores `database.*`. Read `docs/postgresql.md` in the pulled chart.
- Keys under `<component>.config` are not validated. Check spelling against `values.yaml`.
- Enable `registry.persistence` or object storage. The default is `emptyDir`.
- Enable `trivy.enabled` if a scanner is wanted.
- Put storage credentials in `registry.storageCredentials.<backend>.existingSecret`, never in `registry.config`.

## Upgrades and GitOps

- Pass `-f values.yaml` or `--reset-then-reuse-values`. Never `--reuse-values`.
- Bundled PostgreSQL major upgrades cannot be undone. Dump first as `docs/postgresql.md` of the target chart says.
- Flux and Argo CD: `autoGenSecrets: false` and pin every secret the render names.

## Verify

`scripts/verify-install.sh` only reads. It does not prove login, push, pull, large uploads or storage credentials. Push and pull one image only after the user agrees.
