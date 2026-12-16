# Gotchas

- An existing release may still be named `credential-provider-harbor`. Upgrade that release; a second release installs twice on every node.
- Check the live kubelet process for `--image-credential-provider-bin-dir` and `--image-credential-provider-config`, not the drop-in file. Without them pulls fail with `no basic auth credentials`.
- Never add the registry audience to the API server's `--api-audiences`. It makes a Harbor token a cluster credential and breaks keyless Flux pulls. Remove it if an older guide put it there.
- `kubectl create token --audience` is authorized as you. Test as the node with `AUDIENCE=<aud> scripts/k8s-wif.sh check`. `kubectl auth can-i --as=system:node:<node>` wrongly answers `no` for an audience containing `/`.
- `helm uninstall` leaves binary, config and kubelet wiring on nodes. Remove the config entry and restart the kubelet before deleting the binary. See [uninstall.md](uninstall.md).
- Claim rules are exact; a wildcard `sub` does not cover a namespace. Use one robot per service account, or a rule on `kubernetes.io.namespace`.
- Only kind has been tested end to end on a live cluster. Upstream e2e on kind, k3d, k3s, RKE2, MicroK8s and kubeadm checks kubelet wiring only, without pulling from a real Harbor. Verify on one node first and tell the user.
- `ImagePullBackOff` also means a missing image or tag. Confirm the image exists in Harbor first.
- A rebuilt cluster signs with new keys. Replace `jwks_keys` on a manual-mode trusted issuer.
- k3d nodes need a restart from the host after install. On chart 0.4.0 and older set `kubelet.restart=false`.
- Rollout status and `k8s-wif.sh check` do not prove a pull works. Upstream's `scripts/verify-node-install.sh` checks live kubelet flags on every node; it needs a repo checkout and creates privileged debug pods, so ask first.
