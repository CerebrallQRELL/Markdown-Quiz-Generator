"""Docker demo lifecycle checks without real processes or polling delays."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call, patch

from deployment.run_demo_backend import source_revision, supervise


class DemoRuntimeTests(unittest.TestCase):
    def child(self, exit_code=None):
        child = Mock()
        child.returncode = exit_code
        child.poll.side_effect = lambda: child.returncode
        child.terminate.side_effect = lambda: setattr(child, 'returncode', -15)
        child.kill.side_effect = lambda: setattr(child, 'returncode', -9)
        return child

    def stop_after_iterations(self, iterations):
        stop = Mock()
        stop.is_set.side_effect = [False] * iterations + [True]
        return stop

    def test_revision_detects_content_edits_even_with_same_size_and_timestamp(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'backend.py'
            source.write_text('value = 1\n')
            original_stat = source.stat()
            original = source_revision(root)
            self.assertEqual(source_revision(root), original)
            source.write_text('value = 2\n')
            os.utime(source, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
            self.assertNotEqual(source_revision(root), original)

    def test_revision_tracks_nested_python_additions_renames_and_deletions(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            empty = source_revision(root)
            (root / 'notes.md').write_text('An unrelated file')
            self.assertEqual(source_revision(root), empty)
            nested = root / 'services'
            nested.mkdir()
            source = nested / 'generation.py'
            source.write_text('value = 1\n')
            added = source_revision(root)
            self.assertNotEqual(added, empty)
            renamed = source.rename(nested / 'ollama.py')
            self.assertNotEqual(source_revision(root), added)
            renamed.unlink()
            self.assertEqual(source_revision(root), empty)

    def test_successful_admin_restart_starts_a_new_api_process(self):
        previous, current = self.child(0), self.child()
        stop = self.stop_after_iterations(2)
        stop.wait.side_effect = [False, True]
        command = ['python', '-m', 'quiz_backend.api']
        with patch('deployment.run_demo_backend.subprocess.Popen', side_effect=[previous, current]) as popen:
            self.assertEqual(supervise(command, stop), 0)
        self.assertEqual(popen.call_args_list, [call(command), call(command)])
        previous.terminate.assert_not_called()
        current.terminate.assert_called_once_with()
        current.wait.assert_called_once_with(timeout=10)

    def test_source_edit_replaces_only_the_api_child(self):
        previous, current = self.child(), self.child()
        stop = self.stop_after_iterations(2)
        with TemporaryDirectory() as directory:
            source = Path(directory) / 'backend.py'
            source.write_text('value = 1\n')

            def poll_stop(interval):
                if source.read_text() == 'value = 1\n':
                    source.write_text('value = 2\n')
                    return False
                return True

            stop.wait.side_effect = poll_stop
            with patch('deployment.run_demo_backend.subprocess.Popen', side_effect=[previous, current]) as popen:
                self.assertEqual(supervise(['python', 'api.py'], stop, Path(directory)), 0)
        self.assertEqual(popen.call_count, 2)
        previous.terminate.assert_called_once_with()
        previous.wait.assert_called_once_with(timeout=10)
        current.terminate.assert_called_once_with()

    def test_nonzero_child_exit_is_propagated(self):
        child = self.child(17)
        stop = self.stop_after_iterations(1)
        stop.wait.return_value = False
        with patch('deployment.run_demo_backend.subprocess.Popen', return_value=child) as popen:
            self.assertEqual(supervise(['python', 'api.py'], stop), 17)
        popen.assert_called_once()
        child.terminate.assert_not_called()

    def test_development_source_failure_retries_only_after_correction(self):
        failed, corrected = self.child(1), self.child()
        stop = self.stop_after_iterations(2)
        with TemporaryDirectory() as directory:
            source = Path(directory) / 'backend.py'
            source.write_text('def broken(:\n')
            polls = 0

            def poll_stop(interval):
                nonlocal polls
                polls += 1
                if polls in (2, 3):
                    self.assertEqual(popen.call_count, 1)
                if polls == 3:
                    source.write_text('value = 1\n')
                return polls == 4

            stop.wait.side_effect = poll_stop
            with patch('deployment.run_demo_backend.subprocess.Popen', side_effect=[failed, corrected]) as popen:
                self.assertEqual(supervise(['python', 'api.py'], stop, Path(directory)), 0)
        self.assertEqual(popen.call_count, 2)
        failed.terminate.assert_not_called()
        corrected.terminate.assert_called_once_with()

    def test_development_unchanged_failure_waits_without_respawning(self):
        failed = self.child(1)
        stop = self.stop_after_iterations(1)
        # Three unchanged source polls, then a shutdown while awaiting an edit.
        stop.wait.side_effect = [False, False, False, False, True]
        with patch('deployment.run_demo_backend.source_revision', return_value=b'unchanged') as revision, \
                patch('deployment.run_demo_backend.subprocess.Popen', return_value=failed) as popen:
            self.assertEqual(supervise(['python', 'api.py'], stop, Path('/source')), 0)
        self.assertEqual(revision.call_count, 4)
        popen.assert_called_once()
        failed.terminate.assert_not_called()

    def test_development_shutdown_while_awaiting_edit_does_not_restart(self):
        failed = self.child(1)
        stop = self.stop_after_iterations(1)
        stop.wait.side_effect = [False, True]
        with patch('deployment.run_demo_backend.source_revision', return_value=b'broken') as revision, \
                patch('deployment.run_demo_backend.subprocess.Popen', return_value=failed) as popen:
            self.assertEqual(supervise(['python', 'api.py'], stop, Path('/source')), 0)
        revision.assert_called_once()
        popen.assert_called_once()
        failed.terminate.assert_not_called()

    def test_shutdown_terminates_and_waits_for_child(self):
        child = self.child()
        stop = self.stop_after_iterations(1)
        stop.wait.return_value = True
        with patch('deployment.run_demo_backend.subprocess.Popen', return_value=child):
            self.assertEqual(supervise(['python', 'api.py'], stop), 0)
        child.terminate.assert_called_once_with()
        child.wait.assert_called_once_with(timeout=10)
        child.kill.assert_not_called()

    def test_shutdown_kills_child_that_exceeds_grace_period(self):
        child = self.child()
        child.wait.side_effect = [subprocess.TimeoutExpired(['python', 'api.py'], 10), 0]
        stop = self.stop_after_iterations(1)
        stop.wait.return_value = True
        with patch('deployment.run_demo_backend.subprocess.Popen', return_value=child):
            self.assertEqual(supervise(['python', 'api.py'], stop), 0)
        child.kill.assert_called_once_with()
        self.assertEqual(child.wait.call_args_list, [call(timeout=10), call()])
