#!/usr/bin/env bash
# QuickQ - idempotent GCP infrastructure bootstrap.
#
# Re-running is safe: every step checks whether the resource already exists
# before creating it. Secrets are generated once and never printed.
#
# Usage:  ./infra/setup.sh            (all steps)
#         ./infra/setup.sh github     (only re-set GitHub repo variables)
set -euo pipefail

PROJECT_ID="${PROJECT_ID:-quickq-519015}"
REGION="${REGION:-asia-south1}"
ZONE="${ZONE:-asia-south1-a}"
GITHUB_REPO="${GITHUB_REPO:-mohitrajrathor/QuickQ}"

AR_REPO="quickq"
SQL_INSTANCE="quickq-pg"
SQL_TIER="${SQL_TIER:-db-f1-micro}"
DB_NAME="quickq"
DB_USER="quickq"
VM_NAME="quickq-worker"
VM_TYPE="${VM_TYPE:-e2-small}"
VM_IP_NAME="quickq-worker-ip"
VM_TAG="quickq-worker"
ROUTER="quickq-router"
NAT="quickq-nat"
RUNTIME_SA_NAME="quickq-runtime"
DEPLOYER_SA_NAME="quickq-deployer"
WIF_POOL="github"
WIF_PROVIDER="github"
API_SERVICE="quickq-api"
MIGRATE_JOB="quickq-migrate"

RUNTIME_SA="${RUNTIME_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
DEPLOYER_SA="${DEPLOYER_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
SECRETS=(quickq-secret-key quickq-database-url quickq-database-url-worker quickq-redis-url quickq-groq-api-key
  quickq-nim-api-key)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
G=(--project "$PROJECT_ID" --quiet)

log() { printf '\n==> %s\n' "$*"; }
exists() { "$@" >/dev/null 2>&1; }
rand_hex() { openssl rand -hex "$1"; }

enable_apis() {
  log "Enabling APIs"
  gcloud services enable run.googleapis.com sqladmin.googleapis.com \
    artifactregistry.googleapis.com secretmanager.googleapis.com \
    compute.googleapis.com iam.googleapis.com iamcredentials.googleapis.com \
    cloudresourcemanager.googleapis.com sts.googleapis.com iap.googleapis.com \
    oslogin.googleapis.com cloudtrace.googleapis.com monitoring.googleapis.com \
    logging.googleapis.com "${G[@]}"
}

create_artifact_registry() {
  log "Artifact Registry repo ${AR_REPO}"
  if ! exists gcloud artifacts repositories describe "$AR_REPO" --location "$REGION" "${G[@]}"; then
    gcloud artifacts repositories create "$AR_REPO" --repository-format docker \
      --location "$REGION" --description "QuickQ container images" "${G[@]}"
  fi
  gcloud artifacts repositories set-cleanup-policies "$AR_REPO" --location "$REGION" \
    --policy "$SCRIPT_DIR/ar-cleanup-policy.json" --no-dry-run "${G[@]}" >/dev/null
}

create_service_accounts() {
  log "Service accounts"
  for sa in "$RUNTIME_SA_NAME:QuickQ runtime (Cloud Run + worker VM)" \
            "$DEPLOYER_SA_NAME:QuickQ CI/CD deployer (GitHub Actions)"; do
    name="${sa%%:*}"; display="${sa#*:}"
    if ! exists gcloud iam service-accounts describe "${name}@${PROJECT_ID}.iam.gserviceaccount.com" "${G[@]}"; then
      gcloud iam service-accounts create "$name" --display-name "$display" "${G[@]}"
    fi
  done
}

bind_project_role() {
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$1" \
    --role "$2" --condition None --quiet >/dev/null
}

grant_runtime_roles() {
  log "Runtime SA roles"
  for role in roles/cloudsql.client roles/logging.logWriter roles/monitoring.metricWriter \
              roles/cloudtrace.agent; do
    bind_project_role "$RUNTIME_SA" "$role"
  done
  gcloud artifacts repositories add-iam-policy-binding "$AR_REPO" --location "$REGION" \
    --member "serviceAccount:$RUNTIME_SA" --role roles/artifactregistry.reader "${G[@]}" >/dev/null
}

create_cloud_sql() {
  log "Cloud SQL ${SQL_INSTANCE} (this can take ~10 minutes on first run)"
  if ! exists gcloud sql instances describe "$SQL_INSTANCE" "${G[@]}"; then
    gcloud sql instances create "$SQL_INSTANCE" --database-version POSTGRES_16 \
      --edition enterprise --tier "$SQL_TIER" --region "$REGION" \
      --storage-type SSD --storage-size 10 --storage-auto-increase \
      --backup --backup-start-time 20:30 --retained-backups-count 7 \
      --enable-point-in-time-recovery --retained-transaction-log-days 3 \
      --ssl-mode ENCRYPTED_ONLY --maintenance-window-day SUN --maintenance-window-hour 21 \
      --deletion-protection "${G[@]}"
  fi
  if ! exists gcloud sql databases describe "$DB_NAME" --instance "$SQL_INSTANCE" "${G[@]}"; then
    gcloud sql databases create "$DB_NAME" --instance "$SQL_INSTANCE" "${G[@]}"
  fi
}

create_secret() {
  if ! exists gcloud secrets describe "$1" "${G[@]}"; then
    gcloud secrets create "$1" --replication-policy automatic "${G[@]}"
  fi
}

secret_has_version() {
  [ -n "$(gcloud secrets versions list "$1" --filter 'state=ENABLED' --limit 1 --format 'value(name)' "${G[@]}" 2>/dev/null)" ]
}

add_secret_value() {
  # value is read from stdin so it never appears in argv / shell history
  gcloud secrets versions add "$1" --data-file - "${G[@]}" >/dev/null
}

create_db_user_and_url_secrets() {
  log "Database user + connection secrets"
  create_secret quickq-database-url
  create_secret quickq-database-url-worker
  if secret_has_version quickq-database-url; then
    echo "database url secrets already populated - leaving DB password unchanged"
    return
  fi
  local pw conn
  pw="$(rand_hex 24)"
  conn="${PROJECT_ID}:${REGION}:${SQL_INSTANCE}"
  if exists gcloud sql users describe "$DB_USER" --instance "$SQL_INSTANCE" "${G[@]}"; then
    gcloud sql users set-password "$DB_USER" --instance "$SQL_INSTANCE" --password "$pw" "${G[@]}" >/dev/null
  else
    gcloud sql users create "$DB_USER" --instance "$SQL_INSTANCE" --password "$pw" "${G[@]}" >/dev/null
  fi
  printf 'postgresql+asyncpg://%s:%s@/%s?host=/cloudsql/%s' "$DB_USER" "$pw" "$DB_NAME" "$conn" \
    | add_secret_value quickq-database-url
  printf 'postgresql+asyncpg://%s:%s@cloudsql-proxy:5432/%s' "$DB_USER" "$pw" "$DB_NAME" \
    | add_secret_value quickq-database-url-worker
}

create_app_secrets() {
  log "Application secrets"
  for s in "${SECRETS[@]}"; do create_secret "$s"; done
  if ! secret_has_version quickq-secret-key; then
    rand_hex 32 | tr -d '\n' | add_secret_value quickq-secret-key
  fi
  # quickq-groq-api-key / quickq-nim-api-key intentionally have no version until the keys are added:
  #   printf '%s' "$GROQ_API_KEY" | gcloud secrets versions add quickq-groq-api-key --data-file - --project $PROJECT_ID
  #   printf '%s' "$NIM_API_KEY" | gcloud secrets versions add quickq-nim-api-key --data-file - --project $PROJECT_ID
}

grant_secret_access() {
  log "Secret IAM (runtime: accessor, deployer: viewer metadata only)"
  for s in "${SECRETS[@]}"; do
    gcloud secrets add-iam-policy-binding "$s" --member "serviceAccount:$RUNTIME_SA" \
      --role roles/secretmanager.secretAccessor "${G[@]}" >/dev/null
    gcloud secrets add-iam-policy-binding "$s" --member "serviceAccount:$DEPLOYER_SA" \
      --role roles/secretmanager.viewer "${G[@]}" >/dev/null
  done
}

create_network() {
  log "Network: private Google access, Cloud NAT, firewall"
  gcloud compute networks subnets update default --region "$REGION" \
    --enable-private-ip-google-access "${G[@]}" >/dev/null
  if ! exists gcloud compute routers describe "$ROUTER" --region "$REGION" "${G[@]}"; then
    gcloud compute routers create "$ROUTER" --network default --region "$REGION" "${G[@]}"
  fi
  if ! exists gcloud compute routers nats describe "$NAT" --router "$ROUTER" --region "$REGION" "${G[@]}"; then
    gcloud compute routers nats create "$NAT" --router "$ROUTER" --region "$REGION" \
      --auto-allocate-nat-external-ips --nat-all-subnet-ip-ranges "${G[@]}"
  fi
  _firewall quickq-allow-iap-ssh 800 allow tcp:22 35.235.240.0/20
  _firewall quickq-allow-redis-internal 900 allow tcp:6379 10.0.0.0/8
  _firewall quickq-deny-other-ingress 2000 deny all 0.0.0.0/0
}

_firewall() {
  local name="$1" prio="$2" action="$3" rules="$4" src="$5"
  if exists gcloud compute firewall-rules describe "$name" "${G[@]}"; then return; fi
  gcloud compute firewall-rules create "$name" --network default --direction INGRESS \
    --priority "$prio" --action "$action" --rules "$rules" --source-ranges "$src" \
    --target-tags "$VM_TAG" "${G[@]}"
}

create_worker_vm() {
  log "Worker VM ${VM_NAME}"
  if ! exists gcloud compute addresses describe "$VM_IP_NAME" --region "$REGION" "${G[@]}"; then
    gcloud compute addresses create "$VM_IP_NAME" --region "$REGION" --subnet default "${G[@]}"
  fi
  local ip
  ip="$(gcloud compute addresses describe "$VM_IP_NAME" --region "$REGION" --format 'value(address)' "${G[@]}")"
  if ! exists gcloud compute instances describe "$VM_NAME" --zone "$ZONE" "${G[@]}"; then
    gcloud compute instances create "$VM_NAME" --zone "$ZONE" --machine-type "$VM_TYPE" \
      --image-family debian-12 --image-project debian-cloud \
      --boot-disk-size 30GB --boot-disk-type pd-balanced \
      --network default --subnet default --private-network-ip "$ip" --no-address \
      --service-account "$RUNTIME_SA" --scopes cloud-platform \
      --tags "$VM_TAG" --shielded-secure-boot --shielded-vtpm --shielded-integrity-monitoring \
      --metadata enable-oslogin=TRUE,block-project-ssh-keys=TRUE \
      --metadata-from-file startup-script="$SCRIPT_DIR/vm/startup.sh" "${G[@]}"
  else
    gcloud compute instances add-metadata "$VM_NAME" --zone "$ZONE" \
      --metadata enable-oslogin=TRUE,block-project-ssh-keys=TRUE \
      --metadata-from-file startup-script="$SCRIPT_DIR/vm/startup.sh" "${G[@]}" >/dev/null
  fi
}

create_redis_url_secret() {
  log "Redis URL secret"
  create_secret quickq-redis-url
  if secret_has_version quickq-redis-url; then return; fi
  local ip
  ip="$(gcloud compute addresses describe "$VM_IP_NAME" --region "$REGION" --format 'value(address)' "${G[@]}")"
  printf 'redis://:%s@%s:6379/0' "$(rand_hex 24)" "$ip" | add_secret_value quickq-redis-url
}

create_wif() {
  log "Workload Identity Federation for ${GITHUB_REPO}"
  if ! exists gcloud iam workload-identity-pools describe "$WIF_POOL" --location global "${G[@]}"; then
    gcloud iam workload-identity-pools create "$WIF_POOL" --location global \
      --display-name "GitHub Actions" "${G[@]}"
  fi
  # Only workflows on main running in the protected `production` environment may impersonate
  # the deployer SA (a pushed feature branch with id-token: write must not get prod credentials).
  local mapping condition
  mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref,attribute.environment=assertion.environment,attribute.actor=assertion.actor"
  condition="assertion.repository=='${GITHUB_REPO}' && assertion.ref=='refs/heads/main' && assertion.environment=='production'"
  if ! exists gcloud iam workload-identity-pools providers describe "$WIF_PROVIDER" \
      --workload-identity-pool "$WIF_POOL" --location global "${G[@]}"; then
    gcloud iam workload-identity-pools providers create-oidc "$WIF_PROVIDER" \
      --workload-identity-pool "$WIF_POOL" --location global \
      --issuer-uri "https://token.actions.githubusercontent.com" \
      --attribute-mapping "$mapping" --attribute-condition "$condition" "${G[@]}"
  else
    gcloud iam workload-identity-pools providers update-oidc "$WIF_PROVIDER" \
      --workload-identity-pool "$WIF_POOL" --location global \
      --attribute-mapping "$mapping" --attribute-condition "$condition" "${G[@]}" >/dev/null
  fi
  local num
  num="$(gcloud projects describe "$PROJECT_ID" --format 'value(projectNumber)')"
  gcloud iam service-accounts add-iam-policy-binding "$DEPLOYER_SA" \
    --role roles/iam.workloadIdentityUser \
    --member "principalSet://iam.googleapis.com/projects/${num}/locations/global/workloadIdentityPools/${WIF_POOL}/attribute.repository/${GITHUB_REPO}" \
    "${G[@]}" >/dev/null
}

grant_deployer_roles() {
  log "Deployer SA roles"
  for role in roles/run.admin roles/cloudsql.client roles/compute.viewer \
              roles/iap.tunnelResourceAccessor; do
    bind_project_role "$DEPLOYER_SA" "$role"
  done
  gcloud artifacts repositories add-iam-policy-binding "$AR_REPO" --location "$REGION" \
    --member "serviceAccount:$DEPLOYER_SA" --role roles/artifactregistry.writer "${G[@]}" >/dev/null
  # act-as runtime SA (Cloud Run service/job identity + OS Login on the VM)
  gcloud iam service-accounts add-iam-policy-binding "$RUNTIME_SA" \
    --member "serviceAccount:$DEPLOYER_SA" --role roles/iam.serviceAccountUser "${G[@]}" >/dev/null
  # OS Login with sudo, scoped to the worker VM only
  gcloud compute instances add-iam-policy-binding "$VM_NAME" --zone "$ZONE" \
    --member "serviceAccount:$DEPLOYER_SA" --role roles/compute.osAdminLogin "${G[@]}" >/dev/null
}

set_github_variables() {
  log "GitHub repo variables (${GITHUB_REPO})"
  local num
  num="$(gcloud projects describe "$PROJECT_ID" --format 'value(projectNumber)')"
  local -A vars=(
    [GCP_PROJECT_ID]="$PROJECT_ID"
    [GCP_REGION]="$REGION"
    [GCP_ZONE]="$ZONE"
    [WIF_PROVIDER]="projects/${num}/locations/global/workloadIdentityPools/${WIF_POOL}/providers/${WIF_PROVIDER}"
    [DEPLOYER_SA]="$DEPLOYER_SA"
    [RUNTIME_SA]="$RUNTIME_SA"
    [AR_REPO]="$AR_REPO"
    [CLOUD_RUN_SERVICE]="$API_SERVICE"
    [MIGRATE_JOB]="$MIGRATE_JOB"
    [CLOUDSQL_INSTANCE]="${PROJECT_ID}:${REGION}:${SQL_INSTANCE}"
    [WORKER_VM]="$VM_NAME"
  )
  for k in "${!vars[@]}"; do
    gh variable set "$k" --repo "$GITHUB_REPO" --body "${vars[$k]}"
  done
}

main() {
  if [ "${1:-}" = "github" ]; then set_github_variables; exit 0; fi
  gcloud config set project "$PROJECT_ID" >/dev/null 2>&1
  enable_apis
  create_artifact_registry
  create_service_accounts
  grant_runtime_roles
  create_cloud_sql
  create_db_user_and_url_secrets
  create_network
  create_worker_vm
  create_app_secrets
  create_redis_url_secret
  grant_secret_access
  create_wif
  grant_deployer_roles
  set_github_variables
  log "Done. See infra/README.md for what was created."
}

main "$@"
