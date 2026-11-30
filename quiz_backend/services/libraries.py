"""Prepare optional third-party libraries in a dedicated quiz image."""
# Load hashlib.
import hashlib
# Load re.
import re
# Load shutil.
import shutil
# Load subprocess.
import subprocess
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory

# Use hidden_process_options from sandbox.
from .sandbox import hidden_process_options
# Use runner_request from runner_transport.
from .runner_transport import runner_request


# Package names.
def package_names(value):
    # Enforce the following requirement: Enter package names separated by spaces, commas, or new lines.
    if not isinstance(value, str) or len(value) > 2000:
        # Report Value Error.
        raise ValueError('Enter package names separated by spaces, commas, or new lines.')
    # Sort the items for packages.
    packages = sorted(set(filter(None, re.split(r'[\s,]+', value))))
    # Enforce the following requirement: Use up to 20 package names, optionally with ==version (for example numpy==2.3.0).
    if len(packages) > 20 or any(not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*(?:==[A-Za-z0-9][A-Za-z0-9_.+-]*)?', p) for p in packages):
        # Report Value Error.
        raise ValueError('Use up to 20 package names, optionally with ==version (for example numpy==2.3.0).')
    # Return packages.
    return packages


def install_libraries(value, *, managed: bool = False):
    """Build for an explicit package request using the configured execution boundary."""
    # Use package_names(value) to obtain packages.
    packages = package_names(value)
    # Take this branch when managed.
    if managed:
        # Use runner_request('libraries', packages=' '.join(packages)) to obtain result.
        result = runner_request('libraries', packages=' '.join(packages))
        # Enforce the following requirement: Invalid library response from the managed execution runner.
        if result.keys() != {'image', 'packages'} or not isinstance(result['image'], str) or result['packages'] != ' '.join(packages):
            # Report Runtime Error.
            raise RuntimeError('Invalid library response from the managed execution runner.')
        # Set image from result['image'].
        image = result['image']
        # Enforce the following requirement: The managed execution runner returned an unverified library image.
        if packages and not re.fullmatch(r'sha256:[0-9a-f]{64}', image):
            # Report Runtime Error.
            raise RuntimeError('The managed execution runner returned an unverified library image.')
        # Return (image, result['packages']).
        return image, result['packages']
    # Take this branch when not packages.
    if not packages:
        # Return ('python:3.13-alpine', '').
        return 'python:3.13-alpine', ''
    # Use shutil.which('docker') to obtain executable.
    executable = shutil.which('docker')
    # Enforce the following requirement: Start Docker Desktop before installing Python libraries.
    if not executable:
        # Report Runtime Error.
        raise RuntimeError('Start Docker Desktop before installing Python libraries.')
    # Set base to 'python:3.13-slim'.
    base = 'python:3.13-slim'
    # Set identity from hashlib.sha256((base + '\n' + '\n'.join(packages)).encode()).hexdigest()[:24].
    identity = hashlib.sha256((base + '\n' + '\n'.join(packages)).encode()).hexdigest()[:24]
    # Set image from 'markdown-quiz-libraries:' + identity.
    image = 'markdown-quiz-libraries:' + identity
    # Only wheel distributions; package build scripts never run on the host.
    dockerfile = (f'FROM {base}\n' +
                  'RUN python -m pip install --no-cache-dir --only-binary=:all: -- ' + ' '.join(packages) + '\n')  # Complete the inputs for dockerfile.
    # Handle OSError, subprocess Timeout Expired during this operation.
    try:
        # Keep TemporaryDirectory(prefix='quiz-libraries-') active for this block.
        with TemporaryDirectory(prefix='quiz-libraries-') as context:
            # Use subprocess.run(…) to obtain result.
            result = subprocess.run([executable, 'build', '--tag', image, '--file', '-', context],
                                    input=dockerfile, capture_output=True, text=True, timeout=300,  # Supply input, capture_output, text, timeout.
                                    **hidden_process_options())  # Complete the inputs for result.
    except (OSError, subprocess.TimeoutExpired) as exc:  # Handle (OSError, subprocess.TimeoutExpired) from the preceding operation.
        # Report Runtime Error.
        raise RuntimeError('Library installation failed or timed out. Check Docker and your connection, then retry.') from exc
    # Take this branch when result.returncode.
    if result.returncode:
        # Report Runtime Error.
        raise RuntimeError('Could not install libraries. Check package names and Python 3.13 wheel availability. ' + result.stderr[-2000:])
    # Handle OSError, subprocess Timeout Expired during this operation.
    try:
        # Use subprocess.run(…) to obtain inspected.
        inspected = subprocess.run([executable, 'image', 'inspect', '--format', '{{.Id}}', image],
                                   capture_output=True, text=True, timeout=15, **hidden_process_options())  # Supply capture_output, text, timeout.
    except (OSError, subprocess.TimeoutExpired) as exc:  # Handle (OSError, subprocess.TimeoutExpired) from the preceding operation.
        # Report Runtime Error.
        raise RuntimeError('Could not verify the installed library image. Retry installation.') from exc
    # Use inspected.stdout.strip() to obtain image_id.
    image_id = inspected.stdout.strip()
    # Enforce the following requirement: Could not verify the installed library image. Retry installation.
    if inspected.returncode or not re.fullmatch(r'sha256:[0-9a-f]{64}', image_id):
        # Report Runtime Error.
        raise RuntimeError('Could not verify the installed library image. Retry installation.')
    # Return (image_id, ' '.join(packages)).
    return image_id, ' '.join(packages)
