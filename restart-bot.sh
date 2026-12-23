#!/bin/bash
# Rebuild and restart the bot service. Data in MongoDB is preserved.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

export DOCKER_BUILDKIT=1
SERVICE_NAME="bot"

echo "🛑 Stopping service $SERVICE_NAME..."
docker compose --env-file .env stop "$SERVICE_NAME" || true

echo "🧹 Removing old container $SERVICE_NAME..."
docker compose --env-file .env rm -f "$SERVICE_NAME" || true

echo "🔨 Rebuilding and starting $SERVICE_NAME..."
docker compose --env-file .env up --build -d "$SERVICE_NAME"

echo "✅ Service $SERVICE_NAME started"
echo "👉 View logs: docker compose logs -f $SERVICE_NAME"
