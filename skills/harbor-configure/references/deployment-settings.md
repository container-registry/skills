# Settings that live in the deployment

Sources, read on 2026-12-14:

- [Optional Features](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/optional-features/index.md),
  [System Settings](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/system-settings/index.md),
  [Manage Audit Logs](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/manage-audit-logs/index.md),
  [Runtime Settings](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/runtime-settings/index.md),
  [HTTP Security and Webhook Egress](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/http-security-and-webhook-egress/index.md),
  [Browser Session and Cross-Origin Protection](https://container-registry.com/docs/2.16/administration-manual/authentication-management/browser-session-and-cross-origin-protection/index.md).
- [Configure Harbor System Settings from the Command Line](https://goharbor.io/docs/2.16.0/install-config/configure-system-settings-cli/)
  in the upstream Harbor docs, section "Set Configuration Items Using An
  Environment Variable". The 8gcr docs name `CONFIG_OVERWRITE_JSON` and its
  effect; this upstream page is the only one that describes its format.
- "Custom Configuration via toEnvVars" and the `core.*` rows in the
  [chart README](https://github.com/container-registry/container-registry/blob/f5387ea/deploy/chart/README.md)
  (container-registry/container-registry, commit `f5387ea`).

Nothing in this file was changed on a live instance for this skill. It is a
map to the pages that own the details.

## When the API is the wrong place

| Symptom | Cause | Where to change it |
|---|---|---|
| `get` reports the key under `locked`, or the portal field is greyed out | An environment variable on core pins it | The deployment |
| Every setting and every toggle is locked | Core runs with `CONFIG_OVERWRITE_JSON` | Edit that JSON in the deployment and restart core |
| `PUT /configurations` with `default_project_name` answers 403 | `DEFAULT_PROJECT_NAME` is set on core | The deployment |
| A toggle has `editable: false` and a `locked_by` | The feature's environment variable is set | The deployment |
| The setting is not a key in `get` and not in `features` | First rule out a misspelt key, a write-only key ([config-keys.md](config-keys.md) marks them) and a key this build lacks. What remains is a runtime setting of a component | The deployment, see the table below |

## Runtime settings by topic

These are environment variables or chart values. Read the page for the names
and defaults.

| Topic | Page |
|---|---|
| Trusting a private CA for outgoing TLS (OIDC, LDAP, S3, replication) | Runtime Settings, "Private CA Trust" |
| Go memory limit | Runtime Settings, "Go Memory Limit" |
| Prometheus metrics on core and the exporter | Runtime Settings, "Metrics" |
| How fast a settings change reaches other core replicas, and the database pooler requirement | Runtime Settings, "Settings Cache and Database Sessions" |
| Security response headers, `security.txt` | HTTP Security and Webhook Egress |
| The ReDoc page at `/api/v2.0/docs` | HTTP Security and Webhook Egress, "API Documentation Page" |
| Which destinations webhooks may reach | HTTP Security and Webhook Egress, "Webhook Egress Policy" |
| Session cookie `SameSite` | Browser Session and Cross-Origin Protection |

Two of these matter for authentication changes made through the API:

- A provider with a certificate from a private CA fails `ping-oidc` and
  `ping-ldap` until the CA is mounted into core. Turning certificate
  verification off in the settings works around it and removes the
  protection.
- `SESSION_COOKIE_SAMESITE=Strict` breaks OIDC sign-in, because the redirect
  back from the provider arrives without the session.

## How a value reaches core

| Deployment | Mechanism |
|---|---|
| Helm chart | `core.config` (keys become upper-case environment variables in a ConfigMap), `core.secret` (same, in a Secret), `core.extraEnv` (a list with `valueFrom` support). `core.defaultProjectName` for the default project |
| Docker Compose | `services.core.environment` in the compose file |

`CONFIG_OVERWRITE_JSON` holds a JSON object of configuration keys. While it
is set, settings can be changed only by editing it and restarting core. The
upstream page notes that it cannot change the authentication mode on an
instance that already has users. With the chart, the docs name
`core.configureUserSettings` as the value that sets it.

Use the harbor-deploy-helm or harbor-deploy-compose skill to make these
changes. They restart core, so ask the user first.

## Pinning a setting on purpose

A value pinned by an environment variable cannot be changed in the portal,
which suits an instance managed from Git. Every later change is then a
deployment. `CONFIG_OVERWRITE_JSON` makes every configuration setting
read-only, the audit log settings included, so pin single values
(`DEFAULT_PROJECT_NAME`, a feature's variable) where that is enough.
