"""Check Docker command construction and cleanup, with separate integration cases for a live engine."""
# Load io.
import io
# Load os.
import os
# Load subprocess.
import subprocess
# Load unittest.
import unittest
# Use Mock, patch from unittest.mock.
from unittest.mock import Mock, patch

# Use Settings from quiz_backend.config.
from quiz_backend.config import Settings
# Use run_in_sandbox from quiz_backend.services.sandbox.
from quiz_backend.services.sandbox import run_in_sandbox


# Define Sandbox Policy Tests.
class SandboxPolicyTests(unittest.TestCase):
    # Verify that policy and cleanup.
    @patch('quiz_backend.services.sandbox.shutil.which', return_value='docker')
    @patch('quiz_backend.services.sandbox.subprocess.run')
    @patch('quiz_backend.services.sandbox.subprocess.Popen')
    def test_policy_and_cleanup(self, popen, run, which):
        # Prepare run.side_effect for this operation.
        run.side_effect = [subprocess.CompletedProcess([], 0, 'id', ''),
                           subprocess.CompletedProcess([], 0, 'exited 0', ''),  # Complete the inputs for run.side_effect.
                           subprocess.CompletedProcess([], 0, '', '')]  # Complete the inputs for run.side_effect.
        # Create a test double for process.
        process = Mock(stdin=io.BytesIO(), stdout=io.BytesIO(b'2\n'), stderr=io.BytesIO())
        # Set process.poll.return_value to 0.
        process.poll.return_value = 0
        # Set popen.return_value from process.
        popen.return_value = process
        # Verify run_in_sandbox('print(2)', Settings()).stdout matches '2\n'.
        self.assertEqual(run_in_sandbox('print(2)', Settings()).stdout, '2\n')
        # Set args from run.call_args_list[0].args[0].
        args = run.call_args_list[0].args[0]
        # Read each (flag, value) from the list of values.
        for flag, value in [('--network', 'none'), ('--cap-drop', 'ALL'), ('--user', '10001:10001'),
                            ('--pids-limit', '32'), ('--memory', '128m'), ('--memory-swap', '128m')]:
            # Verify args[args.index(flag) + 1] matches value.
            self.assertEqual(args[args.index(flag) + 1], value)
        # Call assertIn with 'OPENBLAS_NUM_THREADS=1'.
        self.assertIn('OPENBLAS_NUM_THREADS=1', args)
        # Call assertIn with '--read-only'.
        self.assertIn('--read-only', args)
        # Check Not In for '--privileged'.
        self.assertNotIn('--privileged', args)
        # Check Not In for '-v'.
        self.assertNotIn('-v', args)
        # Take this branch when os.name == 'nt'.
        if os.name == 'nt':
            # Verify popen.call_args.kwargs['creationflags'] matches subprocess.CREATE_NO_WINDOW.
            self.assertEqual(popen.call_args.kwargs['creationflags'], subprocess.CREATE_NO_WINDOW)
            # Call assertTrue with all(…).
            self.assertTrue(all(call.kwargs['creationflags'] == subprocess.CREATE_NO_WINDOW for call in run.call_args_list))
        # Verify run.call_args_list[-1].args[0][1:3] matches ['rm', '--force'].
        self.assertEqual(run.call_args_list[-1].args[0][1:3], ['rm', '--force'])

    # Verify that timeout removes container.
    @patch('quiz_backend.services.sandbox.shutil.which', return_value='docker')
    @patch('quiz_backend.services.sandbox.subprocess.run')
    @patch('quiz_backend.services.sandbox.subprocess.Popen')
    def test_timeout_removes_container(self, popen, run, which):
        # Use subprocess.CompletedProcess([], 0, '', '') to obtain run.return_value.
        run.return_value = subprocess.CompletedProcess([], 0, '', '')
        # Create a test double for process.
        process = Mock(stdin=io.BytesIO(), stdout=io.BytesIO(), stderr=io.BytesIO())
        # Set process.poll.return_value to None.
        process.poll.return_value = None
        # Set popen.return_value from process.
        popen.return_value = process
        # Use run_in_sandbox('while True: pass', Settings(sandbox_timeout=0.01)) to obtain result.
        result = run_in_sandbox('while True: pass', Settings(sandbox_timeout=0.01))
        # Call assertTrue with result.timed_out.
        self.assertTrue(result.timed_out)
        # Call process.kill.assert_called_once().
        process.kill.assert_called_once()
        # Verify run.call_args_list[-1].args[0][1:3] matches ['rm', '--force'].
        self.assertEqual(run.call_args_list[-1].args[0][1:3], ['rm', '--force'])


# Define Docker Integration Tests.
@unittest.skipUnless(os.getenv('RUN_DOCKER_TESTS') == '1', 'Requires running Docker and sandbox image')
class DockerIntegrationTests(unittest.TestCase):
    # Verify that real execution alternative and runtime error.
    def test_real_execution_alternative_and_runtime_error(self):
        # Use Settings() to obtain settings.
        settings = Settings()
        # Verify run_in_sandbox('print(1 + 1)', settings).stdout matches '2\n'.
        self.assertEqual(run_in_sandbox('print(1 + 1)', settings).stdout, '2\n')
        # Use run_in_sandbox('raise ValueError("bad")', settings) to obtain result.
        result = run_in_sandbox('raise ValueError("bad")', settings)
        # Call assertNotEqual with result.exit_code.
        self.assertNotEqual(result.exit_code, 0)
        # Call assertIn with 'ValueError'.
        self.assertIn('ValueError', result.stderr)

    # Verify that infinite loop and output cap.
    def test_infinite_loop_and_output_cap(self):
        # Call assertTrue with run_in_sandbox('while True: pass', Settings(sandbox_timeout=2)).timed_out.
        self.assertTrue(run_in_sandbox('while True: pass', Settings(sandbox_timeout=2)).timed_out)
        # Use run_in_sandbox('print("x" * 100000)', Settings()) to obtain result.
        result = run_in_sandbox('print("x" * 100000)', Settings())
        # Call assertTrue with result.output_limited.
        self.assertTrue(result.output_limited)

    # Verify that nonroot readonly and network policy.
    def test_nonroot_readonly_and_network_policy(self):
        # Use run_in_sandbox(…) to obtain result.
        result = run_in_sandbox('import os\nprint(os.getuid())\nopen("/blocked", "w")', Settings())
        # Verify result.stdout matches '10001\n'.
        self.assertEqual(result.stdout, '10001\n')
        # Call assertFalse with result.successful.
        self.assertFalse(result.successful)


# Run the entry point when this file is launched directly.
if __name__ == '__main__':
    # Main on unittest.
    unittest.main()
