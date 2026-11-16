"""Prepare persistent credentials inside Docker, then run the existing API."""
import os
from pathlib import Path
import secrets
import subprocess
import sys


def prepare_security(folder):
    os.umask(0o077)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    token_path = folder / 'token'
    token = os.getenv('QUIZ_API_TOKEN', '').strip()
    if not token:
        token = token_path.read_text().strip() if token_path.exists() else secrets.token_hex(32)
    if len(token) < 32 or not token.isascii() or any(c.isspace() for c in token):
        raise ValueError('QUIZ_API_TOKEN must contain at least 32 ASCII characters without whitespace.')
    token_path.write_text(token + '\n')
    token_path.chmod(0o600)

    def openssl(*args):
        return subprocess.run(['openssl', *args], cwd=folder, check=True,
                              capture_output=True, timeout=60)

    if not (folder / 'ca.crt').exists() and not (folder / 'ca.key').exists():
        openssl('req', '-x509', '-newkey', 'rsa:3072', '-nodes', '-days', '3650',
                '-subj', '/CN=Markdown Quiz Local CA',
                '-addext', 'basicConstraints=critical,CA:TRUE',
                '-addext', 'keyUsage=critical,keyCertSign,cRLSign',
                '-keyout', 'ca.key', '-out', 'ca.crt')
    if not all((folder / name).is_file() for name in ('ca.crt', 'ca.key')):
        raise ValueError('Incomplete CA files; restore the security volume from backup.')
    try:
        openssl('x509', '-checkend', '2592000', '-noout', '-in', 'server.crt')
        renew = not (folder / 'server.key').is_file()
    except subprocess.CalledProcessError:
        renew = True
    if renew:
        openssl('req', '-new', '-newkey', 'rsa:3072', '-nodes', '-subj', '/CN=localhost',
                '-keyout', 'server.key', '-out', 'server.csr')
        (folder / 'server.ext').write_text(
            'subjectAltName=DNS:localhost,IP:127.0.0.1\n'
            'basicConstraints=critical,CA:FALSE\n'
            'keyUsage=critical,digitalSignature,keyEncipherment\n'
            'extendedKeyUsage=serverAuth\n')
        openssl('x509', '-req', '-in', 'server.csr', '-CA', 'ca.crt', '-CAkey', 'ca.key',
                '-CAcreateserial', '-days', '365', '-sha256', '-extfile', 'server.ext', '-out', 'server.crt')
        (folder / 'server.csr').unlink()
        (folder / 'server.ext').unlink()
    for name in ('ca.key', 'server.key'):
        (folder / name).chmod(0o600)
    return token


def main():
    os.environ['QUIZ_API_TOKEN'] = prepare_security('/certs')
    image = os.getenv('SANDBOX_IMAGE', 'python:3.13-alpine')
    if subprocess.run(['docker', 'image', 'inspect', image], stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL, timeout=30).returncode:
        subprocess.run(['docker', 'pull', image], check=True, timeout=600)
    os.execv(sys.executable, [sys.executable, '-m', 'quiz_backend.api', '--managed',
             '--host', '0.0.0.0', '--port', '8765',
             '--tls-cert', '/certs/server.crt', '--tls-key', '/certs/server.key'])


if __name__ == '__main__':
    main()
