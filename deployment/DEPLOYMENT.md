# Docker server deployment

Use a Linux Docker host with Docker Compose v2. From a persistent directory, download the standalone YAML and environment template directly from the repository.

```sh
repo=https://raw.githubusercontent.com/CerebrallQRELL/Markdown-Quiz-Generator
ref=main
curl --fail --location "$repo/$ref/docker-compose.yml" --output docker-compose.yml
curl --fail --location "$repo/$ref/.env.example" --output .env.example
cp -n .env.example .env
```

For a versioned install, set `ref` to a published release tag before downloading and set `QUIZ_IMAGE_TAG` to the same tag in `.env`. You can also extract `markdown-quiz-server-<version>.zip` into the deployment directory. [GitHub Releases](https://github.com/CerebrallQRELL/Markdown-Quiz-Generator/releases)

Release automation publishes the backend and runner images for Linux amd64 after the Python and plugin checks pass. Versioned releases publish matching version tags and update `latest`. Manually dispatched branch builds publish `sha-<full commit SHA>`. Use the same tag for both images by setting `QUIZ_IMAGE_TAG`. If the packages are private, sign in on the host with `docker login ghcr.io` using a GitHub token with `read:packages` and access to both packages. Public packages support anonymous pulls.

## Start an HTTPS server

Create DNS pointing to the Docker host. In the project's `.env`, set these values using your own hostname and the host interface you intend to publish.

```dotenv
QUIZ_HOSTNAME=quiz.example.org
QUIZ_BIND_ADDRESS=0.0.0.0
QUIZ_HOST_PORT=8765
QUIZ_IMAGE_TAG=latest
```

For upgrades, set `QUIZ_IMAGE_TAG` to the matching version shown on the release. Bind to a LAN or VPN interface when possible and allow the configured TCP port through the firewall for your clients. The default binding is loopback.

```sh
docker compose pull
docker compose up -d --no-build
docker compose ps -a
docker compose logs --tail 30 backend
docker compose cp backend:/certs/ca.crt ./quiz-ca.crt
```

The backend generates a private CA, a hostname-valid server certificate, and a ten-minute pairing code. Logs show the HTTPS endpoint, leaf certificate SHA-256 fingerprint and code. Send the **public** CA certificate and fingerprint to the client through a trusted channel. In Obsidian select **Remote Docker Server**, enter `https://quiz.example.org:8765`, paste the CA, optionally pin the leaf fingerprint, enter the code, and click **Pair**. The client validates the chain, hostname and any configured pin before sending credentials or vault data.

Each successful pairing consumes its code. Eight failed attempts exhaust it. To pair another device or replace an expired code without restarting the service:

```sh
docker compose exec backend python /app/bootstrap_server.py --pair
```

The new code appears in that command's terminal output and supersedes the previous code. **Renew** and **Disconnect** affect the current credential. Restarting the backend preserves valid clients. For a lost device, run `docker compose exec backend python -m quiz_backend.credentials --revoke-all` and re-pair the devices you trust.

With a publicly trusted reverse proxy, use its HTTPS origin and leave the plugin CA field empty. Configure the proxy's upstream to use HTTPS, verify the generated CA, and match its upstream hostname. Pin the certificate actually presented to Obsidian. The backend fingerprint applies to direct TLS connections. Generated leaf certificates renew on startup when fewer than 30 days remain. Verify any new fingerprint before updating a pin.

## TrueNAS

On Docker-based TrueNAS SCALE 24.10 or later, configure an Apps pool and choose **Apps → Discover Apps → Install via YAML**. Use `markdown-quiz` as the app name and paste the raw repository YAML into **Custom Config**. Replace the defaults for `QUIZ_HOSTNAME`, `QUIZ_BIND_ADDRESS`, `QUIZ_HOST_PORT` and `QUIZ_IMAGE_TAG` directly in the pasted YAML. Replace the port in both `QUIZ_PUBLIC_PORT` and `ports` if you change it. Use the host-shell installation above with an `.env` on a persistent dataset if you need authenticated GHCR pulls or prefer managing the stack from the CLI. Start one instance with either method. [Raw Compose YAML](https://raw.githubusercontent.com/CerebrallQRELL/Markdown-Quiz-Generator/main/docker-compose.yml) · [TrueNAS custom app guide](https://apps.truenas.com/managing-apps/installing-custom-apps/)

The Compose file uses CPU Ollama by default and preserves downloaded models. The API can be healthy during the initial downloads. Check `model-setup` for successful completion. Keep `ollama` and `runner` unexposed. To update, select a new matching release tag, pull the images and recreate the services with the same Compose project name and volumes.

For a host with GPU support, apply the appropriate [Ollama hardware settings](https://github.com/CerebrallQRELL/Markdown-Quiz-Generator/blob/HEAD/deployment/compose.ollama-hardware.yaml) to the `ollama` service, using an additional Compose override or editing the TrueNAS YAML. Keep the device mappings scoped to `ollama`. For ROCm, select `ollama/ollama:rocm` with `QUIZ_OLLAMA_IMAGE`.

## Persistence and backup

The named study volume contains `/data/notes` and per-vault JSON under `/data/vaults`. The security volume at `/certs` contains the CA, private keys and hashed client credentials. Back up both, along with the plugin's vault key. The runner keeps its image registry in `runner-state`. Include that volume in server backups when you use custom sandbox library images. Stop writers during a backup. The following POSIX-shell example backs up study data and credentials.

```sh
mkdir -p "$HOME/quiz-backups"
docker compose stop backend
docker compose run --rm --no-deps -v "$HOME/quiz-backups:/backup" --entrypoint sh backend -c 'umask 077 && tar czf "/backup/quiz-$(date +%Y%m%d-%H%M%S).tgz" /data /certs'
docker compose start backend
```

Keep archives encrypted and restrict access. Restore into **fresh** study and security volumes with the backend stopped, extracting the archive at the container root so `data/` and `certs/` return to their mounted locations. Back up the original Markdown vault separately. `docker compose down` preserves named volumes. The `-v` flag deletes them. Model downloads use a separate cache volume.

## CLI and troubleshooting

Run `docker compose exec backend python -m quiz_backend --vault /sample --data /data/cli` to use the terminal with example notes and its own progress. To use another source, mount it read-only in a one-off Compose CLI container. Use a separate CLI data directory to avoid concurrent writers to a plugin database.

| Symptom | Check |
| --- | --- |
| Docker unavailable or backend missing | Run `docker info` and `docker compose ps -a`. Start Docker Desktop and provision the project once. |
| TLS verification fails | Check the URL, server clock, public CA and pinned leaf. For a renamed host, set the hostname and recreate the backend. |
| Pairing rejected | Issue a fresh code on the server. Check OS keychain availability if saving the credential fails. |
| Model or sandbox offline | Inspect `docker compose logs model-setup ollama runner`. The API can be ready during model downloads. |
| Local Stop refused | Another local plugin client is connected, the backend is externally owned, or its container was restarted independently. The administrator can inspect Compose state. |

## Security boundary

The API handles notes and model requests for one trusted user and their devices. Paired devices share that user's access. Uploaded Markdown and study files are stored on disk. Restrict host, volume, log and backup access accordingly. Only allow trusted plugins in paired Obsidian vaults.

The API has an authenticated private Unix socket to the fixed-function execution runner. The runner has no network and is the only application service with Docker daemon access. Quiz submissions run in disposable restricted containers. Docker administration remains a host-level privilege. The desktop lifecycle supervisor accepts local IPC and acts only on the designated Compose backend. Remote connections never create a supervisor. For cloud generation, configure approved hosts in `QUIZ_CLOUD_HOSTS` and enter provider keys in the plugin's session controls.
