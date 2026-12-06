#!/bin/sh
set -eu

fail() { printf '%s\n' "$*" >&2; exit 1; }

vault=
open_vault=true
backend_only=false
while [ "$#" -gt 0 ]; do
    case "$1" in
        --vault) [ "$#" -ge 2 ] || fail 'Pass a folder after --vault.'; vault=$2; shift ;;
        --no-open) open_vault=false ;;
        --backend-only) backend_only=true; open_vault=false ;;
        --plan-only)
            echo 'Set up Docker and Obsidian, build the plugin inside Docker, and enable Local Docker in the selected vault.'
            exit 0 ;;
        *) fail 'Usage: sh install-local.sh [--vault FOLDER] [--no-open] [--plan-only]' ;;
    esac
    shift
done

[ "$(id -u)" -ne 0 ] || fail 'Run this installer as your desktop user. It will request sudo for system packages.'
if ! "$backend_only"; then
    if [ -z "$vault" ]; then
        printf 'Path to the folder you want to use as your Obsidian vault: '
        IFS= read -r vault
    fi
    [ -n "$vault" ] && [ -d "$vault" ] || fail 'Choose an existing folder for the vault.'
    vault=$(cd -- "$vault" && pwd -P)
    existing=false
    [ ! -d "$vault/.obsidian" ] || existing=true
fi
install_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
cd "$install_dir/../.."

platform=$(uname -s)
as_root() {
    if ! "$backend_only"; then sudo "$@"; return; fi
    if [ "$platform" = Darwin ]; then
        osascript - "$@" <<'APPLESCRIPT'
on run argv
    set cmd to ""
    repeat with arg in argv
        set cmd to cmd & " " & quoted form of (contents of arg)
    end repeat
    do shell script cmd with administrator privileges
end run
APPLESCRIPT
    else
        command -v pkexec >/dev/null || fail 'Install Docker Engine and Compose, then click Initialize again. Graphical authorization (pkexec) is unavailable.'
        pkexec "$@"
    fi
}
case "$(uname -m)" in
    arm64|aarch64) arch=arm64 ;;
    x86_64|amd64) arch=amd64 ;;
    *) fail 'This installer supports x64 and ARM64 computers.' ;;
esac

temp=$(mktemp -d)
mounted=
cleanup() {
    [ -z "$mounted" ] || hdiutil detach "$mounted" >/dev/null 2>&1 || return 0
    rm -rf -- "$temp"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

download() { curl --fail --location --silent --show-error --retry 2 "$1" -o "$2"; }
mount_image() {
    mkdir -p "$temp/image"
    hdiutil attach "$1" -mountpoint "$temp/image" -nobrowse -readonly >/dev/null
    mounted=$temp/image
}
detach_image() { hdiutil detach "$mounted" >/dev/null; mounted=; }

version=1.15.1
obsidian_release=https://github.com/obsidianmd/obsidian-releases/releases/download/v$version
obsidian=
case "$platform" in
    Darwin)
        docker_app=/Applications/Docker.app
        [ ! -d "$HOME/Applications/Docker.app" ] || docker_app=$HOME/Applications/Docker.app
        if ! command -v docker >/dev/null 2>&1 && [ ! -d "$docker_app" ]; then
            echo 'Downloading Docker Desktop.'
            [ "$(sysctl -n hw.optional.arm64 2>/dev/null || :)" != 1 ] || arch=arm64
            download "https://desktop.docker.com/mac/main/$arch/Docker.dmg" "$temp/Docker.dmg"
            mount_image "$temp/Docker.dmg"
            codesign --verify --deep --strict "$mounted/Docker.app"
            spctl --assess --type execute "$mounted/Docker.app"
            as_root "$mounted/Docker.app/Contents/MacOS/install"
            detach_image
        fi
        PATH="$HOME/.docker/bin:$docker_app/Contents/Resources/bin:$PATH"
        export PATH
        obsidian=/Applications/Obsidian.app
        [ ! -d "$HOME/Applications/Obsidian.app" ] || obsidian=$HOME/Applications/Obsidian.app
        if "$open_vault" && [ ! -d "$obsidian" ]; then
            echo 'Downloading Obsidian Desktop.'
            download "$obsidian_release/Obsidian-$version.dmg" "$temp/Obsidian.dmg"
            printf '%s  %s\n' e05c7e3e2262b14c965bb246dcb74a30fc9098bd669e42957c4d9f788d04fdf4 "$temp/Obsidian.dmg" | shasum -a 256 -c -
            mount_image "$temp/Obsidian.dmg"
            mkdir -p "$HOME/Applications"
            obsidian=$HOME/Applications/Obsidian.app
            ditto "$mounted/Obsidian.app" "$obsidian"
            detach_image
        fi
        if ! docker info >/dev/null 2>&1; then
            echo 'Starting Docker Desktop. Complete its first-launch prompts if shown.'
            open -a "$docker_app"
        fi
        ;;
    Linux)
        . /etc/os-release
        if ! command -v docker >/dev/null 2>&1; then
            case "$ID" in ubuntu|debian) ;; *) fail 'Automatic Docker installation on Linux supports Ubuntu and Debian. Use a local Docker Engine on other distributions.' ;; esac
            echo 'Installing Docker Engine and Compose from Docker’s package repository.'
            as_root apt-get update
            if ! apt-cache show docker-ce >/dev/null 2>&1; then
                as_root apt-get install -y ca-certificates curl
                as_root install -m 0755 -d /etc/apt/keyrings
                download "https://download.docker.com/linux/$ID/gpg" "$temp/docker.asc"
                as_root install -m 0644 "$temp/docker.asc" /etc/apt/keyrings/docker.asc
                printf 'deb [arch=%s signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/%s %s stable\n' \
                    "$(dpkg --print-architecture)" "$ID" "$VERSION_CODENAME" > "$temp/docker.list"
                as_root install -m 0644 "$temp/docker.list" /etc/apt/sources.list.d/markdown-quiz-docker.list
                as_root apt-get update
            fi
            as_root apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
            as_root systemctl enable --now docker
        fi
        if ! docker compose version >/dev/null 2>&1; then
            case "$ID" in ubuntu|debian) ;; *) fail 'The installed Docker Engine needs its Compose plugin.' ;; esac
            if apt-cache show docker-compose-plugin >/dev/null 2>&1; then
                as_root apt-get install -y docker-compose-plugin
            else
                as_root apt-get install -y docker-compose-v2
            fi
        fi
        if "$open_vault"; then
            obsidian=$(command -v obsidian || :)
            if [ -z "$obsidian" ] && [ -x "$HOME/.local/opt/obsidian/obsidian" ]; then
                obsidian=$HOME/.local/opt/obsidian/obsidian
            fi
            if [ -z "$obsidian" ] && ! { command -v xdg-mime >/dev/null && [ -n "$(xdg-mime query default x-scheme-handler/obsidian)" ]; }; then
                case "$ID" in ubuntu|debian) ;; *) fail 'Automatic Obsidian installation on Linux supports Ubuntu and Debian. Open this vault with an existing Obsidian installation.' ;; esac
                command -v curl >/dev/null || sudo apt-get install -y curl ca-certificates
                echo 'Downloading Obsidian Desktop.'
                if [ "$arch" = amd64 ]; then
                    download "$obsidian_release/obsidian_${version}_amd64.deb" "$temp/obsidian.deb"
                    printf '%s  %s\n' f77b6dfc8c040214f2febad2b1b9b051b6a838a47b0f4fb90a31cfcb79b8fcec "$temp/obsidian.deb" | sha256sum -c -
                    sudo apt-get install -y "$temp/obsidian.deb"
                    obsidian=$(command -v obsidian)
                else
                    download "$obsidian_release/obsidian-$version-arm64.tar.gz" "$temp/obsidian.tar.gz"
                    printf '%s  %s\n' acc219e57e2630c4936e7655126572b62167ea02c2e66f8c25c948ad072b4e70 "$temp/obsidian.tar.gz" | sha256sum -c -
                    mkdir "$temp/obsidian"
                    tar -xzf "$temp/obsidian.tar.gz" -C "$temp/obsidian"
                    binary=$(find "$temp/obsidian" -type f -name obsidian -print -quit)
                    [ -n "$binary" ] || fail 'The Obsidian archive did not contain its launcher.'
                    mkdir -p "$HOME/.local/opt/obsidian"
                    cp -a "$(dirname "$binary")/." "$HOME/.local/opt/obsidian/"
                    obsidian=$HOME/.local/opt/obsidian/obsidian
                fi
            fi
        fi
        if ! docker info >/dev/null 2>&1 && [ -S /var/run/docker.sock ] && [ ! -w /var/run/docker.sock ]; then
            if ! id -nG "$(id -un)" | tr ' ' '\n' | grep -qx docker; then
                echo 'Docker requires Docker group access for your account. This gives host administrator-level access through Docker.'
                as_root usermod -aG docker "$(id -un)"
            fi
            fail 'Sign out and back in to load your Docker group membership, then rerun this installer.'
        fi
        ;;
    *) fail 'Use the Windows launcher, or run this script on macOS or Linux.' ;;
esac

attempt=0
while :; do
    endpoint=$(docker context inspect --format '{{.Endpoints.docker.Host}}')
    case "$endpoint" in unix:///*) ;; *) fail 'Select a local Docker context before installing.' ;; esac
    os_type=$(docker --host "$endpoint" info --format '{{.OSType}}' 2>/dev/null || :)
    [ "$os_type" != linux ] || break
    attempt=$((attempt + 1))
    [ "$attempt" -lt 90 ] || fail 'The local Docker engine did not start. Finish Docker’s setup and rerun.'
    sleep 2
done

export QUIZ_DESKTOP_CONTROL=true QUIZ_BIND_ADDRESS=127.0.0.1 QUIZ_HOST_PORT=8765 QUIZ_HOSTNAME=localhost
compose() {
    if [ -f .env ]; then set -- --env-file .env "$@"; fi
    docker --host "$endpoint" compose --project-name markdown-quiz \
        -f deployment/server/docker-compose.yml -f deployment/local-docker/compose.local.yaml "$@"
}
backend=$(compose ps -a -q backend)
if [ -n "$backend" ]; then
    binding=$(docker --host "$endpoint" inspect --format '{{range (index .HostConfig.PortBindings "8765/tcp")}}{{.HostIp}}:{{.HostPort}}{{end}}' "$backend")
    [ "$binding" = '127.0.0.1:8765' ] || fail 'The existing Markdown Quiz backend is configured for a different address or port.'
fi

if ! "$backend_only"; then
    echo 'Building the Obsidian plugin inside Docker.'
    docker --host "$endpoint" build -f deployment/images/Dockerfile.plugin -t markdown-quiz-plugin-installer:local .
fi
compose_up() {
    if "$backend_only"; then set -- --no-recreate "$@"; fi
    compose up -d "$@"
}
echo 'Starting the local Docker backend.'
compose_up --build --wait --wait-timeout 1200 backend
echo 'Preparing Ollama models. First-time downloads can take several minutes.'
compose_up --no-deps model-setup
compose logs --tail 10 model-setup
compose wait model-setup
model_id=$(compose ps -a -q model-setup)
status=$(docker --host "$endpoint" inspect --format '{{.State.Status}} {{.State.ExitCode}}' "$model_id")
[ "$status" = 'exited 0' ] || fail 'Model setup could not finish. Check the model-setup logs.'
compose exec -T backend python -m quiz_backend.credentials --show-login >/dev/null
if "$backend_only"; then exit 0; fi

if pgrep -ix obsidian >/dev/null 2>&1; then
    "$open_vault" || fail 'Close Obsidian before running the installer with --no-open.'
    printf 'Quit Obsidian so it can reload the plugin settings, then press Enter: '
    read -r ignored
    ! pgrep -ix obsidian >/dev/null 2>&1 || fail 'Obsidian is still running. Quit it, then rerun the installer.'
fi
mkdir -p "$vault/.obsidian"
docker --host "$endpoint" run --rm --network none --user "$(id -u):$(id -g)" \
    --volume "$vault/.obsidian:/vault" markdown-quiz-plugin-installer:local

echo 'Local Docker is ready. Markdown Quiz Generator connects when the selected vault opens.'
echo 'If Obsidian shows Restricted Mode, enable community plugins for this vault.'
if "$open_vault"; then
    echo 'If Obsidian asks which vault to open, select the same folder.'
    uri=obsidian://choose-vault
    if "$existing"; then
        encoded=$(printf %s "$vault" | od -An -v -tx1 | awk '{for (i=1; i<=NF; i++) printf "%%%s", $i}')
        uri="obsidian://open?path=$encoded"
    fi
    if [ "$platform" = Darwin ]; then
        open -a "$obsidian" "$uri"
    elif [ -n "$obsidian" ]; then
        "$obsidian" "$uri" </dev/null >/dev/null 2>&1 &
    else
        xdg-open "$uri"
    fi
fi
