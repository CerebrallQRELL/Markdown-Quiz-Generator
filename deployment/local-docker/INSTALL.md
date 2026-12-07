# Local Docker installation

Use this when Obsidian and Docker run on the same desktop. You need a 64-bit Windows, macOS, or Linux computer, internet access for the first download, several GB of free disk space, and an existing Obsidian vault. GPU is preferred local LLM generation. for The installer can install Docker and Obsidian on supported systems. [Watch the demo](https://cdn.jsdelivr.net/gh/CerebrallQRELL/Markdown-Quiz-Generator@1.4.1/media/demo-video.mp4).

## Install

Extract `markdown-quiz-local-docker-1.4.1.zip`. From its top-level folder, run the command for your system. **Replace the example vault path** with your own folder.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\deployment\local-docker\install-local.ps1 -VaultPath 'C:\path\to\your\vault'
```

```sh
sh deployment/local-docker/install-local.sh --vault '/path/to/your vault'
```

The installer builds the backend and plugin, downloads the Ollama models, places the plugin in the vault, and connects it to `https://127.0.0.1:8765`. If Obsidian asks, open that same vault and enable community plugins. The complete CPU Compose file below is also in `deployment/local-docker/docker-compose.yml`. Run manual Compose commands from the extracted top-level folder:

```sh
docker compose -f deployment/local-docker/docker-compose.yml up -d --build
docker compose -f deployment/local-docker/docker-compose.yml ps -a
docker compose -f deployment/local-docker/docker-compose.yml stop
docker compose -f deployment/local-docker/docker-compose.yml up -d --build
```

The last command updates containers after you extract a newer package over the **same project directory**. Keep the named volumes. For a manual plugin install, select **Local Docker** in plugin settings and click **Connect**. The local backend stays on loopback port `8765`.

## Complete Docker Compose YAML

Save as `deployment/local-docker/docker-compose.yml` if you are creating the file yourself. The package already includes it. The backend and runner are built locally from this package; Ollama uses a pinned stable image.

<!-- COMPOSE_YAML_BEGIN -->

```yaml
name: markdown-quiz

services:
  backend:
    image: markdown-quiz-backend:1.4.1
    pull_policy: build
    build:
      context: ../..
      dockerfile: deployment/images/Dockerfile
      target: backend
    labels:
      org.markdown-quiz.desktop: "true"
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
    image: markdown-quiz-runner:1.4.1
    pull_policy: build
    build:
      context: ../..
      dockerfile: deployment/images/Dockerfile
      target: runner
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

## Troubleshooting

| Problem | Try this |
| --- | --- |
| Docker command fails | Start Docker Desktop and check `docker info` and `docker compose version`. |
| Plugin cannot connect | Confirm the backend is running with `docker compose -f deployment/local-docker/docker-compose.yml ps -a`, then use **Test Connection**. |
| First start takes a long time | Model downloads take several minutes. Check `docker compose -f deployment/local-docker/docker-compose.yml logs model-setup ollama`. |
