# Server Docker

[Watch the demo](https://cdn.jsdelivr.net/gh/CerebrallQRELL/Markdown-Quiz-Generator@1.4.1/media/demo-video.mp4)

## What to change

Extract the server ZIP. Copy `.env.example` to `.env`, then set:

- `QUIZ_HOSTNAME` to the **exact LAN IP or DNS name** used in Obsidian's HTTPS URL.
- `QUIZ_BIND_ADDRESS` to that LAN IP or `0.0.0.0` so other devices can connect. The default `127.0.0.1` is local only.
- `QUIZ_HOST_PORT` if port `8765` is busy. Keep `QUIZ_IMAGE_TAG=1.4.1` for this release; change it when updating.
- Optional: `MULTIPLE_CHOICE_MODEL`, `OLLAMA_MODEL`, and `SANDBOX_IMAGE` if you want different models or Python image.

On TrueNAS SCALE, paste the YAML into **Apps → Discover Apps → Install via YAML** and make the same changes in the YAML defaults. Keep the app name when updating so its volumes stay attached. Only the backend port is published; `study`, `security`, `models`, and `runner-state` are persistent volumes.

Start with `docker compose up -d`. If the release images are not available yet, build the included Dockerfile's `backend` and `runner` targets with the `1.4.1` tags first. Get the generated login with `docker compose exec backend python -m quiz_backend.credentials --show-login`, then connect the plugin to `https://YOUR_LAN_IP:8765`.

## Docker Compose YAML

<!-- COMPOSE_YAML_BEGIN -->

```yaml
name: markdown-quiz

services:
  backend:
    image: ${QUIZ_IMAGE_PREFIX:-ghcr.io/cerebrallqrell/markdown-quiz-generator}-backend:${QUIZ_IMAGE_TAG:-1.4.1}
    restart: unless-stopped
    environment:
      QUIZ_HOSTNAME: ${QUIZ_HOSTNAME:-localhost}
      QUIZ_PUBLIC_PORT: ${QUIZ_HOST_PORT:-8765}
      QUIZ_CLOUD_HOSTS: ${QUIZ_CLOUD_HOSTS-api.openai.com}
      OLLAMA_URL: http://ollama:11434
      OLLAMA_MODEL: ${MULTIPLE_CHOICE_MODEL:-qwen2.5:3b}
      DATA_PATH: /data
      SANDBOX_IMAGE: ${SANDBOX_IMAGE:-python:3.13-alpine}
      QUIZ_RUNNER_SOCKET: /run/quiz-runner/runner.sock
      QUIZ_RUNNER_TOKEN_FILE: /run/quiz-runner/token
    ports:
      - target: 8765
        published: "${QUIZ_HOST_PORT:-8765}"
        host_ip: ${QUIZ_BIND_ADDRESS:-127.0.0.1}
    volumes:
      - study:/data
      - security:/certs
      - runner-channel:/run/quiz-runner:ro
    depends_on:
      ollama:
        condition: service_healthy
      runner:
        condition: service_healthy
    healthcheck:
      test: [CMD, python, /app/bootstrap_server.py, --ready]
      interval: 15s
      timeout: 5s
      retries: 5
      start_period: 30s

  runner:
    image: ${QUIZ_IMAGE_PREFIX:-ghcr.io/cerebrallqrell/markdown-quiz-generator}-runner:${QUIZ_IMAGE_TAG:-1.4.1}
    restart: unless-stopped
    network_mode: none
    read_only: true
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    environment:
      QUIZ_RUNNER_SOCKET: /run/quiz-runner/runner.sock
      QUIZ_RUNNER_TOKEN_FILE: /run/quiz-runner/token
      QUIZ_RUNNER_REGISTRY: /runner-state/images.json
      SANDBOX_IMAGE: ${SANDBOX_IMAGE:-python:3.13-alpine}
      SANDBOX_TIMEOUT: ${SANDBOX_TIMEOUT:-5}
      SANDBOX_MEMORY: ${SANDBOX_MEMORY:-128m}
      SANDBOX_CPUS: ${SANDBOX_CPUS:-0.5}
      DOCKER_CONFIG: /tmp/docker
    tmpfs:
      - /tmp
    volumes:
      # Only the trusted runner can manage sandbox containers on the host.
      - /var/run/docker.sock:/var/run/docker.sock
      - runner-channel:/run/quiz-runner
      - runner-state:/runner-state
    healthcheck:
      test: [CMD, python, -c, "import os; from quiz_backend.services.runner_transport import runner_request; assert runner_request('health', image=os.environ['SANDBOX_IMAGE'])['available']"]
      interval: 10s
      timeout: 15s
      retries: 6
      start_period: 11m

  ollama:
    image: ${QUIZ_OLLAMA_IMAGE:-ollama/ollama:0.40.21}
    restart: unless-stopped
    volumes:
      - models:/root/.ollama
    healthcheck:
      test: [CMD, ollama, list]
      interval: 5s
      timeout: 5s
      retries: 30

  model-setup:
    image: ${QUIZ_OLLAMA_IMAGE:-ollama/ollama:0.40.21}
    restart: "on-failure:3"
    environment:
      OLLAMA_HOST: http://ollama:11434
      MULTIPLE_CHOICE_MODEL: ${MULTIPLE_CHOICE_MODEL:-qwen2.5:3b}
      MODEL: ${OLLAMA_MODEL:-qwen2.5-coder:7b}
    entrypoint: [/bin/sh, -c]
    command: ['for model in "$$MULTIPLE_CHOICE_MODEL" "$$MODEL"; do ollama show "$$model" >/dev/null 2>&1 || ollama pull "$$model" || exit 1; done']
    depends_on:
      ollama:
        condition: service_healthy

volumes:
  study:
  security:
  runner-channel:
  runner-state:
  models:
```

<!-- COMPOSE_YAML_END -->
