# Flux

Sources, read 2026-12-14 at commit `68395a9`: [examples/flux/README.md](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/flux/README.md) with `gitops.yaml`, `flux-object-identity-rbac.yaml` and `apps/podinfo.yaml` in the same directory. Background: [Keyless GitOps with Flux 2.10 and Harbor](https://container-registry.com/posts/flux-2-10-keyless-gitops-harbor/index.md).

Flux 2.10 can pull an `OCIRepository` and scan an `ImageRepository` with a token for a ServiceAccount you name. Read the upstream README before applying anything. It carries the tested versions and the manifests.

This file covers Flux's own pulls. The images the deployed workload runs are pulled by the kubelet, which is the `harbor-credential-provider` skill.

## Harbor side

| Field | Value |
|-------|-------|
| Issuer | The cluster's service account issuer: `kubectl get --raw /.well-known/openid-configuration \| jq -r .issuer` |
| Mode | Manual with the cluster JWKS when Harbor cannot reach the API server. Online with the cluster CA as `ca_bundle` when it can |
| Audience | The registry host. Flux requests that audience by default |
| Claim rule | `sub` = `system:serviceaccount:<namespace>:<name>`, one robot per ServiceAccount |

For manual mode the keys come from `kubectl get --raw /openid/v1/jwks`.

## Cluster side

1. Flux 2.10 removed `create` on `serviceaccounts/token` from the default controller RBAC. Apply the upstream `flux-object-identity-rbac.yaml`, and when bootstrapping, list it in the `resources` of the `flux-system` kustomization.
2. Annotate the ServiceAccount with `credential.auth.fluxcd.io/provider: kubernetes` and `credential.auth.fluxcd.io/type: jwt`. Without both, Flux sends no token.
3. Set `provider: generic` and `serviceAccountName` on the `OCIRepository` and `ImageRepository`, with no `secretRef`.

## Things that go wrong

| Error | Cause |
|-------|-------|
| `cannot create resource "serviceaccounts/token"` | The RBAC from step 1 is missing |
| `audience '<registry>' is not allowed as it is intended for the local kubernetes cluster` | The registry is in the API server's `--api-audiences`. Take it out. It does not belong there for kubelet pulls either |
| `UNAUTHORIZED` with no token error before it | The ServiceAccount lacks the two annotations |
| `UNAUTHORIZED` with the annotations in place | No robot matches: `sub` rule not exact, wrong issuer audience, or stale JWKS |
| Every ServiceAccount of the cluster gets `UNAUTHORIZED` | A claim rule without `robot_id` on the issuer |
| `flux push artifact` answers `400 Bad Request` | The repository is named `manifests`. Pick another name |

Flux needs Kubernetes 1.35.2 or newer according to the upstream page. Pushing the artifact is the publisher's job and needs push credentials or a keyless CI job.
