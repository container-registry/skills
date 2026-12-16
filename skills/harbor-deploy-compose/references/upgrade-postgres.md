# Moving a compose install to a newer compose file

Read this before replacing `docker-compose.yaml` on a host that already has
data. It says how to tell which case applies and what has to hold in every
case. The commands are in `deploy/compose/README.md` of the target tag. Run
them from there, because the sequence differs between releases.

Sources: `deploy/compose/README.md` and `docker-compose.yaml` at tag `v2.16.1`
and at `main` commit `f5387ea`, and `deploy/chart/files/pg-upgrade.sh` at
`main`, in
[container-registry/container-registry](https://github.com/container-registry/container-registry/tree/main/deploy/compose),
read on 2026-12-14. No upgrade was run while writing this skill.

No public page describes a minor-version upgrade of 8gcr from start to finish.
The compose README covers the database, the secret key and the registryctl
removal. For everything else, read the
[Harbor release notes](https://container-registry.com/docs/release-notes/harbor/index.md)
between the two versions and tell the user that the procedure is assembled from
those pieces.

## What to find out first

Run these in the existing checkout, with the old compose file still in place.
The commands are written for Docker. On a Podman host use `podman compose` in
their place.

| Question | How |
|---|---|
| Which tag is checked out, which is the target | `git describe --tags`, then the tag list from the skill's step 2 |
| Which PostgreSQL major holds the data | `docker compose exec -T postgresql postgres --version` |
| Which PostgreSQL major the target compose file runs | The `image:` of the `postgresql` service in the target `docker-compose.yaml` |
| Does `config/secret_key` exist | `ls -l config/secret_key` |
| Does the old file have a `registryctl` service and the target not | `grep -n registryctl docker-compose.yaml` in both |

## Cases

| Running | Target compose file | What the target README describes |
|---|---|---|
| Same PostgreSQL major | Same major | No database step. Update the checkout and `HARBOR_TAG` together, then `docker compose up -d` |
| One major older, data in `<major>/docker` on the volume | Has a `postgresql-upgrade` service | An in-place upgrade with `pg_upgrade --link` before the database starts. Dump first. After the new server has started, the old major cannot start on that data again |
| Older data at `/var/lib/postgresql/data` | Any newer major | Dump with the old compose file, then restore into an empty volume. The in-place path refuses this layout and names the directory it found |
| No `config/secret_key` | A file that mounts it | Create the key once before the first start, as the README section "Secret Key" describes, then keep it |
| Has `registryctl` | Has none | Raise `HARBOR_TAG` to a version the target README allows, and start with `--remove-orphans` so the old container is removed |

The README at tag `v2.16.1` describes only the dump and restore path, into
PostgreSQL 18. The README on `main` describes the in-place path from 18 to 19
and keeps dump and restore as the fallback.

## What holds in every case

- Dump before touching the compose file, and stop Harbor's writers first, the
  way the README of that release does, so nothing writes during the dump.
- Check the dump before going on. Both READMEs grep the file for the line
  `-- PostgreSQL database dump complete`. An incomplete dump is not a backup.
- Do not remove a volume or a data directory until the upgraded Harbor works.
  The READMEs guard the removal behind the dump check. Keep that guard, and ask
  the user before any step that deletes data.
- Keep `harbor.sql` and `config/secret_key` together. One is useless without
  the other for stored credentials.
- Update the compose file and `HARBOR_TAG` together. The README warns that an
  older portal image stays `unhealthy` under a newer compose file even though
  it works, because the health probe differs.
- Settings edited directly in the old `postgresql.conf` are not carried over by
  the in-place path. `max_connections` is set on the command line in the
  compose file, so change it there or in an override file.

## After the start

1. Read the upgrade service log where the target has one:
   `docker compose logs postgresql-upgrade`. The README names the line that a
   successful upgrade ends with.
2. Run `scripts/verify.sh`.
3. Only when Harbor works, and after asking the user, remove the old data
   directory with the command from the README.

If the upgrade fails, the README section for that release explains how to
retry and how to restore the dump. Stop and show the user the log before
choosing either.
