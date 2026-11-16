@echo off
setlocal
if exist "%~dp0..\docker-compose.demo.yml" (
    pushd "%~dp0.."
    set "DEMO_COMPOSE=-f docker-compose.demo.yml -f docker-compose.demo.dev.yml"
) else if exist "%~dp0compose.yaml" (
    pushd "%~dp0"
    set "DEMO_COMPOSE=-f compose.yaml"
) else (
    echo Extract the complete demo ZIP or run this from the source checkout.
    exit /b 1
)
if /I "%~1"=="-Stop" goto stop
docker info --format "{{.OSType}}" >nul 2>&1
if errorlevel 1 (
    docker desktop start --detach
    if errorlevel 1 goto failed
)
set "DEMO_ATTEMPTS=0"
:engine
docker info --format "{{.OSType}}" 2>nul | findstr /c:linux >nul
if not errorlevel 1 goto ready
set /a DEMO_ATTEMPTS+=1 >nul
if %DEMO_ATTEMPTS% GEQ 60 goto failed
ping -n 3 127.0.0.1 >nul
goto engine
:ready
echo Starting the demo. First-time downloads can take several minutes.
docker compose %DEMO_COMPOSE% up -d --build --force-recreate --wait --wait-timeout 1200
if errorlevel 1 goto failed
echo Demo ready: http://localhost:3180
if /I not "%~1"=="-PrepareOnly" start "" "http://localhost:3180"
goto done
:stop
docker compose %DEMO_COMPOSE% down --remove-orphans
if errorlevel 1 goto failed
echo Demo stopped. Notes and progress are preserved in Docker volumes.
:done
popd
exit /b 0
:failed
echo Demo startup or shutdown failed. Inspect Docker Desktop and the Compose logs.
popd
pause
exit /b 1
