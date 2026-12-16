# Filtering, sorting and paging lists

Sources, read on 2026-12-14:

- `parameters.query`, `sort`, `page` and `pageSize` in
  [api/v2.0/swagger.yaml](https://github.com/container-registry/container-registry/blob/main/api/v2.0/swagger.yaml)
  (container-registry/container-registry, commit `f5387ea`).
- The parser in
  [src/lib/q/builder.go](https://github.com/container-registry/container-registry/blob/main/src/lib/q/builder.go),
  same commit.
- Requests against an 8gcr 2.16.1 test instance. Lines marked "observed" come
  from there and are not stated in the spec.

Not every list endpoint takes `q` and `sort`. Check the parameter list of the
operation in the spec before relying on them.

## The `q` parameter

`q` holds one or more conditions separated by commas. All conditions must
hold.

| Pattern | Form | Example |
|---|---|---|
| Exact match | `k=v` | `q=name=library` |
| Fuzzy match | `k=~v` | `q=name=~lib` |
| Range | `k=[min~max]` | `q=project_id=[1~3]` |
| Union list, any value matches | `k={v1 v2 v3}` | `q=name={library prod}` |
| Intersection list, all values match | `k=(v1 v2 v3)` | `q=labels=(3 7)` |

Rules from the parser:

- List values are separated by spaces, not commas. A comma ends the condition.
- A range needs exactly one `~`. Either side may be left out, so `[5~]` means
  5 or more.
- Values can be integers, strings in single or double quotes, or times in the
  form `"2020-04-09 02:36:00"`.
- A condition without `=`, or with an empty key or value, answers 400.

The whole value of `q` has to be URL-encoded, because it contains `=`, `~`,
braces, brackets and spaces. With curl, use `-G --data-urlencode 'q=...'`.
With `scripts/harbor-api.sh`, use `--param 'q=...'`. An unencoded brace or
space makes curl reject the URL before any request is sent.

Observed:

- A key the endpoint does not know is ignored. The response is the unfiltered
  list with status 200.
- Fuzzy match on project names ignored case (`name=~SKL` matched `skl-conf`).

## Artifact filters

The artifact list (`listArtifacts`) documents extra `q` keys:

| Condition | Meaning |
|---|---|
| `tags=*` | Tagged artifacts only |
| `tags=nil` | Untagged artifacts only |
| `tags=v` | Artifacts with a tag named exactly `v` |
| `tags=~v` | Artifacts with a tag that fuzzy matches `v` |
| `labels=(id1 id2)` | Artifacts that carry both labels |

Tags are left out of the response unless `with_tag=true` is set. The other
`with_*` switches (`with_label`, `with_scan_overview`, `with_sbom_overview`,
`with_accessory`, `with_immutable_status`) work the same way.

## Sorting

`sort=field1,-field2` sorts by `field1` ascending, then `field2` descending.
Observed: an unknown sort field is ignored without an error.

## Paging

| Parameter | Default | Maximum |
|---|---|---|
| `page` | 1 | none |
| `page_size` | 10 | 100 |

One audit log list uses a `page_size` maximum of 10000 (`pageSizeAuditLogExts`
in the spec).

List responses carry `X-Total-Count` with the number of matching items and a
`Link` header with `rel="prev"` and `rel="next"` URLs. Read all pages by
raising `page` until the number of items held equals `X-Total-Count`, or until
a page comes back empty. `scripts/harbor-api.sh --all` does this with
`page_size=100`.

Observed: `page_size=101` on `/projects` answered 422 with
`page_size in query should be less than or equal to 100`.

A list can change between two page requests. When exact results matter, for
example before a cleanup, sort by a stable field such as `creation_time` and
re-read the total at the end.
