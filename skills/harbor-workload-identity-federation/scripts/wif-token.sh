#!/usr/bin/env bash
#
# Decode a workload JWT, or work out which Harbor federated robot account it
# would sign in as. Read-only: it sends GET requests and changes nothing.
#
# Usage:
#   wif-token.sh decode   < token      print the token header and payload
#   wif-token.sh diagnose < token      compare the token with Harbor's trusted
#                                      issuers and claim rules
#   wif-token.sh --help
#
# The token is read from stdin and never printed or passed as an argument.
#
# Environment (diagnose only):
#   HARBOR_URL         https://harbor.example.com
#   HARBOR_USER        a user that may read the trusted issuer and its rules
#   HARBOR_PASS        its password; sent to curl on stdin, never logged
#   HARBOR_PROJECT_ID  optional; also search this project's trusted issuers
#   CURL_CA_BUNDLE     optional; read by curl itself. CA file for a Harbor
#                      behind a private CA. A personal .curlrc is not read.
#
# Requires: bash, jq 1.6 or newer; curl for diagnose.
#
# Output: one JSON object on stdout, diagnostics on stderr.
# Exit status: 0 when a JSON result was printed, 2 on a usage error.
#
# status values:
#   decoded               decode only: header and payload follow
#   token_malformed       not a three-part JWT with JSON parts; diagnose also
#                         answers it for a missing kid or exp, with a detail
#   token_expired         exp is more than 60 seconds in the past
#   api_error             Harbor refused or did not answer; detail has its message
#   no_trusted_issuer     no trusted issuer has this iss and one of the aud values
#   issuer_rule_mismatch  an issuer claim rule (robot_id 0) does not match
#   no_robot_match        no robot has all of its claim rules satisfied
#   robot_match           robot is the account Harbor would select
#
# Not checked: the token signature, kid and alg, the robot's permissions, and
# whether the robot is expired. A robot_match is necessary for a login to
# work, not sufficient.

# jq programs are single-quoted on purpose; their $names are jq variables.
# shellcheck disable=SC2016

set -euo pipefail
set +x

usage() { awk 'NR > 1 && /^#/ { sub(/^# ?/, ""); print; next } NR > 1 { exit }' "$0"; }

fail_usage() { echo "wif-token.sh: $1" >&2; echo "Run wif-token.sh --help" >&2; exit 2; }

need() { command -v "$1" >/dev/null 2>&1 || fail_usage "need $1 on PATH"; }

# Resolves a claim path the way the docs describe it: dot notation for nested
# claims. A key may itself contain dots ("kubernetes.io"), so every way of
# splitting the path is tried. Emits the claim's scalar values as strings; an
# array claim emits one string per scalar element.
JQ_LIB='
def lookup($parts):
  if ($parts | length) == 0 then .
  elif type != "object" then empty
  else
    range(1; ($parts | length) + 1) as $n
    | ($parts[:$n] | join(".")) as $key
    | if has($key) then .[$key] | lookup($parts[$n:]) else empty end
  end;
def scalars_as_strings:
  if type == "array" then .[] | select(type != "object" and type != "array") | tostring
  elif type == "object" or type == "null" then empty
  else tostring end;
def claim_values($path): [lookup($path | split(".")) | scalars_as_strings] | unique;
def rule_ok($claims): . as $r | ($claims | claim_values($r.claim_path)) | index($r.value) != null;
'

decode_part() {
  # base64url without padding to JSON, through jq so no base64 binary is needed.
  jq -cR 'gsub("-"; "+") | gsub("_"; "/") | @base64d | fromjson' 2>/dev/null <<<"$1"
}

emit() { jq -n "$@"; exit 0; }

read_token() {
  local raw
  [ -t 0 ] && fail_usage "pipe the token on stdin"
  raw=$(tr -d ' \r\n\t' || true)
  [ -n "${raw}" ] || fail_usage "empty token on stdin"
  TOKEN_HEADER="" TOKEN_PAYLOAD=""
  local dots=${raw//[^.]/}
  if [ "${#dots}" -eq 2 ]; then
    TOKEN_HEADER=$(decode_part "${raw%%.*}" || true)
    local rest=${raw#*.}
    TOKEN_PAYLOAD=$(decode_part "${rest%%.*}" || true)
  fi
  unset raw rest
}

api_get() {
  # Credentials go to curl in a config on stdin, so they stay out of the
  # process list. Backslash and double quote are escaped for curl's config
  # syntax. -q comes first so a personal .curlrc cannot add options, such as
  # a request method or a body, to these read-only calls.
  local userpass="${HARBOR_USER}:${HARBOR_PASS}"
  userpass=${userpass//\\/\\\\}
  userpass=${userpass//\"/\\\"}
  printf 'user = "%s"\n' "${userpass}" \
    | curl -q -sS -K - -H 'Accept: application/json' "${HARBOR_URL%/}/api/v2.0$1"
}

# Puts the JSON array Harbor answered with into API_RESULT. On anything else
# it keeps Harbor's own error message in API_ERROR and fails. Results travel
# in variables, not on stdout, so the caller must not run this in $( ).
API_RESULT=""
API_ERROR=""
get_json_array() {
  API_RESULT="" API_ERROR=""
  if ! API_RESULT=$(api_get "$1" 2>/dev/null); then
    # The same read-only call once more, for curl's own reason (a TLS or
    # connection error). It names the host, never the credentials.
    API_ERROR=$(api_get "$1" 2>&1 >/dev/null | tail -n 1 || true)
    API_ERROR=${API_ERROR:-"no answer from ${HARBOR_URL}"}
    return 1
  fi
  if jq -e 'type == "array"' >/dev/null 2>&1 <<<"${API_RESULT}"; then
    return 0
  fi
  API_ERROR=$(jq -r '.errors[0].message // empty' 2>/dev/null <<<"${API_RESULT}" || true)
  API_ERROR=${API_ERROR:-"unexpected answer"}
  return 1
}

api_error() { # api_error REQUEST TOKEN_JSON
  emit --arg r "$1" --arg d "${API_ERROR}" --argjson t "$2" \
    '{status: "api_error", request: $r, detail: $d, token: $t}'
}

cmd_decode() {
  read_token
  if [ -z "${TOKEN_HEADER}" ] || [ -z "${TOKEN_PAYLOAD}" ]; then
    emit '{status: "token_malformed"}'
  fi
  emit --argjson h "${TOKEN_HEADER}" --argjson p "${TOKEN_PAYLOAD}" \
    '{status: "decoded", header: $h, payload: $p}'
}

cmd_diagnose() {
  need curl
  local v
  for v in HARBOR_URL HARBOR_USER HARBOR_PASS; do
    [ -n "${!v:-}" ] || fail_usage "${v} is not set"
  done
  read_token
  if [ -z "${TOKEN_HEADER}" ] || [ -z "${TOKEN_PAYLOAD}" ]; then
    emit '{status: "token_malformed", detail: "not a three-part JWT with JSON header and payload"}'
  fi

  # Harbor requires a kid in the header and a numeric exp claim.
  if ! jq -e '.kid | type == "string" and length > 0' >/dev/null 2>&1 <<<"${TOKEN_HEADER}"; then
    emit '{status: "token_malformed", detail: "the header has no kid"}'
  fi
  if ! jq -e '.exp | type == "number"' >/dev/null 2>&1 <<<"${TOKEN_PAYLOAD}"; then
    emit '{status: "token_malformed", detail: "exp is missing or not a number"}'
  fi

  local token
  token=$(jq -c --argjson now "$(date +%s)" '{
      iss, sub,
      aud: (.aud | if type == "array" then . elif . == null then [] else [.] end),
      exp,
      expired: (.exp + 60 < $now)
    }' <<<"${TOKEN_PAYLOAD}")

  if [ "$(jq -r .expired <<<"${token}")" = "true" ]; then
    emit --argjson t "${token}" '{status: "token_expired", token: $t}'
  fi

  local issuers project_issuers="[]"
  get_json_array '/trusted-issuers?page_size=100' \
    || api_error "GET /trusted-issuers" "${token}"
  issuers=${API_RESULT}
  if [ -n "${HARBOR_PROJECT_ID:-}" ]; then
    case "${HARBOR_PROJECT_ID}" in *[!0-9]*) fail_usage "HARBOR_PROJECT_ID must be a number" ;; esac
    get_json_array \
      "/trusted-issuers?q=Level%3Dproject,ProjectID%3D${HARBOR_PROJECT_ID}&page_size=100" \
      || api_error "GET /trusted-issuers for project ${HARBOR_PROJECT_ID}" "${token}"
    project_issuers=${API_RESULT}
  fi

  local issuer
  issuer=$(jq -c --argjson t "${token}" --argjson p "${project_issuers}" '
      [(. + $p)[] | select(.issuer == $t.iss)
        | select(.audience as $a | $t.aud | index($a) != null)] | first // empty
      | {id, name, issuer, audience, project_id}' <<<"${issuers}")
  if [ -z "${issuer}" ]; then
    emit --argjson t "${token}" --argjson all "${issuers}" --argjson p "${project_issuers}" '{
      status: "no_trusted_issuer", token: $t,
      same_issuer_other_audience:
        [($all + $p)[] | select(.issuer == $t.iss) | {id, name, audience}],
      hint: "iss and aud are compared exactly, trailing slash, scheme and port included"}'
  fi

  local iid rules
  iid=$(jq -r .id <<<"${issuer}")
  get_json_array "/trusted-issuers/${iid}/claims" \
    || api_error "GET /trusted-issuers/${iid}/claims" "${token}"
  rules=${API_RESULT}

  local verdict
  verdict=$(jq -c --argjson claims "${TOKEN_PAYLOAD}" "${JQ_LIB}"'
      map(. + {robot_id: (.robot_id // 0)}) as $rules
      | [$rules[] | select(.robot_id == 0)
          | select(rule_ok($claims) | not) | {claim_path, value}] as $issuer_failed
      | [$rules[] | select(.robot_id != 0)] | group_by(.robot_id)
      | map({
          robot_id: .[0].robot_id,
          rules: length,
          failed: [.[] | . as $r | select(rule_ok($claims) | not)
            | {claim_path, expected: .value, token_has: ($claims | claim_values($r.claim_path))}]
        }) as $robots
      | {
          issuer_failed: $issuer_failed,
          matched: ([$robots[] | select(.failed | length == 0)]
                    | sort_by([-.rules, .robot_id]) | map(.robot_id)),
          not_matched: [$robots[] | select(.failed | length > 0) | {robot_id, failed}]
        }' <<<"${rules}")

  if [ "$(jq '.issuer_failed | length' <<<"${verdict}")" -gt 0 ]; then
    emit --argjson t "${token}" --argjson i "${issuer}" --argjson v "${verdict}" '{
      status: "issuer_rule_mismatch", token: $t, trusted_issuer: $i,
      failed_issuer_rules: $v.issuer_failed,
      hint: "issuer claim rules (robot_id 0) must match every token of this issuer"}'
  fi

  local rid
  rid=$(jq -r '.matched[0] // empty' <<<"${verdict}")
  if [ -z "${rid}" ]; then
    emit --argjson t "${token}" --argjson i "${issuer}" --argjson v "${verdict}" '{
      status: "no_robot_match", token: $t, trusted_issuer: $i,
      robots: $v.not_matched,
      hint: "a robot matches only when all of its rules equal the token claims exactly"}'
  fi

  # The robot may not be readable by this user; the match stands either way.
  local robot
  robot=$(api_get "/robots/${rid}" 2>/dev/null \
    | jq -ce 'select(type == "object" and has("name")) | {id, name, level, disable, expires_at}' 2>/dev/null) \
    || robot=$(jq -n --argjson id "${rid}" '{id: $id}')

  emit --argjson t "${token}" --argjson i "${issuer}" --argjson v "${verdict}" --argjson r "${robot}" '{
    status: "robot_match", token: $t, trusted_issuer: $i, robot: $r,
    other_matching_robots: $v.matched[1:],
    not_checked: ["signature", "robot permissions", "robot expiry"]}'
}

need jq
case "${1:-}" in
  decode)   cmd_decode ;;
  diagnose) cmd_diagnose ;;
  -h|--help|help) usage; exit 0 ;;
  *) usage >&2; exit 2 ;;
esac
