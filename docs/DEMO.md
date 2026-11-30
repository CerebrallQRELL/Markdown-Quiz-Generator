# Run the Markdown Quiz Generator browser demo

The demo runs Obsidian, the quiz backend, and Ollama in Docker. It starts with
sample Biology and Python notes. The first start downloads container images and
an Ollama model.

## Start from the demo ZIP

Install and start Docker with Linux containers and a Compose plugin that
supports `include`, then extract the complete `markdown-quiz-demo-*.zip` download.

- On Windows, run `Start-Demo.cmd` from the extracted directory.
- On macOS or Linux, run the commands below from that same directory.

```sh
sh deployment/quiz-compose.sh -f compose.yaml up -d --build --force-recreate --wait --wait-timeout 1200
```

Open [the demo desktop](http://localhost:3180), review any Obsidian trust
prompt, and open the quiz pane from the ribbon.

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
