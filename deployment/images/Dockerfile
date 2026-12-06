# Build the managed execution runner and API as separate images. Compose selects the stage for each service.
FROM python:3.13-slim AS runner
# Install the system tools required by this image and discard the package lists.
RUN apt-get update && apt-get install -y --no-install-recommends docker-cli && rm -rf /var/lib/apt/lists/*
# Resolve subsequent build and runtime paths under /app.
WORKDIR /app
# Include quiz_backend/ in /app/quiz_backend/.
COPY quiz_backend/ /app/quiz_backend/
# Set runtime defaults for processes in this image.
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# Select the command Docker runs when this container starts.
ENTRYPOINT ["python", "-m", "quiz_backend.services.runner"]

# Start the build stage from python:3.13-slim.
FROM python:3.13-slim AS backend
# The managed API consumes the private runner socket, so its image needs no Docker CLI.
RUN apt-get update && apt-get install -y --no-install-recommends openssl && rm -rf /var/lib/apt/lists/*
# Resolve subsequent build and runtime paths under /app.
WORKDIR /app
# Include quiz_backend/ in /app/quiz_backend/.
COPY quiz_backend/ /app/quiz_backend/
# Include deployment/images/bootstrap_server.py in /app/bootstrap_server.py.
COPY vault/example.md /sample/example.md
COPY deployment/images/bootstrap_server.py /app/bootstrap_server.py
# Set runtime defaults for processes in this image.
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# Select the command Docker runs when this container starts.
ENTRYPOINT ["python", "/app/bootstrap_server.py"]
