---
name: harbor-deploy-compose
description: Install, upgrade, or troubleshoot Harbor and 8gcr (8gears Container Registry) on one host with the 8gcr compose file. Use for docker compose or podman compose, local test instances, .env, secret_key, TLS, private CA, and PostgreSQL upgrades.
license: Apache-2.0
compatibility: Needs git, openssl, jq and Docker Compose or Podman Compose. Verification also needs curl. The local test shortcut needs Task.
---

# Deploy Harbor with the 8gcr compose file

Applies to 8gcr's `deploy/compose` in [container-registry/container-registry](https://github.com/container-registry/container-registry), images from `8gears.container-registry.com/8gcr/`. No `install.sh`, `prepare` or `harbor.yml`; upstream Harbor's offline installer is out of scope. Done means `/api/v2.0/health` is healthy and `.env`, `config/secret_key` and the tag are recorded. `deploy/compose/README.md` at the user's tag is the source of truth.

## Docs

- [Compose README](https://github.com/container-registry/container-registry/blob/main/deploy/compose/README.md): install, secret key, TLS, image repository, PostgreSQL.
- [Local example README](https://github.com/container-registry/container-registry/blob/main/deploy/compose/example/local/README.md): Taskfile and manual start.
- [.env.example](https://github.com/container-registry/container-registry/blob/main/deploy/compose/.env.example): every `.env` key.
- [Harbor release notes](https://container-registry.com/docs/release-notes/harbor/index.md): versions between running and target.

## Workflow

1. Inspect: checkout, `.env`, `config/secret_key`, `docker compose ps -a`, `docker volume ls`. An existing key or database volume means an upgrade.
2. Resolve the tag at run time: `git ls-remote --tags --refs --sort=-v:refname https://github.com/container-registry/container-registry 'v*'`. Use the newest tag without a suffix, `git clone --branch <tag> --depth 1`, and read its compose README.
3. Local throwaway: `task dev:release:up IMAGE_REPO=8gears.container-registry.com/8gcr/ TAG=<tag>` as a background job.
4. Real install: `scripts/init-compose.sh --dir <checkout>/deploy/compose --fill-secrets` (see `--help`). Have the user set the endpoint, TLS paths and `HARBOR_TAG` in `.env`.
5. Run `docker compose config --quiet`, then ask before `docker compose up -d`.

Read [references/gotchas.md](references/gotchas.md) on Podman, a non-443 HTTPS port or a failed step, [references/upgrade-postgres.md](references/upgrade-postgres.md) before moving an existing install to a newer compose file, and [references/private-ca.md](references/private-ca.md) when Harbor must trust a private CA.

## Gotchas

- Run the compose file from the same tag as the images: `HARBOR_TAG=<tag>`, `IMAGE_REPO=8gears.container-registry.com/8gcr/` (trailing `/`).
- Never regenerate `config/secret_key` while the `postgres-data` volume exists. Back up both together, and ask before `docker compose down -v` or `task dev:release:down:clean`; both delete the volumes, and the task also deletes the local secret key.
- Never ask the user to paste a secret.

## Verify

Run `scripts/verify.sh --dir <checkout>/deploy/compose --url <EXT_ENDPOINT>` (see `--help`). It does not prove push or pull; `--push-test` does but writes to the registry, so ask first.

Related: [harbor-deploy-helm](../harbor-deploy-helm/SKILL.md) for Kubernetes installs.
If the user reports wrong or missing guidance, read [references/skill-feedback.md](references/skill-feedback.md).
