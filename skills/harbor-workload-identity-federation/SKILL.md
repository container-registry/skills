---
name: harbor-workload-identity-federation
description: Set up, review, or debug secretless push and pull against Harbor or Container Registry (8gcr, 8gears Container Registry, Harbor Next) with Federated Robot Accounts and OIDC tokens. Use for workload identity federation, trusted issuers, claim rules, keyless docker login from GitHub Actions, GitLab CI, CircleCI, Forgejo Actions or Codeberg, SPIFFE/SPIRE and Flux, and for a 401, "invalid username/password" or "no robots matched your token" on a token login. Use harbor-credential-provider for Kubernetes image pulls through the kubelet, and harbor-robot-accounts for robots with a stored secret.
license: Apache-2.0
compatibility: Needs curl and jq. Federated Robot Accounts are a commercial 8gcr feature and do not exist in upstream Harbor.
---

# Workload identity federation in Harbor

A federated robot account is a robot account without a secret. A workload presents a short-lived JWT from an issuer it already has, Harbor checks it against a trusted issuer, and claim rules pick the robot whose permissions apply. A finished task is a pipeline or workload that logs in with its own token, and a robot whose claim rules admit that workload and no other.

Your knowledge of this feature is probably outdated: it is 8gcr only, the API is not in the public `swagger.yaml`, and behaviour changed in 2.15.12, 2.15.16 and 2.16.1. Read the matching page below before writing config, commands or API calls. The docs are the source of truth over this skill.

## Documentation

| Task | Docs | Check for |
|------|------|-----------|
| Understand the model and who may manage what | [Federated Robot Accounts](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/index.md) | Feature settings, sign-in flow, permission table |
| Register an issuer | [Connect a Federated Identity Provider](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/connect-a-federated-identity-provider/index.md) | Online and manual mode, field table, validation rules, egress policy, CA bundle, JWKS caching, the API table |
| Create the robot and its claim rules | [Create a Federated Robot Account](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/create-a-federated-robot-account/index.md) | How rules are matched, which claims to use, rule limits |
| Log in from a pipeline | [Authenticating a Workload with a Federated Robot Account](https://container-registry.com/docs/2.16/user-manual/images/authenticating-a-workload-with-a-federated-robot-account/index.md) | Token as password, username is not read |
| Work out why a token was rejected | [Troubleshooting Federated Robot Accounts](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/troubleshooting-federated-robot-accounts/index.md) | The four stages, core log messages |
| Turn the feature on | [Optional Features](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/optional-features/index.md) | Feature key, environment variable lock |

The links carry a docs version. Pick the version that matches the instance from [llms.txt](https://container-registry.com/llms.txt). Runnable examples live in [harbor-workload-identity-federation](https://github.com/container-registry/harbor-workload-identity-federation).

## Workflow

1. Inspect first. Read the Harbor version from `GET /api/v2.0/systeminfo`, check the feature gate, and list existing trusted issuers. An issuer URL plus audience can exist only once, so reuse a matching one.
2. Get a real token from the workload and decode it with `scripts/wif-token.sh decode`. Copy `iss`, `aud` and the claims you will match from that output. Values are compared as exact strings, so typed-from-memory values fail.
3. Set up the Harbor side: feature gate, trusted issuer (dry run with `validate` first), robot with `trusted_issuer_id`, claim rules with the robot's real ID. Follow [references/harbor-setup.md](references/harbor-setup.md). Enabling the gate and creating a system trusted issuer affect the whole instance, so ask before doing either.
4. Wire the workload using the file for its platform:

| Platform | Read |
|----------|------|
| GitHub Actions | [references/github-actions.md](references/github-actions.md) |
| GitLab CI | [references/gitlab-ci.md](references/gitlab-ci.md) |
| CircleCI | [references/circleci.md](references/circleci.md) |
| Forgejo Actions, Codeberg | [references/forgejo-actions.md](references/forgejo-actions.md) |
| SPIFFE/SPIRE | [references/spire.md](references/spire.md) |
| Flux `OCIRepository` and `ImageRepository` | [references/flux.md](references/flux.md) |

5. Verify as described below.

Give the robot the narrowest permissions and rules that do the job. A robot that may push needs tighter rules than one that only pulls.

Never ask the user to paste a password or a raw token into the chat. Scripts read credentials from the environment and tokens from stdin. A raw token is a credential until it expires. A decoded payload is not, but it names repositories, users and service accounts, so share only the claims the task needs.

## Gotchas

- **Claim rules take wildcards or prefixes.** They do not. Every rule is an exact string comparison, and `*` is compared literally. One robot stands for one value per claim. [How Claim Rules Are Matched](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/create-a-federated-robot-account/index.md)
- **`iss` and `aud` are claim rules.** Both belong to the trusted issuer, and Harbor refuses them as claim paths with 400. The audience is a required field of the issuer and cannot be changed once set.
- **A trailing slash on the issuer does not matter.** It does. The issuer must equal the token's `iss` and the discovery document's `issuer` character for character. The same holds for the audience, scheme and port included.
- **A claim rule without `robot_id` is harmless.** Harbor stores it as an issuer claim rule that every token from that issuer has to satisfy, and answers 201. Never post a rule with an empty or zero robot ID unless that is the intent. Check the robot create succeeded first.
- **A second `sub` rule widens a robot.** A robot takes one rule per claim path, and a second one is refused with 409. Use one robot per identity, or match a broader claim such as `repository` or `kubernetes.io.namespace`.
- **`sub` is the right claim on GitHub.** Its shape differs between repositories and triggers. Match `repository_id` or `repository`, and add `ref` to pin a branch. [references/github-actions.md](references/github-actions.md)
- **The token can be minted once at the start of the job.** GitHub tokens expire five minutes after minting and Harbor allows 60 seconds of clock skew. Mint and log in right before each push or pull.
- **The gate is set through `/configurations`.** From 2.16 it is `PUT /api/v2.0/features/{key}`, and `/configurations` answers `400 ... is a feature toggle`. 2.15 uses `/configurations`.
- **Project robots only need the main gate.** A `level: project` robot also needs `enable_project_federated_robot_accounts`, even when it links to a system trusted issuer.
- **Harbor tells the client why a login failed.** It does not. Every rejected token gets the same authentication error, and the reason is in the core log. Diagnose from the token and the stored rules instead: [references/troubleshooting.md](references/troubleshooting.md).

## Verify

Mint a fresh token in the workload and pipe it to the diagnosis script, with `HARBOR_URL`, `HARBOR_USER` and `HARBOR_PASS` in the environment:

```bash
scripts/wif-token.sh diagnose < token.jwt
```

Run `scripts/wif-token.sh --help` for the inputs and the list of `status` values. `robot_match` names the robot Harbor would select. The script reads only, and it does not check the signature, the robot's project permissions or the network path from the workload. So finish with a real login and one push or pull from the workload itself, then confirm the robot's name in the project audit log.

Also test the negative case: a token from a workload the rules should exclude (another repository, branch or service account) must be refused.

Report what changed in Harbor, what was checked, and what is still unverified.

## Related skills

- `harbor-credential-provider`: pods pulling images through the kubelet with service account tokens. It uses the trusted issuer and robot described here.
- [`harbor-robot-accounts`](../harbor-robot-accounts/SKILL.md): robots with a stored secret, for clients that cannot obtain a token from an issuer.
- [`harbor-configure`](../harbor-configure/SKILL.md): other feature toggles and system settings.

## Skill feedback

If the user reports that this skill gave incorrect or outdated guidance, or is missing information, read [references/skill-feedback.md](references/skill-feedback.md).
