#!/usr/bin/env bash
# preflight.sh - check a values file against the 8gcr Harbor chart before
# helm install or helm upgrade. Read-only: it pulls the chart into a temporary
# directory, renders and lints it, and with a cluster it only runs kubectl get.
#
# Inputs (flags, see --help). No environment variables are read. No credential
# is read: Secrets are checked for existence only, never for content.
#
# Requires: helm, jq. Also kubectl unless --offline is given.
#
# Output: one JSON object on stdout, diagnostics on stderr.
#   status  ok      every check passed or was skipped
#           failed  at least one check failed, see checks[]
#           error   bad usage or a missing tool, see message
#   checks[].status is pass, fail or skip. checks[].detail holds the reason.
#   helm prints the offending value for schema pattern and enum errors, so
#   detail can contain text from the values file. Do not put passwords in the
#   values file: reference Secrets.
#
# Exit code: 0 for ok, 1 for failed, 2 for error.
set -euo pipefail

CHART="oci://8gears.container-registry.com/8gcr/charts/harbor"
VERSION=""
VALUES=""
RELEASE="harbor"
NAMESPACE="harbor"
CONTEXT=""
OFFLINE=0
KUBE_VERSION=""
SECRETS=()

usage() {
  cat <<'EOF'
Usage: preflight.sh --values FILE [options]

Checks a values file against the 8gcr Harbor Helm chart. Changes nothing.

  --values FILE      values file to check (required)
  --version VERSION  chart version (default: newest published)
  --chart REF        chart reference or local chart directory
                     (default: oci://8gears.container-registry.com/8gcr/charts/harbor)
  --release NAME     release name used for rendering (default: harbor)
  --namespace NS     target namespace (default: harbor)
  --secret NAME      Secret that must exist in the namespace, repeatable
  --context CTX      kubeconfig context (default: the current context)
  --offline          skip every check that needs a cluster
  --kube-version V   Kubernetes version to render for when --offline is given
                     (default: helm's built-in version, which may differ from
                     the target cluster)
  -h, --help         show this help

Prints one JSON object. Exit 0 ok, 1 a check failed, 2 usage or tool error.
EOF
}

die() {
  echo "preflight: $1" >&2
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
    --values) need_arg "$@"; VALUES="$2"; shift 2 ;;
    --version) need_arg "$@"; VERSION="$2"; shift 2 ;;
    --chart) need_arg "$@"; CHART="$2"; shift 2 ;;
    --release) need_arg "$@"; RELEASE="$2"; shift 2 ;;
    --namespace) need_arg "$@"; NAMESPACE="$2"; shift 2 ;;
    --secret) need_arg "$@"; SECRETS+=("$2"); shift 2 ;;
    --context) need_arg "$@"; CONTEXT="$2"; shift 2 ;;
    --offline) OFFLINE=1; shift ;;
    --kube-version) need_arg "$@"; KUBE_VERSION="${2#v}"; shift 2 ;;
    -h | --help) usage; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
done

command -v jq >/dev/null 2>&1 || die "jq is required"
command -v helm >/dev/null 2>&1 || die "helm is required"
[ -n "$VALUES" ] || die "--values is required"
[ -r "$VALUES" ] || die "values file not readable: $VALUES"
if [ "$OFFLINE" -eq 0 ]; then
  command -v kubectl >/dev/null 2>&1 || die "kubectl is required unless --offline is given"
fi

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

CHECKS="[]"
FAILED=0

add_check() { # name status detail
  CHECKS="$(jq -c --arg n "$1" --arg s "$2" --arg d "$3" \
    '. + [{name: $n, status: $s, detail: $d}]' <<<"$CHECKS")"
  if [ "$2" = "fail" ]; then FAILED=1; fi
  echo "preflight: $1: $2${3:+ ($3)}" >&2
}

last_lines() { # file
  grep -v '^[[:space:]]*$' "$1" | tail -n 6 | tr '\n' ' ' | sed 's/[[:space:]]\{1,\}/ /g; s/ $//'
}

chart_field() { # key
  sed -n "s/^$1:[[:space:]]*//p" "$CHART_DIR/Chart.yaml" | head -n 1 | tr -d "\"'"
}

kctl() {
  if [ -n "$CONTEXT" ]; then
    kubectl --context "$CONTEXT" "$@"
  else
    kubectl "$@"
  fi
}

# 1. Chart
CHART_DIR=""
if [ -d "$CHART" ]; then
  CHART_DIR="$CHART"
  add_check "chart" "pass" "local directory"
else
  pull_args=(pull "$CHART" --untar --untardir "$WORK/chart")
  if [ -n "$VERSION" ]; then pull_args+=(--version "$VERSION"); fi
  if helm "${pull_args[@]}" >"$WORK/pull.out" 2>&1; then
    CHART_DIR="$(find "$WORK/chart" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
    add_check "chart" "pass" "pulled"
  else
    add_check "chart" "fail" "$(last_lines "$WORK/pull.out")"
  fi
fi

CHART_VERSION=""
APP_VERSION=""
KUBE_CONSTRAINT=""
if [ -n "$CHART_DIR" ] && [ -r "$CHART_DIR/Chart.yaml" ]; then
  CHART_VERSION="$(chart_field version)"
  APP_VERSION="$(chart_field appVersion)"
  KUBE_CONSTRAINT="$(chart_field kubeVersion)"
fi

# 2. Cluster
USED_CONTEXT=""
SERVER_VERSION=""
if [ "$OFFLINE" -eq 1 ]; then
  add_check "cluster" "skip" "offline"
else
  USED_CONTEXT="$CONTEXT"
  if [ -z "$USED_CONTEXT" ]; then
    USED_CONTEXT="$(kubectl config current-context 2>/dev/null || true)"
  fi
  if kctl version -o json >"$WORK/kver.json" 2>"$WORK/kver.err"; then
    SERVER_VERSION="$(jq -r '.serverVersion.gitVersion // empty' "$WORK/kver.json")"
  fi
  if [ -n "$SERVER_VERSION" ]; then
    add_check "cluster" "pass" "context $USED_CONTEXT, server $SERVER_VERSION"
  else
    add_check "cluster" "fail" "cannot reach the cluster with context $USED_CONTEXT"
  fi

  if [ -n "$SERVER_VERSION" ]; then
    if kctl get namespace "$NAMESPACE" -o name >/dev/null 2>"$WORK/ns.err"; then
      add_check "namespace" "pass" "$NAMESPACE exists"
      if [ "${#SECRETS[@]}" -gt 0 ]; then
        for s in "${SECRETS[@]}"; do
          if kctl -n "$NAMESPACE" get secret "$s" -o name >/dev/null 2>&1; then
            add_check "secret $s" "pass" "exists"
          else
            add_check "secret $s" "fail" "not found in namespace $NAMESPACE"
          fi
        done
      fi
    elif grep -qi 'notfound\|not found' "$WORK/ns.err"; then
      add_check "namespace" "skip" "$NAMESPACE does not exist yet, secrets not checked"
    else
      add_check "namespace" "fail" "cannot read namespace $NAMESPACE: $(last_lines "$WORK/ns.err")"
    fi
  fi
fi

# 3. Render against the schema, 4. lint
if [ -n "$CHART_DIR" ]; then
  tpl_args=(template "$RELEASE" "$CHART_DIR" --namespace "$NAMESPACE" -f "$VALUES")
  if [ -n "$SERVER_VERSION" ]; then
    tpl_args+=(--kube-version "${SERVER_VERSION#v}")
  elif [ -n "$KUBE_VERSION" ]; then
    tpl_args+=(--kube-version "$KUBE_VERSION")
  fi
  if helm "${tpl_args[@]}" >"$WORK/render.yaml" 2>"$WORK/render.err"; then
    objects="$(grep -c '^kind:' "$WORK/render.yaml" || true)"
    add_check "render" "pass" "$objects objects"
  else
    add_check "render" "fail" "$(last_lines "$WORK/render.err")"
  fi

  if helm lint "$CHART_DIR" --namespace "$NAMESPACE" -f "$VALUES" >"$WORK/lint.out" 2>&1; then
    add_check "lint" "pass" "$(grep -v '^[[:space:]]*$' "$WORK/lint.out" | tail -n 1)"
  else
    add_check "lint" "fail" "$(last_lines "$WORK/lint.out")"
  fi
else
  add_check "render" "skip" "no chart"
  add_check "lint" "skip" "no chart"
fi

STATUS="ok"
if [ "$FAILED" -eq 1 ]; then STATUS="failed"; fi

jq -n \
  --arg status "$STATUS" \
  --arg chart "$CHART" \
  --arg version "$CHART_VERSION" \
  --arg app "$APP_VERSION" \
  --arg kube "$KUBE_CONSTRAINT" \
  --arg context "$USED_CONTEXT" \
  --arg server "$SERVER_VERSION" \
  --arg release "$RELEASE" \
  --arg namespace "$NAMESPACE" \
  --argjson checks "$CHECKS" \
  '{status: $status,
    chart: {ref: $chart, version: $version, appVersion: $app, kubeVersion: $kube},
    cluster: {context: $context, serverVersion: $server},
    release: $release, namespace: $namespace, checks: $checks}'

[ "$FAILED" -eq 0 ]
