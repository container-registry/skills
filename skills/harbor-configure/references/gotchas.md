# Gotchas in detail

## Secrets

- Never ask the user to paste a password, client secret or bind password. Have them write it to a file and pass `KEY=@path`.
- `oidc_client_secret` and `ldap_search_password` are write-only: a diff cannot tell if they are set or correct. Test with `ping-ldap` or a real sign-in.
- Raw `GET /configurations` returns `uaa_client_secret`. Treat its output as sensitive.

## Where a setting lives

- 2.16 and newer: toggles such as `enable_model_sync` go to `PUT /api/v2.0/features/{feature_key}`; `/configurations` answers 400 `<key> is a feature toggle`. 2.15: set them through `/configurations`. See [features.md](features.md).
- An unknown key sent to `/configurations` answers 200 and stores nothing (8gcr 2.16.1). The script refuses such keys; raw curl does not.
- A key in neither `get` nor `features` is a write-only secret ([config-keys.md](config-keys.md) marks them), a typo, or a deployment setting ([deployment-settings.md](deployment-settings.md)).
- `CONFIG_OVERWRITE_JSON` makes every setting and toggle read-only. Changing an environment variable needs a core restart: a deployment task.
- Audit log keys are not read from environment variables. Set them by API or `CONFIG_OVERWRITE_JSON`.

## Authentication mode

- Switching needs an instance with no users besides `admin`; accounts cannot be migrated. Stop and let the user decide.
- Run `ping-oidc` or `ping-ldap` before switching; they run from core. A wrong setup locks out everyone except local `admin`.
- OIDC: include `offline_access` in the scope for most providers, or CLI secrets stop working when the access token expires.

## Other settings

- Read-only mode blocks push, tag and delete for everyone; pulls and toggle changes still work.
- `default_project_name` must name an existing project (else 400). Empty disables the fallback, and requests without a project in the path are rejected.
- `robot_name_prefix` cannot be empty; changing it marks existing robots as legacy.

## After a change

- Other core replicas pick it up within seconds, or within 5 minutes without database notifications.
- Each change writes an audit log entry, `update_configuration` or `update_feature`.
