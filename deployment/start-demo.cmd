@echo off
rem Keep the launcher variables local to this invocation.
setlocal
rem Locate the Compose file for this installation.
if exist "%~dp0..\docker-compose.demo.yml" (
    rem Resolve relative build paths from the demo directory.
    pushd "%~dp0.."
    rem Select the Compose files used by start and stop.
    set "DEMO_COMPOSE=-f docker-compose.demo.yml -f docker-compose.demo.dev.yml"
rem Locate the Compose file for this installation.
) else if exist "%~dp0compose.yaml" (
    rem Resolve relative build paths from the demo directory.
    pushd "%~dp0"
    rem Select the Compose files used by start and stop.
    set "DEMO_COMPOSE=-f compose.yaml"
) else (
    rem Report the current demo status.
    echo Extract the complete demo ZIP or run this from the source checkout.
    rem Return the launcher status to the caller.
    exit /b 1
)
rem Honor the requested launcher mode.
if /I "%~1"=="-Stop" goto stop
rem Check whether the Linux engine can accept commands.
docker info --format "{{.OSType}}" >nul 2>&1
rem Handle a failed Docker command.
if errorlevel 1 (
    rem Start Docker Desktop in the background.
    docker desktop start --detach
    rem Handle a failed Docker command.
    if errorlevel 1 goto failed
)
rem Start the engine readiness counter at zero.
set "DEMO_ATTEMPTS=0"
:engine
rem Check whether the Linux engine can accept commands.
docker info --format "{{.OSType}}" 2>nul | findstr /c:linux >nul
rem Continue startup once the Linux engine responds.
if not errorlevel 1 goto ready
rem Count this readiness attempt.
set /a DEMO_ATTEMPTS+=1 >nul
rem Stop waiting when the startup deadline expires.
if %DEMO_ATTEMPTS% GEQ 60 goto failed
rem Wait briefly before polling the engine again.
ping -n 3 127.0.0.1 >nul
rem Continue at the engine step.
goto engine
:ready
rem Report the current demo status.
echo Starting the demo. First-time downloads can take several minutes.
rem Build the stack and wait for healthy services.
call "deployment\quiz-compose.cmd" %DEMO_COMPOSE% up -d --build --force-recreate --wait --wait-timeout 1200
rem Handle a failed Docker command.
if errorlevel 1 goto failed
rem Report the current demo status.
echo Demo ready: http://localhost:3180
rem Honor the requested launcher mode.
if /I not "%~1"=="-PrepareOnly" start "" "http://localhost:3180"
rem Continue at the done step.
goto done
:stop
rem Stop the stack and retain its volumes.
docker compose %DEMO_COMPOSE% down --remove-orphans
rem Handle a failed Docker command.
if errorlevel 1 goto failed
rem Report the current demo status.
echo Demo stopped. Notes and progress are preserved in Docker volumes.
:done
rem Restore the original working directory.
popd
rem Return the launcher status to the caller.
exit /b 0
:failed
rem Report the current demo status.
echo Demo startup or shutdown failed. Inspect Docker Desktop and the Compose logs.
rem Restore the original working directory.
popd
rem Keep the diagnostic visible when launched from Explorer.
pause
rem Return the launcher status to the caller.
exit /b 1
