# Harbor setup over the API

Sources, read 2026-12-14:

- [Connect a Federated Identity Provider](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/connect-a-federated-identity-provider/index.md) (field table, validation rules, API table)
- [Create a Federated Robot Account](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/create-a-federated-robot-account/index.md)
- [examples/kubernetes/README.md, "Harbor Setup"](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/README.md#harbor-setup) and [examples/github-actions/README.md](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/github-actions/README.md) at commit `68395a9`

The trusted issuer endpoints are not in the public `swagger.yaml`. The docs API table and the request bodies in the examples above are the only public description, so read them before sending a field this file does not show.

The same steps exist in the portal under **Administration > Trusted Issuers** and **Administration > Robot Accounts**. Use the API when the task has to be repeatable.

## Conventions

The snippets expect `HARBOR_URL` (for example `https://harbor.example.com`), `HARBOR_USER` and `HARBOR_PASS` in the environment. The password goes to curl through a config on stdin, so it never appears in the process list:

```bash
api() {  # api METHOD ENDPOINT [JSON_BODY]
  local method=$1 endpoint=$2 userpass="$HARBOR_USER:$HARBOR_PASS"; shift 2
  userpass=${userpass//\\/\\\\}; userpass=${userpass//\"/\\\"}
  printf 'user = "%s"\n' "$userpass" |
    curl -q -sS -K - -X "$method" -H 'Content-Type: application/json' \
      ${1:+--data-binary} "$@" "${HARBOR_URL%/}/api/v2.0$endpoint"
}
```

The function works in bash and zsh. Do not rename `endpoint` to `path`: zsh ties that name to `PATH`. The two substitutions escape `\` and `"` for curl's config syntax, and `-q` as the first option keeps a personal `.curlrc` out of the request.

A system trusted issuer needs a system administrator. A project trusted issuer needs the project permission `federated-idp`, which only Project Admin holds among the built-in roles.

## 1. Inspect

```bash
api GET /systeminfo | jq -r .harbor_version
api GET /features | jq '.features[] | select(.key | test("federated")) | {key, enabled, editable}'
api GET '/trusted-issuers?page_size=100' | jq '[.[] | {id, name, issuer, audience, offline_validation}]'
```

`/features` exists from 2.16. An empty `harbor_version` for an unauthenticated caller is normal. Send credentials.

## 2. Feature gate

Off by default. Every trusted issuer and federated robot call answers 403 until it is on. Ask the user before changing it.

| Harbor | Call |
|--------|------|
| 2.16 and newer | `PUT /features/enable_commercial_federated_robot_accounts` with `{"enabled":true}` |
| 2.15 | `PUT /configurations` with `{"enable_commercial_federated_robot_accounts":true}` |

A project-level robot also needs the configuration key `enable_project_federated_robot_accounts`. Without it Harbor answers `403 project-level federated robot accounts feature is not enabled`.

If the gate is set through its environment variable on core, the switch is locked and the API cannot change it. See the Optional Features page.

## 3. Trusted issuer

Choose the mode. It cannot be changed afterwards.

| Situation | Mode | Body |
|-----------|------|------|
| Harbor core can reach the issuer over HTTPS (GitHub, GitLab.com, CircleCI, Codeberg, public cluster issuers) | Online | `name`, `issuer`, `audience` |
| Issuer uses a private CA but is reachable | Online | add `ca_bundle` (PEM CA certificates) |
| Harbor cannot reach the issuer (laptop or private cluster) | Manual | add `offline_validation: true` and `jwks_keys` (the JWKS object, public keys only) |
| Discovery document is not at `<issuer>/.well-known/openid-configuration` | Online | add `openid_config_url` |

Dry run first. `validate` runs every creation check and stores nothing:

```bash
BODY=$(jq -n --arg n github-actions --arg iss https://token.actions.githubusercontent.com \
  --arg aud harbor.example.com '{name:$n, issuer:$iss, audience:$aud}')
api POST /trusted-issuers/validate "$BODY" | jq '{issuer, supported_algorithms, claims_supported, errors}'
```

Create only when `errors` is `null`:

```bash
TI=$(api POST /trusted-issuers "$BODY" | jq -r '.id // empty')
: "${TI:?trusted issuer create failed, stop here}"
```

The `${VAR:?}` guard aborts a script, and in an interactive shell it abandons the rest of the command line. Keep it. Every later step needs a real ID.

Version boundaries:

- `validate` and `ca_bundle` need 2.15.16, 2.16.1 or newer.
- 2.15.15 and older, and 2.16.0, answer `openid_config_url is required for online validation`. Add `openid_config_url` set to the issuer without a trailing slash followed by `/.well-known/openid-configuration`.
- From 2.15.12 the audience is a field of the issuer. An issuer created before that may have no audience and rejects every token until it is set once with `PUT /trusted-issuers/{id}` and `{"audience":"..."}`. Read [Upgrading Harbor to 2.15.12](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/deploy/helm/harbor-credential-provider/README.md#upgrading-harbor-to-21512) before touching such an issuer, because the audience can be set only once.

For a project trusted issuer add `project_id`. List them with `GET /trusted-issuers?q=Level%3Dproject,ProjectID%3D<id>`. The plain list returns system issuers only.

Manual mode keys are never refreshed. After a key rotation or a cluster rebuild, replace them with `PUT /trusted-issuers/{id}` and a new `jwks_keys`.

## 4. Federated robot

The robot is an ordinary robot create with `trusted_issuer_id`. No secret is returned.

```bash
ROBOT_BODY=$(jq -n --arg n github-actions --arg p myproject --argjson ti "$TI" '{
  name: $n, level: "system", duration: -1, trusted_issuer_id: $ti,
  permissions: [{kind: "project", namespace: $p,
    access: [{resource: "repository", action: "pull"},
             {resource: "repository", action: "push"}]}]}')
RB=$(api POST /robots "$ROBOT_BODY" | jq -r '.id // empty')
: "${RB:?robot create failed, stop here}"
```

Drop the `push` entry for a workload that only pulls. A system robot links to a system trusted issuer only. A project robot links to an issuer of its own project or to any system issuer.

## 5. Claim rules

Rules attach through the issuer, with the robot they belong to:

```bash
RULES=$(jq -n --argjson rb "$RB" '{rules: [
  {claim_path: "repository", value: "acme/web", robot_id: $rb},
  {claim_path: "ref", value: "refs/heads/main", robot_id: $rb}]}')
api POST "/trusted-issuers/$TI/claims" "$RULES"
api GET "/trusted-issuers/$TI/claims" | jq -c '.[] | {claim_path, value, robot_id}'
```

Build the body with `jq --argjson` as shown. With an empty `$RB`, jq fails and `$RULES` is empty, so stop there instead of posting it. A rule that reaches Harbor with `robot_id` `0` or without one becomes an issuer claim rule that every token of the issuer must satisfy, and it locks out every other workload of that issuer.

What the rules can express:

- Exact string comparison only. A token matches a robot when all of the robot's rules match.
- Nested claims use dots, for example `kubernetes.io.namespace`.
- An array claim matches when any scalar element equals the value.
- When the issuer has `claims_supported`, a claim path must be on that list. gitlab.com's list lacks `namespace_path`, for example.
- `claim_path` up to 128 characters, `value` up to 256.
- Two robots at the same level on one issuer cannot hold identical rule sets (409).
- When several robots match, the one with the most rules wins, then the lowest ID.

To remove rules, send the same `{"rules": [...]}` shape to `DELETE /trusted-issuers/{id}/claims`. The docs say only that the rules to delete go in the body. The shape was confirmed on 2.16.1, where a rule given by `claim_path` and `value` without `robot_id` removed an issuer claim rule.

## 6. Clean up

Delete robots before their issuer. Harbor refuses to delete an issuer that still has robots, and deleting a robot deletes its rules.

```bash
api DELETE "/robots/$RB"
api DELETE "/trusted-issuers/$TI"
```

Ask before deleting anything you did not create in this session.

## Private issuers and egress

Core fetches the discovery document and the JWKS under its own egress policy: `HARBOR_TRUSTED_ISSUER_EGRESS_POLICY` (`allow_all`, `block_restricted`, `public_only`) and `HARBOR_TRUSTED_ISSUER_EGRESS_ALLOWLIST`, each falling back to the webhook egress setting. A blocked target answers `400 the URL's host is not allowed by the trusted issuer egress policy`. With the Helm chart these go in `core.extraEnv`. Changing them restarts core, so it is the operator's decision. The values and fallbacks are in the docs page under "Network Access".
