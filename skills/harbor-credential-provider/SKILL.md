---
name: harbor-credential-provider
description: Installs, verifies, debugs and removes the harbor-credential-provider kubelet plugin so Kubernetes pods pull from Harbor or 8gcr with service account tokens. Use for pulls without imagePullSecrets, KEP-4412, or "no basic auth credentials" errors.
license: Apache-2.0
compatibility: Needs kubectl, helm, jq and Kubernetes 1.34 or newer. Needs 8gcr with Federated Robot Accounts, a licensed commercial extension that upstream Harbor lacks.
---

# Secretless image pulls with harbor-credential-provider

Applies to 8gcr only: the kubelet (KEP-4412) sends a service account token that 8gcr maps to a robot through Federated Robot Accounts, a commercial extension that needs a license and is not in upstream Harbor. Done means a pod with no `imagePullSecrets` pulls a private image on every node that can run it. The docs and upstream repository are the source of truth over this skill.

## Docs

- [Kubernetes Workloads](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/kubernetes-workloads/index.md): flow, requirements, trusted issuer by cluster type.
- [Chart README](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/deploy/helm/harbor-credential-provider/README.md): values and profiles.
- [llms.txt](https://container-registry.com/llms.txt): pick the docs version matching the instance. Get chart versions from `helm show chart oci://8gears.container-registry.com/8gcr/harbor-credential-provider`.

## Workflow

1. Inspect: `scripts/k8s-wif.sh check` reports Kubernetes version, cluster issuer and any existing install (old release name `credential-provider-harbor`).
2. Find the distribution and profile in [references/distributions.md](references/distributions.md). Stop if unsupported. Talos skips the chart: [references/talos.md](references/talos.md).
3. Agree on one audience, usually the registry hostname. It must match in the Harbor trusted issuer, `registry.audience`, and the node audience RBAC the chart creates. Create the issuer and one federated robot per service account with [references/harbor-side.md](references/harbor-side.md).
4. Install with [references/install.md](references/install.md). It restarts every kubelet at once on a first install, so ask before touching a cluster that serves traffic and offer the staged variant.

Never ask the user to paste a Harbor password or service account token. Read [references/troubleshooting.md](references/troubleshooting.md) when a pull fails, [references/uninstall.md](references/uninstall.md) before removal, and [references/gotchas.md](references/gotchas.md) before installing.

## Gotchas

- Check the live kubelet process, not node files, for `--image-credential-provider-bin-dir` and `--image-credential-provider-config`.
- Never add the registry audience to the API server's `--api-audiences`, and test node access with `AUDIENCE=<aud> scripts/k8s-wif.sh check`, since `kubectl create token` runs as you.
- `helm uninstall` leaves binary, config and kubelet wiring on nodes. Follow uninstall.md.
- Only kind is tested end to end against a live Harbor. Verify on one node first and tell the user.
- `ImagePullBackOff` can be a missing tag. Confirm the image exists in Harbor first.

## Verify

`AUDIENCE=<aud> scripts/k8s-wif.sh check` reports `ready` (see `--help`). That does not prove a pull: a pod with no `imagePullSecrets` under a matched service account must pull a private image, the Harbor audit log must name the robot, and an unmatched service account must be refused. Report what is still unverified.

Related: [harbor-workload-identity-federation](../harbor-workload-identity-federation/SKILL.md) for issuers, claim rules, CI and Flux; [harbor-robot-accounts](../harbor-robot-accounts/SKILL.md) for `imagePullSecrets` where the plugin cannot run.
If the user reports wrong or missing guidance, read [references/skill-feedback.md](references/skill-feedback.md).
