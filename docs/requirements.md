# Requirements Specification

## Changes to the Original Requirements

Some of the original requirements changed during development as the project became more focused on the Obsidian plugin, AI-generated questions, and Docker deployment.

| Requirement | What Changed | Why |
| --- | --- | --- |
| FR-102 | Reduced the maximum note upload size from 10 MB to 800,000 UTF-8 bytes. | The backend limits request sizes. Larger notes need to be split. |
| FR-346 | Replaced a single retry with up to three attempts for multiple-choice questions and configurable retries for coding questions. | AI models do not always generate valid questions on the first attempt. |
| FR-347 | Added Retry and Skip options for term questions and fallback options for coding questions. | The two question types handle generation failures differently. |
| FR-410 | Scores are calculated using recorded question results instead of the original planned question count. | Notes can change or become unavailable during a quiz. |
| FR-801–807 | Added separate user workspaces, reverse questions, question regeneration, session checks, model downloads, coding options, and local backend controls. | These features improve the usability and flexibility of the plugin. |
| NFR-25–31 | Added HTTPS verification, release requirements, automated testing, and deployment requirements. | These requirements support secure and reliable deployment. |
| FR-808 | Removed native mobile apps, collaboration, and essay grading. | The project focuses on desktop Obsidian, multiple-choice questions, and Python exercises. |
| Browser demo | Removed the browser-based Obsidian demo from the final build. | Users install the plugin directly into Obsidian instead. |

## Functional Requirements

These requirements describe what the application should be able to do and whether those features were implemented.

| Requirement | Description | Status |
| --- | --- | --- |
| FR-101–106 | Read UTF-8 Markdown files, handle invalid input, and leave the user's original notes unchanged. | Complete with revised upload limit |
| FR-201–206 | Find tagged terms, definitions, and Python code blocks. Track their original source and skip unsupported content. | Complete |
| FR-301–306 | Generate multiple-choice questions using the correct answer from the student's notes and three incorrect choices. | Complete |
| FR-321–326 | Create Python fill-in-the-blank questions, hide solutions, and validate code using an isolated Docker container. | Complete |
| FR-341–350 | Validate AI-generated content, reject poor or duplicate answers, handle generation failures, and store generated content separately from notes. | Complete with updated retry and recovery behavior |
| FR-401–411 | Allow students to start, filter, answer, skip, and review quizzes within Obsidian. | Complete with updated scoring |
| FR-501–505 | Save answers, mastery levels, review dates, and unfinished quiz sessions without counting retried answers twice. | Complete |
| FR-801 | Keep each plugin installation's notes and study progress separate when using a shared server. | Complete |
| FR-802–803 | Allow questions to work in both directions and let users regenerate answer choices. | Complete |
| FR-804 | Update resumed questions if the original notes or answer choices have changed. | Complete |
| FR-805 | Allow users to download and select Ollama models and receive feedback if a download fails. | Complete |
| FR-806 | Allow AI to modify Python examples and select blanks, with a built-in fallback if generation fails. | Complete |
| FR-807 | Allow the plugin to start and stop its own local Docker backend. | Complete |
| FR-808 | Support mobile apps, collaboration, and essay grading. | Removed from project scope |

## Non-Functional Requirements

These requirements describe how the application should perform, including its security, reliability, usability, and deployment.

| Requirement | Description | Status |
| --- | --- | --- |
| NFR-01–05 | Process notes efficiently, calculate scores correctly, handle model timeouts, and limit retries. | Implemented. Original performance and load targets have not been fully verified. |
| NFR-06–12 | Protect original notes, isolate Python execution, prevent sandboxed code from accessing the network, and handle failures safely. | Complete |
| NFR-13–19 | Provide usable study controls, clear error messages, progress tracking, and prevent invalid questions or unintended answers from being displayed. | Implemented. Acceptance testing was completed; formal timing results were not recorded. |
| NFR-20–24 | Preserve study progress and recover sessions after errors, retries, or changes to notes. | Complete |
| NFR-25 | Verify HTTPS connections before sending login information or notes. | Complete |
| NFR-26 | Provide an installable Obsidian plugin and matching Docker images for the backend and Python runner. | Published and verified with the 1.4.1 installation packages |
| NFR-27 | Provide a publicly accessible deployment using verified HTTPS. | Partially complete. Public access has not been verified. |
| NFR-28–29 | Automatically deploy successful builds and test the running service. | Workflow implemented. Production activation and verification require the SSH configuration in the deployment guide. |
| NFR-30 | Run automated tests and enforce a minimum code coverage requirement. | GitHub Actions enforces at least 80% Python backend line coverage. |
| NFR-31 | Collect acceptance testing results from three external users. | Completed |

## Testing Results

Both the Python backend and Obsidian plugin passed their automated test suites.

| Test Suite | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: |
| Python backend | 236 | 0 | 0 |
| Obsidian plugin | 10 | 0 | 0 |
| **Total** | **246** | **0** | **0** |

All executed tests passed. The tests cover question generation, validation, code execution, and failure handling.

## Final Status

All functional requirements within the revised project scope have been implemented. Remaining verification includes performance benchmarking, formal usability timing, and production deployment.

## Detailed Requirement Status

See the [traceability matrix](testing.md#final-traceability-matrix) for verification references and remaining work.
