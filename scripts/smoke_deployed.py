"""Check the deployed API from within its backend container."""

from base64 import b64encode
import json
import ssl
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from quiz_backend.credentials import Credentials


def main():
    health_url = 'https://127.0.0.1:8765/api/v1/health'
    context = ssl.create_default_context(cafile='/certs/ca.crt')
    try:
        with urlopen(health_url, context=context, timeout=15):
            raise RuntimeError('Health endpoint accepted an unauthenticated request')
    except HTTPError as error:
        if error.code != 401:
            raise

    login = Credentials('/certs').login()
    auth = b64encode(f"{login['username']}:{login['password']}".encode()).decode('ascii')
    request = Request(health_url, headers={'Authorization': f'Basic {auth}'})
    with urlopen(request, context=context, timeout=30) as response:
        health = json.load(response)
    if (health['service'] != 'markdown-quiz-generator' or health['api_version'] != 1
            or health['status'] != 'ok' or not health['sandbox'] or not health['ollama']):
        raise RuntimeError('Backend health check failed')
    print('Deployed HTTPS API, authentication, sandbox and Ollama passed.')


if __name__ == '__main__':
    main()
