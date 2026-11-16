# Markdown Quiz Generator

## Installation

1. Install and start Docker Desktop with Linux containers enabled.
2. Download this repository using **Code → Download ZIP** and extract it.
3. Open the extracted folder and double-click **Start-Demo.cmd**.
4. Open [http://localhost:3180](http://localhost:3180) in your browser.
5. Review any first-run Obsidian prompts, then open the Quiz pane using the brain icon.

The first start downloads the required images and AI model and may take several minutes.
Obsidian, the backend, and Ollama run in Docker; no separate Python or Node.js installation is needed.

To stop, double-click **Stop-Demo.cmd**. Your notes and quiz progress are saved.

Closing the Obsidian window reopens it automatically after a few seconds so the
browser does not stay on an empty black desktop.

### macOS or Linux

With Docker and Docker Compose installed, run this from the extracted folder:

```sh
docker compose -f docker-compose.demo.yml -f docker-compose.demo.dev.yml up -d --build --force-recreate --wait
```

Open [http://localhost:3180](http://localhost:3180). To stop:

```sh
docker compose -f docker-compose.demo.yml -f docker-compose.demo.dev.yml down --remove-orphans
```

For installation in your existing Obsidian app, see [Obsidian setup](docs/OBSIDIAN_SETUP.md).
