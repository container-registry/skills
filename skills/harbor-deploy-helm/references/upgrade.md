# Upgrading a release of the 8gcr Harbor chart

Read this before `helm upgrade` on an existing release. It lists what to check
and where the procedure for each case lives. The commands themselves are in the
target chart's docs, because they differ between chart versions.

Sources: `README.md`, `docs/postgresql.md` and `CHANGELOG.md` in the chart
package 2.2.2, and the same files at `main` commit `f5387ea` of
[container-registry/container-registry](https://github.com/container-registry/container-registry/tree/main/deploy/chart),
read on 2026-12-14. No upgrade was run while writing this skill.

No public page describes a minor-version upgrade of 8gcr from start to finish.
What follows is assembled from the files above. Tell the user so, and have a
database backup before a minor upgrade.

## Before the upgrade

1. Record the current state: `helm list -n <ns>`, `helm get values <release> -n <ns> -o yaml`
   and `helm history <release> -n <ns>`. Keep the values output as the values
   file if the user has none. It contains every password that was set inline.
   Restrict the file (`chmod 600`), keep it out of version control, and move
   those passwords into Secrets that the values file references.
2. Pull the target chart (`helm pull ... --untar`) and read its `CHANGELOG.md`
   from the installed version up to the target, plus the
   [chart release notes](https://container-registry.com/docs/release-notes/harbor-helm-chart/index.md)
   and the [Harbor release notes](https://container-registry.com/docs/release-notes/harbor/index.md)
   for the new `appVersion`.
3. Find out which database path the release uses:
   `helm get values <release> -n <ns> -o yaml` shows `postgresql.enabled: true`
   for the bundled subchart. Otherwise the database is external and the chart
   does not touch its version. Check the release notes of the target Harbor
   version for a PostgreSQL requirement, and upgrade that database separately
   if one is named.
4. Render the target chart with the existing values:
   `scripts/preflight.sh --values values.yaml --version <target> --release <release> --namespace <ns>`.
   A values file that rendered on the old chart can fail on the new one.
5. Ask the user for a go-ahead and a maintenance window. Pods restart.

## Rules that hold for every upgrade

- Pass the values file with `-f`. `--reuse-values` keeps the old chart's
  defaults and skips new ones. Coming from a 2.15 chart the render fails with
  `Upgrading from a harbor-next 2.15 chart with --reuse-values is not supported`.
  `--reset-then-reuse-values` (Helm 3.14 or newer) is the alternative.
- Keep `secretKey` unchanged for the life of the database. Harbor encrypts
  stored credentials with it. Back it up together with the database.
- Pin `--version`. Without it Helm takes the newest chart, which may also be a
  new Harbor minor.

## Bundled PostgreSQL (`postgresql.enabled: true`)

A chart can ship a newer PostgreSQL major. An init container then upgrades the
data directory in place on the first start, with `pg_upgrade --link`. After the
new server has started on the data, the old major cannot read it again.

| Target chart | What its `docs/postgresql.md` describes |
|---|---|
| 2.2.2 (PostgreSQL 18) | A `pgautoupgrade` init container. It deletes the old cluster once it succeeds, and there is no downgrade |
| `main` (PostgreSQL 19) | A `pgdata-upgrade` init container, a dump command chain to run first, a table of what it does per volume layout, and "If the upgrade fails" |

Open `docs/postgresql.md` in the target chart and follow it. In every version:

- Dump the database before the upgrade and check that the dump is complete.
  The `main` doc greps the file for `-- PostgreSQL database dump complete`.
- Stop core and jobservice before the dump so nothing writes during it.
- With `core.autoscaling` or `jobservice.autoscaling` on, scale the two
  Deployments back up by hand afterwards. The `main` doc notes that the HPA does
  not scale up from 0.
- Keep the dump and `secretKey` until Harbor works on the new version.
- A values file that pins `postgresql.image.tag` to the old major fails to
  render on a chart that expects the new one. Remove the pin to upgrade.

## registryctl sidecar and garbage collection

On `main`, the README section "Garbage collection and the registryctl sidecar"
says that from Harbor v2.17.0 the registry serves the GC delete API itself and
the chart drops the `registryctl` sidecar, deciding by the registry image tag.
A registry pinned by digest, or by a tag that is not a release version, needs
`registry.controller.enabled: true` while it is older than v2.17.0. Otherwise
GC runs and keeps the blobs. Read that section when the target chart has it.

## After the upgrade

Run `scripts/verify-install.sh --release <release> --namespace <ns> --url <externalURL>`.
Then compare `helm get values` with the values file, and check
`kubectl -n <ns> get pods` for restarts. For the bundled
PostgreSQL, read the init container log as the target chart's
`docs/postgresql.md` describes.

## Rolling back

`helm rollback` restores the manifests only. The database keeps the schema the
newer Harbor migrated it to, and an older core may refuse to start on it. An
upgraded PostgreSQL data directory stays upgraded. The way back is the dump.
Tell the user this before the upgrade.
