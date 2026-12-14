# Harbor side for a cluster

Sources, read 2026-12-14: [Kubernetes Workloads, "Set Up the Registry Side"](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/kubernetes-workloads/index.md), [Connect a Federated Identity Provider](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/connect-a-federated-identity-provider/index.md), and [examples/kubernetes/README.md, "Harbor Setup"](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/README.md#harbor-setup) at commit `68395a9`.

The cluster is the token issuer. Harbor needs a trusted issuer for it and one federated robot per service account that pulls. The trusted issuer endpoints are not in the public `swagger.yaml`, so take request bodies from the two sources above.

If the `harbor-workload-identity-federation` skill is installed, its setup reference covers the API calls in more detail. This file covers what is specific to a cluster.

## 1. Read the cluster's issuer

```bash
scripts/k8s-wif.sh issuer
```

It prints the issuer, the `jwks_uri` and the JWKS. The issuer is whatever the API server's `--service-account-issuer` says, by default `https://kubernetes.default.svc.cluster.local`. Use it exactly as printed.

## 2. Choose the mode

| Cluster | Mode |
|---------|------|
| Issuer published on a public URL, as on EKS, GKE and AKS | Online, with the issuer URL only |
| Harbor can reach the API server, for example Harbor in the same cluster | Online against the API server. Four conditions below |
| Harbor cannot reach the API server: laptop, private network | Manual, with the JWKS pasted in |

The mode cannot be changed after creation.

Manual mode body, built from the cluster. Review it, then post it to `POST /api/v2.0/trusted-issuers` as a Harbor administrator:

```bash
AUDIENCE=harbor.example.com ISSUER_NAME=my-cluster scripts/k8s-wif.sh issuer-body > trusted-issuer.json
```

Manual mode keys are never refreshed. When the cluster's signing key rotates or the cluster is rebuilt, replace them with `PUT /api/v2.0/trusted-issuers/{id}` and a new `jwks_keys`.

Online mode against a private API server needs all four of these. Each is described in the two sources above, with commands:

1. The issuer URL and the `jwks_uri` host resolve and connect from Harbor core.
2. Anonymous requests can read the discovery document and the keys. That takes a ClusterRoleBinding of `system:service-account-issuer-discovery` to `system:unauthenticated`, and an API server that allows anonymous requests at all. k3s and k3d turn anonymous auth off by default. This changes cluster security settings, so ask the user first.
3. Harbor's trusted issuer egress policy allows those hosts.
4. Harbor trusts the API server certificate. Give the cluster CA as the issuer's `ca_bundle` (Harbor 2.15.16, 2.16.1 or newer).

On k3d and kind the `jwks_uri` carries the node's IP address. Harbor stores it at creation and it cannot be edited, so a node restart that changes the IP strands an online issuer. Prefer manual mode for local clusters.

Run `POST /api/v2.0/trusted-issuers/validate` with the body before creating an online issuer. It stores nothing and answers with Harbor's own error.

## 3. Audience

The trusted issuer's `audience` is required and cannot be changed later. It must be the same string as `registry.audience` in the chart. It does not have to be a hostname or resolve. One issuer URL can be registered several times with different audiences, for example one cluster serving two registries.

## 4. Robot and claim rule

Create a robot with `trusted_issuer_id` and pull permission on the projects the cluster deploys from, then add its rule through `POST /api/v2.0/trusted-issuers/{id}/claims` with the robot's real ID:

```text
sub = system:serviceaccount:<namespace>:<service-account>
```

- Matching is exact. `system:serviceaccount:*:*` matches nothing.
- One rule per claim path per robot, so one robot per service account. A second `sub` rule answers 409.
- For a whole namespace, use a rule on `kubernetes.io.namespace` instead of `sub`.
- A rule posted without `robot_id` becomes an issuer rule that every token of the cluster must satisfy, and locks out every other service account. Check the robot create succeeded before posting the rule.
- Do not add `iss` or `aud` rules. Harbor refuses them.
- A project-level robot also needs `enable_project_federated_robot_accounts`.

The pod itself needs no projected volume, annotation or secret. It only has to run under the service account the rule names.

## Feature gate

Federated robot accounts are off by default and every call above answers 403 until an administrator enables `enable_commercial_federated_robot_accounts`: `PUT /api/v2.0/features/{key}` from 2.16, `PUT /api/v2.0/configurations` on 2.15. It affects the whole instance, so ask first.

## Existing issuers from before Harbor 2.15.12

Such an issuer may have no audience and rejects every token, with `trusted issuer <name> has no audience` in the core log. The audience can be set only once. Read ["Upgrading Harbor to 2.15.12"](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/deploy/helm/harbor-credential-provider/README.md#upgrading-harbor-to-21512) before changing it.
