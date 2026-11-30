# Accept the launcher options supplied by the caller.
param([switch]$PrepareOnly, [switch]$Stop)
# Propagate PowerShell errors to the launcher.
$ErrorActionPreference = 'Stop'
# Locate the checkout above the deployment directory.
$sourceRoot = Split-Path -Parent $PSScriptRoot
# Handle Test-Path -LiteralPath (Join-Path $sourceRoot 'docker-compose.demo.yml' before proceeding.
if (Test-Path -LiteralPath (Join-Path $sourceRoot 'docker-compose.demo.yml')) {
    # Use this directory as the Compose project root.
    $demoRoot = $sourceRoot
    # Choose Compose files for this installation.
    $composeArgs = @('compose', '-f', 'docker-compose.demo.yml', '-f', 'docker-compose.demo.dev.yml')
    # Track whether live source reload is available.
    $development = $true
# Handle Test-Path -LiteralPath (Join-Path $PSScriptRoot 'compose.yaml' before proceeding.
} elseif (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'compose.yaml')) {
    # Use this directory as the Compose project root.
    $demoRoot = $PSScriptRoot
    # Choose Compose files for this installation.
    $composeArgs = @('compose', '-f', 'compose.yaml')
    # Track whether live source reload is available.
    $development = $false
} else {
    # Stop setup and explain the missing prerequisite.
    throw 'Run this launcher from the source checkout or extract the complete demo ZIP first.'
}
# Resolve relative Compose paths from the demo directory.
Push-Location -LiteralPath $demoRoot
# Run this operation with error or cleanup handling.
try {
    # Resolve the Docker executable once for this invocation.
    $docker = (Get-Command docker -ErrorAction Stop).Source
    # Handle $Stop before proceeding.
    if ($Stop) {
        # Run the selected Docker operation.
        & $docker @composeArgs down --remove-orphans
        # Handle $LASTEXITCODE -ne 0 before proceeding.
        if ($LASTEXITCODE -ne 0) { throw 'Could not stop the demo containers.' }
        # Report launcher status to the caller.
        Write-Output 'Demo stopped. Its notes and progress are preserved in Docker volumes.'
        # Finish after completing the requested stop.
        exit 0
    }
    # Run the selected Docker operation.
    & $docker info --format '{{.OSType}}' *> $null
    # Handle $LASTEXITCODE -ne 0 before proceeding.
    if ($LASTEXITCODE -ne 0) {
        # Run the selected Docker operation.
        & $docker desktop start --detach
        # Handle $LASTEXITCODE -ne 0 before proceeding.
        if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop with Linux containers, then run the demo again.' }
    }
    # Record whether Docker is ready for Linux containers.
    $engineReady = $false
    # Poll until the service is ready or the retry budget expires.
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        # Set $engine for this setup step.
        $engine = & $docker info --format '{{.OSType}}' 2>$null
        # Handle $LASTEXITCODE -eq 0 -and $engine -eq 'linux' before proceeding.
        if ($LASTEXITCODE -eq 0 -and $engine -eq 'linux') { $engineReady = $true; break }
        # Give the service time to start before probing again.
        Start-Sleep -Seconds 2
    }
    # Handle -not $engineReady before proceeding.
    if (-not $engineReady) { throw 'Docker Linux engine did not become ready. Complete Docker Desktop setup, then rerun.' }
    # Report launcher status to the caller.
    Write-Output 'Starting the isolated demo. First-time image/model downloads can take several minutes.'
    # Recreate both members of the shared network namespace together on every launch.
    $composeFiles = $composeArgs | Select-Object -Skip 1
    & (Join-Path $demoRoot 'deployment/quiz-compose.cmd') @composeFiles up -d --build --force-recreate --wait --wait-timeout 1200
    # Handle $LASTEXITCODE -ne 0 before proceeding.
    if ($LASTEXITCODE -ne 0) { throw "Demo startup failed. Run docker $($composeArgs -join ' ') logs to inspect it." }
    # Use the loopback address published by Compose.
    $url = 'http://localhost:3180'
    # Record whether the browser desktop has responded.
    $webReady = $false
    # Poll until the service is ready or the retry budget expires.
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        # Run this operation with error or cleanup handling.
        try {
            # Probe the browser desktop over loopback.
            $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 3
            # Handle $response.StatusCode -eq 200 before proceeding.
            if ($response.StatusCode -eq 200) { $webReady = $true; break }
        # Handle an unavailable service during setup.
        } catch { }
        # Give the service time to start before probing again.
        Start-Sleep -Seconds 2
    }
    # Handle -not $webReady before proceeding.
    if (-not $webReady) { throw "The browser desktop did not respond. Inspect docker $($composeArgs -join ' ') logs obsidian." }
    # Report launcher status to the caller.
    Write-Output "Demo ready: $url"
    # Handle $development before proceeding.
    if ($development) { Write-Output 'Source development enabled: Python reloads and plugin edits rebuild/reload automatically.' }
    # Report launcher status to the caller.
    Write-Output 'Only test files are included. Review any Obsidian trust prompt yourself; no permission prompts are bypassed.'
    # Handle -not $PrepareOnly before proceeding.
    if (-not $PrepareOnly) { Start-Process $url -WindowStyle Normal | Out-Null }
# Restore state even when startup fails.
} finally {
    # Restore the caller’s working directory.
    Pop-Location
}
