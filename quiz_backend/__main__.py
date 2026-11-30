"""Run the interactive CLI for python -m quiz_backend and pass its exit status to the shell."""
# Use main from main.
from .main import main

# Report System Exit.
raise SystemExit(main())
