#!/usr/bin/env bash
# verify-install.sh - check a Harbor release installed with the 8gcr Helm
# chart. Read-only: kubectl rollout status and two anonymous GET requests.
#
# Inputs (flags, see --help). No environment variables are read and no
# credential is used.
#
# Requires: jq. kubectl for the rollout check, curl for the URL check.
#
# Output: one JSON object on stdout, diagnostics on stderr.
#   status  ok      every check passed or was skipped
#           failed  at least one check failed, see checks[]
#           error   bad usage or a missing tool, see message
#   checks[].status is pass, fail or skip.
#
# Exit code: 0 for ok, 1 for failed, 2 for error.
#
# A pass does not prove login, push or pull. See the skill's Verify section.
set -euo pipefail

RELEASE=""
NAMESPACE="harbor"
CONTEXT=""
URL=""
TIMEOUT="300s"
INSECURE=0
SKIP_ROLLOUT=0

usage() {
  cat <<'EOF'
Usage: verify-install.sh --release NAME [options]

Checks a Harbor release from the 8gcr Helm chart. Changes nothing.

  --release NAME    Helm release name (required unless --skip-rollout)
  --namespace NS    namespace of the release (default: harbor)
  --context CTX     kubeconfig context (default: the current context)
  --url URL         externalURL of Harbor; adds the /api/v2.0/health and
                    /api/v2.0/systeminfo checks
  --timeout DUR     rollout timeout per workload (default: 300s)
  --insecure        skip TLS verification for --url (test clusters only)
  --skip-rollout    only run the URL checks
  -h, --help        show this help

Prints one JSON object. Exit 0 ok, 1 a check failed, 2 usage or tool error.
EOF
}

die() {
  echo "verify-install: $1" >&2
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
    --release) need_arg "$@"; RELEASE="$2"; shift 2 ;;
    --namespace) need_arg "$@"; NAMESPACE="$2"; shift 2 ;;
    --context) need_arg "$@"; CONTEXT="$2"; shift 2 ;;
    --url) need_arg "$@"; URL="${2%/}"; shift 2 ;;
    --timeout) need_arg "$@"; TIMEOUT="$2"; shift 2 ;;
    --insecure) INSECURE=1; shift ;;
    --skip-rollout) SKIP_ROLLOUT=1; shift ;;
    -h | --help) usage; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
done

command -v jq >/dev/null 2>&1 || die "jq is required"
if [ "$SKIP_ROLLOUT" -eq 0 ]; then
  [ -n "$RELEASE" ] || die "--release is required"
  command -v kubectl >/dev/null 2>&1 || die "kubectl is required for the rollout check"
fi
if [ -n "$URL" ]; then
  command -v curl >/dev/null 2>&1 || die "curl is required for --url"
fi
if [ "$SKIP_ROLLOUT" -eq 1 ] && [ -z "$URL" ]; then
  die "nothing to check: give --url or drop --skip-rollout"
fi

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

CHECKS="[]"
FAILED=0

add_check() { # name status detail
  CHECKS="$(jq -c --arg n "$1" --arg s "$2" --arg d "$3" \
    '. + [{name: $n, status: $s, detail: $d}]' <<<"$CHECKS")"
  if [ "$2" = "fail" ]; then FAILED=1; fi
  echo "verify-install: $1: $2${3:+ ($3)}" >&2
}

kctl() {
  if [ -n "$CONTEXT" ]; then
    kubectl --context "$CONTEXT" "$@"
  else
    kubectl "$@"
  fi
}

fetch() { # path outfile
  local args=(-sS --max-time 20 -o "$2" -w '%{http_code}')
  if [ "$INSECURE" -eq 1 ]; then args+=(-k); fi
  # -q first: ignore a user's .curlrc, which could add credentials or a method
  curl -q "${args[@]}" "$URL$1" 2>"$WORK/curl.err" || true
}

# 1. Rollout
USED_CONTEXT=""
if [ "$SKIP_ROLLOUT" -eq 1 ]; then
  add_check "rollout" "skip" "skipped by flag"
else
  USED_CONTEXT="$CONTEXT"
  if [ -z "$USED_CONTEXT" ]; then
    USED_CONTEXT="$(kubectl config current-context 2>/dev/null || true)"
  fi
  if kctl -n "$NAMESPACE" get deployments,statefulsets \
    -l "app.kubernetes.io/instance=$RELEASE" -o name >"$WORK/workloads" 2>"$WORK/get.err"; then
    if [ ! -s "$WORK/workloads" ]; then
      add_check "rollout" "fail" "no workloads with app.kubernetes.io/instance=$RELEASE in namespace $NAMESPACE"
    else
      while IFS= read -r w; do
        [ -n "$w" ] || continue
        if kctl -n "$NAMESPACE" rollout status "$w" --timeout "$TIMEOUT" >"$WORK/rollout.out" 2>&1; then
          add_check "rollout $w" "pass" "rolled out"
        else
          add_check "rollout $w" "fail" "$(tail -n 2 "$WORK/rollout.out" | tr '\n' ' ')"
        fi
      done <"$WORK/workloads"
    fi
  else
    add_check "rollout" "fail" "$(tail -n 2 "$WORK/get.err" | tr '\n' ' ')"
  fi
fi

# 2. API
HEALTH=""
AUTH_MODE=""
if [ -z "$URL" ]; then
  add_check "health" "skip" "no --url"
  add_check "systeminfo" "skip" "no --url"
else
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

  code="$(fetch /api/v2.0/systeminfo "$WORK/sysinfo.json")"
  if [ "$code" = "200" ] && jq -e . "$WORK/sysinfo.json" >/dev/null 2>&1; then
    AUTH_MODE="$(jq -r '.auth_mode // empty' "$WORK/sysinfo.json")"
    add_check "systeminfo" "pass" "auth_mode ${AUTH_MODE:-unknown}"
  else
    add_check "systeminfo" "fail" "HTTP $code from $URL/api/v2.0/systeminfo"
  fi
fi

STATUS="ok"
if [ "$FAILED" -eq 1 ]; then STATUS="failed"; fi

jq -n \
  --arg status "$STATUS" \
  --arg release "$RELEASE" \
  --arg namespace "$NAMESPACE" \
  --arg context "$USED_CONTEXT" \
  --arg url "$URL" \
  --arg health "$HEALTH" \
  --arg auth "$AUTH_MODE" \
  --argjson checks "$CHECKS" \
  '{status: $status, release: $release, namespace: $namespace, context: $context,
    url: $url, health: $health, authMode: $auth, checks: $checks}'

[ "$FAILED" -eq 0 ]
