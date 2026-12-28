#!/usr/bin/env bash
# Runs ON the worker VM (as root, via `gcloud compute ssh --tunnel-through-iap`).
# Renders /opt/quickq/.env from Secret Manager using the VM service account,
# then pulls and (re)starts the compose stack. Secrets are never echoed.
#
#   sudo /opt/quickq/deploy.sh <backend-image-uri> [extra KEY=VALUE ...]
set -euo pipefail

IMAGE="${1:?usage: deploy.sh <backend-image-uri> [KEY=VALUE ...]}"
shift || true
APP_DIR="/opt/quickq"
PROJECT_ID="$(curl -fs -H 'Metadata-Flavor: Google' http://metadata.google.internal/computeMetadata/v1/project/project-id)"
REGION="asia-south1"
CLOUDSQL_INSTANCE="${PROJECT_ID}:${REGION}:quickq-pg"

secret() {
  gcloud secrets versions access latest --secret "$1" --project "$PROJECT_ID" 2>/dev/null || true
}

render_env() {
  local redis_url db_url redis_pw groq nim tmp
  redis_url="$(secret quickq-redis-url)"
  db_url="$(secret quickq-database-url-worker)"
  groq="$(secret quickq-groq-api-key)"
  nim="$(secret quickq-nim-api-key)"
  [ -n "$redis_url" ] && [ -n "$db_url" ] || { echo "required secrets missing" >&2; exit 1; }
  # redis://:<password>@<ip>:6379/0  -> password, and an in-compose-network URL for the worker
  redis_pw="$(printf '%s' "$redis_url" | sed -E 's#^redis://:([^@]+)@.*#\1#')"
  tmp="$(mktemp "$APP_DIR/.env.XXXXXX")"
  chmod 600 "$tmp"
  {
    echo "BACKEND_IMAGE=$IMAGE"
    echo "CLOUDSQL_INSTANCE=$CLOUDSQL_INSTANCE"
    echo "REDIS_PASSWORD=$redis_pw"
    echo "WORKER_REDIS_URL=redis://:${redis_pw}@redis:6379/0"
    echo "WORKER_DATABASE_URL=$db_url"
    echo "SECRET_KEY=$(secret quickq-secret-key)"
    [ -n "$groq" ] && echo "GROQ_API_KEY=$groq"
    [ -n "$nim" ] && echo "NIM_API_KEY=$nim"
    echo "ENVIRONMENT=production"
    echo "DEBUG=false"
    echo "LOG_JSON=true"
    echo "SERVICE_ROLE=worker"
    for kv in "$@"; do echo "$kv"; done
  } > "$tmp"
  mv "$tmp" "$APP_DIR/.env"
}

main() {
  mkdir -p "$APP_DIR"
  cd "$APP_DIR"
  [ -f docker-compose.yml ] || { echo "missing $APP_DIR/docker-compose.yml" >&2; exit 1; }
  gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet >/dev/null 2>&1
  render_env "$@"
  docker compose pull --quiet
  docker compose up -d --remove-orphans
  docker image prune -af --filter "until=72h" >/dev/null 2>&1 || true
  docker compose ps
}

main "$@"
