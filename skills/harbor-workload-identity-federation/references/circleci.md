# CircleCI

Sources, read 2026-12-14 at commit `68395a9`: [examples/circleci/README.md](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/circleci/README.md), [config.yml](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/circleci/config.yml). Token claims: [CircleCI OIDC tokens](https://circleci.com/docs/guides/permissions-authentication/openid-connect-tokens/).

## Harbor side

| Field | Value |
|-------|-------|
| Issuer | `https://oidc.circleci.com/org/<org-id>`. One issuer per CircleCI organization, so one trusted issuer per organization |
| Mode | Online |
| Audience | Any agreed string. The registry hostname is the usual choice |
| Claim rule | `oidc.circleci.com/project-id` with the project ID. Add `oidc.circleci.com/vcs-ref`, for example `refs/heads/main`, to pin a branch |

The organization ID is under Organization Settings > Overview, the project ID under Project Settings > Overview. Prefer the project ID over `sub`, which contains the ID of the user who triggered the pipeline.

## Job side

```bash
TOKEN=$(circleci run oidc get --aud "harbor.example.com")
echo "$TOKEN" | docker login -u circleci --password-stdin harbor.example.com
```

## Things that go wrong

- `$CIRCLE_OIDC_TOKEN` also holds a token, but its audience is always the organization ID. Use `circleci run oidc get --aud` so Harbor sees the audience it expects.
- `circleci run oidc get` does not mask the token. Do not echo it.
