# Harbor setup over the API

Sources, read 2026-12-14: [Connect a Federated Identity Provider](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/connect-a-federated-identity-provider/index.md) (field table, validation rules, API table), [Create a Federated Robot Account](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/create-a-federated-robot-account/index.md), [examples/kubernetes/README.md, "Harbor Setup"](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/README.md#harbor-setup) and [examples/github-actions/README.md](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/github-actions/README.md) at commit `68395a9`. The trusted issuer endpoints are not in the public `swagger.yaml`. Read the docs API table and the example bodies before sending a field this file does not show. The portal has the same steps under **Administration > Trusted Issuers** and **Administration > Robot Accounts**; use the API when the task has to be repeatable.

## Conventions

Snippets expect `HARBOR_URL`, `HARBOR_USER` and `HARBOR_PASS` in the environment. The password reaches curl through a config on stdin, so it stays out of the process list:

```bash
api() {
  local method=$1 endpoint=$2 userpass="$HARBOR_USER:$HARBOR_PASS"; shift 2
  userpass=${userpass//\\/\\\\}; userpass=${userpass//\"/\\\"}
  printf 'user = "%s"\n' "$userpass" |
    curl -q -sS -K - -X "$method" -H 'Content-Type: application/json' \
      ${1:+--data-binary} "$@" "${HARBOR_URL%/}/api/v2.0$endpoint"
}
```

Works in bash and zsh. Do not rename `endpoint` to `path`: zsh ties that name to `PATH`. The substitutions escape `\` and `"` for curl's config syntax; `-q` first keeps a personal `.curlrc` out. A system trusted issuer needs a system administrator. A project trusted issuer needs the project permission `federated-idp`, which among built-in roles only Project Admin holds.

## 1. Inspect

```bash
api GET /systeminfo | jq -r .harbor_version
api GET /features | jq '.features[] | select(.key | test("federated")) | {key, enabled, editable}'
api GET '/trusted-issuers?page_size=100' | jq '[.[] | {id, name, issuer, audience, offline_validation}]'
```

`/features` exists from 2.16. `harbor_version` is empty for an unauthenticated caller.

## 2. Feature gate

Off by default; every trusted issuer and federated robot call answers 403 until it is on. Ask the user before changing it. 2.16 and newer: `PUT /features/enable_commercial_federated_robot_accounts` with `{"enabled":true}`. 2.15: `PUT /configurations` with `{"enable_commercial_federated_robot_accounts":true}`.

A project-level robot also needs the configuration key `enable_project_federated_robot_accounts`, else `403 project-level federated robot accounts feature is not enabled`. If the gate is set by its environment variable on core, the API cannot change it (see the Optional Features page).

## 3. Trusted issuer

The mode cannot be changed afterwards.

| Situation | Mode | Body |
|-----------|------|------|
| Core reaches the issuer over HTTPS (GitHub, GitLab.com, CircleCI, Codeberg, public cluster issuers) | Online | `name`, `issuer`, `audience` |
| Issuer uses a private CA but is reachable | Online | add `ca_bundle` (PEM CA certificates) |
| Core cannot reach the issuer (laptop, private cluster) | Manual | add `offline_validation: true` and `jwks_keys` (JWKS object, public keys only) |
| Discovery document not at `<issuer>/.well-known/openid-configuration` | Online | add `openid_config_url` |

Dry run with `validate`, which runs every creation check and stores nothing. Create only when `errors` is `null`. Keep the `${VAR:?}` guard: it aborts a script, or the rest of an interactive command line, and every later step needs a real ID.

```bash
BODY=$(jq -n --arg n github-actions --arg iss https://token.actions.githubusercontent.com \
  --arg aud harbor.example.com '{name:$n, issuer:$iss, audience:$aud}')
api POST /trusted-issuers/validate "$BODY" | jq '{issuer, supported_algorithms, claims_supported, errors}'
TI=$(api POST /trusted-issuers "$BODY" | jq -r '.id // empty')
: "${TI:?trusted issuer create failed, stop here}"
```

- `validate` and `ca_bundle` need 2.15.16, 2.16.1 or newer. 2.15.15 and older, and 2.16.0, answer `openid_config_url is required for online validation`; set `openid_config_url` to the issuer without trailing slash plus `/.well-known/openid-configuration`.
- From 2.15.12 the audience is an issuer field. An older issuer without audience rejects every token until `PUT /trusted-issuers/{id}` sets `{"audience":"..."}`, which works only once. Read [Upgrading Harbor to 2.15.12](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/deploy/helm/harbor-credential-provider/README.md#upgrading-harbor-to-21512) first.
- A project trusted issuer takes `project_id`. List them with `GET /trusted-issuers?q=Level%3Dproject,ProjectID%3D<id>`; the plain list returns system issuers only.
- Manual mode keys are never refreshed. After key rotation or cluster rebuild, `PUT /trusted-issuers/{id}` with new `jwks_keys`.
- Core fetches discovery and JWKS under `HARBOR_TRUSTED_ISSUER_EGRESS_POLICY` (`allow_all`, `block_restricted`, `public_only`) and `HARBOR_TRUSTED_ISSUER_EGRESS_ALLOWLIST`, each falling back to the webhook egress setting. A blocked target answers `400 the URL's host is not allowed by the trusted issuer egress policy`. Helm: `core.extraEnv`. Changing them restarts core, so it is the operator's call ("Network Access" in the docs page).

## 4. Federated robot

An ordinary robot create with `trusted_issuer_id`. No secret is returned. Drop `push` for a pull-only workload. A system robot links to a system issuer only; a project robot links to an issuer of its own project or any system issuer.

```bash
ROBOT_BODY=$(jq -n --arg n github-actions --arg p myproject --argjson ti "$TI" '{
  name: $n, level: "system", duration: -1, trusted_issuer_id: $ti,
  permissions: [{kind: "project", namespace: $p,
    access: [{resource: "repository", action: "pull"},
             {resource: "repository", action: "push"}]}]}')
RB=$(api POST /robots "$ROBOT_BODY" | jq -r '.id // empty')
: "${RB:?robot create failed, stop here}"
```

## 5. Claim rules

```bash
RULES=$(jq -n --argjson rb "$RB" '{rules: [
  {claim_path: "repository", value: "acme/web", robot_id: $rb},
  {claim_path: "ref", value: "refs/heads/main", robot_id: $rb}]}')
api POST "/trusted-issuers/$TI/claims" "$RULES"
api GET "/trusted-issuers/$TI/claims" | jq -c '.[] | {claim_path, value, robot_id}'
```

With an empty `$RB`, jq fails and `$RULES` is empty; stop instead of posting. A rule with `robot_id` `0` or none becomes an issuer claim rule that every token of the issuer must satisfy, locking out its other workloads.

- Exact string comparison. A token matches a robot when all of its rules match. Nested claims use dots (`kubernetes.io.namespace`). An array claim matches when any scalar element equals the value.
- If the issuer has `claims_supported`, the path must be on it (gitlab.com lacks `namespace_path`).
- `claim_path` up to 128 characters, `value` up to 256. Two robots at the same level on one issuer cannot hold identical rule sets (409). When several robots match, most rules wins, then lowest ID.

To remove rules, send the same `{"rules": [...]}` body to `DELETE /trusted-issuers/{id}/claims`. Confirmed on 2.16.1: a rule given by `claim_path` and `value` without `robot_id` removed an issuer claim rule.

## 6. Clean up

`api DELETE "/robots/$RB"` before `api DELETE "/trusted-issuers/$TI"`: Harbor refuses to delete an issuer that still has robots. Deleting a robot deletes its rules. Ask before deleting anything not created in this session.
