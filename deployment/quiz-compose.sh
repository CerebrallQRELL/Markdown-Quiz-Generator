#!/bin/sh
# Run Compose with the accelerator available to the selected Docker engine.
set -eu
if [ -z "${OLLAMA_HARDWARE:-}" ] || [ "$OLLAMA_HARDWARE" = auto ]; then
    image=ollama/ollama:latest
    # Fetch the normal runtime once before probing. Report image/daemon failures.
    docker image inspect "$image" >/dev/null 2>&1 || docker pull "$image" >&2
    if docker run --rm --network none --gpus all --entrypoint nvidia-smi "$image" -L 2>/dev/null | grep -q '^GPU '; then
        OLLAMA_HARDWARE=nvidia
    elif docker run --rm --network none --device /dev/kfd --device /dev/dri --entrypoint sh "$image" -c 'test -c /dev/kfd && ls /dev/dri/renderD* >/dev/null' >/dev/null 2>&1; then
        OLLAMA_HARDWARE=rocm
    elif docker run --rm --network none --device /dev/dri --entrypoint sh "$image" -c 'ls /dev/dri/renderD* >/dev/null' >/dev/null 2>&1; then
        OLLAMA_HARDWARE=vulkan
    else
        OLLAMA_HARDWARE=cpu
    fi
fi
export OLLAMA_HARDWARE
echo "Ollama hardware: $OLLAMA_HARDWARE" >&2
exec docker compose "$@"
