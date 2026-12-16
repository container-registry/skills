# Trusting a private CA in a compose install

Read this when Harbor has to reach an OIDC provider, an LDAP server, an S3
endpoint, a replication target or a Trivy database mirror whose certificate is
signed by a private CA.

Sources: `deploy/compose/README.md` section "Private CA Certificates" and
`dockerfile/README.md` section "Trusted CA Certificates" at `main` commit
`f5387ea` of
[container-registry/container-registry](https://github.com/container-registry/container-registry),
and the docs page
[Runtime Settings](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/runtime-settings/index.md),
read on 2026-12-14. The override file was merged with `podman-compose config`
against the `main` compose file. No container was started with it.

## How trust works in the images

The Go images set `SSL_CERT_DIR` to a list that includes `/etc/harbor/ca` and
`/harbor_cust_cert`. Every PEM file in those directories is trusted in addition
to the public bundle. The certificates are read once at process start.

Two images behave differently:

| Image | Behaviour |
|---|---|
| portal | Runs nginx and does not read these directories |
| Trivy adapter | Does not set `SSL_CERT_DIR`, so it ignores `/etc/harbor/ca` until the override sets the variable |

## Steps

The commands are written for Docker. On a Podman host use `podman compose`
in their place.

1. Put the CA certificate, PEM encoded, in `deploy/compose/config/ca/`. Make it
   world-readable (`chmod 644`), because the containers run as UID 10000.
2. Copy the override from the compose README section "Private CA Certificates"
   into `docker-compose.override.yaml` next to `docker-compose.yaml`. Compose
   loads that file name automatically. Use the README of the checked-out tag.
3. Make the service list in the override match the compose file. List the
   services of the base file alone, because the override adds its own:
   `docker compose -f docker-compose.yaml config --services`. Remove every
   service block from the override whose name is not in that list. See the
   first pitfall below.
4. Check the merge with `docker compose config --quiet`.
5. Ask the user, then restart the services so they read the certificate:
   `docker compose up -d`.

## Pitfalls

- An override entry for a service that the compose file does not have creates
  that service. The README on `main` still lists `registryctl` in the override,
  while the `main` compose file has no such service. Merging the two yields a
  `registryctl` service with a volume and no image. Remove the `registryctl`
  line when the base file's service list does not contain it. Report the
  mismatch to the user as a docs issue in the upstream repository.
- Mount the CA directory at `/etc/harbor/ca`. Do not mount a volume over
  `/etc/ssl/certs`, which holds the public bundle. `dockerfile/README.md` asks
  for single files there, never a directory.
- Setting `SSL_CERT_DIR` yourself replaces the image's list. Repeat the default
  directories in the new value, as the docs page describes, or the public CAs
  are no longer trusted.
- A changed certificate has no effect until the service restarts.
- This covers outgoing connections from Harbor. Clients that talk to a Harbor
  with a self-signed or private certificate need that CA in their own trust
  store. The compose README section "TLS Certificates" covers the Docker side.

## Verify

Trigger the connection that needed the CA: the OIDC or LDAP connection test in
the Harbor configuration, the "test connection" of a registry endpoint, or a
scan. If the logs of the service (`docker compose logs core`) still show a
certificate verification error, the certificate is not mounted in that service
or the service was not restarted.
