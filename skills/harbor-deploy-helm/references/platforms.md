# Platform notes for the 8gcr Harbor chart

One section per platform. Each names the guide and example to read and the one
or two points that differ from a plain Kubernetes install. The files sit in the
chart package under `docs/guide/` and `example/`, and in
[container-registry/container-registry](https://github.com/container-registry/container-registry/tree/main/deploy/chart).

Sources read on 2026-12-14 in chart package 2.2.2: `docs/guide/openshift.md`
in full, the introductions of `docs/guide/{k3s,rancher,nutanix-kp}.md`,
`example/README.md`, `example/k3d-local/README.md`, and the first sections of
`example/argocd/README.md` and `example/aws-eks-irsa/README.md`.

None of these platforms was installed while writing this skill. Only the
example values files were rendered with `helm template`. Treat each guide as
the instruction and report to the user which parts you could not check.

## k3d and k3s

| Read | For |
|---|---|
| [example/k3d-local](https://github.com/container-registry/container-registry/tree/main/deploy/chart/example/k3d-local) | Local test cluster with Traefik and a throwaway PostgreSQL Deployment |
| [docs/guide/k3s.md](https://github.com/container-registry/container-registry/blob/main/deploy/chart/docs/guide/k3s.md) | k3s with a CloudNativePG database in the same namespace |

The k3d example sets `harborAdminPassword: "Harbor12345"` and a plain database
password in the values file. That is acceptable for a cluster on a laptop and
nowhere else. It serves `https://harbor.localhost` with a self-signed
certificate (`tls.certSource: auto`).

## OpenShift

| Read | For |
|---|---|
| [docs/guide/openshift.md](https://github.com/container-registry/container-registry/blob/main/deploy/chart/docs/guide/openshift.md) | Why each value differs |
| [example/openshift](https://github.com/container-registry/container-registry/tree/main/deploy/chart/example/openshift) | Complete values file, walkthrough, troubleshooting |

Three things differ, all from the guide:

- The router turns an Ingress into a Route only when the Ingress carries
  `route.openshift.io/termination` and has no `ingressClassName`. TLS ends at
  the router, so `tls.enabled` stays `false` and `ingress.tls` stays empty.
- The restricted SCC rejects fixed UIDs. There is no chart-wide
  `securityContext`, so the security context fields are set to `null` for each
  component and for Valkey. Copy the block from the example values file.
- The example runs PostgreSQL from `registry.redhat.io/rhel9/postgresql-16`
  through `extraManifests`, because that image runs under the restricted SCC.

## Rancher and RKE2

| Read | For |
|---|---|
| [docs/guide/rancher.md](https://github.com/container-registry/container-registry/blob/main/deploy/chart/docs/guide/rancher.md) | Supported Rancher and RKE2 versions, database setup, install |
| [example/rke2-rancher](https://github.com/container-registry/container-registry/tree/main/deploy/chart/example/rke2-rancher) | Values file |

Check the "Supported versions" section of the guide against the cluster before
starting.

## Nutanix Kubernetes Platform

Read [docs/guide/nutanix-kp.md](https://github.com/container-registry/container-registry/blob/main/deploy/chart/docs/guide/nutanix-kp.md).
It covers CloudNativePG, a Loki and Alloy monitoring stack, the ingress
controller, and a debugging section.

## AWS EKS with IRSA

Read [example/aws-eks-irsa](https://github.com/container-registry/container-registry/tree/main/deploy/chart/example/aws-eks-irsa).
The registry reaches S3, and core and jobservice reach Aurora PostgreSQL, through IAM roles
for service accounts, with no static AWS credentials in Secrets. Start from the
complete `values-aws-irsa.yaml` in that directory. The role ARN annotation on
the service accounts is not enough on its own: the example also mounts the
service account token for core, jobservice and registry, sets the IAM auth
settings for core and jobservice, and omits `registry.storageCredentials`. The directory
ships `setup.sh` and `teardown.sh`, which create and delete AWS resources. Read
them and ask the user before running either.

## Flux and Argo CD

| Read | For |
|---|---|
| [example/flux](https://github.com/container-registry/container-registry/tree/main/deploy/chart/example/flux) | HelmRelease, and `identity-secrets.yaml` with the Secrets to create and the commands that generate them |
| [example/argocd](https://github.com/container-registry/container-registry/tree/main/deploy/chart/example/argocd) | Application with the OCI chart and a `$values` git source |

Both need `autoGenSecrets: false`. The Argo CD example states that it is
mandatory there and that it requires Argo CD 2.6 or newer. The Secrets are the
same for both tools. Never commit them in plain text.

## Other examples

`example/private-ca` (PostgreSQL `verify-full`, Redis over TLS, a shared CA),
`example/upstream-goharbor` (upstream images), `example/grafana-dashboard`
(Prometheus and Grafana), `example/airlock-microgateway`.
