#!/usr/bin/env bash
# ==============================================================================
# Script de Despliegue Docker para Appfasia Beta
# Detecta si usar podman compose o docker compose automaticamente
# ==============================================================================
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
cd "$DIR"

echo "===================================================="
echo "    Iniciando Despliegue de Appfasia en Docker"
echo "===================================================="

# Verificar si existe .env
if [ ! -f .env ]; then
    echo "[AVISO] No se encontro archivo .env en la raiz. Copiando desde .env.example..."
    cp .env.example .env
fi

# Detectar ejecutor de contenedores
COMPOSE_CMD=""

# Asegurar permisos de ejecucion en scripts
chmod +x ./start_docker.sh ./stop_docker.sh ./CRE/scripts/*.sh 2>/dev/null || true

# Asegurar socket de podman si se utiliza podman rootless
if command -v podman >/dev/null 2>&1; then
    systemctl --user start podman.socket 2>/dev/null || true
    export DOCKER_HOST="unix:///run/user/$(id -u)/podman/podman.sock"
fi

if podman compose version >/dev/null 2>&1; then
    COMPOSE_CMD="podman compose"
    echo "[OK] Utilizando podman compose (Rootless disponible)"
elif docker compose version >/dev/null 2>&1 && docker ps >/dev/null 2>&1; then
    COMPOSE_CMD="docker compose"
    echo "[OK] Utilizando docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
    COMPOSE_CMD="docker-compose"
    echo "[OK] Utilizando docker-compose clásico"
else
    # Fallback con podman o docker
    if command -v podman >/dev/null 2>&1; then
        COMPOSE_CMD="podman compose"
    else
        COMPOSE_CMD="docker compose"
    fi
fi

echo "Ejecutando construccion e inicio de contenedores..."
# Construir las imagenes una a la vez: cortex-service y celery-worker comparten
# Dockerfile y, en paralelo, Podman puede corromper capas ("Digest did not match").
export COMPOSE_PARALLEL_LIMIT="${COMPOSE_PARALLEL_LIMIT:-1}"

$COMPOSE_CMD up -d --build

echo ""
echo "===================================================="
echo "          Despliegue Completado con Exito!"
echo "===================================================="
echo " Servicios disponibles:"
echo " - Frontend IRE (pulse-client): http://localhost:8081"
echo " - Backend CRE (cortex-service): http://localhost:8000"
echo " - Documentacion API Swagger:   http://localhost:8000/docs"
echo " - Base de datos PostgreSQL:    localhost:5434"
echo " - Broker Redis:                localhost:6379"
echo "===================================================="
echo " Para ver logs: $COMPOSE_CMD logs -f"
echo " Para detener:  ./stop_docker.sh o $COMPOSE_CMD down"
echo "===================================================="
