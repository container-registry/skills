#!/usr/bin/env bash
#
# harbor-api.sh: call one Harbor REST API v2.0 endpoint and print one JSON
# object describing the result.
#
# Usage:
#   harbor-api.sh [options] PATH
#
#   PATH                  path below /api/v2.0, for example /projects
#
# Options:
#   -X, --method METHOD   GET (default), HEAD, POST, PUT, PATCH or DELETE
#   -p, --param KEY=VALUE query parameter, URL-encoded by this script; repeatable
#   -d, --data JSON       request body. @FILE reads a file, @- reads stdin
#   -H, --header 'K: V'   extra request header; repeatable
#       --all             GET only: fetch every page (page_size=100) and return
#                         one merged array
#       --raw             print the response body only, without the envelope
#       --anonymous       send no credentials
#       --yes             required with DELETE
#   -h, --help            show this text
#
# Environment:
#   HARBOR_URL        required. Base URL, for example https://harbor.example.com
#   HARBOR_USER       required unless --anonymous. User or robot account name
#   HARBOR_PASS       required unless --anonymous. Password or robot secret.
#                     Read from the environment, passed to curl over stdin,
#                     never printed
#   HARBOR_CACERT     optional. PEM file with the CA of a private TLS endpoint
#   HARBOR_INSECURE   optional. 1 skips TLS verification (test instances only)
#   HARBOR_ALLOW_HTTP optional. 1 allows an http:// HARBOR_URL. Credentials
#                     then travel unencrypted (local test instances only)
#   HARBOR_MAX_PAGES  optional. Page limit for --all, default 1000
#
# Needs: bash, curl, jq.
#
# Output: one JSON object on stdout, diagnostics on stderr.
#   status "ok"            exit 0. Fields: http_status, method, path, data,
#                          and for lists total (X-Total-Count) and count
#   status "http_error"    exit 1. Harbor answered 3xx, 4xx or 5xx. Fields:
#                          http_status, errors (Harbor's errors array),
#                          request_id. Redirects are not followed
#   status "incomplete"    exit 4. --all stopped at HARBOR_MAX_PAGES. data
#                          holds the pages read so far
#   status "usage_error"   exit 2. Bad arguments, or DELETE without --yes
#   status "config_error"  exit 2. Missing environment or missing tool
#   status "network_error" exit 3. curl could not complete the request
#
# With --raw, stdout carries the response body alone and the exit code is the
# only status signal.

set -euo pipefail
set +x

usage() { sed -n '3,50p' "$0" | sed 's/^# \{0,1\}//'; }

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

method=GET
path=""
body=""
have_body=0
all=0
raw=0
anonymous=0
yes=0
params=()
headers=()

while [ $# -gt 0 ]; do
  case "$1" in
    -h|--help) usage; exit 0 ;;
    -X|--method) [ $# -ge 2 ] || fail usage_error 2 "$1 needs a value"; method=$(printf '%s' "$2" | tr '[:lower:]' '[:upper:]'); shift 2 ;;
    -p|--param) [ $# -ge 2 ] || fail usage_error 2 "$1 needs KEY=VALUE"; params+=("$2"); shift 2 ;;
    -d|--data) [ $# -ge 2 ] || fail usage_error 2 "$1 needs a value"; body=$2; have_body=1; shift 2 ;;
    -H|--header) [ $# -ge 2 ] || fail usage_error 2 "$1 needs a value"; headers+=("$2"); shift 2 ;;
    --all) all=1; shift ;;
    --raw) raw=1; shift ;;
    --anonymous) anonymous=1; shift ;;
    --yes) yes=1; shift ;;
    --) shift; [ $# -eq 0 ] || { path=$1; shift; } ;;
    -*) fail usage_error 2 "unknown option: $1" ;;
    *) [ -z "$path" ] || fail usage_error 2 "more than one PATH given"; path=$1; shift ;;
  esac
done

for tool in curl jq; do
  command -v "$tool" >/dev/null 2>&1 || fail config_error 2 "need $tool on PATH"
done

[ -n "$path" ] || fail usage_error 2 "PATH is required, for example /projects"
case "$path" in
  /api/v2.0/*) path=${path#/api/v2.0} ;;
  /*) ;;
  *) fail usage_error 2 "PATH must start with /" ;;
esac
case "$path" in
  *\?*) fail usage_error 2 "put query parameters in --param KEY=VALUE, not in PATH" ;;
esac
case "$method" in
  GET|HEAD|POST|PUT|PATCH|DELETE) ;;
  *) fail usage_error 2 "unsupported method: $method" ;;
esac
if [ "$method" = DELETE ] && [ "$yes" -ne 1 ]; then
  fail usage_error 2 "DELETE needs --yes. Confirm the target with a GET first."
fi
if [ "$all" -eq 1 ] && [ "$method" != GET ]; then
  fail usage_error 2 "--all works with GET only"
fi
if [ "$all" -eq 1 ]; then
  for kv in "${params[@]+"${params[@]}"}"; do
    case "$kv" in
      page=*|page_size=*) fail usage_error 2 "--all sets page and page_size itself; remove --param ${kv%%=*}" ;;
    esac
  done
fi

[ -n "${HARBOR_URL:-}" ] || fail config_error 2 "HARBOR_URL is not set"
# The scheme is compared in lower case, so HTTPS:// is accepted. bash 3.2 has
# no ${var,,}, hence tr.
scheme=$(printf '%s' "${HARBOR_URL%%:*}" | tr '[:upper:]' '[:lower:]')
case "$scheme://${HARBOR_URL#*://}" in
  https://*) ;;
  http://*)
    [ "${HARBOR_ALLOW_HTTP:-0}" = 1 ] || [ "$anonymous" -eq 1 ] \
      || fail config_error 2 "HARBOR_URL is http://, which would send the credentials unencrypted. Use https://, or set HARBOR_ALLOW_HTTP=1 for a local test instance"
    ;;
  *) fail config_error 2 "HARBOR_URL must start with https:// or http://" ;;
esac
if [ "$anonymous" -ne 1 ]; then
  [ -n "${HARBOR_USER:-}" ] || fail config_error 2 "HARBOR_USER is not set (or pass --anonymous)"
  [ -n "${HARBOR_PASS:-}" ] || fail config_error 2 "HARBOR_PASS is not set (or pass --anonymous)"
fi
max_pages=${HARBOR_MAX_PAGES:-1000}
case "$max_pages" in
  ''|*[!0-9]*) fail config_error 2 "HARBOR_MAX_PAGES must be a number" ;;
esac

api="${HARBOR_URL%/}/api/v2.0"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# The body is copied to a file first, so stdin stays free for the curl config
# that carries the credentials.
if [ "$have_body" -eq 1 ]; then
  case "$body" in
    @-) cat >"$tmp/body" ;;
    @*) [ -r "${body#@}" ] || fail usage_error 2 "cannot read body file ${body#@}"; cat "${body#@}" >"$tmp/body" ;;
    *) printf '%s' "$body" >"$tmp/body" ;;
  esac
fi

query=""
add_query() {
  local key=$1 value=$2 enc
  enc=$(jq -rn --arg k "$key" --arg v "$value" '($k | @uri) + "=" + ($v | @uri)')
  if [ -z "$query" ]; then query="$enc"; else query="$query&$enc"; fi
}
for kv in "${params[@]+"${params[@]}"}"; do
  case "$kv" in
    *=*) add_query "${kv%%=*}" "${kv#*=}" ;;
    *) fail usage_error 2 "--param needs KEY=VALUE, got: $kv" ;;
  esac
done

# request EXTRA_QUERY: one HTTP call. Writes $tmp/out and $tmp/hdr, sets $code.
code=""
request() {
  local extra=${1:-} url="$api$path" q="$query"
  if [ -n "$extra" ]; then
    if [ -z "$q" ]; then q="$extra"; else q="$q&$extra"; fi
  fi
  [ -z "$q" ] || url="$url?$q"

  local args=(-sS -o "$tmp/out" -D "$tmp/hdr" -w '%{http_code}' -H 'Accept: application/json')
  if [ "$method" = HEAD ]; then args+=(-I); else args+=(-X "$method"); fi
  if [ "$have_body" -eq 1 ]; then
    args+=(-H 'Content-Type: application/json' --data-binary "@$tmp/body")
  fi
  for h in "${headers[@]+"${headers[@]}"}"; do args+=(-H "$h"); done
  [ -z "${HARBOR_CACERT:-}" ] || args+=(--cacert "$HARBOR_CACERT")
  [ "${HARBOR_INSECURE:-0}" != 1 ] || args+=(-k)

  : >"$tmp/out"
  local rc=0
  if [ "$anonymous" -eq 1 ]; then
    code=$(curl "${args[@]}" "$url" 2>"$tmp/err") || rc=$?
  else
    # Credentials reach curl as a config file on stdin, so they never appear
    # in the process list. Backslash and double quote are escaped for curl's
    # config syntax.
    local user=${HARBOR_USER//\\/\\\\} pass=${HARBOR_PASS//\\/\\\\}
    user=${user//\"/\\\"}
    pass=${pass//\"/\\\"}
    code=$(printf 'user = "%s:%s"\n' "$user" "$pass" | curl "${args[@]}" -K - "$url" 2>"$tmp/err") || rc=$?
  fi
  # curl -I writes the response headers to the output file; they are already
  # in $tmp/hdr, so a HEAD response has no body here.
  [ "$method" != HEAD ] || : >"$tmp/out"
  if [ "$rc" -ne 0 ]; then
    fail network_error 3 "curl failed (exit $rc): $(tr -d '\r' <"$tmp/err" | head -n 1)"
  fi
}

header() {
  # header NAME: value of one response header from the last request
  tr -d '\r' <"$tmp/hdr" | awk -v n="$1" 'BEGIN { n = tolower(n) ":" } tolower($1) == n { $1 = ""; sub(/^ /, ""); v = $0 } END { print v }'
}

body_json() {
  # Print the last response body as JSON: parsed when it is JSON, a string
  # when it is not, null when it is empty.
  if [ ! -s "$tmp/out" ]; then
    printf 'null\n'
  elif jq -e . "$tmp/out" >/dev/null 2>&1; then
    jq -c . "$tmp/out"
  else
    jq -Rsc . "$tmp/out"
  fi
}

http_error() {
  if [ "$raw" -eq 1 ]; then
    cat "$tmp/out"
  else
    body_json | jq -c --arg m "$method" --arg p "$path" --argjson c "$code" --arg r "$(header X-Request-Id)" \
      '{status: "http_error", http_status: $c, method: $m, path: $p,
        errors: (if type == "object" and has("errors") then .errors else [] end),
        request_id: (if $r == "" then null else $r end),
        body: (if type == "object" and has("errors") then null else . end)}'
  fi
  printf 'Harbor answered HTTP %s for %s %s\n' "$code" "$method" "$path" >&2
  exit 1
}

if [ "$all" -eq 1 ]; then
  printf '[]' >"$tmp/merged"
  page=1
  total=""
  complete=1
  while :; do
    request "page=$page&page_size=100"
    [ "$code" -lt 300 ] || http_error
    if ! jq -e 'type == "array"' "$tmp/out" >/dev/null 2>&1; then
      fail usage_error 2 "--all needs an endpoint that returns a JSON array; $path does not"
    fi
    total=$(header X-Total-Count)
    got=$(jq 'length' "$tmp/out")
    jq -c -s '.[0] + .[1]' "$tmp/merged" "$tmp/out" >"$tmp/merged.new"
    mv "$tmp/merged.new" "$tmp/merged"
    have=$(jq 'length' "$tmp/merged")
    [ "$got" -gt 0 ] || break
    if [ -n "$total" ] && [ "$have" -ge "$total" ]; then break; fi
    if [ -z "$total" ] && [ "$got" -lt 100 ]; then break; fi
    page=$((page + 1))
    if [ "$page" -gt "$max_pages" ]; then
      printf 'stopped after %s pages (HARBOR_MAX_PAGES); the result is incomplete\n' "$max_pages" >&2
      complete=0
      break
    fi
  done
  if [ "$raw" -eq 1 ]; then
    cat "$tmp/merged"
  else
    jq -c --arg m "$method" --arg p "$path" --arg t "$total" --argjson full "$complete" \
      '{status: (if $full == 1 then "ok" else "incomplete" end), http_status: 200, method: $m, path: $p,
        total: (if $t == "" then null else ($t | tonumber) end),
        count: length, data: .}' "$tmp/merged"
  fi
  [ "$complete" -eq 1 ] || exit 4
  exit 0
fi

request ""
[ "$code" -lt 300 ] || http_error

if [ "$raw" -eq 1 ]; then
  cat "$tmp/out"
else
  body_json | jq -c --arg m "$method" --arg p "$path" --argjson c "$code" \
    --arg t "$(header X-Total-Count)" --arg l "$(header Location)" \
    '{status: "ok", http_status: $c, method: $m, path: $p}
     + (if $t == "" then {} else {total: ($t | tonumber)} end)
     + (if type == "array" then {count: length} else {} end)
     + (if $l == "" then {} else {location: $l} end)
     + {data: .}'
fi
