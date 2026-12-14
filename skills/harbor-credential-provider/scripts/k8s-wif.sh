#!/usr/bin/env bash
#
# Read what a cluster offers for secretless pulls from Harbor with
# harbor-credential-provider. It runs kubectl get and version, and sends
# SubjectAccessReview requests, which the API server answers without storing
# anything. It changes nothing on the cluster and never talks to Harbor.
#
# Usage:
#   k8s-wif.sh check         version, issuer, node audience RBAC, install state
#   k8s-wif.sh issuer        the cluster's issuer, jwks_uri and public JWKS
#   k8s-wif.sh issuer-body   a manual-mode trusted issuer body for Harbor
#   k8s-wif.sh --help
#
# Environment:
#   AUDIENCE         the audience agreed with Harbor; required for issuer-body,
#                    optional for check (the RBAC test is skipped without it)
#   ISSUER_NAME      name of the trusted issuer; required for issuer-body
#   NAMESPACE        namespace of the chart release (default kube-system)
#   KUBE_CONTEXT     kubectl context (default: the current one)
#
# Requires: bash, kubectl, jq.
#
# Output: one JSON object on stdout, diagnostics on stderr.
# Exit status: 0 when a JSON result was printed, 2 on a usage error.
#
# status values of check:
#   kubectl_error        the API server did not answer; detail has the reason
#   unsupported_version  Kubernetes is older than 1.34, the chart will not install
#   not_installed        no harbor-credential-provider DaemonSet in NAMESPACE
#   no_pods_scheduled    a DaemonSet exists but selects no node (nodeSelector,
#                        affinity or tolerations exclude every node)
#   audience_denied      at least one node may not request AUDIENCE
#   audience_unknown     the access review could not be run (it needs permission
#                        to create subjectaccessreviews); nodes show "unknown"
#   rollout_incomplete   the DaemonSet has pods that are not Ready
#   ready                installed, rolled out, and every node may request AUDIENCE
#                        (or AUDIENCE was not given: see audience_checked)
# status values of issuer:
#   ok, kubectl_error
# issuer-body prints the request body alone, or a kubectl_error object.
#
# Not checked: whether the live kubelet runs with the credential provider
# flags, and anything on the Harbor side. "ready" does not prove a pull works.

# jq programs are single-quoted on purpose; their $names are jq variables.
# shellcheck disable=SC2016

set -euo pipefail

usage() { awk 'NR > 1 && /^#/ { sub(/^# ?/, ""); print; next } NR > 1 { exit }' "$0"; }

fail_usage() { echo "k8s-wif.sh: $1" >&2; echo "Run k8s-wif.sh --help" >&2; exit 2; }

need() { command -v "$1" >/dev/null 2>&1 || fail_usage "need $1 on PATH"; }

NAMESPACE="${NAMESPACE:-kube-system}"
MIN_MINOR=34
SELECTOR="app.kubernetes.io/name=harbor-credential-provider"

kc() {
  if [ -n "${KUBE_CONTEXT:-}" ]; then
    kubectl --context "${KUBE_CONTEXT}" "$@"
  else
    kubectl "$@"
  fi
}

emit() { jq -n "$@"; exit 0; }

kubectl_error() { # kubectl_error WHAT DETAIL
  emit --arg w "$1" --arg d "$2" '{status: "kubectl_error", request: $w, detail: $d}'
}

# Runs kubectl and leaves stdout in KC_OUT. Results travel in a variable so
# the caller can report from this shell. On failure the same read-only call
# runs once more to collect the reason from stderr.
KC_OUT=""
kc_json() { # kc_json WHAT ARGS...
  local what=$1 err; shift
  if ! KC_OUT=$(kc "$@" 2>/dev/null); then
    err=$(kc "$@" 2>&1 >/dev/null | tail -n 1 || true)
    kubectl_error "${what}" "${err:-kubectl failed}"
  fi
  jq -e . >/dev/null 2>&1 <<<"${KC_OUT}" || kubectl_error "${what}" "answer is not JSON"
}

read_issuer() {
  kc_json "get --raw /.well-known/openid-configuration" get --raw /.well-known/openid-configuration
  DISCOVERY=${KC_OUT}
  ISSUER=$(jq -r '.issuer // empty' <<<"${DISCOVERY}")
  JWKS_URI=$(jq -r '.jwks_uri // empty' <<<"${DISCOVERY}")
  [ -n "${ISSUER}" ] || kubectl_error "discovery document" "no issuer in the document"
}

read_jwks() {
  # Every API server serves its own signing keys at /openid/v1/jwks. The
  # jwks_uri in the discovery document can name another host (a public issuer
  # URL on EKS, for example), which kubectl cannot fetch, so the fixed path is
  # used and jwks_uri is only reported.
  local jwks_path="/openid/v1/jwks"
  kc_json "get --raw ${jwks_path}" get --raw "${jwks_path}"
  JWKS=${KC_OUT}
  jq -e '.keys | type == "array" and length > 0' >/dev/null 2>&1 <<<"${JWKS}" \
    || kubectl_error "JWKS" "no keys in the document"
  # A JWKS endpoint publishes public keys only. Refuse to pass on anything else.
  if jq -e '[.keys[] | has("d") or has("p") or has("q") or has("k")] | any' >/dev/null <<<"${JWKS}"; then
    kubectl_error "JWKS" "the document carries private key members; not printing it"
  fi
}

cmd_issuer() {
  read_issuer
  read_jwks
  emit --arg i "${ISSUER}" --arg u "${JWKS_URI}" --argjson k "${JWKS}" \
    '{status: "ok", issuer: $i, jwks_uri: $u, jwks: $k}'
}

cmd_issuer_body() {
  [ -n "${AUDIENCE:-}" ] || fail_usage "AUDIENCE is not set"
  [ -n "${ISSUER_NAME:-}" ] || fail_usage "ISSUER_NAME is not set"
  read_issuer
  read_jwks
  emit --arg n "${ISSUER_NAME}" --arg i "${ISSUER}" --arg a "${AUDIENCE}" --argjson k "${JWKS}" \
    '{name: $n, issuer: $i, offline_validation: true, jwks_keys: $k, audience: $a}'
}

cmd_check() {
  kc_json "version" version -o json
  local version minor
  version=$(jq -c '.serverVersion | {git: .gitVersion, major, minor}' <<<"${KC_OUT}")
  minor=$(jq -r '.minor | tostring | gsub("[^0-9].*$"; "")' <<<"${version}")
  local major
  major=$(jq -r '.major | tostring' <<<"${version}")
  local version_ok=false
  if [ "${major}" -gt 1 ] 2>/dev/null || { [ "${major}" = "1" ] && [ "${minor:-0}" -ge "${MIN_MINOR}" ]; }; then
    version_ok=true
  fi

  read_issuer

  kc_json "get nodes" get nodes -o json
  local node_names
  node_names=$(jq -r '.items[].metadata.name' <<<"${KC_OUT}")

  local nodes="[]" audience_checked=false name answer review
  if [ -n "${AUDIENCE:-}" ]; then
    audience_checked=true
    while IFS= read -r name; do
      [ -n "${name}" ] || continue
      # The kubelet's token request is authorized as the node, so ask as the
      # node. `kubectl auth can-i` reads an audience that contains "/" as
      # TYPE/NAME and answers "no" for it, so the review is sent directly.
      review=$(jq -n --arg a "${AUDIENCE}" --arg u "system:node:${name}" '{
          apiVersion: "authorization.k8s.io/v1", kind: "SubjectAccessReview",
          spec: {user: $u, groups: ["system:nodes", "system:authenticated"],
            resourceAttributes: {verb: "request-serviceaccounts-token-audience",
              group: "", resource: $a}}}')
      answer=$(kc create -f - -o json 2>/dev/null <<<"${review}" \
        | jq -r 'if .status.allowed == true then "yes"
                 elif .status.allowed == false then "no" else "unknown" end' 2>/dev/null || true)
      nodes=$(jq -c --arg n "${name}" --arg a "${answer:-unknown}" \
        '. + [{name: $n, may_request_audience: $a}]' <<<"${nodes}")
    done <<<"${node_names}"
  else
    nodes=$(jq -cRs 'split("\n") | map(select(length > 0) | {name: .})' <<<"${node_names}")
  fi

  kc_json "get daemonset" get daemonset -n "${NAMESPACE}" -l "${SELECTOR}" -o json
  local ds
  ds=$(jq -c '[.items[] | {
      name: .metadata.name,
      desired: (.status.desiredNumberScheduled // 0),
      ready: (.status.numberReady // 0),
      updated: (.status.updatedNumberScheduled // 0)}]' <<<"${KC_OUT}")

  local status=ready
  if [ "${version_ok}" != "true" ]; then
    status=unsupported_version
  elif [ "$(jq 'length' <<<"${ds}")" -eq 0 ]; then
    status=not_installed
  elif jq -e '[.[] | .desired == 0] | any' >/dev/null <<<"${ds}"; then
    status=no_pods_scheduled
  elif jq -e '[.[] | .may_request_audience == "no"] | any' >/dev/null <<<"${nodes}"; then
    status=audience_denied
  elif jq -e '[.[] | .may_request_audience == "unknown"] | any' >/dev/null <<<"${nodes}"; then
    status=audience_unknown
  elif jq -e '[.[] | .ready < .desired or .updated < .desired] | any' >/dev/null <<<"${ds}"; then
    status=rollout_incomplete
  fi

  emit --arg s "${status}" --argjson v "${version}" --argjson vok "${version_ok}" \
    --arg i "${ISSUER}" --arg u "${JWKS_URI}" --arg ns "${NAMESPACE}" \
    --arg a "${AUDIENCE:-}" --argjson ac "${audience_checked}" \
    --argjson n "${nodes}" --argjson d "${ds}" '{
      status: $s,
      kubernetes: ($v + {supported: $vok}),
      issuer: $i, jwks_uri: $u,
      audience: (if $ac then $a else null end), audience_checked: $ac,
      nodes: $n,
      namespace: $ns, daemonsets: $d,
      not_checked: ["live kubelet flags", "Harbor trusted issuer and claim rules"]}'
}

case "${1:-}" in
  -h|--help|help) usage; exit 0 ;;
  check|issuer|issuer-body) ;;
  *) usage >&2; exit 2 ;;
esac

need kubectl
need jq

case "$1" in
  check)       cmd_check ;;
  issuer)      cmd_issuer ;;
  issuer-body) cmd_issuer_body ;;
esac
