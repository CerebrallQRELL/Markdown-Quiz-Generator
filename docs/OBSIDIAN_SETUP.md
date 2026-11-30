# Install Markdown Quiz Generator in Obsidian

## Plugin

Use Obsidian Desktop 1.11.5 or later. Linux desktops need a working OS keyring for persistent credentials. Obsidian introduced encryption at rest for Secret Storage in 1.11.5. [Obsidian release notes](https://obsidian.md/changelog/2026-01-20-desktop-v1.11.5/)

Extract the plugin ZIP so that `<vault>/.obsidian/plugins/markdown-quiz-generator/` contains `manifest.json`, `main.js`, `styles.css`, and `supervisor.cjs`. Keep existing `data.json` when upgrading. In Obsidian enable the plugin under **Settings → Community plugins**.

To build from source using Node and pnpm:

```sh
pnpm --dir obsidian_plugin install --frozen-lockfile
pnpm --dir obsidian_plugin build
```

Copy the four files above from `obsidian_plugin`. To generate release archives from the checkout run `python scripts/package_release.py`.

## Local Docker Desktop

1. Start Docker Desktop with Linux containers. In the project's existing `.env` set `QUIZ_DESKTOP_CONTROL=true` and `QUIZ_BIND_ADDRESS=127.0.0.1`. Keep the default project name `markdown-quiz` and host port `8765` for desktop discovery.
2. Run `docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build` from the repository root. This prepares the backend, execution runner, models and persistent volumes.
3. In **Settings → Markdown Quiz Generator**, select **Local Docker Desktop**. The plugin obtains the CA and a vault-specific client credential through the local Docker CLI.
4. Click **Test** for API, Ollama and sandbox status. Open the quiz pane via the ribbon. The first quiz uploads Markdown copies and indexes the vault.

**Start backend automatically** starts the opted-in backend at plugin load. **Stop owned backend on exit** lets the local supervisor stop the instance it started after the last local plugin client disconnects. Both settings default to off. Manual **Start** waits for readiness and **Stop** checks ownership. A backend started by Compose is externally owned. After provisioning, an administrator can run `docker compose stop backend` once to hand subsequent starts to the plugin. The runner and model service stay available between sessions. The supervisor uses the current local Docker context and requires the Docker CLI on Obsidian's PATH.

If the local supervisor cannot start with an older Obsidian installer, place a trusted Node 22 or later executable at `%USERPROFILE%/.markdown-quiz/node.exe` (Windows) or `~/.markdown-quiz/node` (macOS/Linux), then reload the plugin.

If upgrading a former Windows process watcher, exit that watcher and remove its **Markdown Quiz lifecycle** startup shortcut before enabling these controls. Stop the former Python service before binding the same port.

## Remote Docker Server

Follow the [server deployment instructions](../deployment/DEPLOYMENT.md). Select **Remote Docker Server** and enter the HTTPS origin. Obtain the CA and fingerprint from the administrator through an authenticated channel. Enter the pairing code, click **Pair**, then **Test**. Each client needs its own code. Credentials are scoped to the address, vault and TLS trust settings. Disconnect before intentionally changing those settings, then pair again. **Renew** rotates its credential. **Disconnect** revokes the credential on the server and clears its saved value. The administrator controls remote startup and shutdown.

## Coding practice

Choose a coding model in plugin settings. Enable model variations to let it change the example. Enable **Use the coding model to rank blanks** to have it recommend what to hide. Either feature works independently in sidebar quizzes and inline practice. Turning both off uses the built-in AST generator and difficulty-based selector.

| Setting | Effect |
| --- | --- |
| Allow identifier randomization | Permits coordinated changes to locally resolvable names. |
| Code variation intensity | Light, balanced and substantial allow up to 3, 7 and 12 targeted edits. |
| Default code difficulty | Easy favors operators and individual references. Medium favors calls, arguments and calculations. Hard favors conditions, loop logic and compound expressions. |
| Minimum and maximum blanks | Bound the number of blanks from 1 to 12. A block must have enough independent locations to meet the minimum while leaving context visible. |
| Maximum cached variations per example | Keeps 1 to 12 validated entries per source. The default is 3. |
| Generation retries | Allows 0 to 5 additional model attempts after a failed proposal. The default is 2. |

When a program needs input, choose **Run answer** and enter each response in the Python terminal as the program requests it. Generated exercises and study progress are saved by the backend. The Python fences in your note stay intact.

## API models

Open **API settings** to enter your session API key and manage models for the configured OpenAI-compatible endpoint. The list starts with `gpt-4o-mini`. Select an **API** entry in the multiple-choice or coding model dropdown to use it for a new quiz or regeneration.

## Upgrade existing progress

Existing Docker study volumes and plugin vault keys retain their original identities. Upgrade with the same Compose project name and volumes. Keep a copy of the original plugin settings, including `vaultKey` and `sessionIds`. Remote clients pair once after updating the backend and plugin.

For a former host-Python installation, perform the import **before the first sync or vault connection**. Stop the old backend, back up its entire data folder, and identify the directory under `backend/data/vaults/` containing this vault's `terms.json` or `code_quizzes.json`. Use that directory and the existing `vaultKey` from plugin `data.json` in the following command. Run it after building the image, with the destination backend stopped.

```sh
docker compose stop backend
docker compose run --rm --no-deps -v "/absolute/path/to/old/vault-data:/legacy:ro" --entrypoint python backend -m quiz_backend.migrate "VAULT_KEY"
docker compose start backend
```

On Windows use an absolute Windows path in the quoted mount argument. The importer validates JSON, stages a byte-preserving copy and refuses an existing destination. It retains sessions, attempt journals, mastery, scheduler history and unknown JSON fields. The first sync rebuilds Markdown copies from Obsidian. Keep the original backup until you have checked your progress in the plugin.
