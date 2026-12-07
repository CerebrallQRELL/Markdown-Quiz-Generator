# Testing and Traceability

## Test Strategy

The project uses automated and manual testing to make sure the Python backend, Obsidian plugin, and Docker deployment work correctly.

- **Unit testing:** Tests individual functions, Markdown parsing, quiz generation, grading, and storage.
- **Integration testing:** Tests communication between components and Docker sandbox execution.
- **Plugin testing:** Tests the interface, settings, connections, and quiz interactions.
- **Build and lint testing:** Checks for coding errors and build problems.
- **Smoke testing:** Verifies that the HTTPS server and its main features work.
- **Acceptance testing:** Tests the application with users in a real environment.

GitHub Actions automatically runs tests and validates builds when changes are pushed to the repository.

## Testing Tools

| Tool | Purpose |
|---|---|
| Python unittest | Backend and API testing |
| Coverage.py | Python backend line coverage |
| Node.js test runner | Obsidian plugin testing |
| Ruff | Python linting |
| TypeScript | Plugin type checking |
| Docker | Integration and sandbox testing |
| OpenSSL | HTTPS testing |
| GitHub Actions | Automated testing and builds |

## How to Run Tests

Run the following commands from the project repository.

### Install Dependencies

```bash
python -m pip install -r requirements-dev.txt
pnpm --dir obsidian_plugin install --frozen-lockfile
```

### Python Unit and API Tests

```bash
python -m unittest discover -s tests -v
```

GitHub Actions fails below 80% backend line coverage. To run the coverage check locally:

```bash
python -m coverage run -m unittest discover -s tests -v
python -m coverage report --show-missing
```

### Docker Integration Tests

Docker must be running.

Windows:

```powershell
$env:RUN_DOCKER_TESTS='1'
python -m unittest discover -s tests -v
```

Linux/macOS:

```bash
RUN_DOCKER_TESTS=1 python -m unittest discover -s tests -v
```

### Plugin Tests

```bash
pnpm --dir obsidian_plugin test
```

### Plugin Build

```bash
pnpm --dir obsidian_plugin build
```

### Python Linting

```bash
python -m ruff check .
```

### Docker Configuration

```bash
docker compose -f deployment/server/docker-compose.yml -f deployment/local-docker/compose.local.yaml config --quiet
```

### HTTPS Smoke Test

```bash
python scripts/smoke_http.py
```

### Release Packaging

```bash
python scripts/package_release.py
```

## Latest Test Results

The latest GitHub Actions results were checked on December 6, 2026, on the main branch at commit `bcc4dad`.

| Test | Result |
|---|---|
| Python and Docker integration tests | 236 passed, 0 failed |
| Plugin Node.js tests | 10 passed, 0 failed |
| Plugin frontend tests | Passed |
| Plugin build | Passed |
| Plugin dependency audit | Passed; no known vulnerabilities found |
| Python linting | Passed |
| Local Docker configuration | Passed |
| Production Docker configuration | Passed |
| HTTPS smoke test | Passed |
| Release packaging and image publication | Not run in this test workflow; handled by the separate build and release workflow |
| Public deployment | Manual deployment; live access was not verified by this CI run |
| Formal user acceptance testing | Completed |

All three jobs in this GitHub Actions run passed. The run verifies automated checks only; it does not verify a live public deployment.

[GitHub Actions Test Results](https://github.com/CerebrallQRELL/Markdown-Quiz-Generator/actions/runs/47720601475)

## Release and Secret Checks

The local backend test run measured 82.87% line coverage against the 80% minimum.

All four published [1.4.1 installation ZIPs](https://github.com/CerebrallQRELL/Markdown-Quiz-Generator/releases/tag/1.4.1) passed integrity checks. The standalone plugin files passed manifest and JavaScript checks in a fresh vault. The three Docker packages passed HTTPS backend smoke tests using fresh volumes and `qwen2.5:0.5b` as the test model. Local Docker installed the plugin into a fresh vault, and Server Docker with Obsidian served its browser interface and enabled the plugin in its fresh vault.

The current Docker YAML and Git history scan found no committed credentials. The four scanner matches were test client identifiers.

## Acceptance Testing Results

Acceptance testing was completed using the application. Testing focused on the usability of the Obsidian plugin and its ability to turn Markdown notes into interactive study material.

| Testing Area | Expected Behavior |
|---|---|
| Backend connection | Connect to the deployed HTTPS server |
| Note synchronization | Import tagged study material |
| Multiple-choice quizzes | Generate questions, grade answers, and provide feedback |
| Python exercises | Generate exercises, execute code, and provide feedback |
| Session recovery | Resume unfinished quizzes |
| Plugin interface | Allow users to navigate quizzes and change settings |

Formal user acceptance testing was completed. Individual participant feedback is not included in this report.

## Final Traceability Matrix

The traceability matrix connects the project requirements to the tests or other evidence used to verify them.

| Requirement | Test or Evidence | Status |
|---|---|---|
| FR-101–106 | API, Markdown parser, and vault sync tests | Covered |
| FR-201–206 | Markdown, frontmatter, and code parsing tests | Covered |
| FR-301–306 | Quiz, distractor, and tag tests | Covered |
| FR-321–326 | Coding exercise and Docker sandbox tests | Covered |
| FR-341–350 | LLM generation, validation, and retry tests | Covered |
| FR-401–411 | Quiz engine, API, and plugin UI tests | Covered |
| FR-501–505 | Storage and session recovery tests | Covered |
| FR-801 | API and workspace separation tests | Covered |
| FR-802–803 | Quiz and question regeneration tests | Covered |
| FR-804 | Session freshness tests | Covered |
| FR-805 | Model download tests | Covered |
| FR-806 | Coding generation and plugin tests | Covered |
| FR-807 | Plugin lifecycle tests | Covered |
| FR-808 | Mobile apps, collaboration, and essay grading | Removed from scope |
| NFR-01–05 | Parser, API, and performance-related tests | Partially verified |
| NFR-06–12 | Docker sandbox, synchronization, and recovery tests | Covered |
| NFR-13–19 | Plugin interface and acceptance testing | Tested; formal timing results not recorded |
| NFR-20–24 | Session recovery and validation tests | Covered |
| NFR-25 | TLS, transport, and HTTPS smoke tests | Covered |
| NFR-26 | Published 1.4.1 release and installation ZIP checks | Published packages verified |
| NFR-27 | Public deployment | HTTPS responded with 401 at the reverse proxy. Public backend access remains unverified. |
| NFR-28–29 | Main release workflow and deployed-backend smoke test | Implemented. Production activation requires SSH configuration. |
| NFR-30 | GitHub Actions coverage check | Enforced at 80% Python backend line coverage |
| NFR-31 | User acceptance testing | Completed |

FR-808 was removed because mobile apps, collaboration, and essay grading were outside the final project scope. Development instead focused on the Obsidian desktop plugin, multiple-choice quizzes, and interactive Python exercises.
