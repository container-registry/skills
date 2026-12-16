# Forgejo Actions and Codeberg

Sources, read 2026-12-14 at commit `68395a9`: [examples/forgejo-actions/README.md](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/forgejo-actions/README.md), [harbor-wif.yml](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/forgejo-actions/harbor-wif.yml). Token claims: [Forgejo Actions OpenID Connect](https://forgejo.org/docs/next/user/actions/security-openid-connect/).

## Harbor side

| Field | Value |
|-------|-------|
| Issuer | The instance URL followed by `/api/actions`. For Codeberg `https://codeberg.org/api/actions` |
| Mode | Online |
| Audience | Any agreed string. The registry hostname is the usual choice |
| Claim rule | `repository_id` with the numeric repository ID, as a string. Add `ref`, for example `refs/heads/main`, to pin a branch |

Every repository on the instance shares one issuer, so the rule has to name the repository. `GET /api/v1/repos/<owner>/<repo>` on the Forgejo instance returns the ID as `id`. It survives a rename, while a rule on `repository` would match whoever owns that name later.

## Workflow side

The workflow opts in with `enable-openid-connect: true`, which takes the place of GitHub's `id-token: write`. The token is in the `value` field of the response. Capture it and pass it as the password, as the upstream workflow does with Buildah:

```bash
RESPONSE=$(curl -sf -H "Authorization: bearer $ACTIONS_ID_TOKEN_REQUEST_TOKEN" \
  "$ACTIONS_ID_TOKEN_REQUEST_URL&audience=harbor.example.com")
TOKEN=$(echo "$RESPONSE" | sed -n 's/.*"value":"\([^"]*\)".*/\1/p')
: "${TOKEN:?no token in the response}"
echo "$TOKEN" | buildah login -u forgejo --password-stdin harbor.example.com
```

Never let the response reach the job log. It holds the raw token.

## Things that go wrong

- Without the `audience` parameter, `aud` is the instance URL followed by the owner, which will not match the trusted issuer.
- Codeberg's hosted runners have no Docker daemon. The upstream workflow builds with Buildah. Read the upstream README for the runner limits and the Buildah version pin before copying it.
