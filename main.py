"""Launch the CLI from this project directory."""
# Use main from quiz_backend.main.
from quiz_backend.main import main

# Run the entry point when this file is launched directly.
if __name__ == '__main__':
    # Report System Exit.
    raise SystemExit(main())
