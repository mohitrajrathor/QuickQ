# QuickQ infrastructure (GCP `quickq-519015`, region `asia-south1`)

Everything here was provisioned with [`infra/setup.sh`](setup.sh). It's idempotent, so re-running it
reconciles the project. It never prints secrets. [`infra/teardown.sh`](teardown.sh) removes everything
(`CONFIRM=quickq-519015 ./infra/teardown.sh`).

```
                     Vercel (quickq.vercel.app)  -- static Vue SPA, security headers
                                   |
                                   | HTTPS (CORS: FRONTEND_URL + preview regex)
                                   v
 GitHub Actions --WIF--> Cloud Run "quickq-api"  (2 vCPU / 4 GiB, min 1 / max 3, concurrency 20)
   ci.yml / deploy.yml       |        |  Direct VPC egress (private ranges only)
                             |        v
                             |   VM "quickq-worker" 10.160.0.2  (e2-small, no public IP)
                             |     docker compose: redis:6379 (password) + celery worker + cloud-sql-proxy
                             |        |
                             v        v
                 Cloud SQL "quickq-pg" (Postgres 16 + pgvector, unix socket / Auth Proxy, IAM-authorized)

 Secret Manager -> runtime SA "quickq-runtime" ; Artifact Registry "quickq" -> images tagged with git SHA
 Cloud NAT "quickq-nat" -> outbound internet for the VM (Groq + NVIDIA NIM APIs, apt, Docker Hub)
```

## Resources created

| Resource | Name / value | Notes |
|---|---|---|
| APIs | run, sqladmin, artifactregistry, secretmanager, compute, iam, iamcredentials, cloudresourcemanager, sts, iap, oslogin, cloudtrace, monitoring, logging (+ cloudbilling, used once to look up the SKU prices below) | `gcloud services enable` |
| Artifact Registry | `asia-south1-docker.pkg.dev/quickq-519015/quickq` (Docker) | cleanup policy: keep the 10 newest versions, delete versions older than 14 days ([ar-cleanup-policy.json](ar-cleanup-policy.json)) |
| Cloud SQL | `quickq-pg`, POSTGRES_16, **Enterprise** edition, `db-f1-micro`, zonal (asia-south1-a), 10 GB PD-SSD with auto-grow | automated daily backups (7 retained, 20:30 UTC), PITR with 3 days of logs, `ssl-mode=ENCRYPTED_ONLY`, **no authorized networks** (it's reachable only through the Cloud SQL connector or Auth Proxy, with IAM), deletion protection on, maintenance window Sun 21:00 UTC |
| Cloud SQL DB / user | database `quickq`, user `quickq` (random 48-hex-char password, only stored in Secret Manager) | `pgvector` is installed by the Alembic migration (`CREATE EXTENSION vector`); the user is a `cloudsqlsuperuser` member |
| Service account | `quickq-runtime@quickq-519015.iam.gserviceaccount.com` | identity for Cloud Run, the migrate job and the worker VM |
| Service account | `quickq-deployer@quickq-519015.iam.gserviceaccount.com` | used by GitHub Actions through WIF. There are **no JSON keys** |
| Secret Manager | `quickq-secret-key` (v1) | 64-hex JWT signing key |
|  | `quickq-database-url` (v1) | `postgresql+asyncpg://quickq:***@/quickq?host=/cloudsql/quickq-519015:asia-south1:quickq-pg` (Cloud Run unix socket) |
|  | `quickq-database-url-worker` (v1) | `postgresql+asyncpg://quickq:***@cloudsql-proxy:5432/quickq` (VM compose network) |
|  | `quickq-redis-url` (v1) | `redis://:***@10.160.0.2:6379/0` |
|  | `quickq-groq-api-key` (**no version yet**) | deploy.yml leaves `GROQ_API_KEY` unset until a version exists. To add it: `printf '%s' "$GROQ_API_KEY" \| gcloud secrets versions add quickq-groq-api-key --data-file - --project quickq-519015` |
|  | `quickq-nim-api-key` (v1) | NVIDIA NIM key for the slow last-resort chat tier (Groq 120b -> Groq 20b -> NIM `qwen/qwen4-35b-a3b`). deploy.yml adds `NIM_API_KEY=quickq-nim-api-key:latest` to Cloud Run `--set-secrets` only when a version exists, and `vm/deploy.sh` writes `NIM_API_KEY` into the worker `.env` the same way as the Groq key (the worker runs RAGAS evals, whose default judge is NIM). Created and IAM-bound by `setup.sh` (idempotent); add a value with `printf '%s' "$NIM_API_KEY" \| gcloud secrets versions add quickq-nim-api-key --data-file - --project quickq-519015` |
| VPC (default network) | subnet `default` asia-south1 10.160.0.0/20 | Private Google Access **enabled** |
| Cloud Router + NAT | `quickq-router`, `quickq-nat` (auto-allocated IPs, all subnet ranges) | egress for the VM, which has no external IP |
| Internal static IP | `quickq-worker-ip` = `10.160.0.2` | stable Redis address for `quickq-redis-url` |
| Firewall (target tag `quickq-worker`) | `quickq-allow-iap-ssh` (prio 800, tcp:22 from 35.235.240.0/20 only) | SSH only through IAP |
|  | `quickq-allow-redis-internal` (prio 900, tcp:6379 from 10.0.0.0/8) | Cloud Run Direct VPC egress uses IPs from 10.160.0.0/20 |
|  | `quickq-deny-other-ingress` (prio 2000, deny all from 0.0.0.0/0) | overrides the project's `default-allow-ssh` / `default-allow-rdp` / `default-allow-internal` for the VM |
| Compute Engine VM | `quickq-worker`, e2-small, Debian 12, 30 GB pd-balanced, asia-south1-a, **no public IP**, Shielded VM (secure boot, vTPM, integrity), OS Login on, project SSH keys blocked | [startup script](vm/startup.sh) installs Docker CE and the compose plugin, adds 2 GB swap, and sets up Artifact Registry auth. The stack is [docker-compose.prod.yml](../docker-compose.prod.yml), and its `.env` is rendered from Secret Manager by [vm/deploy.sh](vm/deploy.sh) |
| WIF pool / provider | `github` / `github` (OIDC `token.actions.githubusercontent.com`) | attribute condition `assertion.repository=='mohitrajrathor/QuickQ'`. Only `principalSet://…/attribute.repository/mohitrajrathor/QuickQ` can impersonate the deployer |
| Cloud Run job | `quickq-migrate` | `alembic upgrade head`, Cloud SQL attached, secrets from Secret Manager. Redeployed with the new image and executed (`--wait`) by CD **before** every service deploy |
| Cloud Run service | `quickq-api`, https://quickq-api-93498541526.asia-south1.run.app | **Currently a placeholder** (`cloudrun/container/hello`, min 0) to prove the deployer's permissions and to fix the URL. The first CD run replaces it with the real image and settings (2 vCPU / 4 GiB, min 1, max 3, concurrency 20, CPU boost, request-based billing) |
| Vercel | project `quickq` (team `mohitrajrathors-projects`, id `prj_PVkcPEUVIpBBTgpq2X8clNji5iqS`), root `frontend`, framework Vite, Node 22, domain `quickq.vercel.app` | env `VITE_API_URL=https://quickq-api-93498541526.asia-south1.run.app` (production + preview + development). **Not deployed yet.** |

### IAM (least privilege)

| Principal | Role | Scope |
|---|---|---|
| quickq-runtime | `roles/cloudsql.client`, `roles/logging.logWriter`, `roles/monitoring.metricWriter`, `roles/cloudtrace.agent` | project |
| quickq-runtime | `roles/secretmanager.secretAccessor` | each of the 6 `quickq-*` secrets (not project-wide) |
| quickq-runtime | `roles/artifactregistry.reader` | repo `quickq` (lets the VM pull images) |
| quickq-deployer | `roles/run.admin`, `roles/cloudsql.client`, `roles/compute.viewer`, `roles/iap.tunnelResourceAccessor` | project |
| quickq-deployer | `roles/artifactregistry.writer` | repo `quickq` |
| quickq-deployer | `roles/iam.serviceAccountUser` | on quickq-runtime only (deploy as it, OS Login on the VM) |
| quickq-deployer | `roles/compute.osAdminLogin` | instance `quickq-worker` only |
| quickq-deployer | `roles/secretmanager.viewer` | the 6 secrets (metadata only, used to check whether the Groq / NIM keys have a version. It **cannot read values**; this was verified) |
| GitHub repo principalSet | `roles/iam.workloadIdentityUser` | on quickq-deployer |

### GitHub configuration (set with `gh variable set`)

`GCP_PROJECT_ID, GCP_REGION, GCP_ZONE, WIF_PROVIDER, DEPLOYER_SA, RUNTIME_SA, AR_REPO, CLOUD_RUN_SERVICE,
MIGRATE_JOB, CLOUDSQL_INSTANCE, WORKER_VM, API_URL, FRONTEND_URL (https://quickq.vercel.app), CORS_ORIGINS,
CORS_ORIGIN_REGEX (Vercel preview URLs), VERCEL_ORG_ID, VERCEL_PROJECT_ID, VERCEL_DEPLOY_VIA_ACTIONS=true`.

**Still needed from the owner (secrets):**

* `VERCEL_TOKEN`: create one at https://vercel.com/account/tokens, then run `gh secret set VERCEL_TOKEN`.
  The Vercel GitHub App can't see this repo (`vercel git connect` returned `repo_not_found`), so production
  frontend deploys run from `deploy.yml` instead. Alternative: install the Vercel GitHub App for
  `mohitrajrathor/QuickQ`, run `vercel git connect`, then `gh variable set VERCEL_DEPLOY_VIA_ACTIONS --body false`.

**Admin bootstrap.** Sign-up never grants admin (email ownership is not verified), and `ADMIN_EMAILS` is no
longer read. After the owner has registered and can sign in, promote the account out of band:

```bash
gcloud run jobs execute quickq-migrate --project quickq-519015 --region asia-south1 --wait \
  --command python --args=-m,scripts.promote_admin,<owner-email>
```

(or `uv run python -m scripts.promote_admin <email>` from `backend/` through the Cloud SQL proxy). The
`ADMIN_EMAILS` GitHub secret can be deleted.

**Metrics token (optional).** In production `/metrics` returns 404 unless `METRICS_TOKEN` is set. To scrape it,
create the secret and let the deployer see its metadata:

```bash
openssl rand -hex 24 | gcloud secrets create quickq-metrics-token --data-file=- --project quickq-519015
gcloud secrets add-iam-policy-binding quickq-metrics-token --project quickq-519015 \
  --member serviceAccount:<runtime-sa> --role roles/secretmanager.secretAccessor
gcloud secrets add-iam-policy-binding quickq-metrics-token --project quickq-519015 \
  --member serviceAccount:<deployer-sa> --role roles/secretmanager.viewer
```

**WIF scope.** `create_wif` in `setup.sh` restricts the provider to `refs/heads/main` jobs that run in the
`production` environment (every deploy job declares it). Re-run `infra/setup.sh` (or just its `create_wif`
step) to apply the tighter condition to the existing provider, and add protection rules to the
`production` environment in the GitHub repo settings.

## CI/CD

* **`.github/workflows/ci.yml`** runs on every PR and on pushes to main.
  * backend: `uv sync --frozen` (CPU torch), `ruff check`, `alembic upgrade head`, then `pytest --cov`. It uses pgvector/pg16 and redis:7.4 service containers and caches the HF models.
  * frontend: `npm ci`, lint and tests if those scripts exist, then `vite build`.
  * docker: builds the production backend image with the GHA layer cache, smoke-tests it with `--network none` (to prove the models are baked in), and builds the nginx frontend target.
* **`.github/workflows/deploy.yml`** is triggered by `workflow_run` after CI succeeds on a push to main, or manually. It runs in concurrency group `deploy-production` and never cancels a deploy in progress.
  1. Authenticates with WIF and builds and pushes `quickq-api:<git-sha>` and `:latest`.
  2. Runs `gcloud run jobs deploy quickq-migrate … --execute-now --wait` (`alembic upgrade head`). A failed migration stops the deploy.
  3. Runs `gcloud run deploy quickq-api` with Cloud SQL, Direct VPC egress, secrets and the env file.
  4. Smoke-tests `GET /ready` (DB + Redis) and `/health`.
  5. Worker: copies `docker-compose.prod.yml` and `vm/deploy.sh` over IAP (`gcloud compute scp/ssh --tunnel-through-iap`, OS Login), then `deploy.sh <image>` renders `.env` from Secret Manager and runs `docker compose pull && up -d`.
  6. Frontend: `vercel pull/build/deploy --prod` (only when `VERCEL_TOKEN` is set).

## Verified during provisioning (2026-12-27)

* `infra/setup.sh` ran end to end with exit code 0.
* Local `docker build ./backend` succeeded: `torch 2.16.0+cpu` with no CUDA, and the models load offline. The image runs as uid 10001, and `/health` and `/ready` returned `ok` against local Postgres and Redis. Artifact Registry shows **1.17 GB** for the first pushed image.
* Bootstrap image `quickq-api:bootstrap-b6ec748` was pushed to Artifact Registry and deployed to the VM with `vm/deploy.sh`. Redis, cloudsql-proxy and worker are up, the Celery worker logged `ready`, and through the proxy the worker sees Postgres `16.16` with the `vector` extension available.
* The **deployer SA** was tested by temporarily granting my user token-creator on it, which was revoked afterwards:
  * IAP SSH with OS Login and sudo on the VM works.
  * It can push tags to Artifact Registry.
  * It can deploy and execute the `quickq-migrate` job. `alembic current` ran over the Cloud SQL unix socket and exited 0.
  * It can deploy the placeholder Cloud Run service with Direct VPC egress and `--allow-unauthenticated`.
  * It can list secret versions, but reading secret values is denied, as intended.
* A throwaway Cloud Run job pinged Redis at 10.160.0.2 with the password through Direct VPC egress and exited 0. The job was then deleted.
* Org policy and quota: there were no blockers. `gcloud resource-manager org-policies list` returned none.

## Monthly cost estimate (honest, list prices)

The unit prices below came from the Cloud Billing Catalog API on 2026-12-27 for asia-south1, except the Cloud NAT
rates, which are the published list price. These are estimates and the billing report is the source of truth.

| Item | Unit price | Assumption | ≈ USD / month |
|---|---|---|---|
| Cloud Run min instance, idle (request-based billing) | CPU $0.0000025/vCPU-s, mem $0.0000025/GiB-s | 1 instance × 2 vCPU × 4 GiB × 730 h | **39.4** |
| Cloud Run active requests | CPU $0.000024/vCPU-s, mem $0.0000025/GiB-s | portfolio traffic, e.g. 5k requests × 3 s | ~1–2 (largely inside the free tier) |
| Cloud SQL db-f1-micro (zonal) | $0.0126/h | 730 h | 9.2 |
| Cloud SQL SSD storage | $0.204/GiB-mo | 10 GB | 2.0 |
| Cloud SQL backups + PITR logs | $0.096/GiB-mo | < 5 GB at this data size | ~0.5 |
| VM e2-small | core $0.0262/h × 0.5 + RAM $0.00351/GiB-h × 2 | 730 h | 14.7 |
| VM boot disk pd-balanced | $0.12/GiB-mo | 30 GB | 3.6 |
| Cloud NAT | $0.0014/h per VM + $0.045/GB processed | 1 VM, < 5 GB | ~1.2 |
| Artifact Registry | $0.10/GB-mo after 0.5 GB free | ≤ 10 versions with shared layers, ~2–6 GB | ~0.2–0.6 |
| Secret Manager | 6 active versions free | 4 versions | 0 |
| Logging / Monitoring / Trace | free allotments | low volume | 0 |
| Vercel | Hobby | | 0 |
| **Total** | | | **≈ $71–74 / month** |

The biggest lever is the always-warm Cloud Run instance (~$39). Setting `--min-instances 0` drops the total to about
**$33/month**, but cold starts get slower because the image loads models into memory. Running teardown.sh stops all charges.

## Operations cheat sheet

```bash
make api-url                 # Cloud Run URL
make ready                   # GET /ready on prod
make api-logs                # recent Cloud Run logs
make worker-ssh              # IAP SSH to the VM
make worker-logs             # celery logs
gcloud run jobs execute quickq-migrate --region asia-south1 --wait --project quickq-519015   # re-run migrations
./infra/setup.sh github      # re-push GitHub variables
```

Security notes:
* Redis is never exposed publicly. The VM has no external IP, the firewall allows 6379 only from 10/8, and Redis requires a password.
* Cloud SQL has no authorized networks.
* Containers run as a non-root user (uid 10001).
* Secrets are passed to Cloud Run with `--set-secrets`. They're never in the image or in git, and the deployer SA can't read them.
