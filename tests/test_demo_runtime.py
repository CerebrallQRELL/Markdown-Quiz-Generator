"""Docker demo lifecycle checks without real processes or polling delays."""
# Load os.
import os
# Use Path from pathlib.
from pathlib import Path
# Load subprocess.
import subprocess
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Load unittest.
import unittest
# Use Mock, call, patch from unittest.mock.
from unittest.mock import Mock, call, patch

# Use main, source_revision, supervise from deployment.run_demo_backend.
from deployment.run_demo_backend import main, source_revision, supervise


# Define Demo Runtime Tests.
class DemoRuntimeTests(unittest.TestCase):
    # Verify that demo requires the private runner before launch.
    def test_demo_requires_the_private_runner_before_launch(self):
        # Keep patch.dict(os.environ, {}, clear=True), patch('deployment.run_demo_backend.supervise') active for this block.
        with patch.dict(os.environ, {}, clear=True), patch('deployment.run_demo_backend.supervise') as launch:
            # Keep self.assertRaisesRegex(RuntimeError, 'private execution runner') active for this block.
            with self.assertRaisesRegex(RuntimeError, 'private execution runner'):
                # Main.
                main()
        # Confirm launch received no calls.
        launch.assert_not_called()

    # Verify that demo launch keeps the socket and local vault mode.
    def test_demo_launch_keeps_the_socket_and_local_vault_mode(self):
        # Prepare runner for this operation.
        runner = {
            'QUIZ_RUNNER_SOCKET': '/run/quiz-runner/runner.sock',  # Supply QUIZ_RUNNER_SOCKET.
            'QUIZ_RUNNER_TOKEN_FILE': '/run/quiz-runner/token',  # Supply QUIZ_RUNNER_TOKEN_FILE.
            'QUIZ_API_TOKEN': 'do-not-inherit',  # Supply QUIZ_API_TOKEN.
        }
        # Keep patch.dict(os.environ, runner, clear=True), patch('deployment.run_demo_backend.signal.signal'), patch('deployment.run_demo_backend.supervise', return_value=0), patch('deployment.run_demo_backend.subprocess.run') active for this block.
        with patch.dict(os.environ, runner, clear=True), \
                patch('deployment.run_demo_backend.signal.signal'), \
                patch('deployment.run_demo_backend.supervise', return_value=0) as launch, \
                patch('deployment.run_demo_backend.subprocess.run') as child:
            # Verify main() matches 0.
            self.assertEqual(main(), 0)
            # Verify os.environ['QUIZ_RUNNER_SOCKET'] matches runner['QUIZ_RUNNER_SOCKET'].
            self.assertEqual(os.environ['QUIZ_RUNNER_SOCKET'], runner['QUIZ_RUNNER_SOCKET'])
            # Verify os.environ['QUIZ_RUNNER_TOKEN_FILE'] matches runner['QUIZ_RUNNER_TOKEN_FILE'].
            self.assertEqual(os.environ['QUIZ_RUNNER_TOKEN_FILE'], runner['QUIZ_RUNNER_TOKEN_FILE'])
            # Check Not In for 'QUIZ_API_TOKEN'.
            self.assertNotIn('QUIZ_API_TOKEN', os.environ)
        # Set command from launch.call_args.args[0].
        command = launch.call_args.args[0]
        self.assertEqual(command[1:], ['/app/bootstrap_server.py'])
        # Confirm child received no calls.
        child.assert_not_called()

    # Child.
    def child(self, exit_code=None):
        # Create a test double for child.
        child = Mock()
        # Set child.returncode from exit_code.
        child.returncode = exit_code
        # Set child.poll.side_effect from lambda: child.returncode.
        child.poll.side_effect = lambda: child.returncode
        # Set child.terminate.side_effect from lambda: setattr(child, 'returncode', -15).
        child.terminate.side_effect = lambda: setattr(child, 'returncode', -15)
        # Set child.kill.side_effect from lambda: setattr(child, 'returncode', -9).
        child.kill.side_effect = lambda: setattr(child, 'returncode', -9)
        # Return child.
        return child

    # Stop after iterations.
    def stop_after_iterations(self, iterations):
        # Create a test double for stop.
        stop = Mock()
        # Set stop.is_set.side_effect from [False] * iterations + [True].
        stop.is_set.side_effect = [False] * iterations + [True]
        # Return stop.
        return stop

    # Verify that revision detects content edits even with same size and timestamp.
    def test_revision_detects_content_edits_even_with_same_size_and_timestamp(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Resolve the path for root.
            root = Path(directory)
            # Set source from root / 'backend.py'.
            source = root / 'backend.py'
            # Write the text to source.
            source.write_text('value = 1\n')
            # Use source.stat() to obtain original_stat.
            original_stat = source.stat()
            # Use source_revision(root) to obtain original.
            original = source_revision(root)
            # Verify source_revision(root) matches original.
            self.assertEqual(source_revision(root), original)
            # Write the text to source.
            source.write_text('value = 2\n')
            # Call os.utime with source.
            os.utime(source, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
            # Call assertNotEqual with source_revision(root).
            self.assertNotEqual(source_revision(root), original)

    # Verify that revision tracks nested python additions renames and deletions.
    def test_revision_tracks_nested_python_additions_renames_and_deletions(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Resolve the path for root.
            root = Path(directory)
            # Use source_revision(root) to obtain empty.
            empty = source_revision(root)
            # Write 'An unrelated file' to the combined value.
            (root / 'notes.md').write_text('An unrelated file')
            # Verify source_revision(root) matches empty.
            self.assertEqual(source_revision(root), empty)
            # Set nested from root / 'services'.
            nested = root / 'services'
            # Call nested.mkdir().
            nested.mkdir()
            # Set source from nested / 'generation.py'.
            source = nested / 'generation.py'
            # Write the text to source.
            source.write_text('value = 1\n')
            # Use source_revision(root) to obtain added.
            added = source_revision(root)
            # Call assertNotEqual with added.
            self.assertNotEqual(added, empty)
            # Use source.rename(nested / 'ollama.py') to obtain renamed.
            renamed = source.rename(nested / 'ollama.py')
            # Call assertNotEqual with source_revision(root).
            self.assertNotEqual(source_revision(root), added)
            # Unlink renamed.
            renamed.unlink()
            # Verify source_revision(root) matches empty.
            self.assertEqual(source_revision(root), empty)

    # Verify that successful admin restart starts a new api process.
    def test_successful_admin_restart_starts_a_new_api_process(self):
        # Prepare (previous, current) for this operation.
        previous, current = self.child(0), self.child()
        # Use self.stop_after_iterations(2) to obtain stop.
        stop = self.stop_after_iterations(2)
        # Prepare stop.wait.side_effect for this operation.
        stop.wait.side_effect = [False, True]
        # Prepare command for this operation.
        command = ['python', '-m', 'quiz_backend.api']
        # Keep patch(…) active for this block.
        with patch('deployment.run_demo_backend.subprocess.Popen', side_effect=[previous, current]) as popen:
            # Verify supervise(command, stop) matches 0.
            self.assertEqual(supervise(command, stop), 0)
        # Verify popen.call_args_list matches [call(command), call(command)].
        self.assertEqual(popen.call_args_list, [call(command), call(command)])
        # Confirm previous.terminate received no calls.
        previous.terminate.assert_not_called()
        # Check the single call to current.terminate and its arguments.
        current.terminate.assert_called_once_with()
        # Check the single call to current.wait and its arguments.
        current.wait.assert_called_once_with(timeout=10)

    # Verify that source edit replaces only the api child.
    def test_source_edit_replaces_only_the_api_child(self):
        # Prepare (previous, current) for this operation.
        previous, current = self.child(), self.child()
        # Use self.stop_after_iterations(2) to obtain stop.
        stop = self.stop_after_iterations(2)
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Set source from Path(directory) / 'backend.py'.
            source = Path(directory) / 'backend.py'
            # Write the text to source.
            source.write_text('value = 1\n')

            # Poll stop.
            def poll_stop(interval):
                # Take this branch when source.read_text() == 'value = 1\n'.
                if source.read_text() == 'value = 1\n':
                    # Write the text to source.
                    source.write_text('value = 2\n')
                    # Return False.
                    return False
                # Return True.
                return True

            # Set stop.wait.side_effect from poll_stop.
            stop.wait.side_effect = poll_stop
            # Keep patch(…) active for this block.
            with patch('deployment.run_demo_backend.subprocess.Popen', side_effect=[previous, current]) as popen:
                # Verify supervise(['python', 'api.py'], stop, Path(directory)) matches 0.
                self.assertEqual(supervise(['python', 'api.py'], stop, Path(directory)), 0)
        # Verify popen.call_count matches 2.
        self.assertEqual(popen.call_count, 2)
        # Check the single call to previous.terminate and its arguments.
        previous.terminate.assert_called_once_with()
        # Check the single call to previous.wait and its arguments.
        previous.wait.assert_called_once_with(timeout=10)
        # Check the single call to current.terminate and its arguments.
        current.terminate.assert_called_once_with()

    # Verify that nonzero child exit is propagated.
    def test_nonzero_child_exit_is_propagated(self):
        # Use self.child(17) to obtain child.
        child = self.child(17)
        # Use self.stop_after_iterations(1) to obtain stop.
        stop = self.stop_after_iterations(1)
        # Set stop.wait.return_value to False.
        stop.wait.return_value = False
        # Keep patch('deployment.run_demo_backend.subprocess.Popen', return_value=child) active for this block.
        with patch('deployment.run_demo_backend.subprocess.Popen', return_value=child) as popen:
            # Verify supervise(['python', 'api.py'], stop) matches 17.
            self.assertEqual(supervise(['python', 'api.py'], stop), 17)
        # Call popen.assert_called_once().
        popen.assert_called_once()
        # Confirm child.terminate received no calls.
        child.terminate.assert_not_called()

    # Verify that development source failure retries only after correction.
    def test_development_source_failure_retries_only_after_correction(self):
        # Prepare (failed, corrected) for this operation.
        failed, corrected = self.child(1), self.child()
        # Use self.stop_after_iterations(2) to obtain stop.
        stop = self.stop_after_iterations(2)
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Set source from Path(directory) / 'backend.py'.
            source = Path(directory) / 'backend.py'
            # Write the text to source.
            source.write_text('def broken(:\n')
            # Set polls to 0.
            polls = 0

            # Poll stop.
            def poll_stop(interval):
                # Share polls with the enclosing function.
                nonlocal polls
                # Update polls.
                polls += 1
                # Take this branch when polls in (2, 3).
                if polls in (2, 3):
                    # Verify popen.call_count matches 1.
                    self.assertEqual(popen.call_count, 1)
                # Take this branch when polls == 3.
                if polls == 3:
                    # Write the text to source.
                    source.write_text('value = 1\n')
                # Return polls == 4.
                return polls == 4

            # Set stop.wait.side_effect from poll_stop.
            stop.wait.side_effect = poll_stop
            # Keep patch(…) active for this block.
            with patch('deployment.run_demo_backend.subprocess.Popen', side_effect=[failed, corrected]) as popen:
                # Verify supervise(['python', 'api.py'], stop, Path(directory)) matches 0.
                self.assertEqual(supervise(['python', 'api.py'], stop, Path(directory)), 0)
        # Verify popen.call_count matches 2.
        self.assertEqual(popen.call_count, 2)
        # Confirm failed.terminate received no calls.
        failed.terminate.assert_not_called()
        # Check the single call to corrected.terminate and its arguments.
        corrected.terminate.assert_called_once_with()

    # Verify that development unchanged failure waits without respawning.
    def test_development_unchanged_failure_waits_without_respawning(self):
        # Use self.child(1) to obtain failed.
        failed = self.child(1)
        # Use self.stop_after_iterations(1) to obtain stop.
        stop = self.stop_after_iterations(1)
        # Three unchanged source polls, then a shutdown while awaiting an edit.
        stop.wait.side_effect = [False, False, False, False, True]
        # Keep patch(…), patch('deployment.run_demo_backend.subprocess.Popen', return_value=failed) active for this block.
        with patch('deployment.run_demo_backend.source_revision', return_value=b'unchanged') as revision, \
                patch('deployment.run_demo_backend.subprocess.Popen', return_value=failed) as popen:  # Supply return_value.
            # Verify supervise(['python', 'api.py'], stop, Path('/source')) matches 0.
            self.assertEqual(supervise(['python', 'api.py'], stop, Path('/source')), 0)
        # Verify revision.call_count matches 4.
        self.assertEqual(revision.call_count, 4)
        # Call popen.assert_called_once().
        popen.assert_called_once()
        # Confirm failed.terminate received no calls.
        failed.terminate.assert_not_called()

    # Verify that development shutdown while awaiting edit does not restart.
    def test_development_shutdown_while_awaiting_edit_does_not_restart(self):
        # Use self.child(1) to obtain failed.
        failed = self.child(1)
        # Use self.stop_after_iterations(1) to obtain stop.
        stop = self.stop_after_iterations(1)
        # Prepare stop.wait.side_effect for this operation.
        stop.wait.side_effect = [False, True]
        # Keep patch('deployment.run_demo_backend.source_revision', return_value=b'broken'), patch('deployment.run_demo_backend.subprocess.Popen', return_value=failed) active for this block.
        with patch('deployment.run_demo_backend.source_revision', return_value=b'broken') as revision, \
                patch('deployment.run_demo_backend.subprocess.Popen', return_value=failed) as popen:  # Supply return_value.
            # Verify supervise(['python', 'api.py'], stop, Path('/source')) matches 0.
            self.assertEqual(supervise(['python', 'api.py'], stop, Path('/source')), 0)
        # Call revision.assert_called_once().
        revision.assert_called_once()
        # Call popen.assert_called_once().
        popen.assert_called_once()
        # Confirm failed.terminate received no calls.
        failed.terminate.assert_not_called()

    # Verify that shutdown terminates and waits for child.
    def test_shutdown_terminates_and_waits_for_child(self):
        # Use self.child() to obtain child.
        child = self.child()
        # Use self.stop_after_iterations(1) to obtain stop.
        stop = self.stop_after_iterations(1)
        # Set stop.wait.return_value to True.
        stop.wait.return_value = True
        # Keep patch('deployment.run_demo_backend.subprocess.Popen', return_value=child) active for this block.
        with patch('deployment.run_demo_backend.subprocess.Popen', return_value=child):
            # Verify supervise(['python', 'api.py'], stop) matches 0.
            self.assertEqual(supervise(['python', 'api.py'], stop), 0)
        # Check the single call to child.terminate and its arguments.
        child.terminate.assert_called_once_with()
        # Check the single call to child.wait and its arguments.
        child.wait.assert_called_once_with(timeout=10)
        # Confirm child.kill received no calls.
        child.kill.assert_not_called()

    # Verify that shutdown kills child that exceeds grace period.
    def test_shutdown_kills_child_that_exceeds_grace_period(self):
        # Use self.child() to obtain child.
        child = self.child()
        # Prepare child.wait.side_effect for this operation.
        child.wait.side_effect = [subprocess.TimeoutExpired(['python', 'api.py'], 10), 0]
        # Use self.stop_after_iterations(1) to obtain stop.
        stop = self.stop_after_iterations(1)
        # Set stop.wait.return_value to True.
        stop.wait.return_value = True
        # Keep patch('deployment.run_demo_backend.subprocess.Popen', return_value=child) active for this block.
        with patch('deployment.run_demo_backend.subprocess.Popen', return_value=child):
            # Verify supervise(['python', 'api.py'], stop) matches 0.
            self.assertEqual(supervise(['python', 'api.py'], stop), 0)
        # Check the single call to child.kill and its arguments.
        child.kill.assert_called_once_with()
        # Verify child.wait.call_args_list matches [call(timeout=10), call()].
        self.assertEqual(child.wait.call_args_list, [call(timeout=10), call()])
