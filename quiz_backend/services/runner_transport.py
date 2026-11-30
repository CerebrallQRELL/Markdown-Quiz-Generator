"""Private, bounded protocol between the managed API and the Docker runner."""

# Load json.
import json
# Load os.
import os
# Load re.
import re
# Load socket.
import socket
# Load struct.
import struct
# Load time.
import time
# Use Path from pathlib.
from pathlib import Path


# Set MAX_FRAME_BYTES to 1100000.
MAX_FRAME_BYTES = 1_100_000
# Use struct.Struct('!I') to obtain FRAME_LENGTH.
FRAME_LENGTH = struct.Struct("!I")
# Use re.compile('[0-9a-f]{64}') to obtain TOKEN_FORMAT.
TOKEN_FORMAT = re.compile(r"[0-9a-f]{64}")
# Prepare RESPONSE_TIMEOUTS for this operation.
RESPONSE_TIMEOUTS = {"terminal_start": 75, "terminal_line": 75, "health": 35, "run": 95, "libraries": 330}


# Unique fields.
def _unique_fields(pairs: list[tuple[str, object]]) -> dict:
    # Prepare result for this operation.
    result = {}
    # Read each (name, value) from pairs.
    for name, value in pairs:
        # Enforce the following requirement: Repeated runner field.
        if name in result:
            # Report Value Error.
            raise ValueError("Repeated runner field.")
        # Set result[name] from value.
        result[name] = value
    # Return result.
    return result


def read_token(path: str | Path) -> str:
    """Read the deployment secret with a fixed upper bound on file contents."""
    # Keep Path(path).open(encoding='ascii') active for this block.
    with Path(path).open(encoding="ascii") as stream:
        # Use stream.read(67).removesuffix('\n') to obtain token.
        token = stream.read(67).removesuffix("\n")
    # Enforce the following requirement: Invalid runner token.
    if not TOKEN_FORMAT.fullmatch(token):
        # Report Value Error.
        raise ValueError("Invalid runner token.")
    # Return token.
    return token


def receive_frame(connection: socket.socket, timeout: float) -> dict:
    """Read one length-prefixed JSON object before a single overall deadline."""
    # Set deadline from time.monotonic() + timeout.
    deadline = time.monotonic() + timeout

    # Read exactly.
    def read_exactly(length: int) -> bytes:
        # Use bytearray() to obtain result.
        result = bytearray()
        # Repeat while len(result) < length.
        while len(result) < length:
            # Set remaining from deadline - time.monotonic().
            remaining = deadline - time.monotonic()
            # Enforce the following requirement: Runner frame timed out.
            if remaining <= 0:
                # Report Timeout Error.
                raise TimeoutError("Runner frame timed out.")
            # Call connection.settimeout with remaining.
            connection.settimeout(remaining)
            # Use connection.recv(min(65536, length - len(result))) to obtain chunk.
            chunk = connection.recv(min(65536, length - len(result)))
            # Enforce the following requirement: Incomplete runner frame.
            if not chunk:
                # Report Value Error.
                raise ValueError("Incomplete runner frame.")
            # Call result.extend with chunk.
            result.extend(chunk)
        # Return bytes(result).
        return bytes(result)

    # Use FRAME_LENGTH.unpack(read_exactly(FRAME_LENGTH.size)) to obtain (length,).
    (length,) = FRAME_LENGTH.unpack(read_exactly(FRAME_LENGTH.size))
    # Enforce the following requirement: Invalid runner frame length.
    if not 0 < length <= MAX_FRAME_BYTES:
        # Report Value Error.
        raise ValueError("Invalid runner frame length.")
    # Decode the JSON into result.
    result = json.loads(
        read_exactly(length).decode("utf-8"), object_pairs_hook=_unique_fields  # Supply object_pairs_hook.
    )
    # Enforce the following requirement: Runner frame must contain an object.
    if not isinstance(result, dict):
        # Report Value Error.
        raise ValueError("Runner frame must contain an object.")
    # Return result.
    return result


def send_frame(connection: socket.socket, message: dict) -> None:
    """Bound the wire representation independently of operation-specific limits."""
    # Use json.dumps(message, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode(…) to obtain data.
    data = json.dumps(
        message, ensure_ascii=False, allow_nan=False, separators=(",", ":")  # Supply ensure_ascii, allow_nan, separators.
    ).encode("utf-8")  # Complete the inputs for data.
    # Enforce the following requirement: Runner frame is too large.
    if len(data) > MAX_FRAME_BYTES:
        # Report Value Error.
        raise ValueError("Runner frame is too large.")
    # Call connection.settimeout with 5.
    connection.settimeout(5)
    # Call connection.sendall with FRAME_LENGTH.pack(len(data)) + data.
    connection.sendall(FRAME_LENGTH.pack(len(data)) + data)


def runner_request(operation: str, **arguments) -> dict:
    """Call the private Unix socket and reject missing or malformed responses."""
    # Use os.environ.get('QUIZ_RUNNER_SOCKET') to obtain path.
    path = os.environ.get("QUIZ_RUNNER_SOCKET")
    # Use os.environ.get('QUIZ_RUNNER_TOKEN_FILE') to obtain token_path.
    token_path = os.environ.get("QUIZ_RUNNER_TOKEN_FILE")
    # Enforce the following requirement: The managed execution runner is not configured.
    if (
        not path
        or not token_path
        or not Path(path).is_absolute()
        or not Path(token_path).is_absolute()
    ):
        # Report Runtime Error.
        raise RuntimeError("The managed execution runner is not configured.")
    # Handle Attribute Error, OSError, Value Error, Recursion Error during this operation.
    try:
        # Use read_token(token_path) to obtain token.
        token = read_token(token_path)
        # Keep socket.socket(socket.AF_UNIX) active for this block.
        with socket.socket(socket.AF_UNIX) as connection:
            # Call connection.settimeout with 5.
            connection.settimeout(5)
            # Call connection.connect with path.
            connection.connect(path)
            # Call send_frame with connection.
            send_frame(connection, dict(operation=operation, token=token, **arguments))
            # Use receive_frame(connection, RESPONSE_TIMEOUTS[operation]) to obtain response.
            response = receive_frame(connection, RESPONSE_TIMEOUTS[operation])
    except (AttributeError, OSError, ValueError, RecursionError) as exc:  # Handle (AttributeError, OSError, ValueError, RecursionError) from the preceding operation.
        # Report Runtime Error.
        raise RuntimeError("The managed execution runner is unavailable.") from exc

    # Take this branch when response.keys() == {'result'} and isinstance(response['result'], dict).
    if response.keys() == {"result"} and isinstance(response["result"], dict):
        # Return response['result'].
        return response["result"]
    # Take this branch when the values of isinstance, str, response, len.
    if (
        response.keys() == {"error"}
        and isinstance(response["error"], str)
        and len(response["error"]) <= 2000
    ):
        # Report Runtime Error.
        raise RuntimeError(response["error"])
    # Report Runtime Error.
    raise RuntimeError("Invalid response from the managed execution runner.")
