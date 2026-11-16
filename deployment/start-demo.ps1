param([switch]$PrepareOnly, [switch]$Stop)
$ErrorActionPreference = 'Stop'
$sourceRoot = Split-Path -Parent $PSScriptRoot
if (Test-Path -LiteralPath (Join-Path $sourceRoot 'docker-compose.demo.yml')) {
    $demoRoot = $sourceRoot
    $composeArgs = @('compose', '-f', 'docker-compose.demo.yml', '-f', 'docker-compose.demo.dev.yml')
    $development = $true
} elseif (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'compose.yaml')) {
    $demoRoot = $PSScriptRoot
    $composeArgs = @('compose', '-f', 'compose.yaml')
    $development = $false
} else {
    throw 'Run this launcher from the source checkout or extract the complete demo ZIP first.'
}
Push-Location -LiteralPath $demoRoot
try {
$docker = (Get-Command docker -ErrorAction Stop).Source
if ($Stop) {
    & $docker @composeArgs down --remove-orphans
    if ($LASTEXITCODE -ne 0) { throw 'Could not stop the demo containers.' }
    Write-Output 'Demo stopped. Its notes and progress are preserved in Docker volumes.'
    exit 0
}
& $docker info --format '{{.OSType}}' *> $null
if ($LASTEXITCODE -ne 0) {
    & $docker desktop start --detach
    if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop with Linux containers, then run the demo again.' }
}
$engineReady = $false
for ($attempt = 0; $attempt -lt 60; $attempt++) {
    $engine = & $docker info --format '{{.OSType}}' 2>$null
    if ($LASTEXITCODE -eq 0 -and $engine -eq 'linux') { $engineReady = $true; break }
    Start-Sleep -Seconds 2
}
if (-not $engineReady) { throw 'Docker Linux engine did not become ready. Complete Docker Desktop setup, then rerun.' }
Write-Output 'Starting the isolated demo. First-time image/model downloads can take several minutes.'
# Recreate both members of the shared network namespace together on every launch.
& $docker @composeArgs up -d --build --force-recreate --wait --wait-timeout 1200
if ($LASTEXITCODE -ne 0) { throw "Demo startup failed. Run docker $($composeArgs -join ' ') logs to inspect it." }
$url = 'http://localhost:3180'
$webReady = $false
for ($attempt = 0; $attempt -lt 60; $attempt++) {
    try {
        $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 3
        if ($response.StatusCode -eq 200) { $webReady = $true; break }
    } catch { }
    Start-Sleep -Seconds 2
}
if (-not $webReady) { throw "The browser desktop did not respond. Inspect docker $($composeArgs -join ' ') logs obsidian." }
Write-Output "Demo ready: $url"
if ($development) { Write-Output 'Source development enabled: Python reloads and plugin edits rebuild/reload automatically.' }
Write-Output 'Only test files are included. Review any Obsidian trust prompt yourself; no permission prompts are bypassed.'
if (-not $PrepareOnly) { Start-Process $url -WindowStyle Normal | Out-Null }
} finally {
    Pop-Location
}
