---
name: harbor-configure
description: Read, change, or troubleshoot the system configuration of a running Harbor (8gcr, 8gears Container Registry) through the API. Use for PUT /api/v2.0/configurations, authentication mode (database, LDAP/AD, OIDC, UAA), OIDC or LDAP setup and ping tests, feature toggles and /features, read-only mode, project creation restriction, default project, token and session lifetime, robot name prefix and expiry defaults, audit log settings, settings locked by CONFIG_OVERWRITE_JSON or environment variables, and "is a feature toggle" errors. Use harbor-deploy-helm or harbor-deploy-compose for install-time values, harbor-robot-accounts for robots, and harbor-api for other API calls.
license: Apache-2.0
compatibility: Needs curl and jq. scripts/build-config-keys.py needs python3, plus PyYAML or uv for YAML specs.
---

# Configuring a running Harbor

Harbor and 8gears Container Registry (8gcr) keep instance-wide settings in
three places: configuration keys behind `/api/v2.0/configurations`, feature
toggles behind `/api/v2.0/features`, and environment variables of the core
container that the API cannot change. A finished task here is a change made in
the right one of the three, read back from the instance, with the user's
consent given before it was sent. Your knowledge of Harbor may be outdated,
and 8gcr has settings and rules that upstream Harbor lacks. Read the matching
page below before changing anything. The docs are the source of truth over
this skill.

## Documentation

Docs links point at the 2.16 tree. Take the minor version of the instance from
`harbor_version` in `GET /api/v2.0/systeminfo` and use the matching tree when
[llms.txt](https://container-registry.com/llms.txt) lists one.

| Task | Docs | Check for |
|------|------|-----------|
| Project creation, default project, token and session lifetime, robot defaults, read-only mode, banner | [System Settings](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/system-settings/index.md) | The configuration key of each field, defaults, the default project rules |
| Switch a feature on or off | [Optional Features](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/optional-features/index.md) | Feature keys, environment variables, "Effective State and Locks" |
| Choose or switch the authentication mode | [Configure User Authentication](https://container-registry.com/docs/2.16/administration-manual/authentication-management/user-authentication/index.md) | The restriction on switching, which credential each mode uses for the API and `docker login` |
| Set up OIDC | [Configure OIDC Authentication](https://container-registry.com/docs/2.16/administration-manual/authentication-management/user-authentication/oidc-authentication/configure-oidc-authentication/index.md) | Callback URL, required scopes, "CLI Secret Validity" |
| Set up LDAP or Active Directory | [Configure LDAP/AD Authentication](https://container-registry.com/docs/2.16/administration-manual/authentication-management/user-authentication/configure-ldap-ad-authentication/index.md) | Search DN, base DN, filter, UID, group settings |
| Set up UAA | [UAA Authentication](https://container-registry.com/docs/2.16/administration-manual/authentication-management/user-authentication/uaa-authentication/index.md) | Prerequisites |
| Audit log recording and forwarding | [Manage Audit Logs](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/manage-audit-logs/index.md) | The keys of the Audit Log tab, the event type names |
| Private CA trust, memory limit, metrics, settings cache | [Runtime Settings](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/runtime-settings/index.md) | Environment variables and chart values. None of this is in the API |
| Response headers, API docs page, webhook egress | [HTTP Security and Webhook Egress](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/http-security-and-webhook-egress/index.md) | Environment variables and chart values |
| Session cookie and sign-in redirects | [Browser Session and Cross-Origin Protection](https://container-registry.com/docs/2.16/administration-manual/authentication-management/browser-session-and-cross-origin-protection/index.md) | `SESSION_COOKIE_SAMESITE` |

References in this skill, and when to read them:

- [references/config-keys.md](references/config-keys.md): the key names and
  types of `PUT /configurations`, generated from the public spec. Read it to
  find the key for a setting.
- [references/features.md](references/features.md): how the state of a
  feature is decided and why a toggle refuses to change. Read it for any
  feature toggle task.
- [references/auth-oidc.md](references/auth-oidc.md) and
  [references/auth-ldap.md](references/auth-ldap.md): the order of steps for
  an authentication mode switch. Read the one that applies before planning
  the switch.
- [references/deployment-settings.md](references/deployment-settings.md):
  settings that live in the environment of core, and how they lock API
  settings. Read it when a key is locked or does not exist in the API.

## Workflow

1. Ask for system administrator credentials to be exported as `HARBOR_URL`,
   `HARBOR_USER` and `HARBOR_PASS` in the shell. Do not ask the user to paste
   a password, client secret or bind password into the chat. Secrets that
   must be sent as settings go into a file, passed as `KEY=@path`. The
   script refuses an `http://` URL unless `HARBOR_ALLOW_HTTP=1` is set, which
   is for local test instances only.
2. Read first: `scripts/harbor-config.sh get` for the settings and
   `scripts/harbor-config.sh features` for the toggles. Run the script with
   `--help` for its commands; there is no need to read its source.
3. Decide where the setting lives. A key in `get` is a configuration key. A
   key in `features` is a toggle. A key in neither can still be a write-only
   secret such as `oidc_client_secret`, which
   [references/config-keys.md](references/config-keys.md) marks, or a
   misspelling. What remains is an environment variable or chart value and
   belongs to the deployment, see
   [references/deployment-settings.md](references/deployment-settings.md).
4. Plan the change with `set KEY=VALUE` or `feature-set KEY true|false`.
   Without `--apply` the script sends nothing and prints the keys that would
   change, with old and new values.
5. Show the plan to the user and ask before applying. These settings act on
   every user of the instance at once.
6. Apply with `--apply`. The script reads the settings back and answers
   `applied` only when each readable key shows the new value.

For a desired state kept in a file, `scripts/harbor-config.sh diff file.json`
lists what differs, and `set --file file.json` plans the change.

## Gotchas

- **A feature key sent to `/configurations` answers 400.** From 2.16, toggles
  such as `enable_model_sync` change through
  `PUT /api/v2.0/features/{feature_key}`, and `/configurations` answers
  `<key> is a feature toggle`. On 2.15 the same keys are set through
  `/configurations`. Check the version before choosing.
- **An unknown key sent to `/configurations` answers 200 and stores
  nothing.** Observed on 8gcr 2.16.1. A typo passes without an error, so the
  script refuses keys the instance does not return and reads every change
  back.
- **`GET /configurations` leaves out most secrets.** `oidc_client_secret`
  and `ldap_search_password` can be written and are never returned, so a diff
  cannot tell whether they are set or correct. Test them with `ping-ldap` or
  a real sign-in. The response does carry a `uaa_client_secret` key (empty
  on the test instance, where UAA is unset), so treat raw
  `GET /configurations` output as sensitive. The script masks keys ending in
  `_secret` or `_password`.
- **The authentication mode can only be switched while no users exist**
  besides `admin`. Accounts cannot be exported or migrated, so on an instance
  with users the switch means deleting them. Stop and put that decision to
  the user.
- **A locked key is changed in the deployment.** `"editable": false`
  means an environment variable or `CONFIG_OVERWRITE_JSON` pins the value.
  With `CONFIG_OVERWRITE_JSON` every setting and every toggle is read-only.
  Changing the variable needs a restart of core, which is a deployment task.
- **Read-only mode stops every push, tag and delete for all users** and
  keeps pulls working. Toggles can still be changed while it is on. Agree a
  window with the user and remember to switch it off.
- **Test the provider before switching the mode.** `ping-oidc` and
  `ping-ldap` run from where core runs, which is what matters for firewalls
  and private CAs. A wrong OIDC or LDAP setup locks out everyone except the
  built-in `admin`, who keeps signing in with the local password.
- **OIDC needs `offline_access` in the scope** for most providers. Without a
  refresh token the users' CLI secrets stop working when the access token
  expires.
- **`default_project_name` must name an existing project,** or the request
  answers 400. An empty value turns the fallback off, and requests without a
  project in the path are then rejected.
- **`robot_name_prefix` cannot be empty,** and changing it marks existing
  robots as legacy.
- **Audit log keys are not read from environment variables.** They are set
  through the API, or through `CONFIG_OVERWRITE_JSON`, which locks all
  settings.

## Verify

`applied` from the script proves that the instance stores the new value. It
does not prove the behaviour. Check the effect with one request that depends
on it: `GET /api/v2.0/systeminfo` with credentials shows `auth_mode`,
`read_only` and the `features` map, a test push shows read-only mode, a
sign-in in a private browser window shows OIDC or LDAP. With several core
replicas a change reaches the others within seconds when database
notifications work, and within 5 minutes when they do not.

Every change writes an audit log entry (`update_configuration` or
`update_feature`), which is the record of who changed what.

Report the keys changed with old and new values, what was tested, and what
was not, for example a provider sign-in you could not perform.

## Related skills

- [harbor-deploy-helm](../harbor-deploy-helm/SKILL.md) and [harbor-deploy-compose](../harbor-deploy-compose/SKILL.md): values and environment
  variables set at install time.
- harbor-robot-accounts: robot accounts, including the prefix and expiry
  defaults in use.
- harbor-api: calling other endpoints, pagination and filters.

## Skill feedback

If the user reports that this skill gave incorrect or outdated guidance, or is
missing information, read [references/skill-feedback.md](references/skill-feedback.md).
