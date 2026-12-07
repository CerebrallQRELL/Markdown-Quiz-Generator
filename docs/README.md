# Markdown Quiz Generator

Markdown Quiz Generator turns tagged Markdown notes and Python examples into practice questions in Obsidian. Students can take multiple-choice quizzes, complete Python blanks, review feedback, and resume saved sessions. The Python backend stores progress and grades answers.

**Team:** Maxwell Chamberlain.\
**Source:** [Markdown Quiz Generator](https://github.com/CerebrallQRELL/Markdown-Quiz-Generator).\
**Live URL:** https://project.prismarinebrick.uk/

[![Watch the demo](../media/demo-preview.png)](../media/demo-video.mp4)

A local installation uses `https://127.0.0.1:8765` for its API.

## Run locally with Docker

1. Install Docker Desktop with Linux containers and Docker Compose v2. Install Obsidian Desktop 1.11.5 or later.
2. From the source repository root, run `deployment/local-docker/install-local.cmd` on Windows. On macOS or Linux, run `sh deployment/local-docker/install-local.sh --vault '/path/to/your vault'`.
3. Open the vault, enable the **Markdown Quiz Generator** community plugin, and choose **Settings -> Markdown Quiz Generator -> Backend connection -> Local Docker → Initialize**. The first setup downloads images and models.

For a manual build, run `docker compose -f deployment/server/docker-compose.yml -f deployment/local-docker/compose.local.yaml up -d --build` from the repository root. See the [user guide](user-guide.md) for the study workflow and the [deployment guide](deployment.md) for a remote server.

## Run the tests

```sh
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m unittest discover -s tests
pnpm --dir obsidian_plugin install --frozen-lockfile
pnpm --dir obsidian_plugin build
pnpm --dir obsidian_plugin test
```

Docker integration tests need a running Linux Docker daemon and `RUN_DOCKER_TESTS=1`. Full commands and latest results are in [testing](testing.md).

## Documents

- [Requirements specification](requirements.md)
- [Design and system architecture](design.md)
- [AI feature](ai-feature.md)
- [Testing and traceability](testing.md)
- [Deployment and rollback](deployment.md)
- [User guide](user-guide.md)
