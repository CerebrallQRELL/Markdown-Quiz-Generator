param(
    [string]$VaultPath,
    [switch]$NoOpen,
    [switch]$BackendOnly,
    [switch]$PlanOnly
)

$ErrorActionPreference = 'Stop'
if ($PlanOnly) {
    Write-Output 'Install Docker Desktop and Obsidian if needed, build the plugin in Docker, and set up Local Docker auto-connect in the selected vault.'
    return
}

trap {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}

function Find-Docker {
    $command = Get-Command docker.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command) { return $command.Source }
    foreach ($base in @("$env:LOCALAPPDATA\Programs", $env:ProgramFiles)) {
        if (!$base) { continue }
        $path = Join-Path $base 'Docker\Docker\resources\bin\docker.exe'
        if (Test-Path -LiteralPath $path -PathType Leaf) { return $path }
        $path = Join-Path $base 'DockerDesktop\resources\bin\docker.exe'
        if (Test-Path -LiteralPath $path -PathType Leaf) { return $path }
    }
}

function Install-DesktopApp($url, $expectedHash, $arguments) {
    $installer = Join-Path ([IO.Path]::GetTempPath()) ("quiz-setup-$([guid]::NewGuid()).exe")
    try {
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $installer
        if ($expectedHash -and (Get-FileHash -LiteralPath $installer).Hash -ne $expectedHash) {
            throw 'The downloaded installer failed its checksum verification.'
        }
        if ((Get-AuthenticodeSignature -LiteralPath $installer).Status -ne 'Valid') {
            throw 'The downloaded installer did not have a valid Windows signature.'
        }
        $processArgs = @{FilePath = $installer; Wait = $true; PassThru = $true}
        if ($arguments) { $processArgs.ArgumentList = $arguments }
        $installed = Start-Process @processArgs
        if ($installed.ExitCode -in 1641, 3010) { throw 'Windows needs a restart. Restart and run this installer again.' }
        if ($installed.ExitCode -ne 0) { throw "The desktop app installer exited with code $($installed.ExitCode)." }
    } finally {
        [IO.File]::Delete($installer)
    }
}

$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
if (!$BackendOnly -and !$VaultPath) {
    Add-Type -AssemblyName System.Windows.Forms
    $picker = New-Object System.Windows.Forms.FolderBrowserDialog
    try {
        $picker.Description = 'Select the root folder of your existing Obsidian vault.'
        $picker.ShowNewFolderButton = $true
        if ($picker.ShowDialog() -ne 'OK') { return }
        $VaultPath = $picker.SelectedPath
    } finally {
        $picker.Dispose()
    }
}
if (!$BackendOnly) {
    if (!(Test-Path -LiteralPath $VaultPath -PathType Container)) { throw 'Choose an existing folder for the vault.' }
    $vault = (Resolve-Path -LiteralPath $VaultPath).Path
    $config = Join-Path $vault '.obsidian'
    $existingVault = Test-Path -LiteralPath $config -PathType Container
}
$obsidianProtocol = 'Registry::HKEY_CLASSES_ROOT\obsidian\shell\open\command'

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$docker = Find-Docker
if (!$docker) {
    $machine = $env:PROCESSOR_ARCHITECTURE
    if ($env:PROCESSOR_ARCHITEW6432) { $machine = $env:PROCESSOR_ARCHITEW6432 }
    if ($machine -notin 'AMD64', 'ARM64') { throw 'Docker Desktop requires 64-bit Windows on x64 or ARM64.' }
    $arch = $machine.ToLowerInvariant()
    & {
        $ErrorActionPreference = 'SilentlyContinue'
        & wsl.exe --version *> $null
    }
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Setting up Windows Subsystem for Linux for Docker Desktop.'
        $wsl = Start-Process wsl.exe -Verb RunAs -ArgumentList '--install', '--no-distribution' -Wait -PassThru
        if ($wsl.ExitCode -ne 0) { throw 'Finish WSL setup, restart if prompted, and run this installer again.' }
    }
    Write-Host 'Downloading Docker Desktop. Follow any Windows or Docker setup prompts.'
    Install-DesktopApp "https://desktop.docker.com/win/main/$arch/Docker%20Desktop%20Installer.exe" '' @('install', '--user')
    $docker = Find-Docker
    if (!$docker) { throw 'Docker Desktop did not expose its CLI. Finish Windows setup and run the installer again.' }
}

if (!$BackendOnly -and !$NoOpen -and !(Test-Path $obsidianProtocol)) {
    Write-Host 'Downloading Obsidian Desktop.'
    $release = Invoke-RestMethod -Uri 'https://api.github.com/repos/obsidianmd/obsidian-releases/releases/latest'
    $asset = $release.assets | Where-Object { $_.name -match '^Obsidian-[0-9.]+\.exe$' } | Select-Object -First 1
    if (!$asset -or $asset.digest -notmatch '^sha256:[a-f0-9]{64}$') {
        throw 'Could not find a verified Obsidian Windows installer in the official release.'
    }
    Install-DesktopApp $asset.browser_download_url ($asset.digest.Substring(7))
    if (!(Test-Path $obsidianProtocol)) { throw 'Finish Obsidian setup and run the installer again.' }
}

$endpoint = & $docker context inspect --format '{{.Endpoints.docker.Host}}'
if ($LASTEXITCODE -ne 0 -or $endpoint -notmatch '^npipe:////\./pipe/[^\s]+$') {
    throw 'Select a local Docker Desktop context before running this installer.'
}
# Windows PowerShell can turn the expected offline stderr into a terminating error.
$engine = & {
    $ErrorActionPreference = 'SilentlyContinue'
    & $docker --host $endpoint info --format '{{.OSType}}' 2>$null
}
if (!$engine) {
    Write-Host 'Starting Docker Desktop. Complete its first-launch and WSL prompts if shown.'
    & $docker desktop start --timeout 180
    if ($LASTEXITCODE -ne 0) { throw 'Finish Docker Desktop or WSL setup, then run this installer again.' }
    $endpoint = & $docker context inspect --format '{{.Endpoints.docker.Host}}'
    if ($LASTEXITCODE -ne 0 -or $endpoint -notmatch '^npipe:////\./pipe/[^\s]+$') {
        throw 'Select the local Docker Desktop context and run this installer again.'
    }
    $engine = & $docker --host $endpoint info --format '{{.OSType}}'
}
if ($engine -ne 'linux') {
    throw 'Switch Docker Desktop to Linux containers and rerun this installer.'
}

$compose = @('--host', $endpoint, 'compose', '--project-name', 'markdown-quiz')
$envFile = Join-Path $root '.env'
if (Test-Path -LiteralPath $envFile -PathType Leaf) { $compose += @('--env-file', $envFile) }
$compose += @('-f', (Join-Path $PSScriptRoot '../server/docker-compose.yml'), '-f', (Join-Path $PSScriptRoot 'compose.local.yaml'))

# The Obsidian supervisor discovers this exact project and loopback port.
$localEnvironment = @{
    QUIZ_DESKTOP_CONTROL = 'true'
    QUIZ_BIND_ADDRESS = '127.0.0.1'
    QUIZ_HOST_PORT = '8765'
    QUIZ_HOSTNAME = 'localhost'
}
$previousEnvironment = @{}
foreach ($name in $localEnvironment.Keys) {
    $previousEnvironment[$name] = [Environment]::GetEnvironmentVariable($name)
    [Environment]::SetEnvironmentVariable($name, $localEnvironment[$name])
}
Push-Location -LiteralPath $root
try {
    $backendIds = @(& $docker @compose ps -a -q backend)
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect the existing Docker Compose project.' }
    if ($backendIds.Count -gt 1) { throw 'More than one backend exists in the markdown-quiz project.' }
    if ($backendIds.Count -eq 1) {
        $bindingsJson = & $docker --host $endpoint inspect --format '{{json .HostConfig.PortBindings}}' $backendIds[0]
        if ($LASTEXITCODE -ne 0) { throw 'Could not inspect the existing backend port.' }
        $bindings = @(($bindingsJson | ConvertFrom-Json).'8765/tcp')
        if ($bindings.Count -ne 1 -or $bindings[0].HostIp -ne '127.0.0.1' -or $bindings[0].HostPort -ne '8765') {
            throw 'The existing markdown-quiz backend uses a different port or network interface. Review that deployment before installing Local Docker.'
        }
    }

    if (!$BackendOnly) {
        Write-Host 'Building the Obsidian plugin inside Docker.'
        & $docker --host $endpoint build -f deployment/images/Dockerfile.plugin -t markdown-quiz-plugin-installer:local .
        if ($LASTEXITCODE -ne 0) { throw 'Could not build the Obsidian plugin image.' }
    }

    $up = @('up', '-d')
    if ($BackendOnly) { $up += '--no-recreate' }
    Write-Host 'Building and starting the local Docker backend.'
    & $docker @compose @up --build --wait --wait-timeout 1200 backend
    if ($LASTEXITCODE -ne 0) { throw 'Backend startup failed. Check the output above and the backend, runner, and ollama logs in Docker Desktop.' }
    Write-Host 'Preparing Ollama models. The first download can take several minutes. See model-setup in Docker Desktop for live progress.'
    & $docker @compose @up --no-deps model-setup
    if ($LASTEXITCODE -ne 0) { throw 'Could not start the model download.' }
    & $docker @compose wait model-setup
    if ($LASTEXITCODE -ne 0) { throw 'Model setup failed. Check the model-setup logs in Docker Desktop, then rerun this installer.' }
    $modelId = & $docker @compose ps -a -q model-setup
    if ($LASTEXITCODE -ne 0 -or !$modelId) { throw 'Could not inspect the model download result.' }
    $modelStatus = & $docker --host $endpoint inspect --format '{{.State.Status}} {{.State.ExitCode}}' $modelId
    if ($LASTEXITCODE -ne 0 -or $modelStatus -ne 'exited 0') { throw 'Model setup did not complete. Check the model-setup logs in Docker Desktop.' }

    & $docker @compose exec -T backend python -m quiz_backend.credentials --show-login | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'The backend did not generate a local login.' }
} finally {
    Pop-Location
    foreach ($name in $previousEnvironment.Keys) {
        [Environment]::SetEnvironmentVariable($name, $previousEnvironment[$name])
    }
}

if ($BackendOnly) { return }

if (Get-Process Obsidian -ErrorAction SilentlyContinue) {
    if ($NoOpen) { throw 'Close Obsidian before running the installer with -NoOpen.' }
    [void](Read-Host 'Quit Obsidian so it can reload the plugin settings, then press Enter')
    if (Get-Process Obsidian -ErrorAction SilentlyContinue) { throw 'Obsidian is still running. Quit it and rerun the installer.' }
}

[void][IO.Directory]::CreateDirectory($config)
& $docker --host $endpoint run --rm --network none --volume "${config}:/vault" markdown-quiz-plugin-installer:local
if ($LASTEXITCODE -ne 0) { throw 'Could not install the plugin in the selected vault.' }

Write-Host 'Local Docker is ready. Markdown Quiz Generator will connect when this vault opens.'
Write-Host 'If Obsidian shows Restricted Mode, enable community plugins for this vault.'
if (!$NoOpen) {
    Write-Host 'If Obsidian asks which vault to open, select the same folder.'
    if ($existingVault) {
        Start-Process ('obsidian://open?path=' + [uri]::EscapeDataString($vault)) -WindowStyle Normal
    } else {
        Start-Process 'obsidian://choose-vault' -WindowStyle Normal
    }
}
