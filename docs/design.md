# Design and system architecture

Removed demo docker from installation.

## System overview

```mermaid
flowchart LR
    U[User] --> O[Obsidian plugin]
    V[(Markdown notes)] --> O
    O -->|HTTPS| A[Python backend]
    A --> P[Markdown parser]
    A --> Q[Quiz engine]
    P --> D[(Study data)]
    Q --> D
    Q --> G[LLM generation]
    G --> L[Ollama]
    G -. Optional .-> C[Cloud LLM]
    Q --> R[Execution runner]
    R --> X[Python Docker sandbox]
```

The user creates notes in Obsidian. The plugin sends these notes to the Python backend, which extracts study material, generates questions, grades answers, and tracks progress.

Ollama runs LLMs locally, but users can also configure a cloud LLM. Python code is tested in a separate Docker sandbox.

## How a note becomes a quiz

```mermaid
sequenceDiagram
    participant O as Obsidian plugin
    participant B as Backend
    participant S as Study storage
    O->>B: Connect and sync notes
    B->>S: Parse and save study material
    O->>B: Start quiz
    B->>S: Retrieve study material
    B-->>O: Display question
    O->>B: Submit answer
    B->>S: Save results and progress
    B-->>O: Return feedback
```

When the plugin connects, it is assigned a separate workspace. The backend scans new or modified notes and updates the available study material.

Quiz progress is saved so users can resume previous sessions. When a quiz is resumed, the backend checks whether the original study material has changed.

## Question generation

```mermaid
flowchart TD
    I[Select study material] --> T{Question type}
    T -->|Multiple choice| M[Generate wrong answers]
    T -->|Python| C[Generate code and blanks]
    M --> V[Validate answers]
    C --> R[Test in Python sandbox]
    V -->|Valid| P[Display question]
    R -->|Valid| P
    V -->|Failed| E[Retry or skip]
    R -->|Failed| F[Use fallback or skip]
    P --> A[Submit answer]
    A --> G[Grade and save progress]
```

**Multiple-choice questions:** The correct answer comes directly from the user's notes. The LLM generates three incorrect answers, which are checked for duplicates, relevance, and formatting.

**Python questions:** The backend can use an LLM to modify existing code and select sections to turn into blanks. The generated code is tested in a Docker sandbox before being used in a quiz. A built-in generator is also available if LLM generation fails.

## Data storage and security

The system uses separate Docker volumes to store:

- **Study data:** Notes, terms, code, quiz sessions, and user progress.
- **Security data:** Login credentials and TLS certificates.
- **LLMs:** Downloaded Ollama models.

Each installation has its own workspace to keep study data separate. Remote connections use HTTPS, and Python code runs in an isolated Docker sandbox. Only the execution runner has access to the Docker socket.

The plugin does not modify the user's original notes.

## Deployment

The backend can run locally on the user's computer or on a remote Docker server. Local installations can start and stop the backend through the Obsidian plugin.
