# Markdown Quiz Generator

Turn Markdown notes into multiple-choice quizzes and Python fill-in-the-blank practice inside Obsidian. The plugin keeps quiz history and study progress in a Docker backend, uses Ollama for local question generation, and runs Python answers in isolated containers.

[![Watch the 54-second demo](media/demo-preview.png)](https://cdn.jsdelivr.net/gh/CerebrallQRELL/Markdown-Quiz-Generator@1.4.1/media/demo-video.mp4)

## Install

Choose one release package. Each ZIP includes its own installation guide and the demo video. See the [installation overview](INSTALLATION.md) or [Releases](https://github.com/CerebrallQRELL/Markdown-Quiz-Generator/releases).

| Package | Use it when | Guide |
| --- | --- | --- |
| Obsidian Plugin | You already have a backend, or want the plugin to initialize Local Docker. | [Install the plugin](deployment/plugin/INSTALL.md) |
| Local Docker | Obsidian and Docker run on your computer. | [Set up Local Docker](deployment/local-docker/INSTALL.md) |
| Server Docker | Obsidian runs on your computer; the backend runs on Linux or TrueNAS SCALE. | [Set up a server](deployment/server/INSTALL.md) |
| Server Docker with Obsidian | You want to use Obsidian through a browser on the server. | [Set up browser Obsidian](deployment/server-with-obsidian/INSTALL.md) |

## What it does

- Builds quizzes from tagged term–definition notes and Python code blocks.
- Generates multiple-choice questions with a local Ollama model.
- Grades Python practice in a separate, isolated runner.
- Saves quiz sessions, mastery, and review progress across restarts.

## Build and test from source

The plugin needs Node 24 and pnpm 11.25.0. The backend needs Python 3.13. Docker is needed for the full runtime.

```sh
pnpm --dir obsidian_plugin install --frozen-lockfile
pnpm --dir obsidian_plugin build
pnpm --dir obsidian_plugin test
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests
```

Run `python scripts/package_release.py` after building the plugin to create local ZIPs in `dist/`.

## Project layout

- `obsidian_plugin/`: Obsidian interface and plugin tests.
- `quiz_backend/`: API, quiz logic, storage, model integration, and runner.
- `deployment/`: complete Compose files, installers, and package guides.
- `media/`: demo video and preview image.
- `scripts/` and `tests/`: packaging, smoke checks, and automated tests.

Released packages are versioned together. Keep the plugin and backend on matching releases when updating.

See the [project documentation](https://github.com/CerebrallQRELL/Markdown-Quiz-Generator/tree/main/docs) for requirements, design, testing, and deployment.
