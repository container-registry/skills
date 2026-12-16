# SPIFFE/SPIRE

Sources, read 2026-12-14 at commit `68395a9`: [examples/spire/README.md](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/spire/README.md), [spire.yaml](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/spire/spire.yaml). Background: [SPIRE OIDC Discovery Provider](https://github.com/spiffe/spire/tree/main/support/oidc-discovery-provider).

Harbor validates a JWT-SVID against the keys the SPIRE OIDC Discovery Provider publishes. It needs Harbor 2.15.16, 2.16.1 or newer when the discovery provider uses a private CA, because that takes `ca_bundle`.

## Harbor side

| Field | Value |
|-------|-------|
| Issuer | SPIRE's `jwt_issuer`, served over https. `http://` and `spiffe://` issuers are refused with `issuer must use https` |
| Mode | Online, with `ca_bundle` when the serving certificate is not publicly trusted |
| Audience | Any agreed string. The registry hostname is the usual choice |
| Claim rule | `sub` with the full SPIFFE ID, for example `spiffe://example.org/ns/demo/sa/harbor-client` |

A JWT-SVID carries only `aud`, `exp`, `iat`, `iss` and `sub`, so `sub` is the only claim a rule can use. One robot maps to one SPIFFE ID. A trust domain or a path prefix cannot be expressed.

Harbor finds the issuer through the token's `iss`. The SPIFFE trust domain takes no part in that.

## Workload side

Run inside the workload, where the agent socket is mounted:

```bash
spire-agent api fetch jwt -audience harbor.example.com \
    -socketPath /run/spire/sockets/agent.sock -output json \
  | jq -r '.[0].svids[0].svid' \
  | docker login -u spiffe --password-stdin harbor.example.com
```

## Things that go wrong

- `jwt_issuer` must be the same on the SPIRE server and the discovery provider. Otherwise tokens carry an `iss` that differs from the discovery document and Harbor rejects them.
- A JWT-SVID lives five minutes by default. Fetch a new one before each login.
- `spire-agent api fetch jwt` answering `no identity issued` means no registration entry matches the pod. That is a SPIRE problem, not a Harbor one.
- Harbor core must reach the discovery provider. With Harbor outside the cluster, publish the provider on a host Harbor can reach and set `jwt_issuer` to that URL.
