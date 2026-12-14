# Switching to LDAP or Active Directory authentication

Sources, read on 2026-12-14:

- [Configure User Authentication](https://container-registry.com/docs/2.16/administration-manual/authentication-management/user-authentication/index.md)
- [Configure LDAP/AD Authentication](https://container-registry.com/docs/2.16/administration-manual/authentication-management/user-authentication/configure-ldap-ad-authentication/index.md)
- [How LDAP/AD Authentication Works](https://container-registry.com/docs/2.16/administration-manual/authentication-management/user-authentication/how-ldap-ad-authentication-works/index.md)
- `Configurations`, `LdapConf` and `/ldap/ping` in
  [api/v2.0/swagger.yaml](https://github.com/container-registry/container-registry/blob/f5387ea/api/v2.0/swagger.yaml)
  (container-registry/container-registry, commit `f5387ea`).

Validation state: not validated against a directory server. On an 8gcr 2.16.1
test instance without LDAP settings, `ping-ldap` answered 500 with an empty
body. Everything else here follows the docs and the spec.

## Before touching the instance

1. Confirm the instance has no users besides `admin`. The mode can only be
   switched on an instance without users.
2. Collect from the directory administrator: server URL, a search (bind) DN
   and its password, the base DN, the attribute that holds the login name,
   and whether groups are used.
3. Have the user write the bind password into a file.

## Field to key

Matched by the key descriptions in the spec. Check each against
[config-keys.md](config-keys.md) and `scripts/harbor-config.sh get`.

| Portal field | Key | Notes |
|---|---|---|
| Auth Mode | `auth_mode` | `ldap_auth` |
| LDAP URL | `ldap_url` | |
| LDAP Search DN | `ldap_search_dn` | |
| LDAP Search Password | `ldap_search_password` | Write-only |
| LDAP Base DN | `ldap_base_dn` | |
| LDAP Filter | `ldap_filter` | Restricts who can sign in |
| LDAP UID | `ldap_uid` | Typically `uid` or `cn` |
| LDAP Scope | `ldap_scope` | Integer: 0 base, 1 one level, 2 subtree |
| Verify certificate | `ldap_verify_cert` | |
| LDAP Group Base DN | `ldap_group_base_dn` | |
| LDAP Group Filter | `ldap_group_search_filter` | `objectclass=groupOfNames` for OpenLDAP, `objectclass=group` for Active Directory |
| LDAP Group GUID | `ldap_group_attribute_name` | Typically `cn` |
| LDAP Group Admin DN | `ldap_group_admin_dn` | Members get system admin rights |
| LDAP Group Membership | `ldap_group_membership_attribute` | Default `memberof` |
| LDAP Scope (groups) | `ldap_group_search_scope` | Integer, as above |

## Steps

Test the settings before storing them. `ping-ldap --file` sends an `LdapConf`
object to `POST /api/v2.0/ldap/ping`, and Harbor tries the connection without
saving anything. Have the user create the file, since it holds the bind
password:

```json
{
  "ldap_url": "ldaps://ldap.example.com",
  "ldap_search_dn": "cn=harbor,ou=service,dc=example,dc=com",
  "ldap_search_password": "<bind password>",
  "ldap_base_dn": "ou=people,dc=example,dc=com",
  "ldap_uid": "uid",
  "ldap_scope": 2,
  "ldap_verify_cert": true
}
```

```bash
C=scripts/harbor-config.sh
$C ping-ldap --file ./ldap-test.json        # .result.success must be true
$C set --file ./ldap-test.json auth_mode=ldap_auth --allow-missing            # plan
$C set --file ./ldap-test.json auth_mode=ldap_auth --allow-missing --apply    # after the user agreed
rm ./ldap-test.json
```

`ping-ldap` without `--file` tests the stored settings, which is the check to
run after applying. `GET /api/v2.0/ldap/users/search` then shows whether the
filter finds the expected users.

Then verify with a real directory user in a private browser window, with the
`admin` session kept open elsewhere.

## Things that go wrong

- **Users cannot be created, deleted or given a new password in the
  portal.** Expected in this mode. All of that happens in the directory, and
  self-registration is off.
- **Command-line login for directory users.** The two docs pages disagree:
  one says LDAP users authenticate to the API and `docker login` with their
  directory password, the other says that only the built-in `admin` can.
  Test `docker login` with a non-admin directory user on the instance before
  telling anyone it works, and offer robot accounts for automation either
  way.
- **TLS errors against a directory with a private CA.** Mount the CA into
  core, see [deployment-settings.md](deployment-settings.md).
- **Group settings left empty while the directory has groups.** The docs
  say these settings cannot be left empty in that case.

## Going back

Switching back to database mode has the same precondition: no users.
