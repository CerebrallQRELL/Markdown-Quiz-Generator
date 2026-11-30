# Run the Markdown Quiz Generator browser demo

The demo runs Obsidian, the quiz backend, and Ollama in Docker. It starts with
sample Chemistry, Biology, and Python notes. The first start downloads container images and
an Ollama model.

## Start from the demo ZIP

Install and start Docker with Linux containers and a Compose plugin that
supports `include`, then extract the complete `markdown-quiz-demo-*.zip` download.

- On Windows, run `Start-Demo.cmd` from the extracted directory.
- On macOS or Linux, run the commands below from that same directory.

```sh
sh deployment/quiz-compose.sh -f compose.yaml up -d --remove-orphans --force-recreate --wait --wait-timeout 1200
```

Open [the demo desktop](http://localhost:3180), review any Obsidian trust
prompt, and open the quiz pane from the ribbon.

The launcher and the TrueNAS GUI both pull the published `testing` demo and runner images. To deploy an exact revision on both hosts, set `QUIZ_IMAGE_TAG=sha-<full published commit SHA>` in both deployments. On TrueNAS, update the existing app so its mounted vault and study data carry over.

For live source development in a checkout, run `docker compose -f docker-compose.demo.yml -f docker-compose.demo.dev.yml up -d --build --force-recreate`. Run the regular launcher to return to the published images.

## Connect a laptop to the same backend

In the demo's `.env`, set `QUIZ_HOSTNAME` to the Docker host's LAN hostname or IP and `QUIZ_BIND_ADDRESS` to its LAN IP. The quiz API uses port 8765 by default. Recreate the stack with the same Compose command and volumes. In the extracted demo directory, run `docker compose -f compose.yaml exec backend python -m quiz_backend.credentials --show-login` to read the generated login. In the laptop plugin choose **Remote Docker Server**, enter `https://<host>:8765` and those credentials, and select **Connect**. The GUI and laptop can now alternate while retaining separate notes and quiz progress.

## Try the source notes

Open **Chemistry** for inline definitions, a labeled molarity card with detail bullets, and a plain term followed by a definition. Follow the link to **Membranes** and filter the quiz by `Biology/Transport` to practice that section. The diffusion card contains an aliased Obsidian link, and the accumulator card in **Python Input** contains a Markdown text link. The parser uses their visible labels when computing the definition hashes.

In **Python Input**, select **Practice this code** on the concentration comparison. Enter `12` and `7` on separate lines to see `inward`, then try two equal values to see `no net movement`.

## Run a terminal quiz

The running demo also supports the terminal menu, using the sample vault, Ollama
model, and execution runner. Terminal progress is stored in its own directory
on the study volume. From an extracted demo, run the following command.

```sh
docker compose -f compose.yaml exec backend python -m quiz_backend --vault /config/vault --data /data/cli
```

From the checkout, substitute `-f docker-compose.demo.yml` for `-f compose.yaml`.

## Stop the demo

Use `Stop-Demo.cmd` on Windows or run this from the extracted directory.

```sh
docker compose -f compose.yaml down --remove-orphans
```

Stopping with these commands preserves the demo's notes and progress in
Docker volumes. If startup fails, inspect the service logs.

```sh
docker compose -f compose.yaml logs backend model-setup obsidian runner
```

The demo desktop is published on loopback. Keep the demo on a trusted machine
and use the separately packaged plugin for your existing Obsidian vault.
The API sends coding exercises to a separate authenticated Unix socket runner.
Only the runner receives the Docker daemon socket.
