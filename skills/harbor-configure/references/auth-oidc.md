# Switching to OIDC authentication

Sources, read on 2026-12-14:

- [Configure User Authentication](https://container-registry.com/docs/2.16/administration-manual/authentication-management/user-authentication/index.md)
- [Configure OIDC Authentication](https://container-registry.com/docs/2.16/administration-manual/authentication-management/user-authentication/oidc-authentication/configure-oidc-authentication/index.md)
- [OIDC configuration for Azure AD](https://container-registry.com/docs/2.16/administration-manual/authentication-management/user-authentication/oidc-authentication/oidc-configuration-for-azure-ad/index.md)
- [OIDC Configuration for Google Workspaces](https://container-registry.com/docs/2.16/administration-manual/authentication-management/user-authentication/oidc-authentication/oidc-configuration-for-google-workspaces/index.md)
- `Configurations` and `/system/oidc/ping` in
  [api/v2.0/swagger.yaml](https://github.com/container-registry/container-registry/blob/f5387ea/api/v2.0/swagger.yaml)
  (container-registry/container-registry, commit `f5387ea`).

Validation state: `ping-oidc` was run against an 8gcr 2.16.1 test instance
(200 for a public provider, 400 for an unreachable one), and the plan output
of `set` was checked. The switch itself was not performed, so the order below
follows the docs and has not been proven end to end.

## Before touching the instance

1. Confirm the instance has no users besides `admin`
   (`GET /api/v2.0/users`). The mode can only be switched on an instance
   without users, and accounts cannot be migrated. If users exist, stop and
   let the user decide.
2. At the provider, register the redirect URL
   `https://<harbor-host>/c/oidc/callback` and note the client ID and client
   secret. The provider pages above walk through Azure AD and Google
   Workspace.
3. Have the user write the client secret into a file. It must not appear in
   the chat or on a command line.

## Field to key

The docs describe the portal form. These are the configuration keys behind
it, matched by the key descriptions in the spec. Check each against
[config-keys.md](config-keys.md) and `scripts/harbor-config.sh get`.

| Portal field | Key | Notes from the docs |
|---|---|---|
| Auth Mode | `auth_mode` | `oidc_auth` |
| Primary Auth Mode | `primary_auth_mode` | Sends users straight to the provider. Database login stays at `account/sign-in` |
| OIDC Provider Name | `oidc_name` | |
| OIDC Endpoint | `oidc_endpoint` | Must serve `/.well-known/openid-configuration`. Some providers need a trailing `/` |
| OIDC Client ID | `oidc_client_id` | |
| OIDC Client Secret | `oidc_client_secret` | Write-only |
| Group Claim Name | `oidc_groups_claim` | |
| OIDC Admin Group | `oidc_admin_group` | Members get admin rights |
| OIDC Scope | `oidc_scope` | At least `openid`, `email`, `offline_access`; add `profile` for names. Comma-separated, as in the Azure AD page |
| Verify Certificate | `oidc_verify_cert` | |
| Automatic Onboarding | `oidc_auto_onboard` | |
| Username Claim | `oidc_user_claim` | Used with automatic onboarding |

## Steps

```bash
C=scripts/harbor-config.sh

# 1. Can core reach the provider? Sends nothing to the settings.
$C ping-oidc https://idp.example.com/realms/main

# 2. Plan. The secret comes from a file and is shown as "(hidden)".
$C set auth_mode=oidc_auth oidc_name=main \
  oidc_endpoint=https://idp.example.com/realms/main \
  oidc_client_id=harbor oidc_client_secret=@./oidc-client-secret \
  oidc_scope=openid,email,profile,offline_access oidc_verify_cert=true \
  --allow-missing

# 3. After the user agreed: the same command with --apply.
```

`--allow-missing` is needed because the instance does not return
`oidc_client_secret`. It also turns off the typo guard for the other keys in
the same call, so compare the key names with the plan output before applying.

Then verify in a private browser window: the login page shows the provider
button, and a sign-in returns to the portal. Keep the `admin` session open in
another window until that works.

## Things that go wrong

- **Sign-in loops or fails after the redirect.** Compare the redirect URL at
  the provider with the external URL of the instance, scheme and port
  included. With `SESSION_COOKIE_SAMESITE=Strict` on core, OIDC sign-in
  cannot work.
- **CLI secrets stop working after some hours.** The scope lacks
  `offline_access`, so there is no refresh token. Google is the exception
  the docs name: it needs no `offline_access`.
- **`docker login` with the provider password fails.** Expected. OIDC users
  log in on the command line with the CLI secret from their profile. Only
  `admin` uses a password.
- **An OIDC user's API script gets 401 or 403.** The CLI secret is accepted
  for a short list of API calls only. Use a robot account.
- **Azure AD groups do not match.** The group claim carries object IDs.
  Add the object ID of the group to a project. Group names do not work.
- **`ping-oidc` answers 400 `failed to verify connection`.** Core cannot
  reach the endpoint or does not trust its certificate. For a private CA see
  [deployment-settings.md](deployment-settings.md).

## Going back

Switching back to database mode has the same precondition: no users. Plan
the rollback before the switch, and say so to the user.
