# Gotchas

## Credentials

- Keep secrets out of chat, files and argv. With plain curl, feed `user = "name:secret"` to `curl -K -` on stdin.
- In OIDC mode a user's CLI secret reaches only CLI and replication calls. Automate with a robot account or `admin`. See "CLI Secret Validity" in [Configure OIDC Authentication](https://container-registry.com/docs/2.16/administration-manual/authentication-management/user-authentication/oidc-authentication/configure-oidc-authentication/index.md).
- A robot gets 412 from `/users/current`. Prove a robot's access by calling the endpoint the task needs.
- A reused browser `sid` cookie gets 403 on `POST`, `PUT` and `DELETE` unless `Origin` or `Sec-Fetch-Site` is same-origin. Suspect this before permissions. See [Browser Session and Cross-Origin Protection](https://container-registry.com/docs/2.16/administration-manual/authentication-management/browser-session-and-cross-origin-protection/index.md).

## Requests

- Anonymous calls are allowed: an empty password returns public objects with 200. Wrong credentials return 401.
- An unknown `q` or `sort` key is ignored and the full list returns with 200. Compare `X-Total-Count` with and without the filter before acting, above all before deleting.
- `page_size` above the operation's maximum (100 on most lists, 10000 on one audit log list) returns 422.
- `q` uses `k=v`, `k=~v`, ranges and space-separated lists. The `**`, `?` and `{a,b}` globs belong to retention and replication rules.
- Send `X-Is-Resource-Name: true` when a `{project_name_or_id}` project name is all digits.
- `{repository_name}` excludes the project and is encoded twice: `a/b` becomes `a%252Fb`.

## Spec and docs

- `swagger.yaml` on `main` describes the next release, and commercial builds serve more paths. When an indexed path returns 404, check `<HARBOR_URL>/swagger.json`.
- The Swagger UI is at `/devcenter-api-2.0`. ReDoc at `/api/v2.0/docs` needs `API_DOCS_ENABLE=true` on core. See [HTTP Security and Webhook Egress](https://container-registry.com/docs/2.16/administration-manual/other-system-settings/http-security-and-webhook-egress/index.md).
- `/ping` and `/health` need no credentials, so they prove nothing about a login.
- To rebuild `endpoints.md` for an instance, run `scripts/build-endpoint-index.py` on its saved `/swagger.json` and redirect the output. A YAML spec needs `uv run`. `build-endpoint-index.py SPEC --check references/endpoints.md` exits 1 when the file is stale.
