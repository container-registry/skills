# Compose gotchas

- Podman: use `podman compose` and `podman volume ls`; pass `--compose-cmd "podman compose"` and `--cli podman` to `scripts/verify.sh`.
- `-beta` tags are rebuilt and move. Do not use them for anything the user keeps.
- The local example serves `http://localhost` on port 80 with `admin` / `Harbor12345`. Use it on a developer machine only.
- `.env.example` can name an older `HARBOR_TAG` than the checkout, and the local example leaves `IMAGE_REPO` empty (locally built images). Set both.
- Images older than the compose file's minimum `HARBOR_TAG` (README "Image Repository") fail garbage collection.
- The token signing key must be PKCS#1 and both key files mode 644. Use the README commands or `scripts/init-compose.sh`.
- Without TLS, log in to an explicit port, for example `localhost:80`.
- HTTPS on a port other than 443: copy `tls.conf`, set the port there and point `TLS_CONF` at the copy. `PORT_HTTPS` alone is not enough.
- `POSTGRES_VERSION` is not read; the compose file fixes the major.
- Keep `harbor.sql` from an upgrade out of commits and off shared disks. `.gitignore` does not cover it.
- The verify push test leaves `<project>/skl-verify` in the registry and logs out of it afterwards. Tell the user.
