#!/bin/bash
# Build and start the full stack (MongoDB + bot).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

export DOCKER_BUILDKIT=1

echo "🔨 Building and starting the bot..."
docker compose --env-file .env up --build -d

echo "✅ Stack started"
echo "👉 View logs: docker compose logs -f"
