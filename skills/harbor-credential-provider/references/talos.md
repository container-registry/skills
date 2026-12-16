# Talos Linux

Source, read 2026-12-14 at commit `68395a9`: [examples/talos/README.md](https://github.com/container-registry/harbor-workload-identity-federation/blob/main/examples/talos/README.md) with `schematic.yaml`, `talos-machine-config-patch.yaml`, `node-audience-rbac.yaml` and `workload-example.yaml` in the same directory.

The Helm chart does not work on Talos. Talos has no systemd and an immutable root filesystem, so nothing can copy a binary onto a node at run time. The binary ships as the official system extension `siderolabs/harbor-credential-provider`, and the kubelet is wired through `machine.kubelet.credentialProviderConfig`.

Installing the extension is a `talosctl upgrade`, which reboots the node. Ask the user and plan it per worker.

## Route by Talos version

| Talos | How the extension gets on the node |
|-------|-------------------------------------|
| v1.14 and later | Image Factory schematic. The extension is in the factory catalog |
| v1.11 to v1.13 | A custom installer built with `imager`, because the catalog for these releases lacks the extension |
| Older | Not covered upstream |

Check the catalog for a given version before choosing:

```bash
curl -s https://factory.talos.dev/version/<talos-version>/extensions/official | jq -r '.[].name' | grep harbor
```

Follow the upstream page for the commands. It pins image digests and schematic IDs that this file would let go stale.

## After the upgrade

1. Confirm the extension and binary: `talosctl --nodes <ip> get extensions` and `talosctl --nodes <ip> ls /usr/local/lib/kubelet/credentialproviders`.
2. Apply the machine config patch with the credential provider config. No reboot.
3. Apply the node audience RBAC. On Talos nothing creates it for you.
4. Check the live kubelet command line has both `--image-credential-provider-*` flags.

## Things that go wrong

- The provider `name` in the kubelet config must equal the file name the extension installs, `harbor-credential-provider`. The kubelet finds the binary by that name.
- The audience must be identical in the kubelet config's `serviceAccountTokenAudience`, in the RBAC's `resources` entry and on the Harbor trusted issuer.
- The factory answering `official extension ... is not available for Talos version ...` means the release predates the catalog entry. Use the `imager` route.
- Do not hand-build a `FROM scratch` extension image. The upstream page explains the supported way to build an unreleased version.

## Uninstall

Removal is the same declarative steps in reverse. The upstream page has the commands.

1. Delete the node audience RBAC.
2. Remove `credentialProviderConfig` from the machine config with a `talosctl patch mc`. The kubelet stops calling the provider.
3. Optionally upgrade to an image built from a schematic without the extension. That is another reboot. Leaving the extension installed is harmless once the kubelet no longer points at it.

The Harbor side is the same as for any cluster: [harbor-side.md](harbor-side.md), usually in manual mode for private clusters.
