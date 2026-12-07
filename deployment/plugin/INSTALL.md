# Install the Obsidian plugin

Use Obsidian Desktop **1.11.5 or newer**. Download `markdown-quiz-generator-1.4.1.zip` from [GitHub Releases](https://github.com/CerebrallQRELL/Markdown-Quiz-Generator/releases), or use the local copy in `dist/plugin/`. [Watch the demo](https://cdn.jsdelivr.net/gh/CerebrallQRELL/Markdown-Quiz-Generator@1.4.1/media/demo-video.mp4).

1. Close Obsidian. Extract the ZIP. Copy its `markdown-quiz-generator` folder into `<your vault>/.obsidian/plugins/`. The resulting folder must contain `main.js`, `manifest.json`, `styles.css`, and `supervisor.cjs`. Keep any existing `data.json` when updating.
2. Open the vault. Go to **Settings → Community plugins**. Turn off Restricted Mode if prompted, then enable **Markdown Quiz Generator**.
3. Open **Settings → Markdown Quiz Generator → Backend connection**. For a backend on this computer, choose **Local Docker** and click **Initialize**. Follow Docker Desktop prompts; the first model download can take several minutes. For a Linux or TrueNAS server, choose **Remote Docker Server**, enter its `https://HOST:8765` URL and the generated username and password, then click **Connect**.
4. Click **Test Connection**. Open the **Quiz** pane from the ribbon.

On Windows, the plugin folder is `C:\path\to\your\vault\.obsidian\plugins\markdown-quiz-generator`. Replace `C:\path\to\your\vault` with your vault folder.

## Troubleshooting

| Problem | Try this |
| --- | --- |
| Plugin is missing | Check the exact folder path and that `manifest.json` is directly inside it. Restart Obsidian and enable community plugins. |
| Local backend is unavailable | Start Docker Desktop, then click **Initialize** again. |
| Server connection fails | Check the HTTPS URL, port, server hostname, and generated login. Run `docker compose ps -a` on the server. |
| Quizzes have no model | Wait for the model download; inspect `docker compose logs model-setup ollama`. |
