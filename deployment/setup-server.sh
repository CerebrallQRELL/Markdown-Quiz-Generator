#!/bin/sh
set -eu
# Run Compose from the directory containing the deployment bundle.
cd "$(dirname "$0")/.."
# Check that Docker is available before attempting setup.
command -v docker >/dev/null || { echo 'Install Docker with its Compose plugin first.'; exit 1; }
# Fetch and start the released server images.
docker compose pull
docker compose up -d --no-build
# Print the HTTPS address for the plugin.
echo 'Read the HTTPS URL with docker compose logs backend. For the plugin login run docker compose exec backend python -m quiz_backend.credentials --show-login.'
