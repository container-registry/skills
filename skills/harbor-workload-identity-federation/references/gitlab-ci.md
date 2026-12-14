# GitLab CI

Sources, read 2026-12-14 at commit `68395a9`: [README.md, "GitLab CI Example"](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/README.md#gitlab-ci-example), [examples/gitlab-ci/README.md](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/gitlab-ci/README.md), [.gitlab-ci.yml](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/gitlab-ci/.gitlab-ci.yml). Token claims: [GitLab ID token docs](https://docs.gitlab.com/ci/secrets/id_token_authentication.html).

## Harbor side

| Field | Value |
|-------|-------|
| Issuer | `https://gitlab.com` for GitLab.com, no trailing slash. For a self-managed instance, read `iss` from a decoded token |
| Mode | Online, when Harbor core can reach the instance |
| Audience | Any agreed string. The registry hostname is the usual choice |
| Claim rule | `project_path` (`<group>/<project>`). Add `ref_path`, for example `refs/heads/main`, or `ref` to pin a branch |

gitlab.com publishes a `claims_supported` list without `namespace_path`, so Harbor refuses a rule on it even though tokens carry the claim. Run `validate` and read `claims_supported` before choosing a claim.

## Pipeline side

The job requests the token with `id_tokens`. GitLab puts it in the named variable:

```yaml
build-and-push:
  image: docker:latest
  services:
    - docker:dind
  id_tokens:
    ID_TOKEN:
      aud: harbor.example.com
  script:
    - echo "$ID_TOKEN" | docker login -u not-relevant --password-stdin harbor.example.com
    - docker build -t harbor.example.com/myproject/image:$CI_COMMIT_SHA .
    - docker push harbor.example.com/myproject/image:$CI_COMMIT_SHA
```

Adapt the Docker or BuildKit setup to the runner. The upstream example uses a remote BuildKit endpoint and writes the Docker auth file directly.

## Things that go wrong

- No `id_tokens` block means no `$ID_TOKEN`, and the login sends an empty password.
- The `aud` under `id_tokens` must equal the trusted issuer's audience exactly.
- A self-managed GitLab on a private network or a private CA needs the egress allowlist or `ca_bundle` on the issuer. See [harbor-setup.md](harbor-setup.md).
