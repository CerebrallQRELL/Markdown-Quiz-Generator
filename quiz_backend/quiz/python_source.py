"""Shared source validation and UTF-8 coordinates for Python quiz programs."""

# Load ast.
import ast
# Load re.
import re
from textwrap import dedent
# Load unicodedata.
import unicodedata

# Set MAX_SOURCE_LENGTH to 10000.
MAX_SOURCE_LENGTH = 10_000
# Set MAX_NODES to 2000.
MAX_NODES = 2_000
# Use frozenset(…) to obtain FORBIDDEN_MODULES.
FORBIDDEN_MODULES = frozenset(
    {
        "builtins",  # Complete the inputs for FORBIDDEN_MODULES.
        "ctypes",  # Complete the inputs for FORBIDDEN_MODULES.
        "importlib",  # Complete the inputs for FORBIDDEN_MODULES.
        "multiprocessing",  # Complete the inputs for FORBIDDEN_MODULES.
        "os",  # Complete the inputs for FORBIDDEN_MODULES.
        "pathlib",  # Complete the inputs for FORBIDDEN_MODULES.
        "pickle",  # Complete the inputs for FORBIDDEN_MODULES.
        "shutil",  # Complete the inputs for FORBIDDEN_MODULES.
        "socket",  # Complete the inputs for FORBIDDEN_MODULES.
        "subprocess",  # Complete the inputs for FORBIDDEN_MODULES.
        "threading",  # Complete the inputs for FORBIDDEN_MODULES.
    }
)
# Use frozenset({'__import__', 'breakpoint', 'compile', 'eval', 'exec', 'open'}) to obtain FORBIDDEN_CALLS.
FORBIDDEN_CALLS = frozenset(
    {"__import__", "breakpoint", "compile", "eval", "exec", "open"}  # Complete the inputs for FORBIDDEN_CALLS.
)
# Use frozenset(…) to obtain BIDI_CONTROLS.
BIDI_CONTROLS = frozenset(
    {"ALM", "LRE", "RLE", "LRO", "RLO", "PDF", "LRI", "RLI", "FSI", "PDI"}  # Complete the inputs for BIDI_CONTROLS.
)
# Use re.compile(b'\\r\\n?|\\n') to obtain LINE_BOUNDARY.
LINE_BOUNDARY = re.compile(rb"\r\n?|\n")


def parse_program(source: str) -> ast.Module:
    """Validate the teaching subset without executing source or rewriting literals.

    The syntactic checks reject obvious system operations. Independent runtime
    isolation remains responsible for enforcing filesystem and process policy.
    """
    # Enforce the following requirement: Expected a nonempty Python program up to 10,000 characters.
    if (
        not isinstance(source, str)
        or not source.strip()
        or len(source) > MAX_SOURCE_LENGTH
    ):
        # Report Value Error.
        raise ValueError("Expected a nonempty Python program up to 10,000 characters.")
    # Read each character from source.
    for character in source:
        # Use unicodedata.category(character) to obtain category.
        category = unicodedata.category(character)
        # Enforce the following requirement: Python source contains an unsupported Unicode control character.
        if (
            character == "\ufeff"
            or category == "Cs"
            or (category == "Cc" and character not in "\r\n\t")
            or character in "\u061c\u200e\u200f"
            or unicodedata.bidirectional(character) in BIDI_CONTROLS
        ):
            # Report Value Error.
            raise ValueError(
                "Python source contains an unsupported Unicode control character."
            )
    # Handle Recursion Error during this operation.
    try:
        # Use ast.parse(source) to obtain tree.
        tree = ast.parse(source)
    except RecursionError as exc:  # Handle RecursionError from the preceding operation.
        # Report Value Error.
        raise ValueError("Python source is too deeply nested.") from exc
    # Read each (count, node) from enumerate(ast.walk(tree), 1).
    for count, node in enumerate(ast.walk(tree), 1):
        # Enforce the following requirement: Python source has too many syntax nodes.
        if count > MAX_NODES:
            # Report Value Error.
            raise ValueError("Python source has too many syntax nodes.")
        # Take this branch when isinstance(node, ast.Import).
        if isinstance(node, ast.Import):
            # Collect modules from node.names.
            modules = [alias.name.partition(".")[0] for alias in node.names]
        # Take this branch when isinstance(node, ast.ImportFrom).
        elif isinstance(node, ast.ImportFrom):
            # Enforce the following requirement: Relative imports are unavailable in coding quizzes.
            if node.level:
                # Report Value Error.
                raise ValueError("Relative imports are unavailable in coding quizzes.")
            # Prepare modules for this operation.
            modules = [(node.module or "").partition(".")[0]]
        else:  # Use the alternative path when the preceding condition does not apply.
            # Prepare modules for this operation.
            modules = []
        # Enforce the following requirement: This import is unavailable in coding quizzes.
        if FORBIDDEN_MODULES.intersection(modules):
            # Report Value Error.
            raise ValueError("This import is unavailable in coding quizzes.")
        # Enforce the following requirement: This operation is unavailable in coding quizzes.
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in FORBIDDEN_CALLS
        ):
            # Report Value Error.
            raise ValueError("This operation is unavailable in coding quizzes.")
    # Return tree.
    return tree


def source_offsets(source: str) -> tuple[bytes, list[int]]:
    """Return UTF-8 bytes and physical line starts, matching AST column units."""
    # Use source.encode('utf-8') to obtain encoded.
    encoded = source.encode("utf-8")
    # Return (encoded, [0, *(match.end() for match in LINE_BOUNDARY.finditer(encoded))]).
    return encoded, [0, *(match.end() for match in LINE_BOUNDARY.finditer(encoded))]


def node_span(node: ast.AST, starts: list[int]) -> tuple[int, int]:
    """Translate a positioned AST node to a byte range in its original source."""
    # Return the values of starts, node.
    return (
        starts[node.lineno - 1] + node.col_offset,  # Complete the inputs for the returned value.
        starts[node.end_lineno - 1] + node.end_col_offset,  # Complete the inputs for the returned value.
    )

def unfence_python(source: str) -> str:
    """Remove a pasted Markdown fence while preserving the Python body."""
    if len(source) > MAX_SOURCE_LENGTH:
        raise ValueError("Code practice supports blocks up to 10,000 characters.")
    lines = source.strip("\r\n").split("\n")
    opening = re.fullmatch(r"(`{3,}|~{3,})\s*(?:py|python)", lines[0].strip(), re.I)
    if opening:
        marker = opening[1]
        lines = lines[1:]
        if lines and re.fullmatch(re.escape(marker[0]) + "{" + str(len(marker)) + ",}", lines[-1].strip()):
            lines.pop()
        source = "\n".join(lines)

    return source


def practice_source(source: str) -> str:
    source = unfence_python(source)
    try:
        tree = parse_program(source)
    except IndentationError as exc:
        # A pasted block can have a common margin outside its Python indentation.
        if exc.msg != "unexpected indent":
            raise
        unindented = dedent(source)
        if unindented == source:
            raise
        source = unindented
        tree = parse_program(source)
    if not tree.body:
        return source
    last = tree.body[-1]
    definitions = tree.body[:-1]
    if (not isinstance(last, ast.Expr) or not isinstance(last.value, ast.Call)
            or not isinstance(last.value.func, ast.Name)
            or not all(isinstance(node, ast.FunctionDef) for node in definitions)):
        return source
    name = last.value.func.id
    if (not any(node.name == name and any(isinstance(stmt, ast.Return) and stmt.value is not None
                                          for stmt in ast.walk(node)) for node in definitions)
            or any(isinstance(node, ast.Name) and node.id == "print" for node in ast.walk(tree))
            or any(node.name == "print" for node in definitions)):
        return source
    raw, offsets = source_offsets(source)
    start, end = node_span(last.value, offsets)
    return (raw[:start] + b"print(" + raw[start:end] + b")" + raw[end:]).decode("utf-8")
