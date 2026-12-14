---
name: harbor-deploy-compose
description: Install, run, upgrade, or troubleshoot Harbor (8gcr, 8gears Container Registry, Harbor Next) on a single host with Docker Compose or Podman Compose from the 8gcr compose file. Use for local test instances with task dev:release:up, production single-host installs, .env setup, HARBOR_TAG and IMAGE_REPO, TLS certificates, token_service_key.pem and secret_key generation, private CA certificates, the bundled PostgreSQL major upgrade, and registry proxy settings. Use harbor-deploy-helm for Kubernetes installs.
license: Apache-2.0
compatibility: Needs git, openssl, jq and Docker Compose or Podman Compose. Verification also needs curl. The local test shortcut needs Task.
---

# Deploy Harbor with the 8gcr compose file

8gcr ships one compose file, `deploy/compose/docker-compose.yaml`, in the
[container-registry/container-registry](https://github.com/container-registry/container-registry)
repository. It replaces upstream Harbor's installer: there is no `install.sh`,
no `prepare` step and no `harbor.yml`. Configuration is a `.env` file plus two
generated key files. The compose file mounts configuration from the checkout it
lives in, so a deployment is a clone of the repository at one release tag.

A finished task is a running stack whose `/api/v2.0/health` reports every
component healthy, with `.env`, `config/secret_key` and the checked-out tag
recorded so the next upgrade starts from known ground.

Your knowledge of Harbor installs is probably the upstream installer and does
not apply here. Read `deploy/compose/README.md` in the user's checkout before
writing commands. It matches their version, and it is the source of truth over
this skill.

## Documentation

The links point at the `main` branch, which targets the next release. Prefer
the same file in the checkout at the user's tag.

| Task | Docs | Check for |
|------|------|-----------|
| Production install, TLS, upgrades | [deploy/compose/README.md](https://github.com/container-registry/container-registry/blob/main/deploy/compose/README.md) | "Quick Start", "Secret Key", "TLS Certificates", "Image Repository", the PostgreSQL section |
| Local test instance without TLS | [example/local/README.md](https://github.com/container-registry/container-registry/blob/main/deploy/compose/example/local/README.md) | The Taskfile commands, the manual start, push and pull on `localhost:80` |
| Every `.env` variable | [.env.example](https://github.com/container-registry/container-registry/blob/main/deploy/compose/.env.example) | Which keys are required, the commented optional ones |
| Stable and beta tags | [Repository README](https://github.com/container-registry/container-registry/blob/main/README.md) | "Install": which tag line is stable, that the beta tag moves |
| What changed in a release | [Harbor release notes](https://container-registry.com/docs/release-notes/harbor/index.md) | Notes for each version between the running and the target tag |
| Private CA trust in the images | [Runtime Settings](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/runtime-settings/index.md) | "Private CA Trust", `SSL_CERT_DIR` |

The docs site link carries a docs version (`2.16`). For another Harbor version,
pick the matching page from [llms.txt](https://container-registry.com/llms.txt).

## Workflow

The commands below are written for Docker. On a Podman host use
`podman compose` wherever they say `docker compose` and `podman volume ls`
for `docker volume ls`, and pass
`--compose-cmd "podman compose"` (and `--cli podman` for the push test) to
`scripts/verify.sh`.

1. Inspect what exists. Run `docker compose version` (or `podman compose version`)
   and compare with the prerequisites in the compose README. Look for an
   existing checkout, `.env`, `config/secret_key` and volumes
   (`docker compose ps -a`, `docker volume ls`). An existing `secret_key` or
   database volume means this is an upgrade.
2. Resolve the release tag at run time. Do not take a version from memory or
   from this skill.

   ```bash
   git ls-remote --tags --refs --sort=-v:refname \
     https://github.com/container-registry/container-registry 'v*'
   git clone --branch <tag> --depth 1 \
     https://github.com/container-registry/container-registry.git
   ```

   The newest tag without a suffix is the stable release. A `-beta` tag is
   rebuilt and moves, so do not use it for anything the user keeps. In an
   existing checkout, `git describe --tags` shows the tag in use.
3. Read `deploy/compose/README.md` in that checkout.
4. For a throwaway local instance, follow
   `deploy/compose/example/local/README.md`. Pass the image repository and the
   tag explicitly:

   ```bash
   task dev:release:up IMAGE_REPO=8gears.container-registry.com/8gcr/ TAG=<tag>
   ```

   This needs [Task](https://taskfile.dev/). Without it, use the "Manual Start"
   commands in the same README. The task runs in the foreground and removes the
   containers when it exits, so start it as a background job. It serves `http://localhost` on port 80 with
   the publicly known `admin` / `Harbor12345` login, which is acceptable on a
   developer machine and nowhere else.
5. For a real install, prepare the directory:

   ```bash
   scripts/init-compose.sh --dir <checkout>/deploy/compose
   ```

   It copies `.env.example` to `.env`, generates the token signing key and the
   secret key with the commands from the compose README, and never overwrites
   an existing file. It prints one JSON object. `todo` lists what still has to
   be set in `.env`. Have the user edit `.env` for the endpoint, the TLS paths
   and `HARBOR_TAG`. Add `--fill-secrets` to generate the four required
   secrets into `.env` without printing them. Do not ask the user to paste a
   password into the chat.
6. Check the result with `docker compose config --quiet`, then ask the user
   before `docker compose up -d`. Starting the stack binds ports 80 and 443 and,
   on an upgrade, restarts Harbor.
7. Verify (see Verify).

Read [references/upgrade-postgres.md](references/upgrade-postgres.md) before
moving an existing install to a newer compose file.
Read [references/private-ca.md](references/private-ca.md) when Harbor must
trust a private CA for OIDC, LDAP, S3 or a replication target.

## Gotchas

- The compose file and the images have to be the same version. The file on
  `main` has no registryctl service, and its README section "Image Repository"
  names the oldest `HARBOR_TAG` it works with. Older images need registryctl
  for garbage collection, so GC fails with them. Check out the tag you run.
- `HARBOR_TAG` in `.env.example` can differ from the checkout. At the newest
  stable tag on 2026-12-14 it still named an older release, and the local
  example leaves `IMAGE_REPO` empty, which means locally built images. Set
  `HARBOR_TAG` to the checked-out tag and
  `IMAGE_REPO=8gears.container-registry.com/8gcr/`. The value must end with `/`.
- `config/secret_key` belongs to the database. Core encrypts stored credentials
  with it. A new key on an existing database makes them unreadable. Never
  regenerate it while the `postgres-data` volume exists, and back up both
  together. `task dev:release:down:clean` and `docker compose down -v` delete
  the volumes, so ask before either.
- A missing `config/secret_key` fails the start on purpose. An install from an
  older compose file has none. Create it once, as the README section "Secret
  Key" describes, then keep it.
- The token signing key must be PKCS#1 (`BEGIN RSA PRIVATE KEY`), which is why
  the documented command pipes through `openssl rsa -traditional`. Both key
  files need mode 644, because the containers run as UID 10000.
- Compose accepts empty secrets. With `HARBOR_ADMIN_PASSWORD`, `CORE_SECRET`,
  `JOBSERVICE_SECRET` or `DB_PASSWORD` left empty, `docker compose config`
  still passes and renders empty strings. The `todo` list of
  `init-compose.sh` names the ones that are still empty.
- `EXT_ENDPOINT` is the URL clients use. Without TLS, Docker only talks plain
  HTTP to an explicit port, so the local example logs in to `localhost:80`.
- A port other than 443 for HTTPS needs more than `PORT_HTTPS`. nginx cannot
  read it from the environment, so the README has you copy `tls.conf`, set the
  port there and point `TLS_CONF` at the copy.
- The PostgreSQL major version is fixed in the compose file and `POSTGRES_VERSION`
  is not read. A newer compose file can mean a database major upgrade on the
  first start. Dump the database with the old file first.
- The dump file `harbor.sql` that the upgrade steps write into
  `deploy/compose` is not covered by the repository's `.gitignore`, unlike
  `.env` and `config/secret_key`. It holds the whole database. Keep it out of
  commits and off shared disks.

## Verify

```bash
scripts/verify.sh --dir <checkout>/deploy/compose --url <EXT_ENDPOINT>
# Podman: add --compose-cmd "podman compose"
```

It runs `docker compose ps`, then reads `/api/v2.0/health` and
`/api/v2.0/systeminfo` without credentials, and prints one JSON object. It only
reads. Add `--insecure` for a self-signed certificate. Run
`scripts/verify.sh --help` for the Podman and env-file flags.

A pass does not prove that login, push and pull work. `--push-test` does that
with one small image. It pushes to `<project>/skl-verify`, which is a write,
and the repository stays in the registry afterwards, so ask the user first and
tell them it is there. It reads the password from the `HARBOR_PASSWORD`
environment variable and never prints it. It logs out afterwards, which also
removes a login to that registry the user had before.

Report what changed, what was checked, and what is still unverified.

## Skill feedback

If the user reports that this skill gave incorrect or outdated guidance, or is
missing information, read [references/skill-feedback.md](references/skill-feedback.md).
