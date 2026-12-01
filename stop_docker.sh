#!/usr/bin/env bash
# ==============================================================================
# Script para detener los contenedores de Appfasia Beta
# ==============================================================================
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
cd "$DIR"

# Asegurar socket de podman si se utiliza podman rootless
if command -v podman >/dev/null 2>&1; then
    systemctl --user start podman.socket 2>/dev/null || true
    export DOCKER_HOST="unix:///run/user/$(id -u)/podman/podman.sock"
fi

if podman compose version >/dev/null 2>&1; then
    podman compose down
elif docker compose version >/dev/null 2>&1 && docker ps >/dev/null 2>&1; then
    docker compose down
elif command -v docker-compose >/dev/null 2>&1; then
    docker-compose down
else
    podman compose down || docker compose down
fi

echo "[OK] Todos los servicios de Appfasia han sido detenidos."
