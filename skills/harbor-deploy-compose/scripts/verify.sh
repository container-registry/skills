#!/usr/bin/env bash
# verify.sh - check a Harbor instance started from the 8gcr compose file.
# Without --push-test it only reads: compose ps and two anonymous GET requests.
# With --push-test it logs in, pushes one image to <project>/skl-verify, pulls
# it back and logs out. That writes a repository into the registry, and the
# logout removes any stored login for that registry from the container CLI.
#
# Inputs: flags (see --help) and, only for --push-test, two environment
# variables:
#   HARBOR_USERNAME  login name (default: admin)
#   HARBOR_PASSWORD  password, passed to the login on stdin, never printed and
#                    never placed on a command line
#
# Requires: jq, curl. A compose provider for --dir. A container CLI (docker or
# podman) for --push-test.
#
# Output: one JSON object on stdout, diagnostics on stderr.
#   status  ok      every check passed or was skipped
#           failed  at least one check failed, see checks[]
#           error   bad usage or a missing tool, see message
#   checks[].status is pass, fail or skip.
#
# Exit code: 0 for ok, 1 for failed, 2 for error.
set -euo pipefail
set +x

URL=""
DIR=""
ENV_FILE=""
COMPOSE_CMD="docker compose"
CLI="docker"
INSECURE=0
PUSH_TEST=0
REGISTRY=""
PROJECT="library"
SOURCE_IMAGE=""

usage() {
  cat <<'EOF'
Usage: verify.sh --url URL [options]

Checks a Harbor instance started from the 8gcr compose file.

  --url URL            EXT_ENDPOINT of Harbor, for example https://registry.example.com
  --dir DIR            deploy/compose directory; adds the "compose ps" check
  --env-file FILE      env file to pass to compose (default: compose picks .env)
  --compose-cmd CMD    compose command (default: "docker compose"),
                       for example "podman compose"
  --insecure           skip TLS verification (self-signed test certificates).
                       For the push test this only reaches podman. Docker
                       needs the registry in the daemon's insecure-registries
                       or its CA trusted on the host; this script cannot set
                       that.

Push test, off by default because it writes to the registry:
  --push-test          log in, push SOURCE to PROJECT/skl-verify, pull it back,
                       then log out of the registry. The logout also drops a
                       login to that registry that existed before the test.
  --image SOURCE       local image to push (required with --push-test)
  --registry HOST      registry host and port (default: taken from --url;
                       without TLS give the port, for example localhost:80)
  --project NAME       target project (default: library)
  --cli NAME           container CLI, docker or podman (default: docker)
  Reads HARBOR_PASSWORD (required) and HARBOR_USERNAME (default admin) from
  the environment.

  -h, --help           show this help

Prints one JSON object. Exit 0 ok, 1 a check failed, 2 usage or tool error.
EOF
}

die() {
  echo "verify: $1" >&2
  if command -v jq >/dev/null 2>&1; then
    jq -n --arg m "$1" '{status: "error", message: $m}'
  else
    printf '{"status":"error","message":"jq is required"}\n'
  fi
  exit 2
}

need_arg() {
  [ "$#" -ge 2 ] || die "$1 needs a value"
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --url) need_arg "$@"; URL="${2%/}"; shift 2 ;;
    --dir) need_arg "$@"; DIR="$2"; shift 2 ;;
    --env-file) need_arg "$@"; ENV_FILE="$2"; shift 2 ;;
    --compose-cmd) need_arg "$@"; COMPOSE_CMD="$2"; shift 2 ;;
    --insecure) INSECURE=1; shift ;;
    --push-test) PUSH_TEST=1; shift ;;
    --image) need_arg "$@"; SOURCE_IMAGE="$2"; shift 2 ;;
    --registry) need_arg "$@"; REGISTRY="$2"; shift 2 ;;
    --project) need_arg "$@"; PROJECT="$2"; shift 2 ;;
    --cli) need_arg "$@"; CLI="$2"; shift 2 ;;
    -h | --help) usage; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
done

command -v jq >/dev/null 2>&1 || die "jq is required"
command -v curl >/dev/null 2>&1 || die "curl is required"
[ -n "$URL" ] || die "--url is required"
if [ -n "$DIR" ]; then
  [ -f "$DIR/docker-compose.yaml" ] || die "no docker-compose.yaml in $DIR"
  DIR="$(cd "$DIR" && pwd)"
fi
if [ "$PUSH_TEST" -eq 1 ]; then
  [ -n "$SOURCE_IMAGE" ] || die "--push-test needs --image"
  [ -n "${HARBOR_PASSWORD:-}" ] || die "--push-test needs HARBOR_PASSWORD in the environment"
  command -v "$CLI" >/dev/null 2>&1 || die "$CLI is required for --push-test"
  if [ -z "$REGISTRY" ]; then
    REGISTRY="${URL#*://}"
    REGISTRY="${REGISTRY%%/*}"
  fi
fi

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

CHECKS="[]"
FAILED=0

add_check() { # name status detail
  CHECKS="$(jq -c --arg n "$1" --arg s "$2" --arg d "$3" \
    '. + [{name: $n, status: $s, detail: $d}]' <<<"$CHECKS")"
  if [ "$2" = "fail" ]; then FAILED=1; fi
  echo "verify: $1: $2${3:+ ($3)}" >&2
}

tail_of() { # file
  grep -v '^[[:space:]]*$' "$1" | tail -n 2 | tr '\n' ' ' | sed 's/[[:space:]]\{1,\}/ /g; s/ $//'
}

fetch() { # path outfile
  local args=(-sS --max-time 20 -o "$2" -w '%{http_code}')
  if [ "$INSECURE" -eq 1 ]; then args+=(-k); fi
  # -q first: ignore a user's .curlrc, which could add credentials or a method
  curl -q "${args[@]}" "$URL$1" 2>"$WORK/curl.err" || true
}

# 1. Containers
if [ -z "$DIR" ]; then
  add_check "compose ps" "skip" "no --dir"
else
  read -r -a compose <<<"$COMPOSE_CMD"
  ps_args=(-f "$DIR/docker-compose.yaml")
  if [ -n "$ENV_FILE" ]; then ps_args+=(--env-file "$ENV_FILE"); fi
  if (cd "$DIR" && "${compose[@]}" "${ps_args[@]}" ps) >"$WORK/ps.out" 2>"$WORK/ps.err"; then
    cat "$WORK/ps.out" >&2
    rows="$(grep -c . "$WORK/ps.out" || true)"
    if grep -qi 'unhealthy' "$WORK/ps.out"; then
      add_check "compose ps" "fail" "at least one container is unhealthy"
    elif [ "$rows" -le 1 ]; then
      add_check "compose ps" "fail" "no containers listed for this project"
    else
      add_check "compose ps" "pass" "$((rows - 1)) containers listed, none unhealthy"
    fi
  else
    add_check "compose ps" "fail" "$(tail_of "$WORK/ps.err")"
  fi
fi

# 2. API
HEALTH=""
code="$(fetch /api/v2.0/health "$WORK/health.json")"
if [ "$code" = "200" ] && jq -e . "$WORK/health.json" >/dev/null 2>&1; then
  HEALTH="$(jq -r '.status? // empty' "$WORK/health.json" 2>/dev/null || true)"
  unhealthy="$(jq -r '[.components[]? | select(.status != "healthy") | .name] | join(",")' "$WORK/health.json" 2>/dev/null || true)"
  if jq -e '(.status == "healthy") and (.components | type == "array") and (.components | length > 0) and
      all(.components[]; type == "object" and .status == "healthy" and (.name | type) == "string" and (.name | length) > 0)' \
      "$WORK/health.json" >/dev/null 2>&1; then
    add_check "health" "pass" "$(jq -r '[.components[].name] | join(",")' "$WORK/health.json")"
  elif [ "$HEALTH" = "healthy" ] && [ -z "$unhealthy" ]; then
    add_check "health" "fail" "response has no valid component list"
  else
    add_check "health" "fail" "status ${HEALTH:-unknown}, not healthy: ${unhealthy:-unknown}"
  fi
else
  add_check "health" "fail" "HTTP $code from $URL/api/v2.0/health $(tr '\n' ' ' <"$WORK/curl.err")"
fi

AUTH_MODE=""
code="$(fetch /api/v2.0/systeminfo "$WORK/sysinfo.json")"
if [ "$code" = "200" ] && jq -e . "$WORK/sysinfo.json" >/dev/null 2>&1; then
  AUTH_MODE="$(jq -r '.auth_mode // empty' "$WORK/sysinfo.json")"
  add_check "systeminfo" "pass" "auth_mode ${AUTH_MODE:-unknown}"
else
  add_check "systeminfo" "fail" "HTTP $code from $URL/api/v2.0/systeminfo"
fi

# 3. Push and pull, only on request
PUSHED=""
if [ "$PUSH_TEST" -eq 0 ]; then
  add_check "push test" "skip" "not requested"
else
  tls_flag=()
  cli_version="$("$CLI" --version 2>/dev/null || true)"
  if [ "$INSECURE" -eq 1 ]; then
    case "$cli_version" in
      *[Pp]odman*) tls_flag=(--tls-verify=false) ;;
      *) echo "verify: --insecure does not change $CLI; the daemon must already trust or allow $REGISTRY" >&2 ;;
    esac
  fi
  target="$REGISTRY/$PROJECT/skl-verify:$(date -u +%Y%m%d%H%M%S)"
  user="${HARBOR_USERNAME:-admin}"
  if printf '%s' "$HARBOR_PASSWORD" |
    "$CLI" login ${tls_flag[@]+"${tls_flag[@]}"} -u "$user" --password-stdin "$REGISTRY" >"$WORK/login.out" 2>&1; then
    add_check "login" "pass" "as $user on $REGISTRY"
    if "$CLI" tag "$SOURCE_IMAGE" "$target" >"$WORK/push.out" 2>&1 &&
      "$CLI" push ${tls_flag[@]+"${tls_flag[@]}"} "$target" >>"$WORK/push.out" 2>&1; then
      PUSHED="$target"
      add_check "push" "pass" "$target"
      if "$CLI" pull ${tls_flag[@]+"${tls_flag[@]}"} "$target" >"$WORK/pull.out" 2>&1; then
        add_check "pull" "pass" "$target"
      else
        add_check "pull" "fail" "$(tail_of "$WORK/pull.out")"
      fi
    else
      add_check "push" "fail" "$(tail_of "$WORK/push.out")"
    fi
    "$CLI" rmi "$target" >/dev/null 2>&1 || true
    "$CLI" logout "$REGISTRY" >/dev/null 2>&1 || true
  else
    add_check "login" "fail" "login as $user on $REGISTRY was rejected"
  fi
fi
unset HARBOR_PASSWORD

STATUS="ok"
if [ "$FAILED" -eq 1 ]; then STATUS="failed"; fi

jq -n \
  --arg status "$STATUS" \
  --arg url "$URL" \
  --arg health "$HEALTH" \
  --arg auth "$AUTH_MODE" \
  --arg pushed "$PUSHED" \
  --argjson checks "$CHECKS" \
  '{status: $status, url: $url, health: $health, authMode: $auth,
    pushed: $pushed, checks: $checks}'

[ "$FAILED" -eq 0 ]
