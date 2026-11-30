"""Settings persist in DATA_PATH/settings.json; environment variables win."""
# Use asdict, dataclass from dataclasses.
from dataclasses import asdict, dataclass
# Load os.
import os
# Use Path from pathlib.
from pathlib import Path
# Load re.
import re

# Use read_json, write_json from notes.storage.
from .notes.storage import read_json, write_json


@dataclass
class Settings:
    """Runtime options shared by the CLI, API, model client and code runner. Defaults support running a local vault."""
    # Set vault_path to './vault'.
    vault_path: str = "./vault"
    # Set data_path to './data'.
    data_path: str = "./data"
    # Set ollama_url to 'http://localhost:11434'.
    ollama_url: str = "http://localhost:11434"
    # Set ollama_model to 'qwen3'.
    ollama_model: str = "qwen3"
    # Set ollama_timeout to 120.
    ollama_timeout: float = 120
    # Set sandbox_timeout to 5.
    sandbox_timeout: float = 5
    # Set sandbox_memory to '128m'.
    sandbox_memory: str = "128m"
    # Set sandbox_cpus to 0.5.
    sandbox_cpus: float = 0.5
    # Set sandbox_image to 'python:3.13-alpine'.
    sandbox_image: str = "python:3.13-alpine"
    # Set python_libraries to ''.
    python_libraries: str = ""
    # Set default_quiz_length to 10.
    default_quiz_length: int = 10
    # Set default_code_difficulty to 'medium'.
    default_code_difficulty: str = "medium"
    # Process-owned policy. Saved vault options cannot override these controls.
    managed_execution: bool = False
    # Set cloud_hosts to None.
    cloud_hosts: tuple[str, ...] | None = None

    def editable_values(self):
        """Return the vault options shared by the settings menu and JSON storage."""
        # Use asdict(self) to obtain values.
        values = asdict(self)
        # Remove values entry for 'managed_execution', values entry for 'cloud_hosts'.
        del values["managed_execution"], values["cloud_hosts"]
        # Return values.
        return values

    def validate(self):
        """Check paths, provider settings, limits and difficulty. Return this settings object or raise ValueError describing the invalid option."""
        # Enforce the following requirement: Vault and data paths cannot be empty.
        if not self.vault_path.strip() or not self.data_path.strip():
            # Report Value Error.
            raise ValueError("Vault and data paths cannot be empty.")
        # Enforce the following requirement: Set an HTTP Ollama URL and a model name.
        if not self.ollama_url.startswith(("http://", "https://")) or not self.ollama_model.strip():
            # Report Value Error.
            raise ValueError("Set an HTTP Ollama URL and a model name.")
        # Enforce the following requirement: Timeouts must be between 0 and 3600 seconds.
        if not all(0 < value <= 3600 for value in (self.ollama_timeout, self.sandbox_timeout)):
            # Report Value Error.
            raise ValueError("Timeouts must be between 0 and 3600 seconds.")
        # Enforce the following requirement: Memory must look like 128m or 1g.
        if not re.fullmatch(r"[1-9]\d*[kmg]", self.sandbox_memory.lower()):
            # Report Value Error.
            raise ValueError("Memory must look like 128m or 1g.")
        # Enforce the following requirement: CPU limit must be in (0, 16]; quiz length cannot be negative.
        if not 0 < self.sandbox_cpus <= 16 or self.default_quiz_length < 0:
            # Report Value Error.
            raise ValueError("CPU limit must be in (0, 16]; quiz length cannot be negative.")
        # Enforce the following requirement: Difficulty must be easy, medium, or hard.
        if self.default_code_difficulty not in ("easy", "medium", "hard"):
            # Report Value Error.
            raise ValueError("Difficulty must be easy, medium, or hard.")
        # Return self.
        return self


def load_settings() -> Settings:
    """Read settings.json under DATA_PATH, override fields from environment variables and convert text to the default field types. Return validated settings."""
    # Read the environment override for data_path.
    data_path = os.getenv("DATA_PATH", "./data")
    # Read stored JSON into saved.
    saved = read_json(Path(data_path) / "settings.json", dict)
    # Use Settings().editable_values() to obtain defaults.
    defaults = Settings().editable_values()
    # Prepare values for this operation.
    values = {}
    # Read each (key, default) from defaults.items().
    for key, default in defaults.items():
        # Read the environment override for value.
        value = os.getenv(key.upper(), saved.get(key, default))
        # Handle Value Error, Type Error during this operation.
        try:
            # Use type(default)(value) to obtain values[key].
            values[key] = type(default)(value)
        except (ValueError, TypeError) as exc:  # Handle (ValueError, TypeError) from the preceding operation.
            # Report Value Error.
            raise ValueError(f"Invalid setting: {key}") from exc
    # Set values['data_path'] from data_path.
    values["data_path"] = data_path
    # Return Settings(**values, managed_execution=bool(os.getenv('QUIZ_RUNNER_SOCKET'))).validate(…).
    return Settings(**values, managed_execution=bool(os.getenv("QUIZ_RUNNER_SOCKET"))).validate()


# Save settings.
def save_settings(settings: Settings):
    # Validate on settings.
    settings.validate()
    # Call write_json with Path(settings.data_path) / 'settings.json'.
    write_json(Path(settings.data_path) / "settings.json", settings.editable_values())
