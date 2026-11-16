# Local and server setup (1.3.9)

## Local Windows package
Extract the **markdown-quiz-local-1.3.9.zip** download. In PowerShell, run `./deployment/install-local.ps1`. If PowerShell blocks a downloaded file, review it then use `Unblock-File ./deployment/install-local.ps1` under your normal execution policy. `-PlanOnly` prints the plan without changing the computer.

Setup installs Python 3.13, Ollama, and Docker Desktop via Windows Package Manager, starts the services, pulls the Python sandbox image and qwen2.5-coder:7b model. Internet and sufficient disk/RAM are required. Windows App Installer/winget is a prerequisite. Docker may need WSL, enabled virtualization, an administrator prompt, license acceptance, or a restart. Rerun setup after completing those OS steps. This is an online setup bundle, not a portable Docker engine or offline model download. Logs are in `%LOCALAPPDATA%/MarkdownQuizSetup`.

Copy `markdown-quiz-generator` into `<your vault>/.obsidian/plugins/` and enable it. Restart Obsidian after installation so PATH refreshes. Choose **Local computer**, backend `http://127.0.0.1:8765`, then **Start backend**. If Python is not found, select its executable in settings. Use the Ollama model dropdown after the backend starts. Existing JSON answers are reused; missing distractors alone require generation.

Start backend replaces a different bundled backend version through its local restart endpoint. For old versions without that endpoint, Windows verifies that the listening process is Python running this plugin folder's exact backend.py before stopping it. Unrelated services/other installations must be stopped manually. Server mode only checks connectivity; it never stops a remote service.

## Server package
Extract **markdown-quiz-server-1.3.9.zip** (or clone this GitHub repository). With Docker and Compose installed, copy `.env.example` to `.env` and run from the project root:

```sh
docker compose up --build
```

It builds the API, starts Ollama, prepares the sandbox image, pulls the model, and creates a random token and private HTTPS CA in the `security` Docker volume. Python and OpenSSL run inside Docker. Leave `QUIZ_API_TOKEN` blank for a generated token, or set at least 32 random ASCII characters in `.env`. Read the token with `docker compose exec backend cat /certs/token`. Restarting preserves credentials and study/model volumes; server certificates renew at startup when less than 30 days remain. Restart at least yearly for certificate renewal. This is a single trusted-user deployment. Obsidian remains a separately installed desktop UI, an exception to the course's Docker-only requirement.

The API uses TLS 1.2 or newer and binds to server loopback only. Export its public CA with `docker compose cp backend:/certs/ca.crt ./quiz-ca.crt`, securely copy it to the client, and trust this CA in your operating system's certificate store. Do not copy private keys. For an SSH connection, keep this tunnel open:

```sh
ssh -N -L 8766:127.0.0.1:8765 YOUR_USER@YOUR_SERVER
```

In Obsidian choose **Server**, URL `https://127.0.0.1:8766` for SSH or `https://127.0.0.1:8765` on the Docker host, and paste the token into **Backend token (session only)**. Enter it again after reopening Obsidian. For internet access, use the Cloudflare Tunnel configuration below. Do not expose port 8765 directly to the internet or disable certificate verification.

Server mode uploads Markdown copies from the active vault (up to 800 KB per note; 20,000 notes), then reconciles removed notes after a successful full upload. It never reads a client-specified server path or writes answers back to the Obsidian vault. Notes are stored in the server's study volume, separated by a random vault key persisted in plugin settings. Treat that key and the server token as private. Duplicate vault keys share study data: keep the plugin data when reinstalling, but do not copy it to unrelated vaults. Attachments and plugin files are not uploaded. Back up the study and security volumes and .env securely. TLS protects traffic; stored notes and backups still need host/disk protection. A rescan retries incomplete uploads.

The trusted backend has Docker socket access to create restricted sibling sandbox containers. Student containers receive no socket or vault mounts, no network, a read-only root, unprivileged UID, resource limits, and execution timeout. Run this stack on a dedicated trusted host; Docker socket access is administrative authority. Ollama is internal to the Compose network. CPU inference is the default; provision appropriate RAM for your model.

Update by replacing package code and running `docker compose up -d --build`. The optional Linux wrapper `sh deployment/setup-server.sh` runs the same stack in the background. Stop with `docker compose down` (without `-v` to preserve data). Add models using `docker compose exec ollama ollama pull MODEL`, then reopen plugin settings. Inspect initial model setup using `docker compose logs model-setup`.

### Cloudflare Tunnel later

Run `cloudflared` on the same host as Docker. After creating your named tunnel and DNS route, add this ingress rule to its configuration (replace the hostname and absolute CA path):

```yaml
ingress:
  - hostname: quiz.example.com
    service: https://127.0.0.1:8765
    originRequest:
      originServerName: localhost
      caPool: /absolute/path/to/quiz-ca.crt
      noTLSVerify: false
  - service: http_status:404
```

Keep your tunnel ID and credentials configuration as supplied by Cloudflare. Copy `ca.crt` to a location readable by the `cloudflared` service and use that path in `caPool`; keep both private keys on the server. The public HTTPS URL uses Cloudflare's browser-trusted certificate, so Obsidian does not need your local CA for this connection. Keep backend token authentication enabled. See [Cloudflare's tunnel setup](https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/create-local-tunnel/) and [origin TLS settings](https://developers.cloudflare.com/tunnel/reference/origin-parameters/).

Official runtime instructions: https://docs.docker.com/desktop/setup/install/windows-install/ and https://docs.ollama.com/docker

## Programs using input()
Before starting Coding or inline practice, enter one response per line in **Program input**. For two numeric prompts, enter `5`, a newline, then `4`. The same input is shown with the question and used for expected output and every retry. Use Start over to change it. Missing lines produce an actionable message. Input is saved in plugin settings/session data; do not use secrets. Source notes remain unchanged.

Silent code blocks are skipped during coding-question preparation without changing mastery. Remaining matching blocks fill the requested count where available. Bare expressions are no longer automatically wrapped in print(); use explicit output for a quiz question. The pre-start count is a candidate count; output is checked inside the sandbox when preparing each question.

## Choosing an LLM
Expand **Generation settings** in the quiz menu or during a quiz to choose the generation source and Multiple Choice model. The model picker lists the connected Ollama service’s installed models. Use **Refresh models** after installing another model, or choose **Enter model name…** to enter one manually. Saved models remain selectable when the list cannot load; Ollama must be running with that model installed to generate questions. The section remembers whether it is expanded. Selection is saved and applied with the next start/regenerate request; existing cached answers are preserved. Regeneration is available before answering a question. Multiple-choice regeneration uses that model. Coding regeneration currently uses the deterministic Python variation generator and remains available without Ollama.

### Separate model preferences
Multiple Choice model and Coding model are saved independently in plugin settings. The quiz menu shows the active type; regeneration and inline practice use the actual question type. Existing installations fall back to the previous shared preference until each type is changed. Sessions retain their own model for subsequent questions and regeneration. Coding still uses the built-in Python generator; its saved LLM preference does not change that implementation.
