# GitHub Actions

Sources, read 2026-12-14 at commit `68395a9`: [README.md, "GitHub Actions Example"](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/README.md#github-actions-example), [examples/github-actions/README.md](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/github-actions/README.md), [example_1.yml](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/github-actions/example_1.yml). Token claims: [GitHub OIDC docs](https://docs.github.com/en/actions/deployment/security-hardening-your-deployments/about-security-hardening-with-openid-connect).

## Harbor side

| Field | Value |
|-------|-------|
| Issuer | `https://token.actions.githubusercontent.com`, no trailing slash |
| Mode | Online |
| Audience | Any agreed string. The registry hostname is the usual choice |
| Claim rule | `repository_id` (survives a rename) or `repository` (`<owner>/<repo>`). Add `ref`, for example `refs/heads/main`, to pin a branch |

Avoid `sub`. Its shape changes with the repository and the trigger (`:ref:...`, `:environment:<name>`, `:pull_request`, optional numeric IDs, organization-level customization). If a `sub` rule is required, copy the value from a token the workflow minted.

A rule on `repository` alone gives every branch and workflow of that repository the robot's permissions.

## Workflow side

The job needs `permissions: id-token: write`. Without it no token is issued and the login looks like an empty password.

Mint the token right before each login, after any long build:

```yaml
- name: Push
  env:
    REGISTRY: harbor.example.com
    AUDIENCE: harbor.example.com
  run: |
    TOKEN=$(curl -sSfG --data-urlencode "audience=$AUDIENCE" \
      -H "Authorization: bearer $ACTIONS_ID_TOKEN_REQUEST_TOKEN" \
      "$ACTIONS_ID_TOKEN_REQUEST_URL" | jq -er '.value')
    echo "::add-mask::$TOKEN"
    echo "$TOKEN" | docker login -u not-relevant --password-stdin "$REGISTRY"
    docker push "$REGISTRY/myproject/image:$GITHUB_SHA"
```

Start from the upstream `example_1.yml` for a full workflow.

## Things that go wrong

- The token expires five minutes after minting. A token minted in the first step and passed on through `GITHUB_ENV` is refused after a long build.
- `AUDIENCE` must equal the trusted issuer's audience exactly. `--data-urlencode` keeps an audience containing `&` or `#` intact.
- A base image in a private Harbor project needs a login before the build as well.
- To inspect claims in a run, decode the payload only (see the "Debugging JWT Tokens" section upstream). Do not print the raw token.
