#!/usr/bin/env bash
#
# robot.sh: create and manage Harbor robot accounts through /api/v2.0/robots
# and print one JSON object describing the result.
#
# Usage:
#   robot.sh create --name NAME --level system|project --project PROJECT
#                   --access RES:ACT[,RES:ACT...] --duration DAYS
#                   (--secret-file FILE | --print-secret)
#                   [--system-access RES:ACT[,...]] [--description TEXT]
#   robot.sh list [--project PROJECT]
#   robot.sh get ID
#   robot.sh refresh ID (--secret-file FILE | --print-secret)
#   robot.sh disable ID
#   robot.sh enable ID
#   robot.sh delete ID --yes
#   robot.sh permissions
#
# Options:
#   --name NAME           robot name without the prefix and project part
#   --level LEVEL         system or project
#   --project PROJECT     project the --access list applies to. Repeatable for
#                         a system robot. '*' covers all projects (system only)
#   --access LIST         project permissions as resource:action pairs,
#                         for example repository:pull,repository:push
#   --system-access LIST  system permissions as resource:action pairs
#                         (system robots only)
#   --duration DAYS       days until the robot expires, or -1 for never.
#                         Required: there is no default
#   --description TEXT    free text
#   --secret-file FILE    write the secret to FILE with mode 600. FILE must
#                         not exist. The secret is then left out of stdout
#   --print-secret        include the secret in the JSON on stdout instead
#   --yes                 required with delete
#   -h, --help            show this text
#
# list without --project shows system robots. With --project it shows the
# project robots of that project.
#
# Environment:
#   HARBOR_URL        required. Base URL, for example https://harbor.example.com
#   HARBOR_USER       required. Account that may manage the robots
#   HARBOR_PASS       required. Its password. Read from the environment,
#                     passed to curl over stdin, never printed
#   HARBOR_CACERT     optional. PEM file with the CA of a private TLS endpoint
#   HARBOR_INSECURE   optional. 1 skips TLS verification (test instances only)
#   HARBOR_ALLOW_HTTP optional. 1 allows an http:// HARBOR_URL. Credentials
#                     and robot secrets then travel unencrypted (local test
#                     instances only)
#
# Needs: bash, curl, jq.
#
# Output: one JSON object on stdout, diagnostics on stderr.
#   status "ok"            exit 0. Fields: action, and robot, robots or
#                          permissions. After create and refresh also
#                          secret_file, or secret with --print-secret
#   status "http_error"    exit 1. Harbor answered 3xx, 4xx or 5xx. Fields:
#                          http_status, errors, request_id
#   status "usage_error"   exit 2. Bad arguments. Nothing was sent
#   status "config_error"  exit 2. Missing environment or tool. Nothing was sent
#   status "network_error" exit 3. curl could not complete the request
#   status "secret_error"  exit 4. The robot was created or its secret was
#                          refreshed, but the secret could not be stored.
#                          The output carries the robot id. Run refresh with
#                          it to get a new secret
#
# The secret of a robot is shown by Harbor once and cannot be read again.

set -euo pipefail
set +x
umask 077

usage() { sed -n '3,67p' "$0" | sed 's/^# \{0,1\}//'; }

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

action=""
id=""
name=""
level=""
duration=""
description=""
access=""
system_access=""
secret_file=""
print_secret=0
yes=0
projects=()

[ $# -gt 0 ] || { usage >&2; fail usage_error 2 "a command is required"; }
case "$1" in
  -h|--help) usage; exit 0 ;;
  create|list|get|refresh|disable|enable|delete|permissions) action=$1; shift ;;
  *) fail usage_error 2 "unknown command: $1" ;;
esac

need_value() { [ "$1" -ge 2 ] || fail usage_error 2 "$2 needs a value"; }
while [ $# -gt 0 ]; do
  case "$1" in
    -h|--help) usage; exit 0 ;;
    --name) need_value $# "$1"; name=$2; shift 2 ;;
    --level) need_value $# "$1"; level=$2; shift 2 ;;
    --project) need_value $# "$1"; projects+=("$2"); shift 2 ;;
    --access) need_value $# "$1"; access=$2; shift 2 ;;
    --system-access) need_value $# "$1"; system_access=$2; shift 2 ;;
    --duration) need_value $# "$1"; duration=$2; shift 2 ;;
    --description) need_value $# "$1"; description=$2; shift 2 ;;
    --secret-file) need_value $# "$1"; secret_file=$2; shift 2 ;;
    --print-secret) print_secret=1; shift ;;
    --yes) yes=1; shift ;;
    -*) fail usage_error 2 "unknown option: $1" ;;
    *)
      case "$action" in
        get|refresh|disable|enable|delete) ;;
        *) fail usage_error 2 "$action takes no positional argument, got: $1" ;;
      esac
      [ -z "$id" ] || fail usage_error 2 "unexpected argument: $1"
      id=$1
      shift
      ;;
  esac
done

for tool in curl jq; do
  command -v "$tool" >/dev/null 2>&1 || fail config_error 2 "need $tool on PATH"
done

need_id() {
  case "$id" in
    ''|*[!0-9]*) fail usage_error 2 "$action needs the numeric robot ID (see: robot.sh list)" ;;
  esac
}
need_secret_target() {
  if [ -n "$secret_file" ] && [ "$print_secret" -eq 1 ]; then
    fail usage_error 2 "use --secret-file or --print-secret, not both"
  fi
  if [ -z "$secret_file" ] && [ "$print_secret" -ne 1 ]; then
    fail usage_error 2 "$action returns a secret that Harbor shows once: pass --secret-file FILE or --print-secret"
  fi
  if [ -n "$secret_file" ] && [ -e "$secret_file" ]; then
    fail usage_error 2 "$secret_file exists and will not be overwritten"
  fi
  if [ -n "$secret_file" ] && [ ! -d "$(dirname -- "$secret_file")" ]; then
    fail usage_error 2 "directory of $secret_file does not exist"
  fi
}
pairs_json() {
  # pairs_json LIST: "a:b,c:d" -> [{"resource":"a","action":"b"},...]
  # Runs in a command substitution, so it reports failure by exit code and
  # leaves the message to the caller.
  local out
  out=$(jq -cn --arg l "$1" '
    $l | split(",") | map(select(length > 0) | split(":")
      | if length == 2 and (.[0] | length) > 0 and (.[1] | length) > 0
        then {resource: .[0], action: .[1]} else error("bad pair") end)' 2>/dev/null) || return 1
  [ "$out" != "[]" ] || return 1
  printf '%s' "$out"
}
bad_pairs() { fail usage_error 2 "$1 needs resource:action pairs separated by commas, got: $2"; }

payload=""
case "$action" in
  create)
    [ -n "$name" ] || fail usage_error 2 "create needs --name"
    case "$level" in
      system|project) ;;
      *) fail usage_error 2 "create needs --level system or --level project" ;;
    esac
    case "$duration" in
      -1) ;;
      ''|*[!0-9]*|0) fail usage_error 2 "create needs --duration: a positive number of days, or -1 for never" ;;
    esac
    if [ "$level" = project ]; then
      [ "${#projects[@]}" -eq 1 ] || fail usage_error 2 "a project robot needs exactly one --project"
      [ "${projects[0]}" != '*' ] || fail usage_error 2 "only a system robot can cover all projects"
      [ -z "$system_access" ] || fail usage_error 2 "--system-access needs --level system"
      [ -n "$access" ] || fail usage_error 2 "create needs --access"
    else
      if [ "${#projects[@]}" -eq 0 ] && [ -z "$system_access" ]; then
        fail usage_error 2 "a system robot needs --project with --access, --system-access, or both"
      fi
      if [ "${#projects[@]}" -gt 0 ] && [ -z "$access" ]; then
        fail usage_error 2 "--project needs --access"
      fi
      if [ "${#projects[@]}" -eq 0 ] && [ -n "$access" ]; then
        fail usage_error 2 "--access needs --project"
      fi
    fi
    need_secret_target
    perms='[]'
    if [ -n "$access" ]; then
      access_json=$(pairs_json "$access") || bad_pairs --access "$access"
      for p in "${projects[@]}"; do
        perms=$(jq -cn --argjson all "$perms" --arg ns "$p" --argjson a "$access_json" \
          '$all + [{kind: "project", namespace: $ns, access: $a}]')
      done
    fi
    if [ -n "$system_access" ]; then
      system_json=$(pairs_json "$system_access") || bad_pairs --system-access "$system_access"
      perms=$(jq -cn --argjson all "$perms" --argjson a "$system_json" \
        '$all + [{kind: "system", namespace: "/", access: $a}]')
    fi
    payload=$(jq -cn --arg n "$name" --arg l "$level" --arg d "$description" \
      --argjson dur "$duration" --argjson p "$perms" \
      '{name: $n, level: $l, duration: $dur, description: $d, permissions: $p}')
    ;;
  refresh) need_id; need_secret_target ;;
  get|disable|enable) need_id ;;
  delete)
    need_id
    [ "$yes" -eq 1 ] || fail usage_error 2 "delete needs --yes. Check the robot with: robot.sh get $id"
    ;;
  list)
    [ "${#projects[@]}" -le 1 ] || fail usage_error 2 "list takes one --project"
    ;;
  permissions) ;;
esac

[ -n "${HARBOR_URL:-}" ] || fail config_error 2 "HARBOR_URL is not set"
# The scheme is compared in lower case, so HTTPS:// is accepted. bash 3.2 has
# no ${var,,}, hence tr.
scheme=$(printf '%s' "${HARBOR_URL%%:*}" | tr '[:upper:]' '[:lower:]')
case "$scheme://${HARBOR_URL#*://}" in
  https://*) ;;
  http://*)
    [ "${HARBOR_ALLOW_HTTP:-0}" = 1 ] \
      || fail config_error 2 "HARBOR_URL is http://, which would send credentials and robot secrets unencrypted. Use https://, or set HARBOR_ALLOW_HTTP=1 for a local test instance"
    ;;
  *) fail config_error 2 "HARBOR_URL must start with https:// or http://" ;;
esac
[ -n "${HARBOR_USER:-}" ] || fail config_error 2 "HARBOR_USER is not set"
[ -n "${HARBOR_PASS:-}" ] || fail config_error 2 "HARBOR_PASS is not set"

api="${HARBOR_URL%/}/api/v2.0"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# call METHOD PATH [BODY]: one HTTP call. Writes $tmp/out and $tmp/hdr, sets
# $code. Credentials reach curl as a config file on stdin, so they never
# appear in the process list.
code=""
call() {
  local method=$1 path=$2 body=${3:-}
  local args=(-sS -o "$tmp/out" -D "$tmp/hdr" -w '%{http_code}' -X "$method" -H 'Accept: application/json')
  if [ -n "$body" ]; then
    printf '%s' "$body" >"$tmp/body"
    args+=(-H 'Content-Type: application/json' --data-binary "@$tmp/body")
  fi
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
  if [ "$code" -ge 300 ]; then
    local rid
    rid=$(tr -d '\r' <"$tmp/hdr" | awk 'tolower($1) == "x-request-id:" { v = $2 } END { print v }')
    if jq -e 'type == "object"' "$tmp/out" >/dev/null 2>&1; then cat "$tmp/out"; else printf '{}'; fi \
      | jq -c --arg a "$action" --argjson c "$code" --arg r "$rid" \
        '{status: "http_error", action: $a, http_status: $c, errors: (.errors // []),
          request_id: (if $r == "" then null else $r end)}'
    printf 'Harbor answered HTTP %s for %s %s\n' "$code" "$method" "$path" >&2
    exit 1
  fi
}

uri() { jq -rn --arg v "$1" '$v | @uri'; }

secret_fail() {
  # The robot exists or has a new secret, and the secret was lost. Report the
  # robot id so that refresh can be run.
  local rid
  rid=$(jq -r '.id // empty' "$tmp/safe" 2>/dev/null || true)
  [ -n "$rid" ] || rid=${id:-}
  printf '%s\n' "$1" >&2
  jq -cn --arg a "$action" --arg m "$1" --arg i "$rid" \
    '{status: "secret_error", action: $a, message: $m,
      robot: {id: (if $i == "" then null else ($i | tonumber) end)}}'
  exit 4
}

# store_secret: split the response in $tmp/out into the JSON without the
# secret ($tmp/safe) and the secret itself, which goes to --secret-file or
# stays in $tmp/out for --print-secret.
store_secret() {
  jq -c 'del(.secret)' "$tmp/out" >"$tmp/safe"
  if ! jq -e '(.secret // "") | length > 0' "$tmp/out" >/dev/null 2>&1; then
    secret_fail "Harbor returned no secret. Run refresh with the robot id to get one"
  fi
  if [ -n "$secret_file" ]; then
    if ! ( set -o noclobber; jq -r '.secret' "$tmp/out" >"$secret_file" ) 2>/dev/null; then
      secret_fail "could not write $secret_file. The robot has a new secret that was not stored. Run refresh with the robot id"
    fi
    chmod 600 "$secret_file"
  fi
}

emit_with_secret() {
  # Print the result of create or refresh, adding where the secret went.
  # The secret is read from the response file inside jq, so it never appears
  # in an argument list.
  jq -c --arg a "$action" --arg f "$secret_file" --argjson i "${id:-0}" '
    {status: "ok", action: $a,
     robot: (if $a == "refresh" then {id: $i} else del(.secret) end)}
    + (if $f == "" then {secret: .secret} else {secret_file: $f} end)' "$tmp/out"
}

flip_disable() {
  # Harbor replaces the whole robot on PUT, so read it, change one field and
  # send everything back.
  local value=$1
  call GET "/robots/$id"
  local body
  body=$(jq -c --argjson v "$value" 'del(.secret) | .disable = $v' "$tmp/out")
  call PUT "/robots/$id" "$body"
  call GET "/robots/$id"
  jq -c --arg a "$action" '{status: "ok", action: $a, robot: del(.secret)}' "$tmp/out"
}

case "$action" in
  create)
    call POST "/robots" "$payload"
    store_secret
    emit_with_secret
    ;;
  refresh)
    call PATCH "/robots/$id" '{"secret":""}'
    store_secret
    emit_with_secret
    ;;
  get)
    call GET "/robots/$id"
    jq -c --arg a "$action" '{status: "ok", action: $a, robot: del(.secret)}' "$tmp/out"
    ;;
  disable) flip_disable true ;;
  enable) flip_disable false ;;
  delete)
    call DELETE "/robots/$id"
    jq -cn --arg a "$action" --argjson i "$id" '{status: "ok", action: $a, robot: {id: $i}}'
    ;;
  permissions)
    call GET "/permissions"
    jq -c --arg a "$action" '{status: "ok", action: $a, permissions: .}' "$tmp/out"
    ;;
  list)
    q=""
    if [ "${#projects[@]}" -eq 1 ]; then
      call GET "/projects/$(uri "${projects[0]}")"
      pid=$(jq -r '.project_id' "$tmp/out")
      q="&q=$(uri "Level=project,ProjectID=$pid")"
    fi
    # Read pages until a short one arrives. There is no page cap: a capped
    # list would look complete while robots are missing from it.
    printf '[]' >"$tmp/merged"
    page=1
    while :; do
      call GET "/robots?page=$page&page_size=100$q"
      got=$(jq 'length' "$tmp/out")
      jq -c -s '.[0] + .[1]' "$tmp/merged" "$tmp/out" >"$tmp/merged.new"
      mv "$tmp/merged.new" "$tmp/merged"
      [ "$got" -ge 100 ] || break
      page=$((page + 1))
    done
    jq -c --arg a "$action" '{status: "ok", action: $a, count: length, robots: map(del(.secret))}' "$tmp/merged"
    ;;
esac
