# Markdown Quiz Generator

Markdown Quiz Generator turns tagged Markdown definitions and Python examples into quizzes in Obsidian. The sidebar and inline exercises share one Docker backend for parsing, grading, mastery, scheduling, model generation and study history.

## Run with your own vault

Install Obsidian Desktop 1.11.5 or later. Extract the plugin release into your vault's `.obsidian/plugins` folder and enable **Markdown Quiz Generator**. To use this checkout, build the plugin and copy the four install files listed in the [Obsidian setup guide](docs/OBSIDIAN_SETUP.md).

For **Local Docker Desktop**, start Docker Desktop with Linux containers. Copy `.env.example` to `.env` and set `QUIZ_DESKTOP_CONTROL=true` to allow the plugin to start the provisioned backend. From the repository root run:

```sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
docker compose logs --tail 30 backend
```

Select **Local Docker** in plugin settings and click **Connect**, then **Test Connection**. Start a quiz to sync the vault. Initial model downloads can take several minutes.

For **Remote Docker Server**, download [the raw Compose YAML](https://raw.githubusercontent.com/CerebrallQRELL/Markdown-Quiz-Generator/main/docker-compose.yml) directly from GitHub, or use the server ZIP from [GitHub Releases](https://github.com/CerebrallQRELL/Markdown-Quiz-Generator/releases). The Compose file pulls the API and runner from GHCR. The [deployment guide](deployment/DEPLOYMENT.md) covers Linux and TrueNAS installation, server login and backups.

## Try the sample vault

To run Obsidian itself on a server and open it in a browser, install the [desktop Compose YAML](docker-compose.truenas-gui.yml). The [server instructions](deployment/DEPLOYMENT.md#run-obsidian-in-a-browser-on-the-server) cover the hostname, password and first model download.

With Docker Desktop running, open **Start-Demo.cmd** on Windows. On macOS or Linux run `docker compose -f docker-compose.demo.yml up -d --remove-orphans`. Open [the sample desktop](http://localhost:3180). The bundled plugin signs in automatically. A laptop can use the same backend login and keep its own notes and progress. **Stop-Demo.cmd** stops the demo and preserves progress. See the [demo guide](docs/DEMO.md) for terminal quizzes and development options.

Multiple-choice generation defaults to Qwen2.5 3B. Additional models can be installed in the plugin's generation settings. For coding practice, the selected model can vary a Python example and rank educational blanks. Each option can be enabled independently. Docker verifies the complete program and grades completed answers. Cached programs receive a fresh blank selection on each presentation. See [coding practice settings](docs/OBSIDIAN_SETUP.md#coding-practice) and the [generation pipeline](docs/ARCHITECTURE.md#coding-exercise-generation).

## Verification

GitHub Actions runs the Python and Obsidian plugin tests on pushes and pull requests. You can also run **Tests** manually from the **Actions** tab. The release workflow waits for these checks and the standalone Compose check before publishing images.

Run `pnpm --dir obsidian_plugin build` and `pnpm --dir obsidian_plugin test` after installing plugin dependencies. Python tests live in `tests/`. Install development tools with `python -m pip install -r requirements-dev.txt` and run `python -m unittest discover -s tests`. Set `RUN_DOCKER_TESTS=1` with Docker available to include sandbox integration tests. Run `python scripts/smoke_http.py` for the HTTPS smoke test. The complete local test container is available with `docker compose -f docker-compose.yml -f docker-compose.dev.yml run --rm --build tests`.

For the architecture changes, file inventory and verification limits, see the [1.4.0 refactor report](docs/DOCKER_REFACTOR.md).
