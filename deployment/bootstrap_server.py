"""Prepare persistent credentials inside Docker, then run the existing API."""
import os
from pathlib import Path
import re
import ssl
import json
from ipaddress import ip_address
import subprocess
import sys


def prepare_security(folder):
    os.umask(0o077)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    host = os.getenv('QUIZ_HOSTNAME', 'localhost')
    try:
        san = 'IP:' + str(ip_address(host))
    except ValueError:
        if not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?', host):
            raise ValueError('Invalid QUIZ_HOSTNAME')
        san = 'DNS:' + host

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
        renew = (not (folder / 'server.key').is_file() or
                 not (folder / 'hostname').is_file() or (folder / 'hostname').read_text() != host)
    except subprocess.CalledProcessError:
        renew = True
    if renew:
        openssl('req', '-new', '-newkey', 'rsa:3072', '-nodes', '-subj', '/CN=localhost',
                '-keyout', 'server.key', '-out', 'server.csr')
        (folder / 'server.ext').write_text(
            f'subjectAltName=DNS:localhost,IP:127.0.0.1,{san}\n'
            'basicConstraints=critical,CA:FALSE\n'
            'keyUsage=critical,digitalSignature,keyEncipherment\n'
            'extendedKeyUsage=serverAuth\n')
        openssl('x509', '-req', '-in', 'server.csr', '-CA', 'ca.crt', '-CAkey', 'ca.key',
                '-CAcreateserial', '-days', '365', '-sha256', '-extfile', 'server.ext', '-out', 'server.crt')
        # Unlink the combined value.
        (folder / 'server.csr').unlink()
        # Unlink the combined value.
        (folder / 'server.ext').unlink()
    for name in ('ca.key', 'server.key'):
        (folder / name).chmod(0o600)
    (folder / 'hostname').write_text(host)
    return host


def main():
    from quiz_backend.credentials import Credentials
    folder = Path('/certs')
    if '--ready' in sys.argv:
        from urllib.request import urlopen
        context = ssl.create_default_context(cafile=str(folder / 'ca.crt'))
        with urlopen('https://127.0.0.1:8765/api/v1/ready', context=context, timeout=3) as reply:
            if json.load(reply).get('ready') is not True:
                raise RuntimeError('Backend is starting')
        return
    host = prepare_security(folder)
    login = Credentials(folder).login()
    authority = f'[{host}]' if ':' in host else host
    public_port = os.getenv('QUIZ_PUBLIC_PORT', '8765')
    print(f'Quiz API https://{authority}:{public_port}', flush=True)
    print('Read the plugin username and password inside the backend container with '
          'python -m quiz_backend.credentials --show-login', flush=True)
    if os.getenv('MQ_DESKTOP_LOGIN') == '1':
        # Only the bundled desktop mounts this volume, read-only.
        target = Path('/run/quiz-desktop/login.json')
        temporary = target.with_suffix('.tmp')
        temporary.write_text(json.dumps(login))
        temporary.chmod(0o644)
        temporary.replace(target)
    from quiz_backend.api import main as serve
    serve(['--host', '0.0.0.0', '--port', '8765', '--tls-cert', '/certs/server.crt',
           '--tls-key', '/certs/server.key'])


if __name__ == '__main__':
    main()
