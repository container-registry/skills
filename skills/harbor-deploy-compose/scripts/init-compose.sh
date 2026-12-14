#!/usr/bin/env bash
# init-compose.sh - prepare a deploy/compose directory of the 8gcr repository
# for a first start: .env from .env.example, the token signing key and the
# secret key, generated with the commands from deploy/compose/README.md.
# It never overwrites an existing file and never starts or stops a container.
#
# Inputs (flags, see --help). No environment variables are read.
#
# Requires: openssl, jq.
#
# Secrets: generated values are written to files only. Nothing secret is
# printed on stdout or stderr. .env is created with mode 600.
#
# Output: one JSON object on stdout, diagnostics on stderr.
#   status  ready        the files exist and no required .env key is missing
#           needs_input  the files exist, todo[] lists what is still to set
#           error        bad usage, a missing tool or a failed step, see message
#   files.<name> is created, kept or invalid.
#
# Exit code: 0 for ready and needs_input, 2 for error.
set -euo pipefail

DIR=""
FILL_SECRETS=0
REQUIRED_SECRETS=(HARBOR_ADMIN_PASSWORD CORE_SECRET JOBSERVICE_SECRET DB_PASSWORD)

usage() {
  cat <<'EOF'
Usage: init-compose.sh --dir DIR [--fill-secrets]

Prepares DIR (the deploy/compose directory of a container-registry checkout).

  --dir DIR        directory that holds docker-compose.yaml and .env.example
  --fill-secrets   generate a value for each required secret that is still
                   empty in .env (HARBOR_ADMIN_PASSWORD, CORE_SECRET,
                   JOBSERVICE_SECRET, DB_PASSWORD) with openssl rand -hex 32
  -h, --help       show this help

Creates only what is missing: .env, config/token_service_key.pem and
config/secret_key. An existing secret_key is never replaced.
Prints one JSON object. Exit 0 ready or needs_input, 2 error.
EOF
}

die() {
  echo "init-compose: $1" >&2
  if command -v jq >/dev/null 2>&1; then
    jq -n --arg m "$1" '{status: "error", message: $m}'
  else
    printf '{"status":"error","message":"jq is required"}\n'
  fi
  exit 2
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --dir)
      [ "$#" -ge 2 ] || die "--dir needs a value"
      DIR="$2"
      shift 2
      ;;
    --fill-secrets) FILL_SECRETS=1; shift ;;
    -h | --help) usage; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
done

command -v jq >/dev/null 2>&1 || die "jq is required"
command -v openssl >/dev/null 2>&1 || die "openssl is required"
[ -n "$DIR" ] || die "--dir is required"
[ -f "$DIR/docker-compose.yaml" ] || die "no docker-compose.yaml in $DIR"
[ -f "$DIR/.env.example" ] || die "no .env.example in $DIR"

set +x
umask 077
cd "$DIR"

env_value() { # key -> value of the last uncommented KEY= line, may be empty
  # One layer of matching quotes is removed, as Compose does, so KEY="" and
  # KEY='' count as empty.
  sed -n "s/^$1=//p" .env | tail -n 1 |
    sed -e 's/[[:space:]]*$//' -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'\$/\1/"
}

# 1. .env
ENV_STATE="kept"
if [ ! -e .env ]; then
  cp .env.example .env
  chmod 600 .env
  ENV_STATE="created"
fi

# 2. Token signing key, PKCS#1, world-readable for the container user
[ -d config ] || mkdir -m 755 config
TOKEN_STATE="kept"
if [ ! -e config/token_service_key.pem ]; then
  openssl genpkey -algorithm RSA -outform PEM -pkeyopt rsa_keygen_bits:4096 2>/dev/null |
    openssl rsa -traditional -out config/token_service_key.pem 2>/dev/null ||
    die "could not generate config/token_service_key.pem"
  chmod 644 config/token_service_key.pem
  TOKEN_STATE="created"
fi

# 3. Secret key, 16 alphanumeric characters. Never replaced: it belongs to
#    the database for the lifetime of the install.
SECRET_STATE="kept"
if [ -e config/secret_key ]; then
  len="$(wc -c <config/secret_key | tr -d '[:space:]')"
  case "$len" in
    16 | 24 | 32) ;;
    *) SECRET_STATE="invalid" ;;
  esac
else
  openssl rand -base64 32 | tr -dc 'A-Za-z0-9' | head -c 16 >config/secret_key.tmp
  if [ "$(wc -c <config/secret_key.tmp | tr -d '[:space:]')" != "16" ]; then
    rm -f config/secret_key.tmp
    die "could not generate a 16 character secret key, run again"
  fi
  chmod 644 config/secret_key.tmp
  mv config/secret_key.tmp config/secret_key
  SECRET_STATE="created"
fi

# 4. Required secrets in .env
FILLED="[]"
if [ "$FILL_SECRETS" -eq 1 ]; then
  for key in "${REQUIRED_SECRETS[@]}"; do
    if grep -q "^$key=" .env && [ -z "$(env_value "$key")" ]; then
      value="$(openssl rand -hex 32)"
      sed "s/^$key=.*$/$key=$value/" .env >.env.tmp
      chmod 600 .env.tmp
      mv .env.tmp .env
      unset value
      FILLED="$(jq -c --arg k "$key" '. + [$k]' <<<"$FILLED")"
    fi
  done
fi

# 5. What is still open
TODO="[]"
add_todo() {
  TODO="$(jq -c --arg t "$1" '. + [$t]' <<<"$TODO")"
}

for key in "${REQUIRED_SECRETS[@]}"; do
  if [ -z "$(env_value "$key")" ]; then
    add_todo "$key is empty in .env"
  fi
done

HARBOR_TAG_VALUE="$(env_value HARBOR_TAG)"
[ -n "$HARBOR_TAG_VALUE" ] || add_todo "HARBOR_TAG is empty in .env"

IMAGE_REPO_VALUE="$(env_value IMAGE_REPO)"
case "$IMAGE_REPO_VALUE" in
  "" | */) ;;
  *) add_todo "IMAGE_REPO must end with /" ;;
esac

EXT_ENDPOINT_VALUE="$(env_value EXT_ENDPOINT)"
case "$EXT_ENDPOINT_VALUE" in
  "") add_todo "EXT_ENDPOINT is empty in .env" ;;
  *registry.example.com*) add_todo "EXT_ENDPOINT still has the example host" ;;
esac

for key in TLS_CERT TLS_KEY; do
  path="$(env_value "$key")"
  case "$path" in
    "") ;; # the compose file falls back to ./config/certs
    /dev/null) ;;
    *) [ -f "$path" ] || add_todo "$key points at a file that does not exist" ;;
  esac
done

if [ "$SECRET_STATE" = "invalid" ]; then
  add_todo "config/secret_key exists but is not 16, 24 or 32 bytes long. Do not replace it without the user: it may belong to an existing database"
fi

STATUS="ready"
if [ "$(jq 'length' <<<"$TODO")" -gt 0 ]; then STATUS="needs_input"; fi

echo "init-compose: $STATUS" >&2

jq -n \
  --arg status "$STATUS" \
  --arg dir "$(pwd)" \
  --arg env "$ENV_STATE" \
  --arg token "$TOKEN_STATE" \
  --arg secret "$SECRET_STATE" \
  --arg tag "$HARBOR_TAG_VALUE" \
  --arg repo "$IMAGE_REPO_VALUE" \
  --arg endpoint "$EXT_ENDPOINT_VALUE" \
  --argjson filled "$FILLED" \
  --argjson todo "$TODO" \
  '{status: $status, dir: $dir,
    files: {".env": $env, "config/token_service_key.pem": $token, "config/secret_key": $secret},
    harborTag: $tag, imageRepo: $repo, extEndpoint: $endpoint,
    secretsFilled: $filled, todo: $todo}'
