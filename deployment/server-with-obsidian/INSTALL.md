# Server Docker with Obsidian

[Watch the demo](https://cdn.jsdelivr.net/gh/CerebrallQRELL/Markdown-Quiz-Generator@1.4.1/media/demo-video.mp4)

## What to change

Extract the ZIP. Copy `.env.example` to `.env`, then set:

- `OBSIDIAN_USER` and `OBSIDIAN_PASSWORD` to private values for browser sign-in. They are **separate** from the generated backend login.
- `OBSIDIAN_HOST_PORT` if `3001` is busy. Set `PUID` and `PGID` to the owner of your server storage if needed.
- Keep `QUIZ_IMAGE_TAG=1.4.1` for this release; change it when updating. Change the model names only if you want different Ollama models.

The `obsidian-config` volume keeps the vault, plugin settings, and Obsidian profile. The `study` volume keeps study progress; `security` keeps the backend login and certificate. Keep these volumes when updating.

Start with `docker compose up -d`. If the release images are not available yet, build the included Dockerfile's `backend` and `runner` targets with the `1.4.1` tags first. Open `https://YOUR_LAN_IP:3001/`, sign in, and open `/config/vault`. The plugin is preinstalled; use `docker compose exec backend python -m quiz_backend.credentials --show-login` for its separate backend login.

## Docker Compose YAML

<!-- COMPOSE_YAML_BEGIN -->

```yaml
name: markdown-quiz-browser

services:
  backend:
    image: ${QUIZ_IMAGE_PREFIX:-ghcr.io/cerebrallqrell/markdown-quiz-generator}-backend:${QUIZ_IMAGE_TAG:-1.4.1}
    restart: unless-stopped
    environment:
      QUIZ_HOSTNAME: backend
      QUIZ_PUBLIC_PORT: 8765
      OLLAMA_URL: http://ollama:11434
      OLLAMA_MODEL: ${MULTIPLE_CHOICE_MODEL:-qwen2.5:3b}
      DATA_PATH: /data
      SANDBOX_IMAGE: ${SANDBOX_IMAGE:-python:3.13-alpine}
      QUIZ_RUNNER_SOCKET: /run/quiz-runner/runner.sock
      QUIZ_RUNNER_TOKEN_FILE: /run/quiz-runner/token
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
      SANDBOX_TIMEOUT: 5
      SANDBOX_MEMORY: 128m
      SANDBOX_CPUS: "0.5"
      DOCKER_CONFIG: /tmp/docker
    tmpfs:
      - /tmp
    volumes:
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

  plugin-setup:
    image: node:24-bookworm-slim
    command: [node, /setup/configure-browser-vault.cjs]
    environment:
      PUID: ${PUID:-1000}
      PGID: ${PGID:-1000}
    volumes:
      - obsidian-config:/config
      - ./plugin:/plugin:ro
      - ./configure-browser-vault.cjs:/setup/configure-browser-vault.cjs:ro
    restart: "no"

  obsidian:
    image: lscr.io/linuxserver/obsidian:v1.15.1-ls155
    restart: unless-stopped
    shm_size: 1gb
    environment:
      PUID: ${PUID:-1000}
      PGID: ${PGID:-1000}
      TZ: ${TZ:-Etc/UTC}
      MQ_DOCKER_DESKTOP: "1"
      CUSTOM_USER: ${OBSIDIAN_USER:?Set OBSIDIAN_USER in .env}
      PASSWORD: ${OBSIDIAN_PASSWORD:?Set OBSIDIAN_PASSWORD in .env}
    volumes:
      - obsidian-config:/config
    ports:
      - target: 3001
        published: "${OBSIDIAN_HOST_PORT:-3001}"
        host_ip: 0.0.0.0
    depends_on:
      plugin-setup:
        condition: service_completed_successfully

volumes:
  study:
  security:
  runner-channel:
  runner-state:
  models:
  obsidian-config:
```

<!-- COMPOSE_YAML_END -->
