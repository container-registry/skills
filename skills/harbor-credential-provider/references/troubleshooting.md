# Troubleshooting pulls

Sources, read 2026-12-14: [Troubleshooting Federated Robot Accounts, "Kubernetes Pulls"](https://container-registry.com/docs/2.16/administration-manual/authentication-management/federated-robot-accounts/troubleshooting-federated-robot-accounts/index.md), [repository README, "Troubleshooting"](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/README.md#troubleshooting) and [examples/kubernetes/README.md, "The Three Things That Have To Line Up"](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/kubernetes/README.md#the-three-things-that-have-to-line-up) at commit `68395a9`.

Start with `kubectl describe pod` and read the pull error. Then go through the three things that have to line up, in this order.

| Symptom | Meaning | Next step |
|---------|---------|-----------|
| `no basic auth credentials` | The kubelet never called the plugin | Section 1 |
| `audience not found in pod spec volume` | The node may not request the audience | Section 2 |
| `401 Unauthorized` from the registry | Usually the plugin ran and Harbor refused the token | Rule out section 1 first, the `matchImages` check included, then section 3 |
| `exec format error` | A binary for the wrong architecture was mounted by hand | Use the chart, or the matching release binary |
| `ImagePullBackOff` and none of the above | The image or tag may not exist. A missing image looks like a credential failure | Confirm the reference in Harbor |
| A TLS or protocol error before any authentication | Harbor on plain HTTP or a port without TLS, and containerd was not told | [distributions.md](distributions.md), plain HTTP section |

## 1. The kubelet does not have the flags

The kubelet has to run with `--image-credential-provider-bin-dir` and `--image-credential-provider-config`. Check the live process, not the file the installer wrote.

- Upstream's [`scripts/verify-node-install.sh`](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/scripts/verify-node-install.sh) checks every node through debug pods. Run it from a checkout of the repository, because it loads helpers from `scripts/lib/`. It creates privileged debug pods, so ask first.
- kind: `docker exec <node> sh -c 'tr "\0" " " < /proc/$(pidof kubelet)/cmdline'`. If the flags are missing, reinstall with `kubelet.forceExecStartOverride=true`.
- k3s, k3d and RKE2: the flags never show in `ps`. Check the drop-in under `config.yaml.d` and the service log.
- k3d: the node was not restarted after the install. The installer log says so with `restart disabled`.
- A node that joined after the install is set up when its DaemonSet pod starts. Pulls fail in the gap.
- MicroK8s after a snap refresh, GKE after node replacement: the wiring is gone until the DaemonSet pod reinstalls it.
- Nothing changed after `helm upgrade`: unchanged values restart nothing. Read the installer logs.

Also confirm the image matches a `registry.matchImages` entry. The kubelet calls the plugin only for matching images, and `host` differs from `host:port`.

## 2. The node may not request the audience

```bash
kubectl auth can-i request-serviceaccounts-token-audience <audience> \
  --as=system:node:<node-name> --as-group=system:nodes
```

Ignore the warnings about an unknown resource type. The last line is the answer. This command misreads an audience that contains `/`, such as a URL, as `TYPE/NAME` and answers `no` even when the RBAC is right. `AUDIENCE=<audience> scripts/k8s-wif.sh check` sends the access review itself, handles any audience, and covers every node. `no` means the node audience RBAC is missing or names another audience. Reinstall the chart with `nodeAudienceRbac.create` left on, or apply the standalone RBAC from the repository.

Do not fix this by adding the audience to the API server's `--api-audiences`.

## 3. Harbor refuses the token

Harbor gives the same error for every rejected token. The reason is in the core log. Reproduce outside the kubelet with a token for the same service account and audience:

```bash
kubectl create token <service-account> -n <namespace> --audience=<audience> --duration=10m
```

Decode its payload and compare it with Harbor, character for character:

| Token claim | Must equal |
|-------------|------------|
| `iss` | The trusted issuer's issuer, trailing slash included |
| `aud` | The trusted issuer's audience, which is also `registry.audience` |
| `sub` | The robot's `sub` rule, `system:serviceaccount:<namespace>:<name>` |

The `harbor-workload-identity-federation` skill ships a script that does this comparison against the Harbor API.

Other causes:

- Signature: the cluster was rebuilt or rotated its keys, and a manual-mode issuer still holds the old JWKS.
- Every service account of the cluster is refused: a claim rule without `robot_id` sits on the issuer.
- The pod runs under another service account than the rule names. The default is `default` in the pod's namespace.
- The robot lacks pull permission on the project, or is disabled or expired.
- `trusted issuer <name> has no audience` in the core log: an issuer from before Harbor 2.15.12. See [harbor-side.md](harbor-side.md).
