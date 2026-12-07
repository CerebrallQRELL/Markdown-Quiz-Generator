# Deployment Guide

The Markdown Quiz Generator can run locally or on a remote server using Docker. Installation files and instructions are available in the [GitHub repository](https://github.com/CerebrallQRELL/Markdown-Quiz-Generator).

## Deployment Options

| Option | Description |
| --- | --- |
| [Local Docker](https://github.com/CerebrallQRELL/Markdown-Quiz-Generator/blob/main/deployment/local-docker/INSTALL.md) | Obsidian and the backend run on the user's computer. |
| [Server Docker](https://github.com/CerebrallQRELL/Markdown-Quiz-Generator/blob/main/deployment/server/INSTALL.md) | Obsidian runs on the user's computer and connects to a remote backend. |
| [Server Docker with Obsidian](https://github.com/CerebrallQRELL/Markdown-Quiz-Generator/blob/main/deployment/server-with-obsidian/INSTALL.md) | Both Obsidian and the backend run on a server. Obsidian is accessed through a web browser. |

## Docker Architecture

The Docker deployment consists of four main services:

- **Backend:** Handles notes, quiz generation, grading, and study progress.
- **Ollama:** Runs the local LLMs used to generate questions.
- **Model Setup:** Downloads the required LLMs.
- **Runner:** Executes Python code inside isolated Docker containers.

Docker volumes store user progress, login information, downloaded models, and application data between restarts.

The Python sandbox has no network access and runs separately from the backend. The backend communicates with Obsidian using HTTPS.

## Server Setup

1. Install Docker and Docker Compose on a Linux server or use TrueNAS.
2. Download and extract the appropriate release package from GitHub.
3. Copy `.env.example` to `.env`.
4. Configure the server hostname, ports, and model settings.
5. Allow the backend port through the server's firewall.
6. Start the Docker containers:

```sh
docker compose pull
docker compose up -d --no-build
```

Check that the containers are running:

```sh
docker compose ps -a
```

Retrieve the generated backend login:

```sh
docker compose exec backend python -m quiz_backend.credentials --show-login
```

In the Obsidian plugin settings, select **Remote Docker Server**, enter the server's HTTPS address and login credentials, and connect.

The first startup may take longer because Ollama needs to download the models.

For TrueNAS, the provided Docker Compose YAML can be installed as a custom application.

## Configuration

The `.env` file allows users to configure the deployment without modifying the source code.

| Setting | Purpose |
| --- | --- |
| `QUIZ_HOSTNAME` | Server hostname or IP address |
| `QUIZ_BIND_ADDRESS` | Network interface used by the backend |
| `QUIZ_HOST_PORT` | Backend port |
| `QUIZ_IMAGE_TAG` | Application version |
| `OLLAMA_MODEL` | Coding question model |
| `MULTIPLE_CHOICE_MODEL` | Multiple-choice question model |
| `OLLAMA_HARDWARE` | Hardware acceleration settings |
| `SANDBOX_TIMEOUT` | Python execution time limit |
| `SANDBOX_MEMORY` | Python sandbox memory limit |
| `SANDBOX_CPUS` | Python sandbox CPU limit |
| `OBSIDIAN_USER` | Browser Obsidian username |
| `OBSIDIAN_PASSWORD` | Browser Obsidian password |

Additional settings are included in each release package's `.env.example` file.

The browser Obsidian login is separate from the backend login.

## CI/CD Pipeline

GitHub Actions automatically tests and builds the project.

The testing workflow:

- Checks Python code using Ruff.
- Runs Python and Obsidian plugin tests.
- Enforces at least 80% Python backend line coverage.
- Tests Docker sandbox isolation.
- Validates Docker Compose files.
- Builds the Obsidian plugin.
- Checks HTTPS connectivity.

Once the required tests pass, the build and release workflow creates installation packages and publishes Docker images to the GitHub Container Registry.

Version-tagged builds also publish a GitHub release.

After a successful build on `main`, the release workflow can deploy the commit-tagged backend and runner images to the production Compose host over SSH. It verifies the running backend's HTTPS certificate, authentication, Python sandbox, and Ollama connectivity before saving the new image tag. If the update or smoke test fails, it attempts to restart the previous images.

### Enable automatic deployment

- Start the existing stack from a directory containing `docker-compose.yml` and `.env`. Use the same Compose project name and volume mappings on each deploy.
- Set the repository Actions variable `PRODUCTION_SSH_TARGET` to `user@host` for an SSH account that can run Docker Compose and write to the deployment directory. The host must be reachable from GitHub Actions.
- In the `production` Actions environment, set `PRODUCTION_COMPOSE_DIR` to the absolute deployment path. Set `PRODUCTION_SSH_PORT` if SSH uses a port other than 22.
- Set the `production` environment secrets `PRODUCTION_SSH_KEY` and `PRODUCTION_SSH_KNOWN_HOSTS` to the private key and the trusted SSH host key entry.

Keep service passwords, API keys, and Cloudflare tunnel tokens in private runtime configuration. Compose files use environment references for required credentials.

## Updating the Server

1. Back up the Docker volumes.
2. Download the new release package.
3. Keep the existing configuration and volume mappings.
4. Update `QUIZ_IMAGE_TAG` to the new version.
5. Run:

```sh
docker compose pull
docker compose up -d --no-build
```

After updating, reconnect the Obsidian plugin and test both a multiple-choice question and a Python exercise.

## Rolling Back

If an update causes problems, change `QUIZ_IMAGE_TAG` back to the previous working version and restart the containers using Docker Compose.

Restore the previous Compose files or data backups if necessary.

Do not use `docker compose down -v` during normal updates or rollbacks. This deletes Docker volumes, including saved study progress and login information.
