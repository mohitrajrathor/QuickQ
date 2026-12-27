#!/usr/bin/env bash
# QuickQ - delete every GCP resource created by infra/setup.sh.
# DESTRUCTIVE: the Cloud SQL instance (and its backups) is deleted permanently.
#
#   CONFIRM=quickq-519015 ./infra/teardown.sh
set -uo pipefail

PROJECT_ID="${PROJECT_ID:-quickq-519015}"
REGION="${REGION:-asia-south1}"
ZONE="${ZONE:-asia-south1-a}"
G=(--project "$PROJECT_ID" --quiet)

if [ "${CONFIRM:-}" != "$PROJECT_ID" ]; then
  echo "Refusing to run. Re-run with CONFIRM=$PROJECT_ID to delete all QuickQ resources." >&2
  exit 1
fi

log() { printf '\n==> %s\n' "$*"; }

log "Cloud Run service + migrate job"
gcloud run services delete quickq-api --region "$REGION" "${G[@]}"
gcloud run jobs delete quickq-migrate --region "$REGION" "${G[@]}"
gcloud run jobs delete quickq-seed --region "$REGION" "${G[@]}" 2>/dev/null

log "Worker VM, internal IP, NAT, router, firewall"
gcloud compute instances delete quickq-worker --zone "$ZONE" "${G[@]}"
gcloud compute addresses delete quickq-worker-ip --region "$REGION" "${G[@]}"
gcloud compute routers nats delete quickq-nat --router quickq-router --region "$REGION" "${G[@]}"
gcloud compute routers delete quickq-router --region "$REGION" "${G[@]}"
for fw in quickq-allow-iap-ssh quickq-allow-redis-internal quickq-deny-other-ingress; do
  gcloud compute firewall-rules delete "$fw" "${G[@]}"
done

log "Cloud SQL (deletion protection off, then delete)"
gcloud sql instances patch quickq-pg --no-deletion-protection "${G[@]}"
gcloud sql instances delete quickq-pg "${G[@]}"

log "Secrets"
for s in quickq-secret-key quickq-database-url quickq-database-url-worker quickq-redis-url quickq-groq-api-key; do
  gcloud secrets delete "$s" "${G[@]}"
done

log "Artifact Registry"
gcloud artifacts repositories delete quickq --location "$REGION" "${G[@]}"

log "Workload Identity Federation"
gcloud iam workload-identity-pools providers delete github --workload-identity-pool github --location global "${G[@]}"
gcloud iam workload-identity-pools delete github --location global "${G[@]}"

log "Service accounts + project IAM bindings"
for sa in quickq-runtime quickq-deployer; do
  email="${sa}@${PROJECT_ID}.iam.gserviceaccount.com"
  for role in $(gcloud projects get-iam-policy "$PROJECT_ID" --flatten 'bindings[].members' \
      --filter "bindings.members:serviceAccount:${email}" --format 'value(bindings.role)'); do
    gcloud projects remove-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:${email}" \
      --role "$role" --condition None --quiet >/dev/null
  done
  gcloud iam service-accounts delete "$email" "${G[@]}"
done

log "Teardown finished (APIs left enabled; the Vercel project is managed separately: vercel project rm quickq)"
