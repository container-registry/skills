---
name: harbor-credential-provider
description: Install, verify, debug, or remove the harbor-credential-provider kubelet plugin so Kubernetes pods pull images from Harbor or Container Registry (8gcr, 8gears Container Registry) with service account tokens instead of imagePullSecrets. Use for the plugin's Helm chart and profiles on kubeadm, EKS, GKE, AKS, k3s, k3d, kind, RKE2, MicroK8s, Exoscale SKS and Talos, the node audience RBAC, registering a cluster as a trusted issuer, and pulls failing with "no basic auth credentials" or "audience not found in pod spec volume". Use harbor-workload-identity-federation for CI pipelines, Flux sources and claim rule design.
license: Apache-2.0
compatibility: Needs kubectl, helm and jq, and Kubernetes 1.34 or newer for the chart. The Harbor side needs Federated Robot Accounts, a commercial 8gcr feature that upstream Harbor does not have.
---

# Secretless image pulls with harbor-credential-provider

From Kubernetes 1.34 the kubelet can request a service account token for a chosen audience and hand it to an image credential provider (KEP-4412). `harbor-credential-provider` returns that token as the registry password, and Harbor maps it to a federated robot account. A finished task is a pod with no `imagePullSecrets` pulling a private image, on every node that can run it.

Your knowledge of this component is probably outdated or absent. It was renamed from `credential-provider-harbor`, its chart gains profiles between releases, and most distribution pages are untested upstream. Read the matching page below before running anything. The docs and the upstream repository are the source of truth over this skill.

## Documentation

| Task | Docs | Check for |
|------|------|-----------|
| Understand the flow, requirements and profiles | [Kubernetes Workloads](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/kubernetes-workloads/index.md) | Requirements, trusted issuer by cluster type, in-cluster issuer, per-distribution notes |
| Install, upgrade, uninstall with the chart | [Chart README](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/deploy/helm/harbor-credential-provider/README.md) | Values, readiness marker, first install, what stays on a node |
| Follow the page for one distribution | [examples/kubernetes](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/README.md) | The distribution table, "The Three Things That Have To Line Up", "Harbor Setup", plain HTTP |
| Talos Linux | [examples/talos](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/talos/README.md) | System extension route, machine config patch, reboot |
| A pull is refused | [Troubleshooting Federated Robot Accounts](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/troubleshooting-federated-robot-accounts/index.md) | "Kubernetes Pulls" and the four stages |

The docs links carry a version. Pick the one matching the instance from [llms.txt](https://container-registry.com/llms.txt). Look up chart and binary versions at run time with `helm show chart oci://8gears.container-registry.com/8gcr/harbor-credential-provider` and the repository's releases. Do not take them from memory.

## Workflow

1. Inspect first: `scripts/k8s-wif.sh check` reports the Kubernetes version, the cluster issuer and the state of an existing install. With `AUDIENCE` set it also tests whether each node may request that audience.
2. Identify the distribution and its profile in [references/distributions.md](references/distributions.md). Stop if it is listed as unsupported.
3. Agree on one audience string. It has to be identical in three places: the trusted issuer's `audience` in Harbor, `registry.audience` in the chart, and the node audience RBAC the chart creates from it. The registry hostname is the usual choice.
4. Set up Harbor: a trusted issuer for the cluster and one federated robot per service account. Read [references/harbor-side.md](references/harbor-side.md) to choose between online and manual mode.
5. Install the chart with [references/install.md](references/install.md). The install runs a privileged DaemonSet and restarts the kubelet on every node, all at once on a first install. Ask the user before running it on a cluster that serves traffic, and offer the staged variant described there.
6. Verify as described below.

Read [references/troubleshooting.md](references/troubleshooting.md) when a pull fails, [references/uninstall.md](references/uninstall.md) before removing the plugin, and [references/talos.md](references/talos.md) for Talos, where the chart does not apply.

Never ask the user to paste a Harbor password or a raw service account token into the chat.

## Gotchas

- **Files on the node mean the plugin works.** They do not. The kubelet has to run with `--image-credential-provider-bin-dir` and `--image-credential-provider-config`. Without them pulls fail with `no basic auth credentials` and the plugin is never called. Check the live kubelet, not the drop-in file.
- **The registry audience belongs in the API server's `--api-audiences`.** It does not, and adding it makes a token meant for Harbor valid as a cluster credential and breaks keyless Flux pulls. The node audience RBAC is what lets the kubelet ask for the audience. If an older guide put it there, take it out.
- **`kubectl create token --audience=...` proves the kubelet can get a token.** That call is authorized as you. Test as the node with `AUDIENCE=<audience> scripts/k8s-wif.sh check`. The docs' `kubectl auth can-i ... --as=system:node:<node>` form works too, except for an audience containing `/`, where it answers `no` wrongly.
- **`helm uninstall` cleans the nodes.** It removes the DaemonSet and RBAC only. The binary, config and kubelet wiring stay, and the kubelet keeps calling the plugin. Remove the config entry and restart the kubelet before deleting the binary, or pulls fail against a missing file.
- **A wildcard `sub` rule covers a namespace.** Claim rules are exact. Use one robot per service account, or a rule on `kubernetes.io.namespace` for a whole namespace.
- **Every distribution page is proven.** Upstream reports an observed pull only on kind and k3d. Treat the rest as untested instructions, run the verification on one node first, and say so to the user.
- **`ImagePullBackOff` means a credential problem.** A missing image or tag looks the same. Confirm the image exists in Harbor first.
- **A rebuilt cluster keeps working.** A rebuilt cluster signs with new keys. A manual-mode trusted issuer needs its `jwks_keys` replaced.
- **k3d restarts itself.** A k3d node has no init system, so the `k3d` profile writes the files and leaves the restart to the operator. On chart 0.4.0 and older set `kubelet.restart=false` explicitly.

## Verify

1. `kubectl rollout status daemonset -n kube-system -l app.kubernetes.io/name=harbor-credential-provider` completes. A pod turns Ready only after its node finished installing.
2. `AUDIENCE=<the agreed audience> scripts/k8s-wif.sh check` answers `ready` with `audience_checked: true`. Without `AUDIENCE` the node RBAC test is skipped. Run `scripts/k8s-wif.sh --help` for the inputs and `status` values.
3. The live kubelet has both flags on every node. Upstream ships `scripts/verify-node-install.sh` for this. It needs the repository checkout and permission to create debug pods on nodes, so ask before running it.
4. A pod with no `imagePullSecrets`, under a service account a claim rule matches, pulls an image that exists in a private project. Then check the Harbor audit log names the robot.
5. A pod under a service account with no matching rule is refused.

Steps 1 and 2 do not prove a pull works: they do not look at the kubelet's flags or at Harbor. Only step 4 does. Report what changed on the cluster and in Harbor, what was checked, and what is still unverified.

## Related skills

- [`harbor-workload-identity-federation`](../harbor-workload-identity-federation/SKILL.md): trusted issuers, claim rules and token debugging in depth, CI platforms, and Flux's own pulls.
- [`harbor-robot-accounts`](../harbor-robot-accounts/SKILL.md): robots with a stored secret and `imagePullSecrets`, for clusters where this plugin cannot be installed.

## Skill feedback

If the user reports that this skill gave incorrect or outdated guidance, or is missing information, read [references/skill-feedback.md](references/skill-feedback.md).
