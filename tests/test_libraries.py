"""Check package specifications and the Docker image build used to add optional Python libraries."""
# Load subprocess.
import subprocess
# Load unittest.
import unittest
# Use patch from unittest.mock.
from unittest.mock import patch

# Use package_names, install_libraries from quiz_backend.services.libraries.
from quiz_backend.services.libraries import package_names, install_libraries
# Use validate_imports, coding_instance, grade_coding from quiz_backend.quiz.questions.
from quiz_backend.quiz.questions import validate_imports, coding_instance, grade_coding
# Use Settings from quiz_backend.config.
from quiz_backend.config import Settings
# Use RunResult from quiz_backend.services.sandbox.
from quiz_backend.services.sandbox import RunResult


# Define Library Tests.
class LibraryTests(unittest.TestCase):
    # Verify that package validation.
    def test_package_validation(self):
        # Verify package_names('numpy, pandas\nnumpy') matches ['numpy', 'pandas'].
        self.assertEqual(package_names('numpy, pandas\nnumpy'), ['numpy', 'pandas'])
        # Verify package_names('numpy==2.3.0') matches ['numpy==2.3.0'].
        self.assertEqual(package_names('numpy==2.3.0'), ['numpy==2.3.0'])
        # Read each value from the supplied literal.
        for value in ('--index-url evil', 'https://example.com/pkg.whl', 'numpy;touch', 'a @ file:/tmp/a', 'x$(cmd)', 'a>=1', 'a\nRUN echo nope', None):
            # Take this branch when value == 'a\nRUN echo nope'.
            if value == 'a\nRUN echo nope':
                # These remain ordinary pip package arguments, never Dockerfile instructions.
                self.assertEqual(package_names(value), ['RUN', 'a', 'echo', 'nope'])
            else:  # Use the alternative path when the preceding condition does not apply.
                # Keep self.assertRaises(ValueError) active for this block.
                with self.assertRaises(ValueError): package_names(value)

    # Verify that install builds separate image and reports failure.
    @patch('quiz_backend.services.libraries.shutil.which', return_value='docker')
    @patch('quiz_backend.services.libraries.subprocess.run')
    def test_install_builds_separate_image_and_reports_failure(self, run, which):
        # Prepare run.side_effect for this operation.
        run.side_effect = [subprocess.CompletedProcess([], 0, '', ''), subprocess.CompletedProcess([], 0, 'sha256:' + 'a' * 64, '')]
        # Use install_libraries('numpy, pandas') to obtain (image, packages).
        image, packages = install_libraries('numpy, pandas')
        # Verify image matches 'sha256:' + 'a' * 64.
        self.assertEqual(image, 'sha256:' + 'a' * 64)
        # Verify packages matches 'numpy pandas'.
        self.assertEqual(packages, 'numpy pandas')
        # Set call from run.call_args_list[0].
        call = run.call_args_list[0]
        # Verify call.args[0][1] matches 'build'.
        self.assertEqual(call.args[0][1], 'build')
        # Call assertIn with '--only-binary=:all: -- numpy pandas'.
        self.assertIn('--only-binary=:all: -- numpy pandas', call.kwargs['input'])
        # Check Not In for 'shell'.
        self.assertNotIn('shell', call.kwargs)
        # Set run.side_effect to None.
        run.side_effect = None
        # Use subprocess.CompletedProcess([], 1, '', 'No matching distribution') to obtain run.return_value.
        run.return_value = subprocess.CompletedProcess([], 1, '', 'No matching distribution')
        # Keep self.assertRaisesRegex(RuntimeError, 'No matching distribution') active for this block.
        with self.assertRaisesRegex(RuntimeError, 'No matching distribution'):
            # Call install_libraries with 'nonexistent'.
            install_libraries('nonexistent')

    # Verify that empty packages uses default without install.
    @patch('quiz_backend.services.libraries.subprocess.run')
    def test_empty_packages_uses_default_without_install(self, run):
        # Verify install_libraries('') matches ('python:3.13-alpine', '').
        self.assertEqual(install_libraries(''), ('python:3.13-alpine', ''))
        # Confirm run received no calls.
        run.assert_not_called()

    # Verify that imports validate and apply to generation and grading.
    def test_imports_validate_and_apply_to_generation_and_grading(self):
        # Read each value from the supplied literal.
        for value in ('print(1)', 'import math; open("file")', 'from .local import x', 'import ???'):
            # Keep self.assertRaises(ValueError) active for this block.
            with self.assertRaises(ValueError): validate_imports(value)
        # Prepare executions for this operation.
        executions = []
        # Execute.
        def execute(code, settings):
            # Append code to executions.
            executions.append(code)
            # Return RunResult(stdout='3.0\n', exit_code=0).
            return RunResult(stdout='3.0\n', exit_code=0)
        # Use coding_instance(…) to obtain q.
        q = coding_instance({'original_code': 'print(sqrt(9))'}, Settings(), 'easy',
                            runner=execute, imports='from math import sqrt')  # Supply runner, imports.
        # Call assertTrue with q['generated_code'].startswith('from math import sqrt\n').
        self.assertTrue(q['generated_code'].startswith('from math import sqrt\n'))
        # Call assertTrue with grade_coding(q, q['solutions'], Settings(), runner=execute)['correct'].
        self.assertTrue(grade_coding(q, q['solutions'], Settings(), runner=execute)['correct'])
        # Call assertTrue with all((code.startswith('from math import sqrt\n') for code in executions)).
        self.assertTrue(all(code.startswith('from math import sqrt\n') for code in executions))
