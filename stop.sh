#!/bin/bash
# Stop the stack. MongoDB data stays in the Docker volume.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

export DOCKER_BUILDKIT=1

echo "🛑 Stopping containers..."
docker compose --env-file .env down || true

echo "✅ Stack stopped"
