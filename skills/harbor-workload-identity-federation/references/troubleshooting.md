# Troubleshooting a rejected token

Sources, read 2026-12-14:

- [Troubleshooting Federated Robot Accounts](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/troubleshooting-federated-robot-accounts/index.md)
- [README.md, "Troubleshooting"](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/README.md#troubleshooting) at commit `68395a9`

Error strings below are quoted from those two sources. Harbor's wording can change between releases, so match on the meaning.

A federated sign-in passes four stages. Find the first one that fails.

| Stage | Question | How to check |
|-------|----------|--------------|
| 1 | Did the workload get a token? | The login step sends a non-empty password. `scripts/wif-token.sh decode` prints a payload |
| 2 | Does Harbor accept the token? | When this stage fails on issuer, audience or expiry, `diagnose` answers `no_trusted_issuer`, `token_expired` or `token_malformed`. Signature and JWKS problems show only in the core log |
| 3 | Does a robot match? | `diagnose` answers `robot_match` |
| 4 | Is the robot allowed to do it? | The robot's permissions cover the project and the action |

The client sees the same authentication error for stages 2 and 3, for example `unauthorized` or `invalid username/password`. The reason is in the core service log at debug level, for example `no trusted issuer found for issuer ...` or `JWT signature validation failed`. Ask the operator for that log line when the script cannot explain the failure.

## Stage 1: no token

| Platform | Cause |
|----------|-------|
| GitHub Actions | The job lacks `permissions: id-token: write` |
| GitLab CI | The job has no `id_tokens` block |
| Forgejo Actions | The workflow lacks `enable-openid-connect: true` |
| CircleCI | The job used `$CIRCLE_OIDC_TOKEN`, whose audience is the organization ID |
| Kubernetes kubelet | The node may not request the audience. That belongs to the `harbor-credential-provider` skill |

## Creating or validating the trusted issuer fails

| Error | Cause and fix |
|-------|---------------|
| `403` from any trusted issuer or federated robot call | The feature gate is off |
| `400 audience is required` | Add the `audience` field |
| `400 issuer must use https` | The issuer is `http://` or another scheme |
| `400 ... does not match the expected issuer ...` | The discovery document names a different issuer, often by a trailing slash. Use the document's `issuer` exactly |
| `400 the URL's host is not allowed by the trusted issuer egress policy` | The discovery or JWKS host is blocked, or does not resolve from core. Allowlist it on core |
| `400 failed to fetch OpenID discovery document`, `failed to fetch a valid JWKS document from the URL` | No route, an untrusted certificate, or an issuer that refuses anonymous requests. The remote error is in the core log. For a private CA set `ca_bundle` |
| `400 openid_config_url is required for online validation` | 2.15.15 and older, and 2.16.0. Add `openid_config_url` |
| `OpenID discovery document missing id_token_signing_alg_values_supported` | Use manual mode or fix the document |
| `409 trusted issuer with issuer '...' and audience '...' already exists` | Reuse that issuer, or pick another audience |
| `400 enable_commercial_federated_robot_accounts is a feature toggle` | 2.16 or newer. Use `PUT /features/{key}` |

## Stage 2: Harbor rejects the token

- No trusted issuer for this `iss` and `aud`. Both are exact. A hostname with a port differs from the bare hostname, `https://host` differs from `host`, and a cluster's in-cluster issuer differs from its external URL.
- The trusted issuer has no audience. Core logs `trusted issuer <name> has no audience`. It was created before 2.15.12. Set the audience once, after reading the upgrade notes linked from [harbor-setup.md](harbor-setup.md).
- The token is expired. Mint it right before the login.
- The header has no `kid`, the token has no `exp`, or the header lists `crit` extensions.
- Invalid signature. In online mode after a key rotation, an unknown `kid` triggers a refetch at most once every 30 seconds per JWKS URL, so retry. In manual mode nothing refreshes: replace `jwks_keys` with `PUT /trusted-issuers/{id}`. A rebuilt cluster signs with new keys.
- The JWKS endpoint is unreachable from core. Check the route, the egress policy and TLS trust. How long Harbor keeps using keys it already has is described under "JWKS Caching and Rotation" in the docs.

## Stage 3: no robot matches

`diagnose` lists each robot of the issuer with the rule that failed and the value the token has.

- The value differs by a character. Copy it from the decoded token.
- The rule uses a wildcard or prefix. Neither exists.
- A nested claim was written without dots. The Kubernetes namespace is `kubernetes.io.namespace`.
- The robot has no rules. Such a robot never matches.
- The robot is linked to another trusted issuer than the one the token is routed to by `iss` and `aud`.
- The robot is disabled or expired.
- `issuer_rule_mismatch`: an issuer claim rule (no robot ID) does not match. Every token of the issuer has to satisfy it. If nobody intended it, it came from a claims call with an empty `robot_id`. List the rules and delete it after confirming with the user.
- The wrong robot matched. With several matches, the robot with the most rules wins, then the lowest ID. Add a rule to the narrower robot.

Saving a rule can fail too:

| Error | Cause |
|-------|-------|
| `400 claim_path 'iss' is not accepted` | `iss` and `aud` belong to the issuer |
| `400 claim_path '<path>' is not in the trusted issuer's claims_supported list` | The issuer's discovery document does not list the claim |
| `400 robot <id> is not linked to this trusted issuer` | Post the rule through the issuer the robot is linked to |
| `409 robot <id> already has claim_path '<path>'` | One rule per claim path per robot |
| `409 robot claims exactly match existing robot` | Another robot at the same level has the same rule set |

## Stage 4: authenticated but denied

The login works and the push or pull fails. Check the robot's project list and actions like for any robot account. A missing image also looks like a credential failure, so confirm the reference.

## Still stuck

Collect the decoded token payload, the trusted issuer's issuer and audience, and the robot's claim rules. Those three, without the raw token, are what support needs.
