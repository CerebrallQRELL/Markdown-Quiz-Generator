"""Server profile policy checks without a network or Docker daemon."""

# Load os.
import os
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Load unittest.
import unittest
# Use patch from unittest.mock.
from unittest.mock import patch

# Use main from quiz_backend.api.
from quiz_backend.api import main
# Use Settings from quiz_backend.config.
from quiz_backend.config import Settings
# Use request_json from quiz_backend.services.cloud.
from quiz_backend.services.cloud import request_json


# Define Managed Boundary Tests.
class ManagedBoundaryTests(unittest.TestCase):
    # Verify that non loopback api requires tls before opening a listener.
    def test_non_loopback_api_requires_tls_before_opening_a_listener(self):
        # Keep TemporaryDirectory(), patch.dict(os.environ, {'QUIZ_API_TOKEN': 'a' * 64, 'DATA_PATH': directory}), patch('quiz_backend.api.ThreadingHTTPServer'), patch('sys.stderr') active for this block.
        with (
            TemporaryDirectory() as directory,
            patch.dict(
                os.environ, {"QUIZ_API_TOKEN": "a" * 64, "DATA_PATH": directory}  # Supply QUIZ_API_TOKEN, DATA_PATH.
            ),
            patch("quiz_backend.api.ThreadingHTTPServer") as server,
            patch("sys.stderr") as stderr,
        ):
            # Keep self.assertRaises(SystemExit) active for this block.
            with self.assertRaises(SystemExit):
                # Call main with ['--managed', '--host', '0.0.0.0'].
                main([ "--host", "0.0.0.0"])
        # Confirm server received no calls.
        server.assert_not_called()
        # Call assertIn with 'TLS'.
        self.assertIn(
            "TLS", "".join(call.args[0] for call in stderr.write.call_args_list)  # Complete the inputs for self.assertIn.
        )

    # Verify that managed cloud request checks approved host before transport.
    def test_managed_cloud_request_checks_approved_host_before_transport(self):
        # Use Settings() to obtain settings.
        settings = Settings()
        # Prepare settings.cloud_hosts for this operation.
        settings.cloud_hosts = ("provider.test",)
        # Set settings.api_key to 'synthetic-key'.
        settings.api_key = "synthetic-key"
        settings.api_url = settings.api_key_url = "https://other.test/v1"
        # Set settings.api_model to 'mock-model'.
        settings.api_model = "mock-model"
        # Keep patch('quiz_backend.services.cloud.build_opener') active for this block.
        with patch("quiz_backend.services.cloud.build_opener") as opener:
            # Keep self.assertRaisesRegex(ValueError, 'approved HTTPS provider host') active for this block.
            with self.assertRaisesRegex(ValueError, "approved HTTPS provider host"):
                # Call request_json with settings.
                request_json(settings, "synthetic exercise", {})
        # Confirm opener received no calls.
        opener.assert_not_called()
