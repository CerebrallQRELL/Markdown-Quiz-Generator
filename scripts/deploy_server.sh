#!/usr/bin/env bash
# The release workflow supplies deployment_dir, revision and smoke_test over SSH.
set -euo pipefail
cd "$deployment_dir"
unset QUIZ_IMAGE_TAG

if [[ ! -f .env || -L .env ]] || [[ ! -f docker-compose.yml ]]; then
  echo 'The deployment directory must contain docker-compose.yml and a regular .env file.' >&2
  exit 1
fi

current_images=$(docker compose config --images backend runner)
for service in backend runner; do
  container=$(docker compose ps --status running -q "$service")
  if [[ -z "$container" ]]; then
    echo "Start the existing $service service before enabling automatic deployment." >&2
    exit 1
  fi
  running_image=$(docker inspect --format '{{.Config.Image}}' "$container")
  if ! grep -Fxq -- "$running_image" <<< "$current_images"; then
    echo "The running $service image must match the current Compose configuration for rollback." >&2
    exit 1
  fi
done

umask 077
next_env=$(mktemp .env.deploy.XXXXXX)
trap 'rm -f -- "$next_env"' EXIT
awk '!/^[[:space:]]*(export[[:space:]]+)?QUIZ_IMAGE_TAG[[:space:]]*[:=]/' .env > "$next_env"
printf '\nQUIZ_IMAGE_TAG=sha-%s\n' "$revision" >> "$next_env"

next_compose=(docker compose --env-file "$next_env")
images=$("${next_compose[@]}" config --images backend runner)
for service in backend runner; do
  if ! grep -q -- "-$service:sha-$revision\$" <<< "$images"; then
    echo "The $service image must use QUIZ_IMAGE_TAG." >&2
    exit 1
  fi
done
"${next_compose[@]}" pull backend runner

if "${next_compose[@]}" up --no-build --pull never --wait --wait-timeout 300 backend runner \
    && smoke_test && mv -- "$next_env" .env; then
  echo "Deployed $revision and saved its image tag."
else
  echo 'Deployment failed. Restoring the previous backend and runner image tags.' >&2
  docker compose up --no-build --pull never --wait --wait-timeout 300 backend runner
  exit 1
fi
