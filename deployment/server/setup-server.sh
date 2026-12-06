#!/bin/sh
set -eu
# Run Compose from the directory containing the deployment bundle.
cd "$(dirname "$0")"
command -v docker >/dev/null || { echo 'Install Docker with its Compose plugin first.'; exit 1; }
docker compose pull
docker compose up -d --no-build
# Explain how to look up the address and login without printing credentials.
echo "Read the HTTPS URL with docker compose logs backend."
echo 'To read the plugin login, run python -m quiz_backend.credentials --show-login in the backend container.'
