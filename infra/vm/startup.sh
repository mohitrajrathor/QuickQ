#!/usr/bin/env bash
# GCE startup script for quickq-worker (Debian 12). Runs on every boot; idempotent.
# Installs Docker + compose plugin, adds swap, configures Artifact Registry auth.
set -euo pipefail

REGION="asia-south1"
APP_DIR="/opt/quickq"

install_docker() {
  if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then return; fi
  apt-get update -y
  apt-get install -y ca-certificates curl gnupg
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update -y
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
  systemctl enable --now docker
}

add_swap() {
  # e2-small has 2 GB RAM; the worker loads embedding + guardrail models.
  if swapon --show | grep -q /swapfile; then return; fi
  if [ ! -f /swapfile ]; then
    fallocate -l 2G /swapfile
    chmod 600 /swapfile
    mkswap /swapfile
  fi
  swapon /swapfile
  grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
}

configure_registry_auth() {
  gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet >/dev/null 2>&1 || true
}

configure_docker_logging() {
  # send container logs to journald -> picked up by Ops Agent / serial; cap local size
  if [ -f /etc/docker/daemon.json ]; then return; fi
  cat > /etc/docker/daemon.json <<'JSON'
{ "log-driver": "json-file", "log-opts": { "max-size": "20m", "max-file": "3" } }
JSON
  systemctl restart docker
}

start_stack() {
  mkdir -p "$APP_DIR"
  if [ -f "$APP_DIR/docker-compose.yml" ] && [ -f "$APP_DIR/.env" ]; then
    (cd "$APP_DIR" && docker compose up -d) || true
  fi
}

install_docker
add_swap
configure_registry_auth
configure_docker_logging
start_stack
