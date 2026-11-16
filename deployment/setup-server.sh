#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
command -v docker >/dev/null || { echo 'Install Docker with its Compose plugin first.'; exit 1; }
docker compose up -d --build --force-recreate
echo 'HTTPS backend: https://127.0.0.1:8765. The first model download may take a while.'
echo 'Show token from the project root: docker compose exec backend cat /certs/token'
echo 'See DEPLOYMENT.md for Obsidian setup and verified HTTPS with cloudflared.'
