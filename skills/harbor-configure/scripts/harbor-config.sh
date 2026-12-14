#!/usr/bin/env bash
#
# harbor-config.sh: read and change Harbor system settings and feature toggles
# through /api/v2.0/configurations and /api/v2.0/features, and print one JSON
# object describing the result.
#
# Usage:
#   harbor-config.sh get [KEY...]
#   harbor-config.sh diff FILE
#   harbor-config.sh set [KEY=VALUE...] [--file FILE] [--allow-missing] [--apply]
#   harbor-config.sh features
#   harbor-config.sh feature-set KEY true|false [--apply]
#   harbor-config.sh ping-oidc URL [--skip-verify-cert]
#   harbor-config.sh ping-ldap [--file FILE]
#
# Commands:
#   get          current settings as a flat {key: value} object, all keys or
#                the ones named. Harbor does not return secret settings
#   diff         compare FILE, a flat JSON object of wanted settings, with the
#                instance. Changes nothing
#   set          plan a change, and send it only with --apply. Without --apply
#                it prints what would change and sends nothing. After --apply
#                it reads the settings back and reports each key as verified
#                or not
#   features     feature toggles with their state and lock (8gcr 2.16 and newer)
#   feature-set  plan a toggle change, and send it only with --apply
#   ping-oidc    ask Harbor to test an OIDC endpoint. Changes nothing
#   ping-ldap    ask Harbor to test the stored LDAP settings, or the settings
#                in FILE (an LdapConf JSON object). Changes nothing
#
# Options:
#   KEY=VALUE          a setting. VALUE is converted to the type the instance
#                      reports for KEY (boolean, integer or string).
#                      KEY=@PATH reads the value from a file, for secrets
#   --file FILE        flat JSON object of settings, merged before KEY=VALUE
#   --allow-missing    accept keys the instance does not return. Needed for
#                      write-only secrets such as oidc_client_secret. Without
#                      it an unknown key is refused, because Harbor accepts
#                      unknown keys and stores nothing
#   --apply            send the change
#   --skip-verify-cert ping-oidc: do not verify the endpoint's certificate
#   -h, --help         show this text
#
# Environment:
#   HARBOR_URL        required. Base URL, for example https://harbor.example.com
#   HARBOR_USER       required. A system administrator
#   HARBOR_PASS       required. Its password. Read from the environment,
#                     passed to curl over stdin, never printed
#   HARBOR_CACERT     optional. PEM file with the CA of a private TLS endpoint
#   HARBOR_INSECURE   optional. 1 skips TLS verification (test instances only)
#   HARBOR_ALLOW_HTTP optional. 1 allows an http:// HARBOR_URL. Credentials
#                     and secret settings then travel unencrypted (local test
#                     instances only)
#
# Needs: bash, curl, jq.
#
# Output: one JSON object on stdout, diagnostics on stderr. The value of a
# key whose name ends in _secret or _password is shown as "(hidden)" by every
# command, and so are values given with KEY=@PATH or under --allow-missing.
#   status "ok"            exit 0. get: settings, locked. diff: differences,
#                          missing. features: features. ping-*: result
#   status "planned"       exit 0. set or feature-set without --apply.
#                          Fields: changes, unchanged. Nothing was sent
#   status "applied"       exit 0. The change was sent and read back.
#                          Fields: changes, verified, unverified
#   status "unverified"    exit 5. The change was sent, Harbor answered 2xx,
#                          and at least one readable key does not show the
#                          new value
#   status "refused"       exit 2. A key is locked or unknown. Nothing was sent
#   status "http_error"    exit 1. Harbor answered 3xx, 4xx or 5xx. Fields:
#                          http_status, errors, request_id
#   status "usage_error"   exit 2. Bad arguments. Nothing was sent
#   status "config_error"  exit 2. Missing environment or tool
#   status "network_error" exit 3. curl could not complete the request

set -euo pipefail
set +x
umask 077

usage() { sed -n '3,74p' "$0" | sed 's/^# \{0,1\}//'; }

fail() {
  # fail STATUS EXIT MESSAGE
  printf '%s\n' "$3" >&2
  if command -v jq >/dev/null 2>&1; then
    jq -cn --arg s "$1" --arg m "$3" '{status: $s, message: $m}'
  else
    printf '{"status":"%s","message":"see stderr"}\n' "$1"
  fi
  exit "$2"
}

[ $# -gt 0 ] || { usage >&2; fail usage_error 2 "a command is required"; }
action=""
case "$1" in
  -h|--help) usage; exit 0 ;;
  get|diff|set|features|feature-set|ping-oidc|ping-ldap) action=$1; shift ;;
  *) fail usage_error 2 "unknown command: $1" ;;
esac

file=""
apply=0
allow_missing=0
verify_cert=true
words=()
while [ $# -gt 0 ]; do
  case "$1" in
    -h|--help) usage; exit 0 ;;
    --file) [ $# -ge 2 ] || fail usage_error 2 "--file needs a path"; file=$2; shift 2 ;;
    --apply) apply=1; shift ;;
    --allow-missing) allow_missing=1; shift ;;
    --skip-verify-cert) verify_cert=false; shift ;;
    -*) fail usage_error 2 "unknown option: $1" ;;
    *) words+=("$1"); shift ;;
  esac
done
nwords=${#words[@]}

for tool in curl jq; do
  command -v "$tool" >/dev/null 2>&1 || fail config_error 2 "need $tool on PATH"
done

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

read_json_object() {
  # read_json_object PATH DEST: copy a flat JSON object file, or fail
  [ -r "$1" ] || fail usage_error 2 "cannot read $1"
  jq -ce 'if type == "object" then . else error("not an object") end' "$1" >"$2" 2>/dev/null \
    || fail usage_error 2 "$1 must hold one JSON object"
}

# Argument checks that need no network come first, so a bad call sends nothing.
printf '{}' >"$tmp/wanted"       # key -> raw wanted value
printf '[]' >"$tmp/hidden"       # keys whose values must not be printed
case "$action" in
  get) ;;
  features)
    [ "$nwords" -eq 0 ] || fail usage_error 2 "features takes no argument"
    ;;
  diff)
    [ "$nwords" -eq 1 ] || fail usage_error 2 "diff needs one FILE"
    read_json_object "${words[0]}" "$tmp/wanted"
    ;;
  set)
    if [ -n "$file" ]; then read_json_object "$file" "$tmp/wanted"; fi
    for kv in "${words[@]+"${words[@]}"}"; do
      case "$kv" in
        ?*=*) ;;
        *) fail usage_error 2 "set needs KEY=VALUE, got: $kv" ;;
      esac
      key=${kv%%=*}
      value=${kv#*=}
      case "$value" in
        @*)
          [ -r "${value#@}" ] || fail usage_error 2 "cannot read value file for $key"
          jq -c --arg k "$key" --rawfile v "${value#@}" '. + {($k): ($v | sub("\r?\n$"; ""))}' "$tmp/wanted" >"$tmp/wanted.new"
          jq -c --arg k "$key" '. + [$k]' "$tmp/hidden" >"$tmp/hidden.new"
          mv "$tmp/hidden.new" "$tmp/hidden"
          ;;
        *)
          jq -c --arg k "$key" --arg v "$value" '. + {($k): $v}' "$tmp/wanted" >"$tmp/wanted.new"
          ;;
      esac
      mv "$tmp/wanted.new" "$tmp/wanted"
    done
    [ "$(jq 'length' "$tmp/wanted")" -gt 0 ] || fail usage_error 2 "set needs KEY=VALUE or --file FILE"
    ;;
  feature-set)
    [ "$nwords" -eq 2 ] || fail usage_error 2 "feature-set needs KEY and true or false"
    case "${words[1]}" in
      true|false) ;;
      *) fail usage_error 2 "feature-set needs true or false, got: ${words[1]}" ;;
    esac
    ;;
  ping-oidc)
    [ "$nwords" -eq 1 ] || fail usage_error 2 "ping-oidc needs the endpoint URL"
    ;;
  ping-ldap)
    [ "$nwords" -eq 0 ] || fail usage_error 2 "ping-ldap takes --file FILE only"
    if [ -n "$file" ]; then read_json_object "$file" "$tmp/ldap"; fi
    ;;
esac

[ -n "${HARBOR_URL:-}" ] || fail config_error 2 "HARBOR_URL is not set"
# The scheme is compared in lower case, so HTTPS:// is accepted. bash 3.2 has
# no ${var,,}, hence tr.
scheme=$(printf '%s' "${HARBOR_URL%%:*}" | tr '[:upper:]' '[:lower:]')
case "$scheme://${HARBOR_URL#*://}" in
  https://*) ;;
  http://*)
    [ "${HARBOR_ALLOW_HTTP:-0}" = 1 ] \
      || fail config_error 2 "HARBOR_URL is http://, which would send credentials and secret settings unencrypted. Use https://, or set HARBOR_ALLOW_HTTP=1 for a local test instance"
    ;;
  *) fail config_error 2 "HARBOR_URL must start with https:// or http://" ;;
esac
[ -n "${HARBOR_USER:-}" ] || fail config_error 2 "HARBOR_USER is not set"
[ -n "${HARBOR_PASS:-}" ] || fail config_error 2 "HARBOR_PASS is not set"
api="${HARBOR_URL%/}/api/v2.0"

# call METHOD PATH [BODYFILE]: one HTTP call. Writes $tmp/out and $tmp/hdr,
# sets $code. Credentials reach curl as a config file on stdin, so they never
# appear in the process list. The body is passed as a file for the same reason.
code=""
call() {
  local method=$1 path=$2 bodyfile=${3:-}
  local args=(-sS -o "$tmp/out" -D "$tmp/hdr" -w '%{http_code}' -X "$method" -H 'Accept: application/json')
  [ -z "$bodyfile" ] || args+=(-H 'Content-Type: application/json' --data-binary "@$bodyfile")
  [ -z "${HARBOR_CACERT:-}" ] || args+=(--cacert "$HARBOR_CACERT")
  [ "${HARBOR_INSECURE:-0}" != 1 ] || args+=(-k)
  local user=${HARBOR_USER//\\/\\\\} pass=${HARBOR_PASS//\\/\\\\} rc=0
  user=${user//\"/\\\"}
  pass=${pass//\"/\\\"}
  : >"$tmp/out"
  code=$(printf 'user = "%s:%s"\n' "$user" "$pass" | curl "${args[@]}" -K - "$api$path" 2>"$tmp/err") || rc=$?
  if [ "$rc" -ne 0 ]; then
    fail network_error 3 "curl failed (exit $rc): $(tr -d '\r' <"$tmp/err" | head -n 1)"
  fi
}

http_error() {
  local rid
  rid=$(tr -d '\r' <"$tmp/hdr" | awk 'tolower($1) == "x-request-id:" { v = $2 } END { print v }')
  if jq -e 'type == "object"' "$tmp/out" >/dev/null 2>&1; then cat "$tmp/out"; else printf '{}'; fi \
    | jq -c --arg a "$action" --argjson c "$code" --arg r "$rid" --arg hint "${1:-}" \
      '{status: "http_error", action: $a, http_status: $c, errors: (.errors // []),
        request_id: (if $r == "" then null else $r end)}
       + (if $hint == "" then {} else {hint: $hint} end)'
  printf 'Harbor answered HTTP %s\n' "$code" >&2
  exit 1
}

load_config() {
  # $tmp/current: {key: {value, editable}} as Harbor returns it
  call GET /configurations
  [ "$code" -lt 300 ] || http_error
  jq -ce 'if type == "object" then . else error("not an object") end' "$tmp/out" >"$tmp/current" 2>/dev/null \
    || fail http_error 1 "GET /configurations did not return a JSON object"
}

case "$action" in
  get)
    load_config
    printf '%s\n' "${words[@]+"${words[@]}"}" | jq -Rn '[inputs | select(length > 0)]' >"$tmp/keys"
    jq -c --slurpfile keys "$tmp/keys" '
      . as $cur | ($keys[0]) as $want
      | (if ($want | length) == 0 then ($cur | keys) else $want end) as $sel
      | {status: "ok", action: "get",
         settings: ([$sel[] | select($cur[.] != null)
                     | {key: ., value: (if test("(_secret|_password)$") and $cur[.].value != "" then "(hidden)" else $cur[.].value end)}]
                    | from_entries),
         locked: [$sel[] | select($cur[.] != null and $cur[.].editable == false)],
         not_returned: [$sel[] | select($cur[.] == null)]}' "$tmp/current"
    ;;

  diff)
    load_config
    jq -c --slurpfile cur "$tmp/current" '
      . as $want | $cur[0] as $c
      | {status: "ok", action: "diff",
         differences: [$want | to_entries[] | select($c[.key] != null)
                       | select(($c[.key].value | tostring) != (.value | tostring))
                       | if (.key | test("(_secret|_password)$"))
                         then {key, current: "(hidden)", wanted: "(hidden)", editable: $c[.key].editable}
                         else {key, current: $c[.key].value, wanted: .value, editable: $c[.key].editable} end],
         same: [$want | to_entries[] | select($c[.key] != null)
                | select(($c[.key].value | tostring) == (.value | tostring)) | .key],
         missing: [$want | keys[] | select($c[.] == null)]}' "$tmp/wanted"
    ;;

  set)
    load_config
    # Convert each wanted value to the type the instance reports, and sort the
    # keys into changes, unchanged, locked, missing and bad values.
    jq -c --slurpfile cur "$tmp/current" --slurpfile hid "$tmp/hidden" '
      def coerce($to):
        if $to == "boolean" then
          (if type == "boolean" then . elif . == "true" then true elif . == "false" then false else error("bad") end)
        elif $to == "number" then
          (if type == "number" then . elif (type == "string" and test("^-?[0-9]+$")) then tonumber else error("bad") end)
        else (if type == "string" then . else tostring end) end;
      . as $want | $cur[0] as $c | $hid[0] as $h
      | reduce ($want | to_entries[]) as $e
          ({body: {}, changes: [], unchanged: [], locked: [], missing: [], bad: [], hidden: $h};
           if $c[$e.key] == null then
             .missing += [$e.key] | .hidden += [$e.key]
             | .body[$e.key] = $e.value
           elif $c[$e.key].editable == false then .locked += [$e.key]
           else
             ($c[$e.key].value | type) as $t
             | (try ($e.value | coerce($t)) catch "\u0000bad") as $v
             | if $v == "\u0000bad" then .bad += [{key: $e.key, expected: $t}]
               elif $v == $c[$e.key].value then .unchanged += [$e.key]
               else .body[$e.key] = $v
                    | .changes += [{key: $e.key, from: $c[$e.key].value, to: $v}]
               end
           end)
      | .hidden += [$want | keys[] | select(test("(_secret|_password)$"))]
      | .hidden |= unique
      | .hidden as $hide
      | .changes |= map(if (.key | IN($hide[])) then .from = "(hidden)" | .to = "(hidden)" else . end)
      ' "$tmp/wanted" >"$tmp/plan"

    if [ "$(jq '.bad | length' "$tmp/plan")" -gt 0 ]; then
      jq -c '{status: "usage_error", action: "set", message: "value does not match the type of the setting", bad: .bad}' "$tmp/plan"
      echo "a value does not match the type the instance reports" >&2
      exit 2
    fi
    if [ "$(jq '.locked | length' "$tmp/plan")" -gt 0 ]; then
      jq -c '{status: "refused", action: "set", message: "locked settings are pinned by the deployment (environment variable or CONFIG_OVERWRITE_JSON) and cannot be changed through the API", locked: .locked}' "$tmp/plan"
      echo "refused: locked settings" >&2
      exit 2
    fi
    if [ "$allow_missing" -ne 1 ] && [ "$(jq '.missing | length' "$tmp/plan")" -gt 0 ]; then
      jq -c '{status: "refused", action: "set", message: "the instance does not return these keys. Check the spelling. Feature toggles go through feature-set. For a write-only secret pass --allow-missing", missing: .missing}' "$tmp/plan"
      echo "refused: keys the instance does not return" >&2
      exit 2
    fi
    # Keys sent blind (write-only secrets) count as changes that cannot be read back.
    jq -c '.changes += [.missing[] | {key: ., from: "(hidden)", to: "(hidden)"}]' "$tmp/plan" >"$tmp/plan.new"
    mv "$tmp/plan.new" "$tmp/plan"

    if [ "$apply" -ne 1 ] || [ "$(jq '.body | length' "$tmp/plan")" -eq 0 ]; then
      jq -c '{status: "planned", action: "set", changes: .changes, unchanged: .unchanged,
              message: (if (.changes | length) == 0 then "nothing to change" else "nothing was sent. Run again with --apply to send it" end)}' "$tmp/plan"
      exit 0
    fi

    jq -c '.body' "$tmp/plan" >"$tmp/body"
    call PUT /configurations "$tmp/body"
    [ "$code" -lt 300 ] || http_error "a 400 that names a feature toggle means the key belongs to feature-set"
    load_config
    jq -c --slurpfile cur "$tmp/current" '
      $cur[0] as $c | .hidden as $hide
      | {changes: .changes, unchanged: .unchanged,
         verified: [.body | to_entries[] | select($c[.key] != null and $c[.key].value == .value) | .key],
         unverified: [.body | to_entries[] | select($c[.key] != null and $c[.key].value != .value) | .key],
         not_readable: [.body | keys[] | select($c[.] == null)]}
      | {status: (if (.unverified | length) > 0 then "unverified" else "applied" end), action: "set"} + .' \
      "$tmp/plan" >"$tmp/result"
    cat "$tmp/result"
    [ "$(jq -r '.status' "$tmp/result")" = applied ] || { echo "a setting does not show the new value" >&2; exit 5; }
    ;;

  features)
    call GET /features
    [ "$code" -lt 300 ] || http_error "404 here means the instance has no features API (older than 2.16, or upstream Harbor)"
    jq -c '{status: "ok", action: "features", features: (.features // [])}' "$tmp/out"
    ;;

  feature-set)
    key=${words[0]}
    wanted=${words[1]}
    call GET /features
    [ "$code" -lt 300 ] || http_error "404 here means the instance has no features API (older than 2.16, or upstream Harbor)"
    jq -c --arg k "$key" '(.features // []) | map(select(.key == $k)) | first // empty' "$tmp/out" >"$tmp/feature"
    if [ ! -s "$tmp/feature" ]; then
      jq -cn --arg k "$key" '{status: "refused", action: "feature-set", message: "no such feature on this instance. Run features to list the keys", key: $k}'
      echo "refused: unknown feature $key" >&2
      exit 2
    fi
    if [ "$(jq -r '.editable' "$tmp/feature")" = false ]; then
      jq -c '{status: "refused", action: "feature-set", message: "the feature is locked by the deployment and cannot be changed through the API", key: .key, locked_by: (.locked_by // null), enabled: .enabled}' "$tmp/feature"
      echo "refused: feature is locked" >&2
      exit 2
    fi
    current=$(jq -r '.enabled' "$tmp/feature")
    if [ "$current" = "$wanted" ] || [ "$apply" -ne 1 ]; then
      jq -cn --arg k "$key" --argjson from "$current" --argjson to "$wanted" \
        '{status: "planned", action: "feature-set", key: $k, from: $from, to: $to,
          message: (if $from == $to then "nothing to change" else "nothing was sent. Run again with --apply to send it" end)}'
      exit 0
    fi
    jq -cn --argjson v "$wanted" '{enabled: $v}' >"$tmp/body"
    call PUT "/features/$(jq -rn --arg v "$key" '$v | @uri')" "$tmp/body"
    [ "$code" -lt 300 ] || http_error "a 400 can be a disable guard: some features cannot be switched off while data depends on them"
    call GET /features
    [ "$code" -lt 300 ] || http_error
    now=$(jq -r --arg k "$key" '(.features // []) | map(select(.key == $k)) | first | .enabled' "$tmp/out")
    if [ "$now" = "$wanted" ]; then
      jq -cn --arg k "$key" --argjson from "$current" --argjson to "$wanted" \
        '{status: "applied", action: "feature-set", key: $k, from: $from, to: $to}'
    else
      jq -cn --arg k "$key" --argjson to "$wanted" \
        '{status: "unverified", action: "feature-set", key: $k, wanted: $to, message: "Harbor answered 2xx and the feature does not show the new state"}'
      exit 5
    fi
    ;;

  ping-oidc)
    jq -cn --arg u "${words[0]}" --argjson v "$verify_cert" '{url: $u, verify_cert: $v}' >"$tmp/body"
    call POST /system/oidc/ping "$tmp/body"
    [ "$code" -lt 300 ] || http_error "Harbor could not reach or verify the endpoint from where core runs"
    jq -cn --arg u "${words[0]}" '{status: "ok", action: "ping-oidc", result: {reachable: true, url: $u}}'
    ;;

  ping-ldap)
    if [ -n "$file" ]; then
      call POST /ldap/ping "$tmp/ldap"
    else
      call POST /ldap/ping
    fi
    [ "$code" -lt 300 ] || http_error "a 500 without a body was seen when no LDAP settings are stored"
    jq -c '{status: "ok", action: "ping-ldap", result: .}' "$tmp/out"
    ;;
esac
