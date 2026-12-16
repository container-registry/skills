# Distributions and profiles

Sources, read 2026-12-14 at commit `68395a9`: [chart README, "Profiles"](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/deploy/helm/harbor-credential-provider/README.md#profiles), [examples/kubernetes/README.md](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/README.md) and the page of each distribution, and [Kubernetes Workloads](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/kubernetes-workloads/index.md).

The profile decides where the binary and config go and how the kubelet learns about them. Distributions disagree on where kubelet arguments come from, and that decides whether the install has any effect.

## Support status

The Kubernetes Workloads page states that only kind has been tested end to end on a live cluster. The upstream e2e runs on kind, k3d, k3s, RKE2, MicroK8s and kubeadm check the kubelet wiring only, without pulling from a real Harbor. Every other page is written from the distribution's documentation and from what the installer writes. Tell the user which case applies, and verify on one node before a wider rollout.

## Table

| Distribution | Profile | Read before installing | What to know |
|--------------|---------|------------------------|--------------|
| kubeadm and other systemd nodes | `generic` (default) | [kubeadm](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/kubeadm/README.md) | Writes a drop-in setting `KUBELET_EXTRA_ARGS`. Use `custom` when `/usr/local` is read-only or `noexec` |
| Amazon EKS on AL2023 | `eks` or `aws` | [eks](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/eks/README.md) | The AMI already sets the kubelet flags. The entry is merged into the existing config next to `ecr-credential-provider`. AL2 nodes need `custom` |
| GKE Standard | `gke` | [gke](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/gke/README.md) | Best effort. Node replacement removes the files and pulls fail until the DaemonSet pod reinstalls. Container-Optimized OS needs `custom` with a writable, executable directory |
| AKS | `aks` | [aks](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/aks/README.md) | Patches `KUBELET_FLAGS` in `/etc/default/kubelet`. Fails the install when that file is missing |
| k3s | `k3s` | [k3s](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/k3s/README.md) | Writes a drop-in under `/etc/rancher/k3s/config.yaml.d/` and restarts `k3s` or `k3s-agent`. The flags do not show in `ps`. Rootless k3s is not supported by the installer |
| k3d | `k3d` | [k3d](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/k3d/README.md) | Same files as k3s. The operator restarts the cluster from the host afterwards |
| kind | `kind` | [kind](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/kind/README.md) | Check the live kubelet command line in the node container. If the flags are missing, reinstall with `kubelet.forceExecStartOverride=true` |
| RKE2 | `rke2` | [rke2](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/rke2/README.md) | Writes a drop-in under `/etc/rancher/rke2/config.yaml.d/` and detects server or agent |
| MicroK8s | `microk8s` | [microk8s](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/microk8s/README.md) | Edits the snap's kubelet arguments file. A snap refresh removes the flags, and a rollout restart of the DaemonSet puts them back |
| Exoscale SKS | `sks` | [sks](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/sks/README.md) | Writes a drop-in that replaces the `ExecStart` from `sks.conf`. Fails the install when that file is missing |
| Anything else | `custom` | [chart README](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/deploy/helm/harbor-credential-provider/README.md#values) | Requires `credentialProvider.binDir` and `credentialProvider.configPath` |
| Talos Linux | none | [talos.md](talos.md) | The chart does not apply. System extension plus machine config |
| OpenShift | none | [openshift](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/openshift/README.md) | Not supported. The page explains what it would take |
| GKE Autopilot | none | | Not possible. No privileged host access |

The host paths of each profile are in the chart README's profile table and in its "What stays on a node" table. Read them there. They change between chart releases.

## Requirements

The first applies everywhere. The other two apply to the chart profiles. Talos has its own route in [talos.md](talos.md), with no installer writing to nodes and an RBAC manifest applied by hand.

- Kubernetes 1.34 or newer. The chart declares it as `kubeVersion` and refuses to install below it. On 1.33 the feature gates `KubeletServiceAccountTokenForCredentialProviders` and `ServiceAccountNodeAudienceRestriction` have to be turned on and the binary and config installed by hand. See "Direct Binary" in the [repository README](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/README.md#direct-binary).
- Nodes the installer can write to and whose kubelet it can restart.
- A node may request the audience only with the node audience RBAC, which the chart creates unless `nodeAudienceRbac.create` is off.

## Plain HTTP, other ports and private CAs

A Harbor on port 443 with a certificate the nodes already trust needs nothing. Two other cases need node configuration, or the pull fails even with a good token:

- A certificate from a private or self-signed CA. The container runtime on every node has to trust that CA. The upstream pages do not cover this. Follow the distribution's own documentation for registry CA trust.
- Plain HTTP, or a port without TLS. containerd has to be told on every node.

For the second case: The files differ by distribution (a `hosts.toml` under `/etc/containerd/certs.d/` on kind, `registries.yaml` on k3s and RKE2). Read ["Plain HTTP and non-standard ports"](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/README.md#plain-http-and-non-standard-ports). Keep `<host:port>` identical in the image name, in `registry.host` and in that file.
