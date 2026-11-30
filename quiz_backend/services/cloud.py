"""Request-scoped OpenAI-compatible generation. Credentials are never persisted."""
# Load json.
import json
# Use urlsplit from urllib.parse.
from urllib.parse import urlsplit
# Use Request, build_opener, HTTPRedirectHandler, ProxyHandler from urllib.request.
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
# Use HTTPError from urllib.error.
from urllib.error import HTTPError

# Use GENERATION_SYSTEM from ollama.
from .ollama import GENERATION_SYSTEM


# Define No Redirect.
class NoRedirect(HTTPRedirectHandler):
    # Redirect request.
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Return None.
        return None


def validate_endpoint(url, *, allowed_hosts: tuple[str, ...] | None = None):
    """Validate a user endpoint before sending credentials or study material."""
    # Use urlsplit(url) to obtain parsed.
    parsed = urlsplit(url)
    # Enforce the following requirement: API base URL must use HTTPS without credentials, query, or fragment.
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or
            parsed.password or parsed.query or parsed.fragment):
        # Report Value Error.
        raise ValueError('API base URL must use HTTPS without credentials, query, or fragment.')
    # Enforce the following requirement: Choose an approved HTTPS provider host for this managed server.
    if allowed_hosts is not None and (parsed.hostname not in allowed_hosts or parsed.port not in (None, 443)):
        # Report Value Error.
        raise ValueError('Choose an approved HTTPS provider host for this managed server.')
    # Return url.rstrip('/').
    return url.rstrip('/')


# Request json.
def request_json(settings, prompt, schema):
    # Use getattr(settings, 'api_key', '') to obtain key.
    key = getattr(settings, 'api_key', '')
    # Enforce the following requirement: Enter an API key in settings or the quiz API controls.
    if not key:
        # Report Value Error.
        raise ValueError('Enter an API key in settings or the quiz API controls.')
    # Use getattr(settings, 'api_model', '').strip() to obtain model.
    model = getattr(settings, 'api_model', '').strip()
    # Enforce the following requirement: Enter an API model name.
    if not model:
        # Report Value Error.
        raise ValueError('Enter an API model name.')
    # Use validate_endpoint(…) to obtain endpoint.
    endpoint = validate_endpoint(settings.api_url, allowed_hosts=getattr(settings, 'cloud_hosts', None))
    # Enforce the following requirement: This quiz uses a different API provider. Restore its API URL and key, or start a new quiz.
    if endpoint != getattr(settings, 'api_key_url', '').rstrip('/'):
        # Report Value Error.
        raise ValueError('This quiz uses a different API provider. Restore its API URL and key, or start a new quiz.')
    # Build the mapping for payload.
    payload = dict(model=model, messages=[
        dict(role='system', content=GENERATION_SYSTEM + ' Return only a JSON object matching this schema: ' + json.dumps(schema)),  # Supply role, content.
        dict(role='user', content=prompt)], response_format={'type': 'json_object'})  # Supply response_format, type, role, content.
    # Use Request(…) to obtain request.
    request = Request(endpoint + '/chat/completions', data=json.dumps(payload).encode(),
                      headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key})  # Supply headers, Content-Type, Authorization.
    # Handle HTTPError, OSError, Value Error, Key Error, Index Error, Type Error during this operation.
    try:
        # Explicit HTTPS endpoints control where credentials go. Ambient HTTP
        # proxy variables are outside the provider settings.
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=settings.ollama_timeout) as response:
            # Use response.read(1000001) to obtain raw.
            raw = response.read(1_000_001)
        # Enforce the following requirement: API response exceeds the size limit.
        if len(raw) > 1_000_000:
            # Report Value Error.
            raise ValueError('API response exceeds the size limit.')
        # Decode the JSON into envelope.
        envelope = json.loads(raw)
        # Decode the JSON into result.
        result = json.loads(envelope['choices'][0]['message']['content'])
        # Enforce the following requirement: Expected a JSON object.
        if not isinstance(result, dict):
            # Report Value Error.
            raise ValueError('Expected a JSON object.')
        # Return result.
        return result
    except HTTPError as exc:  # Handle HTTPError from the preceding operation.
        # Provider bodies can echo credentials or prompts; never surface them.
        raise RuntimeError(f'API request failed (HTTP {exc.code}). Check your key, model, quota, and API URL.') from None
    except OSError:  # Handle OSError from the preceding operation.
        # Report Runtime Error.
        raise RuntimeError('API unavailable or timed out. Check the provider and retry.') from None
    except (ValueError, KeyError, IndexError, TypeError):  # Handle (ValueError, KeyError, IndexError, TypeError) from the preceding operation.
        # Report Value Error.
        raise ValueError('API returned invalid JSON content. Use a model supporting JSON output.') from None
