---
name: harbor-workload-identity-federation
description: Set up or debug secretless push and pull to 8gcr (8gears Container Registry) with Federated Robot Accounts, not in upstream Harbor. Use for workload identity federation, OIDC trusted issuers, claim rules, keyless login from CI, SPIRE or Flux.
license: Apache-2.0
compatibility: Needs curl and jq. 8gcr only, with a license for Federated Robot Accounts.
---

# Federated Robot Accounts in 8gcr

8gcr only: a commercial extension that needs a license, absent from upstream Harbor, with no entry in the public `swagger.yaml`. Done means the workload logs in with its own OIDC token and the robot's claim rules admit that workload and no other. The docs are the source of truth.

## Docs

- [Federated Robot Accounts](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/index.md): model, permissions.
- [Connect a Federated Identity Provider](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/connect-a-federated-identity-provider/index.md): issuer fields, modes, egress, API table.
- [Create a Federated Robot Account](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/create-a-federated-robot-account/index.md): claim rule matching and limits.
- [Authenticating a Workload](https://container-registry.com/docs/2.16/user-manual/images/authenticating-a-workload-with-a-federated-robot-account/index.md) and [Optional Features](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/optional-features/index.md): login, feature key.
- [Troubleshooting](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/troubleshooting-federated-robot-accounts/index.md): stages, core log messages.
- [llms.txt](https://container-registry.com/llms.txt): docs for the instance's `harbor_version`.

## Workflow

1. Inspect the version, the feature gate and existing trusted issuers. Reuse an issuer with the same URL and audience.
2. Pipe a real token from the workload to `scripts/wif-token.sh decode` and copy `iss`, `aud` and claim values from its output. Never ask the user to paste a password or token; scripts read them from env and stdin.
3. Create the gate, trusted issuer, robot and claim rules per [references/harbor-setup.md](references/harbor-setup.md). Ask before enabling the gate or creating a system trusted issuer.
4. Wire the workload: [github-actions](references/github-actions.md), [gitlab-ci](references/gitlab-ci.md), [circleci](references/circleci.md), [forgejo-actions](references/forgejo-actions.md) (Codeberg too), [spire](references/spire.md), [flux](references/flux.md). Mint the token right before each login.

## Gotchas

- Claim rules are exact string matches: no wildcards or prefixes; a trailing slash on `iss` or `aud` counts.
- A claim rule without `robot_id` becomes an issuer rule every token must pass. Confirm the robot exists first.
- One rule per claim path per robot. Use one robot per identity or a broader claim such as `repository`.
- Clients get the same error for every rejected token. Use [references/troubleshooting.md](references/troubleshooting.md); more traps in [references/gotchas.md](references/gotchas.md).

## Verify

Run `scripts/wif-token.sh diagnose` (see `--help`) on a fresh token. It skips signature, permissions and network, so then push or pull from the workload and confirm a token from an excluded workload is refused.

Related: `harbor-credential-provider` for kubelet pulls, [harbor-robot-accounts](../harbor-robot-accounts/SKILL.md) for robots with a secret, [harbor-configure](../harbor-configure/SKILL.md) for other feature toggles.
If the user reports wrong or missing guidance, read [references/skill-feedback.md](references/skill-feedback.md).
