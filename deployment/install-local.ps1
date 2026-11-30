param([switch]$PlanOnly)
$ErrorActionPreference = 'Stop'
if ($PlanOnly) { Write-Output 'Build the Docker Compose stack and enable local desktop lifecycle controls.'; exit 0 }
Push-Location (Join-Path $PSScriptRoot '..')
try {
    $env:QUIZ_DESKTOP_CONTROL = 'true'
    docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
    if ($LASTEXITCODE) { throw 'Docker setup failed. Check Docker Desktop is running Linux containers.' }
    Write-Output 'Select Local Docker Desktop in the Obsidian plugin settings to connect.'
} finally { Pop-Location }
