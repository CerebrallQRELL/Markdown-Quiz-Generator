# Markdown Quiz Generator architecture

The Python backend owns source material, quiz decisions, grading, and progress.
The Obsidian plugin provides the sidebar, inline practice, and vault change
notifications. The standalone CLI shares the parser, storage, and quiz rules.

| Component | Source location | Responsibility |
| --- | --- | --- |
| Obsidian client | `obsidian_plugin/src` | Sends vault and quiz requests to the backend and renders session state. |
| HTTP API | `quiz_backend/api.py` | Resolves vault context and connects source and quiz operations to the client. |
| Markdown and persistence | `quiz_backend/notes` | Extracts study definitions, tags, and Python fences. Preserves source identity and writes study state. |
| Quiz engine | `quiz_backend/quiz` | Selects material, prepares questions, checks answers, and updates schedules. |
| External services | `quiz_backend/services` | Interacts with models and provides restricted execution for Python exercises. |
| Command line | `quiz_backend/main.py` | Supports interactive terminal review and local source management. |

## Study flow

The parser assigns identities to material extracted from a note. The backend
uses those identities for quiz selection, mastery, and review history. The API
returns session state to Obsidian, and answers are submitted for grading on the
backend. A single pending attempt journal makes answer progress and request
receipts recover together under the vault's one-writer lock. A source revision
check refreshes stale questions before returning a resumed session.

Ollama or an approved HTTPS provider can generate multiple-choice distractors.
For programming variants, the backend advertises AST targets, applies typed
model edits, checks their effect in the runner, and uses execution results as
the grading reference. Offline exercises remain available. An incremental sync
can queue Ollama work using a copy of just the affected study item. Publication
rechecks the source revision under the vault lock.

## Coding exercise generation

Sidebar and inline sessions call `coding_instance` with the source block, selected model, configured imports, stdin, difficulty and generation preferences. The CLI adapts the same pipeline to its saved single-blank format. Sidebar practice can display a final function call's return value. Inline practice preserves the note's layout when the variation can be applied as token substitutions.

1. The backend publishes numbered AST targets for bindings, literals, operators and expressions. The model proposes related edits or a complete program and may supply a short description. The backend applies expression edits first and resolves identifier edits across lexical scopes, closures, comprehensions and direct keyword calls. It reserves names involved in dynamic lookup, external APIs and ambiguous calls.
2. The backend checks syntax, references, the source's programming constructs and a normalized AST fingerprint. The fingerprint ignores formatting, identifier spelling and inert edits. A meaningful change may produce the same output. The runner executes each new complete program twice under the quiz configuration. The saved solutions must reconstruct those exact bytes. Simple numeric stdin and arithmetic functions can supply additional cases, each checked twice in Docker.
3. The backend enumerates nonoverlapping choices from potentially overlapping candidate spans. When ranking is enabled, the model sees the complete program, its learning objective, the requested difficulty and candidate IDs. It supplies priorities and difficulty classifications. The backend samples using these weights and favors unseen blank configurations. Each presentation retains enough visible code to place the missing expressions in context.
4. The vault's code record stores a bounded pool with complete programs, binding maps, ranked spans, verified output, additional cases and recent blank configurations. Reuse depends on the source content, model, execution settings, imports, stdin and variation preferences. The generator fills the pool, rotates the least recently used entries and requests more diversity after repeated presentations. Suspended sessions retain their original blanks and answers.
5. Grading reconstructs the submitted program and runs it against the primary and applicable additional cases. Equivalent solutions can earn credit. A silent inline snippet with no observable test case retains source-based grading. Programs awaiting stdin stay outside the validated pool.

Model requests log their stage and duration. Rejected proposals supply validation feedback for the next attempt. A failed generation can reuse a validated entry or invoke the built-in generator. Unrankable model responses use the local selector. Logs record the selected IDs, mappings, fallback reasons and runner status without dumping provider credentials or program transcripts.

## Deployment and packaging

The plugin uses HTTP Basic authentication over verified HTTPS. For a private deployment it retrieves the public CA from `/api/v1/auth/authority` and verifies its HMAC-SHA256 with the generated 256-bit password before making authenticated requests. Readiness and the public CA are available before login. The server stores the account on its private security volume.

Each Obsidian vault has a device-local installation ID. On connection the backend resolves that ID to its study directory and returns an opaque, process-local lease. Another installation can take over with its own lease. A stale request reconnects before dispatch, and each operation holds a reference to its own vault for its entire lifetime. Passive health checks leave the active lease alone.

The desktop supervisor communicates over a per-user named pipe or Unix socket. Local clients hold a connection for their lifetime. The supervisor serializes Docker commands, records the exact container ID and startup timestamp it owns, and checks both before shutdown. Remote sessions have no lifecycle control. Only the isolated execution runner mounts the Docker socket.

The demo supplies its desktop with its server login on a dedicated volume. Both demo and production start the same TLS bootstrap and API. The CLI runs inside the image and calls the same Python domain services. Use separate CLI study storage when the API is running.

See the [Obsidian installation and migration guide](OBSIDIAN_SETUP.md) and [server deployment guide](../deployment/DEPLOYMENT.md).
