# Feature toggles

Sources, read on 2026-12-14:

- [Optional Features](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/optional-features/index.md).
  It owns the table of feature keys, environment variables and defaults. Read
  it there; this file does not copy it.
- `/features` and `/features/{feature_key}` in
  [api/v2.0/swagger.yaml](https://github.com/container-registry/container-registry/blob/f5387ea/api/v2.0/swagger.yaml)
  (container-registry/container-registry, commit `f5387ea`).
- The troubleshooting table in the
  [harbor-workload-identity-federation README](https://github.com/container-registry/harbor-workload-identity-federation/blob/68395a9/README.md)
  (commit `68395a9`) for the 2.15 behaviour.
- Read-only calls and refused requests against an 8gcr 2.16.1 test instance.
  No toggle was changed there.

## Which features exist

`scripts/harbor-config.sh features` lists the toggles of the instance with
`key`, `section` (`optional` or `commercial`), `enabled`, `editable` and
`locked_by`. Commercial rows appear only in builds that contain the
commercial features, so the list differs between instances. `GET /api/v2.0/systeminfo` also
returns the effective state of every feature in its `features` map. On the
test instance the map was present only when the call carried credentials.

## What decides the state

The first of these that is set wins:

1. The feature's environment variable on core.
2. The value stored through the Features tab or the API.
3. The default.

A feature whose environment variable is set is locked: `editable` is `false`
and `locked_by` names the variable. An unparsable value counts as off and
still locks. When core runs with `CONFIG_OVERWRITE_JSON`, every toggle is
locked. A locked toggle is changed in the deployment, see
[deployment-settings.md](deployment-settings.md).

## Changing a toggle

Plan, ask the user, then apply:

```bash
scripts/harbor-config.sh feature-set enable_model_sync true           # prints the plan
scripts/harbor-config.sh feature-set enable_model_sync true --apply   # sends it and reads it back
```

The request behind it is `PUT /api/v2.0/features/{feature_key}` with the body
`{"enabled": true}` or `{"enabled": false}`. It needs a system administrator
and works while the registry is in read-only mode.

| Answer | Meaning |
|---|---|
| 200 | Stored. The Optional Features page gives 5 seconds for the change to reach every core replica. Where database notifications do not reach a replica, the 5 minute reload described under Runtime Settings applies |
| 400 | Refused: the toggle is locked, or a disable guard holds it on. The docs give Model Sync as an example, which stays on while a Hugging Face registry endpoint exists |
| 404 `feature <key> not found` | No such key in this build |
| 422 `enabled in body is required` | The body lacks `enabled` (observed; the docs page lists this case under 400) |

Each change writes an audit log entry with the event type `update_feature`.
On the test instance a refused attempt was logged too, as a failed update.

## Version boundary

| Instance | Feature gates are set with |
|---|---|
| 2.16 and newer | `PUT /api/v2.0/features/{feature_key}`. `PUT /configurations` with a feature key answers 400 `<key> is a feature toggle: use PUT /api/v2.0/features/<key>` |
| 2.15 | `PUT /api/v2.0/configurations` with the feature key set to `true` or `false` |

On an instance without the features API, `scripts/harbor-config.sh features`
answers `http_error` with status 404. The 2.15 path was not run for this
skill.

Not every `enable_` key is a toggle. On the test instance a configuration
key named `enable_project_federated_robot_accounts` was returned by `get` and
was not an entry of `features`. It is a different key from the feature toggle
`enable_commercial_federated_robot_accounts`, which the Optional Features page
lists and which changes through `/features`. Do not use one name for the
other.

Commercial features need a build that contains them and a commercial
licence. How a licence is obtained or activated is not described in a public
source this skill could cite; point the user to the vendor.
