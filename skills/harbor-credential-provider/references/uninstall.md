# Uninstalling

Sources, read 2026-12-14 at commit `68395a9`: [chart README, "Uninstalling"](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/deploy/helm/harbor-credential-provider/README.md#uninstalling) and the per-distribution pages under [examples/kubernetes](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/README.md).

This file is for chart installs. On Talos there is no release and nothing an installer wrote: follow the "Uninstall" section in [talos.md](talos.md).

Removing the plugin changes how every node pulls from the registry. Ask the user before starting, and make sure workloads have `imagePullSecrets` or another credential path first, or their next pull fails.

## What `helm uninstall` does

It removes the DaemonSet, the ServiceAccount and the RBAC. It touches nothing on the nodes. The binary, the provider entry, the kubelet wiring and the marker stay, and the kubelet keeps calling the provider. That is the whole job only when the nodes are about to be replaced.

The release name is whatever it was installed under. `helm list -n kube-system` settles it.

## Cleaning a node

The order matters: entry out, restart, then delete. The kubelet reads the credential provider config at startup and keeps calling the provider until it restarts. Deleting the binary first makes pulls from that registry fail against a missing file, which looks like a registry outage.

1. Remove the `harbor-credential-provider` entry from the providers list in the credential provider config.
2. Remove the kubelet wiring the installer wrote for the profile.
3. Restart the kubelet, or the supervisor that embeds it on k3s, RKE2 and MicroK8s.
4. Delete the binary and the marker.

The paths for each profile are in the chart README's "What stays on a node" table, and each distribution page carries the steps filled in. Read them there. Points that differ:

- k3d: a node is a container with no init system, so step 3 cannot run inside it. Restart the node container or the cluster from the machine running k3d, as after the install, and only then delete the binary.
- EKS shares its config file with `ecr-credential-provider`. Remove only the Harbor entry, never the file. No drop-in was written there.
- AKS has a `KUBELET_FLAGS` edit in `/etc/default/kubelet` on top of the drop-in.
- SKS: removing its drop-in puts the `ExecStart` from `sks.conf` back.
- A node upgraded from `credential-provider-harbor` also carries files under the old name. See "Nodes upgraded from the old name".

Replacing the nodes is the simpler route where a node group can be rolled: `helm uninstall`, then roll the group.

## Harbor

Delete the robots first, then the trusted issuer. Harbor refuses to delete an issuer that still has robots. Leave both in place if other clusters or pipelines use them.
