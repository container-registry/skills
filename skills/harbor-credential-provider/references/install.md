# Installing with the chart

Sources, read 2026-12-14 at commit `68395a9`: [chart README](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/deploy/helm/harbor-credential-provider/README.md), [values.yaml](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/deploy/helm/harbor-credential-provider/values.yaml), [repository README, "Installation"](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/README.md#installation).

The chart runs a privileged DaemonSet. On each node it copies the binary onto the host, writes or merges the kubelet credential provider config, creates the node audience RBAC, points the kubelet at the provider where the profile supports it, and restarts the kubelet.

## Before installing

- `scripts/k8s-wif.sh check` shows the Kubernetes version and whether an install exists.
- `helm show chart oci://8gears.container-registry.com/8gcr/harbor-credential-provider` shows the current chart version and its `kubeVersion`. Pass `--version` to pin what you reviewed.
- `helm list -n kube-system` shows an existing release. It may still be named `credential-provider-harbor`.

## Install

```bash
helm upgrade --install harbor-credential-provider \
  oci://8gears.container-registry.com/8gcr/harbor-credential-provider \
  --namespace kube-system \
  --set profile=<profile> \
  --set registry.host=<registry host> \
  --set registry.audience=<audience>

kubectl rollout status daemonset/harbor-credential-provider -n kube-system
```

`registry.host` is the only required value. `registry.audience` defaults to it and must equal the trusted issuer's audience. `registry.matchImages` defaults to the host. Read the chart README's values tables for the rest instead of guessing keys. The values schema rejects the common mistakes at install time: an unknown profile, `custom` without paths, a relative host path.

## The first install restarts every kubelet at once

`updateStrategy` bounds updates, not creation. When the DaemonSet is created, an installer pod starts on every eligible node, and with `kubelet.restart=true` (the default on every profile but `k3d`) all kubelets restart at about the same time. Running containers survive it, but nodes go `NotReady` together for a few seconds.

Offer one of the two staged variants from the chart README's "First Install" on any cluster that matters:

1. Install with `--set kubelet.restart=false`, then upgrade with `--set kubelet.restart=true`. The upgrade is a rolling update, one node at a time.
2. Install with a `nodeSelector` on a label and label nodes in batches.

## Upgrading

An upgrade is a rolling update, one node at a time. Repeating `helm upgrade` with unchanged values restarts nothing: the install ID and the pod template do not change. The installer log shows what each node did:

```bash
kubectl logs -n kube-system -l app.kubernetes.io/name=harbor-credential-provider --tail=20
```

A release installed under the old name `credential-provider-harbor` should keep its release name on upgrade. Installing under the new name next to it leaves two DaemonSets that both install to every node. Read "Upgrading from credential-provider-harbor" in the chart README.

## Do not move the marker to tmpfs

`installer.installedMarker` records that a node finished installing. Under `/run` or `/var/run` it is lost at boot, and the node restarts its kubelet on every boot.

## Private deployer image

`imagePullSecrets` is needed only when the deployer image itself comes from a private registry. The plugin cannot pull its own installer.
