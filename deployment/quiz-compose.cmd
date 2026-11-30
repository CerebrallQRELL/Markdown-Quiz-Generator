@echo off
setlocal
rem Test devices inside the selected Linux engine, including remote Docker contexts.
if defined OLLAMA_HARDWARE if /I not "%OLLAMA_HARDWARE%"=="auto" goto run
set "MQ_PROBE_IMAGE=ollama/ollama:latest"
docker image inspect "%MQ_PROBE_IMAGE%" >nul 2>&1
if errorlevel 1 docker pull "%MQ_PROBE_IMAGE%"
if errorlevel 1 exit /b 1
docker run --rm --network none --gpus all --entrypoint nvidia-smi "%MQ_PROBE_IMAGE%" -L 2>nul | findstr /b /c:"GPU " >nul
if not errorlevel 1 (
    set "OLLAMA_HARDWARE=nvidia"
    goto run
)
docker run --rm --network none --device /dev/kfd --device /dev/dri --entrypoint sh "%MQ_PROBE_IMAGE%" -c "test -c /dev/kfd && ls /dev/dri/renderD* >/dev/null" >nul 2>&1
if not errorlevel 1 (
    set "OLLAMA_HARDWARE=rocm"
    goto run
)
docker run --rm --network none --device /dev/dri --entrypoint sh "%MQ_PROBE_IMAGE%" -c "ls /dev/dri/renderD* >/dev/null" >nul 2>&1
if not errorlevel 1 (
    set "OLLAMA_HARDWARE=vulkan"
) else (
    set "OLLAMA_HARDWARE=cpu"
)
:run
echo Ollama hardware: %OLLAMA_HARDWARE% 1>&2
docker compose %*
exit /b %errorlevel%
