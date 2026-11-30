"""Protect the managed execution boundary without a live Docker daemon."""

# Use BytesIO from io.
from io import BytesIO
# Use Path from pathlib.
from pathlib import Path
# Load socketserver.
import socketserver
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Load threading.
import threading
# Load unittest.
import unittest
# Use Mock, patch from unittest.mock.
from unittest.mock import Mock, patch

# Use QuizAPI from quiz_backend.api.
from quiz_backend.api import QuizAPI
# Use QuizBackend from quiz_backend.backend.
from quiz_backend.backend import QuizBackend
# Use Settings, load_settings, save_settings from quiz_backend.config.
from quiz_backend.config import Settings, load_settings, save_settings
# Use Runner, RunnerServer, prepare_base_image, remove_abandoned_jobs from quiz_backend.services.runner.
from quiz_backend.services.runner import (
    Runner,
    RunnerServer,
    prepare_base_image,
    remove_abandoned_jobs,
)
# Use FRAME_LENGTH, MAX_FRAME_BYTES, receive_frame, runner_request, send_frame from…
from quiz_backend.services.runner_transport import (
    FRAME_LENGTH,
    MAX_FRAME_BYTES,
    receive_frame,
    runner_request,
    send_frame,
)
# Use RunResult, check_sandbox_available, run_in_sandbox from quiz_backend.services.sandbox.
from quiz_backend.services.sandbox import (
    RunResult,
    check_sandbox_available,
    run_in_sandbox,
)


# Set TOKEN from 'a' * 64.
TOKEN = "a" * 64
# Set BASE_IMAGE to 'python:3.13-alpine'.
BASE_IMAGE = "python:3.13-alpine"
# Set BASE_DIGEST from 'sha256:' + 'b' * 64.
BASE_DIGEST = "sha256:" + "b" * 64
# Set LIBRARY_DIGEST from 'sha256:' + 'c' * 64.
LIBRARY_DIGEST = "sha256:" + "c" * 64


# Define Managed Execution Tests.
class ManagedExecutionTests(unittest.TestCase):
    # Verify that managed execution fails closed without a runner.
    def test_managed_execution_fails_closed_without_a_runner(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Use Settings(vault_path=directory, data_path=str(Path(directory) / 'data')) to obtain settings.
            settings = Settings(
                vault_path=directory, data_path=str(Path(directory) / "data")  # Supply vault_path, data_path.
            )
            # Use QuizAPI(QuizBackend(settings)) to obtain api.
            api = QuizAPI(QuizBackend(settings))
            # Keep patch.dict('os.environ', {}, clear=True), patch('quiz_backend.services.sandbox.shutil.which', return_value=None) active for this block.
            with (
                patch.dict("os.environ", {}, clear=True),  # Supply clear.
                patch(
                    "quiz_backend.services.sandbox.shutil.which", return_value=None  # Supply return_value.
                ) as docker,
            ):
                # Keep self.assertRaisesRegex(RuntimeError, 'runner is not configured') active for this block.
                with self.assertRaisesRegex(RuntimeError, "runner is not configured"):
                    # Call run_in_sandbox with 'print(2)'.
                    run_in_sandbox("print(2)", api.backend.settings)
            # Confirm docker received no calls.
            docker.assert_not_called()

    # Verify that execution mode is derived from the entrypoint instead of saved settings.
    def test_execution_mode_is_derived_from_the_entrypoint_instead_of_saved_settings(
        self,
    ):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Use Settings(vault_path=directory, data_path=directory) to obtain settings.
            settings = Settings(vault_path=directory, data_path=directory)
            # Use QuizBackend(settings) to obtain local_backend.
            local_backend = QuizBackend(settings)
            # Use QuizAPI(local_backend) to obtain api.
            api = QuizAPI(local_backend)
            # Call save_settings with api.backend.settings.
            save_settings(api.backend.settings)
            # Verify api backend settings managed execution.
            self.assertTrue(api.backend.settings.managed_execution)
            # Call assertFalse with settings.managed_execution.
            self.assertFalse(settings.managed_execution)
            # Check Not In for 'managed_execution'.
            self.assertNotIn(
                "managed_execution",  # Complete the inputs for self.assertNotIn.
                (Path(directory) / "settings.json").read_text(encoding="utf-8"),  # Supply encoding.
            )
            # Keep patch.dict('os.environ', {'DATA_PATH': directory, 'MANAGED_EXECUTION': '1'}) active for this block.
            with patch.dict(
                "os.environ", {"DATA_PATH": directory, "MANAGED_EXECUTION": "1"}, clear=True  # Supply DATA_PATH, MANAGED_EXECUTION, clear.
            ):
                # Call assertFalse with load_settings().managed_execution.
                self.assertFalse(load_settings().managed_execution)
            # The demo CLI and HTTP API must both use the socket supplied by Compose.
            with patch.dict("os.environ", {"DATA_PATH": directory, "QUIZ_RUNNER_SOCKET": "/run/runner.sock"}, clear=True):
                settings = load_settings()  # Exercise the normal CLI configuration path.
                self.assertTrue(settings.managed_execution)  # Coding jobs go through the shared runner.
                self.assertNotIn("managed_execution", settings.editable_values())  # Vault users cannot override routing.


    # Verify that api sends only code input and image and checks runner result.
    @patch("quiz_backend.services.sandbox.runner_request")
    def test_api_sends_only_code_input_and_image_and_checks_runner_result(
        self, request
    ):
        # Use Settings(managed_execution=True, sandbox_cpus=1.5, sandbox_memory='256m') to obtain settings.
        settings = Settings(
            managed_execution=True, sandbox_cpus=1.5, sandbox_memory="256m"  # Supply managed_execution, sandbox_cpus, sandbox_memory.
        )
        # Build the mapping for result.
        result = dict(
            stdout="2\n", stderr="", exit_code=0, timed_out=False, output_limited=False  # Supply stdout, stderr, exit_code, timed_out.
        )
        # Set request.return_value from result.
        request.return_value = result
        # Verify run_in_sandbox('print(2)', settings, 'input') matches RunResult(stdout='2\n', exit_code=0).
        self.assertEqual(
            run_in_sandbox("print(2)", settings, "input"),  # Complete the inputs for self.assertEqual.
            RunResult(stdout="2\n", exit_code=0),  # Supply stdout, exit_code.
        )
        # Check the single call to request and its arguments.
        request.assert_called_once_with(
            "run", image=BASE_IMAGE, code="print(2)", stdin="input"  # Supply image, code, stdin.
        )
        # Build the mapping for request.return_value.
        request.return_value = dict(result, exit_code=True)
        # Keep self.assertRaisesRegex(RuntimeError, 'Invalid execution result') active for this block.
        with self.assertRaisesRegex(RuntimeError, "Invalid execution result"):
            # Call run_in_sandbox with 'print(2)'.
            run_in_sandbox("print(2)", settings)
        # Prepare request.return_value for this operation.
        request.return_value = {"available": 1}
        # Keep self.assertRaisesRegex(RuntimeError, 'Invalid health response') active for this block.
        with self.assertRaisesRegex(RuntimeError, "Invalid health response"):
            # Call check_sandbox_available with settings.
            check_sandbox_available(settings)


# Define Runner Policy Tests.
class RunnerPolicyTests(unittest.TestCase):
    # Prepare isolated state for each test.
    def setUp(self):
        # Use TemporaryDirectory() to obtain temporary.
        temporary = TemporaryDirectory()
        # Register temporary cleanup for test cleanup.
        self.addCleanup(temporary.cleanup)
        # Set registry from Path(temporary.name) / 'images.json'.
        self.registry = Path(temporary.name) / "images.json"
        # Use Settings(sandbox_image=BASE_DIGEST, sandbox_timeout=3) to obtain policy.
        self.policy = Settings(sandbox_image=BASE_DIGEST, sandbox_timeout=3)
        # Use Runner(TOKEN, BASE_IMAGE, self.policy, self.registry) to obtain runner.
        self.runner = Runner(TOKEN, BASE_IMAGE, self.policy, self.registry)

    # Request.
    def request(self, **overrides):
        # Build the mapping for arguments.
        arguments = dict(
            token=TOKEN, operation="run", image=BASE_IMAGE, code="print(2)", stdin=""  # Supply token, operation, image, code.
        )
        # Call arguments.update with overrides.
        arguments.update(overrides)
        # Return self.runner.dispatch(arguments).
        return self.runner.dispatch(arguments)

    # Verify that bad credentials and invalid fields never reach docker.
    @patch("quiz_backend.services.runner.run_in_sandbox")
    @patch("quiz_backend.services.runner.install_libraries")
    def test_bad_credentials_and_invalid_fields_never_reach_docker(
        self, install, execute
    ):
        # Prepare cases for this operation.
        cases = (
            {"token": "0" * 64},  # Supply token.
            {"operation": "unknown"},  # Supply operation.
            {"timeout": 100},  # Supply timeout.
            {"mounts": []},  # Supply mounts.
            {"image": "unregistered:latest"},  # Supply image.
            {"image": LIBRARY_DIGEST},  # Supply image.
            {"stdin": []},  # Supply stdin.
            {"code": "a" * 100_001},  # Supply code.
            {"stdin": "é" * 32769},  # Supply stdin.
        )
        # Read each overrides from cases.
        for overrides in cases:
            # Keep self.subTest(fields=list(overrides)), self.assertRaises(ValueError) active for this block.
            with self.subTest(fields=list(overrides)), self.assertRaises(ValueError):
                # Request.
                self.request(**overrides)
        # Confirm install received no calls.
        install.assert_not_called()
        # Confirm execute received no calls.
        execute.assert_not_called()

    # Verify that base is pinned and policy is owned by runner.
    @patch(
        "quiz_backend.services.runner.run_in_sandbox",
        return_value=RunResult(stdout="2\n", exit_code=0),  # Supply return_value, stdout, exit_code.
    )
    def test_base_is_pinned_and_policy_is_owned_by_runner(self, execute):
        # Verify self.request()['stdout'] matches '2\n'.
        self.assertEqual(self.request()["stdout"], "2\n")
        # Check the single call to execute and its arguments.
        execute.assert_called_once_with(
            "print(2)", self.policy, "", job_owner=self.runner.owner  # Supply job_owner.
        )
        # Verify execute.call_args.args[1].sandbox_image matches BASE_DIGEST.
        self.assertEqual(execute.call_args.args[1].sandbox_image, BASE_DIGEST)
        # Verify execute.call_args.args[1].sandbox_timeout matches 3.
        self.assertEqual(execute.call_args.args[1].sandbox_timeout, 3)

    # Verify that explicit library install registers image across restarts.
    @patch(
        "quiz_backend.services.runner.run_in_sandbox",
        return_value=RunResult(stdout="2\n", exit_code=0),  # Supply return_value, stdout, exit_code.
    )
    @patch(
        "quiz_backend.services.runner.install_libraries",
        return_value=(LIBRARY_DIGEST, "numpy"),  # Supply return_value.
    )
    def test_explicit_library_install_registers_image_across_restarts(
        self, install, execute
    ):
        # Verify self.runner.dispatch(…) matches dict(image=LIBRARY_DIGEST, packages='numpy').
        self.assertEqual(
            self.runner.dispatch(  # Complete the inputs for self.assertEqual.
                dict(token=TOKEN, operation="libraries", packages="numpy")  # Supply token, operation, packages.
            ),
            dict(image=LIBRARY_DIGEST, packages="numpy"),  # Supply image, packages.
        )
        # Check the single call to install and its arguments.
        install.assert_called_once_with("numpy")
        # Use Runner(TOKEN, BASE_IMAGE, self.policy, self.registry) to obtain runner.
        self.runner = Runner(TOKEN, BASE_IMAGE, self.policy, self.registry)
        # Verify self.request(image=LIBRARY_DIGEST)['stdout'] matches '2\n'.
        self.assertEqual(self.request(image=LIBRARY_DIGEST)["stdout"], "2\n")
        # Verify execute.call_args.args[1].sandbox_image matches LIBRARY_DIGEST.
        self.assertEqual(execute.call_args.args[1].sandbox_image, LIBRARY_DIGEST)
        # Verify self.runner.dispatch(dict(token=TOKEN, operation='libraries', packages='')) matches dict(image=BASE_IMAGE, packages='').
        self.assertEqual(
            self.runner.dispatch(dict(token=TOKEN, operation="libraries", packages="")),  # Supply token, operation, packages.
            dict(image=BASE_IMAGE, packages=""),  # Supply image, packages.
        )
        # Call install.assert_called_once().
        install.assert_called_once()

    # Verify that parallel install is rejected and base image still resolves.
    @patch("quiz_backend.services.runner.install_libraries")
    def test_parallel_install_is_rejected_and_base_image_still_resolves(self, install):
        # Keep self.runner.install_lock active for this block.
        with self.runner.install_lock:
            # Keep self.assertRaisesRegex(RuntimeError, 'already in progress') active for this block.
            with self.assertRaisesRegex(RuntimeError, "already in progress"):
                # Call self.runner.dispatch with dict(token=TOKEN, operation='libraries', packages='numpy').
                self.runner.dispatch(
                    dict(token=TOKEN, operation="libraries", packages="numpy")  # Supply token, operation, packages.
                )
            # Check Is for policy.
            self.assertIs(self.policy, self.runner.image_settings(BASE_IMAGE))
        # Confirm install received no calls.
        install.assert_not_called()

    # Verify that capacity rejection occurs before starting a thread.
    def test_capacity_rejection_occurs_before_starting_a_thread(self):
        # Use RunnerServer.__new__(RunnerServer) to obtain server.
        server = RunnerServer.__new__(RunnerServer)
        # Use threading.BoundedSemaphore(1) to obtain server.workers.
        server.workers = threading.BoundedSemaphore(1)
        # Create a test double for server.shutdown_request.
        server.shutdown_request = Mock()
        # Create a test double for connection.
        connection = Mock()
        # Keep server.workers active for this block.
        with server.workers:
            # Call server.process_request with connection.
            server.process_request(connection, "")
        # Check the single call to server.shutdown_request and its arguments.
        server.shutdown_request.assert_called_once_with(connection)

    # Verify that base digest is verified after preparing an image.
    @patch("quiz_backend.services.runner.subprocess.run")
    def test_base_digest_is_verified_after_preparing_an_image(self, docker):
        # Prepare docker.side_effect for this operation.
        docker.side_effect = [
            Mock(returncode=1),  # Supply returncode.
            Mock(),  # Complete the inputs for docker.side_effect.
            Mock(stdout=BASE_DIGEST + "\n"),  # Supply stdout.
        ]
        # Verify prepare_base_image(BASE_IMAGE) matches BASE_DIGEST.
        self.assertEqual(prepare_base_image(BASE_IMAGE), BASE_DIGEST)
        # Verify docker.call_args_list[1].args[0] matches ['docker', 'pull', BASE_IMAGE].
        self.assertEqual(
            docker.call_args_list[1].args[0], ["docker", "pull", BASE_IMAGE]  # Complete the inputs for self.assertEqual.
        )
        # Keep self.assertRaises(ValueError) active for this block.
        with self.assertRaises(ValueError):
            # Call prepare_base_image with '--not-an-image'.
            prepare_base_image("--not-an-image")

    # Verify that restart cleanup targets only owned container ids.
    @patch("quiz_backend.services.runner.subprocess.run")
    def test_restart_cleanup_targets_only_owned_container_ids(self, docker):
        # Set container from 'a' * 12.
        container = "a" * 12
        # Set docker.return_value.stdout from container + '\n'.
        docker.return_value.stdout = container + "\n"
        # Call remove_abandoned_jobs with self.runner.owner.
        remove_abandoned_jobs(self.runner.owner)
        # Verify docker.call_args_list[0].args[0] matches the list of values.
        self.assertEqual(
            docker.call_args_list[0].args[0],  # Complete the inputs for self.assertEqual.
            [
                "docker",  # Complete the inputs for self.assertEqual.
                "ps",  # Complete the inputs for self.assertEqual.
                "-aq",  # Complete the inputs for self.assertEqual.
                "--filter",  # Complete the inputs for self.assertEqual.
                "label=org.markdownquiz.runner=" + self.runner.owner,  # Complete the inputs for self.assertEqual.
            ],
        )
        # Verify docker.call_args_list[1].args[0] matches ['docker', 'rm', '--force', container].
        self.assertEqual(
            docker.call_args_list[1].args[0], ["docker", "rm", "--force", container]  # Complete the inputs for self.assertEqual.
        )


# Define Runner Framing Tests.
class RunnerFramingTests(unittest.TestCase):
    # Receive.
    def receive(self, framed):
        # Use BytesIO(framed) to obtain stream.
        stream = BytesIO(framed)
        # Create a test double for connection.
        connection = Mock()
        # Set connection.recv.side_effect from lambda size: stream.read(min(size, 7)).
        connection.recv.side_effect = lambda size: stream.read(min(size, 7))
        # Return receive_frame(connection, 1).
        return receive_frame(connection, 1)

    # Verify that frame round trip preserves unicode.
    def test_frame_round_trip_preserves_unicode(self):
        # Create a test double for connection.
        connection = Mock()
        # Build the mapping for original.
        original = dict(code='print("café")')
        # Call send_frame with connection.
        send_frame(connection, original)
        # Set framed from connection.sendall.call_args.args[0].
        framed = connection.sendall.call_args.args[0]
        # Verify self.receive(framed) matches original.
        self.assertEqual(self.receive(framed), original)

    # Verify that frame rejects incomplete excessive or duplicate fields.
    def test_frame_rejects_incomplete_excessive_or_duplicate_fields(self):
        # Set duplicate to b'{"code":"first","code":"second"}'.
        duplicate = b'{"code":"first","code":"second"}'
        # Prepare invalid_frames for this operation.
        invalid_frames = (
            b"\x00\x00",  # Complete the inputs for invalid_frames.
            FRAME_LENGTH.pack(MAX_FRAME_BYTES + 1),  # Complete the inputs for invalid_frames.
            FRAME_LENGTH.pack(10) + b"{}",  # Complete the inputs for invalid_frames.
            FRAME_LENGTH.pack(len(duplicate)) + duplicate,  # Complete the inputs for invalid_frames.
        )
        # Read each framed from invalid_frames.
        for framed in invalid_frames:
            # Keep self.subTest(length=len(framed)), self.assertRaises(ValueError) active for this block.
            with self.subTest(length=len(framed)), self.assertRaises(ValueError):
                # Call receive with framed.
                self.receive(framed)

    # Verify that unix transport authenticates and executes through the service.
    @unittest.skipUnless(
        hasattr(socketserver, "UnixStreamServer"), "Requires Unix domain sockets"
    )
    @patch(
        "quiz_backend.services.runner.run_in_sandbox",
        return_value=RunResult(stdout="2\n", exit_code=0),  # Supply return_value, stdout, exit_code.
    )
    def test_unix_transport_authenticates_and_executes_through_the_service(
        self, execute
    ):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Set path from Path(directory) / 'runner.sock'.
            path = Path(directory) / "runner.sock"
            # Set secret from Path(directory) / 'token'.
            secret = Path(directory) / "token"
            # Write the combined value to secret.
            secret.write_text(TOKEN + "\n", encoding="ascii")
            # Use Runner(…) to obtain runner.
            runner = Runner(
                TOKEN,  # Complete the inputs for runner.
                BASE_IMAGE,  # Complete the inputs for runner.
                Settings(sandbox_image=BASE_DIGEST),  # Supply sandbox_image.
                Path(directory) / "images.json",  # Complete the inputs for runner.
            )
            # Keep RunnerServer(path, runner) active for this block.
            with RunnerServer(path, runner) as server:
                # Use threading.Thread(target=server.serve_forever, daemon=True) to obtain thread.
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                # Start thread.
                thread.start()
                # Ensure cleanup runs on every exit.
                try:
                    # Keep patch.dict(…) active for this block.
                    with patch.dict(
                        "os.environ",
                        QUIZ_RUNNER_SOCKET=str(path),  # Supply QUIZ_RUNNER_SOCKET.
                        QUIZ_RUNNER_TOKEN_FILE=str(secret),  # Supply QUIZ_RUNNER_TOKEN_FILE.
                    ):
                        # Use runner_request('run', code='print(2)', stdin='', image=BASE_IMAGE) to obtain result.
                        result = runner_request(
                            "run", code="print(2)", stdin="", image=BASE_IMAGE  # Supply code, stdin, image.
                        )
                        # Verify result['stdout'] matches '2\n'.
                        self.assertEqual(result["stdout"], "2\n")
                        # Write the combined value to secret.
                        secret.write_text("0" * 64 + "\n", encoding="ascii")
                        # Keep self.assertRaisesRegex(RuntimeError, 'authentication failed') active for this block.
                        with self.assertRaisesRegex(
                            RuntimeError, "authentication failed"
                        ):
                            # Call runner_request with 'run'.
                            runner_request(
                                "run", code="print(2)", stdin="", image=BASE_IMAGE  # Supply code, stdin, image.
                            )
                finally:  # Finish cleanup even if the operation raises an exception.
                    # Shutdown on server.
                    server.shutdown()
                    # Join thread.
                    thread.join(timeout=2)
            # Call execute.assert_called_once().
            execute.assert_called_once()
