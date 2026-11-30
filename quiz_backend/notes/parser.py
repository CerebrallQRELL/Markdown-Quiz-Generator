"""Read-only Markdown parser with scoped tag groups and portable identities."""

# Imports used for Python syntax trees, hashing, logging, file paths, regular
# expressions, text normalization, and typed dictionaries.
import ast
# Load hashlib.
import hashlib
# Load logging.
import logging
# Use Path from pathlib.
from pathlib import Path
# Load re.
import re
# Load unicodedata.
import unicodedata
# Use NotRequired, TypedDict from typing.
from typing import NotRequired, TypedDict

# Create a module-specific logger for scan results and errors.
log = logging.getLogger(__name__)

# Match hashtag names, including nested tags such as #Biology/Cells and optionally
# escaped hashtags. Avoid matches directly after a word character or slash.
TAG = re.compile(r"(?<![\w/])\\?#([\w][\w/-]*)", re.UNICODE)


# Common metadata shared by every term and code block extracted from a note.
class ParsedSource(TypedDict):
    # Stable identifier used to associate a record with saved quiz progress.
    source_id: str
    # Path to the Markdown file, relative to the vault.
    source_file: str
    # One-based line number in the original note.
    source_line: int
    # Tags associated with this record.
    tags: list[str]


# Schema for a study term and its definition.
class ParsedTerm(ParsedSource):
    # Original display text for the term and definition.
    term: str
    # Declare the definition field.
    definition: str
    # Hashes of normalized text, used to identify terms and definition revisions.
    term_hash: str
    # Declare the definition hash field.
    definition_hash: str
    # Optional additional information stored as a list of strings.
    details: NotRequired[list[str]]


# Schema for a fenced Python code block.
class ParsedCode(ParsedSource):
    # Programming language of the extracted block.
    language: str
    # Code as extracted from the note, including its indentation.
    original_code: str
    # Revision hash for detecting changes to the code.
    code_hash: str
    # Distinguishes repeated copies of the same normalized code in one file.
    occurrence: int


# Convert differently formatted versions of the same text into a consistent comparison
# key.
def normalize_text(text: str) -> str:
    # Normalize Unicode characters, such as full-width letters and compatibility forms.
    text = unicodedata.normalize("NFKC", text)
    # Replace standard Markdown links with their visible labels.
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    # Replace Obsidian links with aliases ([[target|alias]]) with the alias text.
    text = re.sub(r"\[\[([^]|]+)\|([^]]+)\]\]", r"\2", text)
    # Remove the brackets from ordinary Obsidian wiki links.
    text = text.replace("[[", "").replace("]]", "")
    # Remove inline code, emphasis, and strikethrough markers.
    text = re.sub(r"(`+|\*{1,3}|~~)", "", text)
    # Remove underscore emphasis markers without stripping underscores inside words.
    text = re.sub(r"(?<!\w)_{1,2}(.+?)_{1,2}(?!\w)", r"\1", text)
    # Collapse whitespace and normalize case for consistent comparisons.
    return " ".join(text.split()).casefold()


# Turn a string into a deterministic SHA-256 hexadecimal hash.
def digest(text: str) -> str:
    # Return hashlib.sha256(text.encode('utf-8')).hexdigest().
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# Create a normalized version of code for identification, not for execution or display.
def normalize_code(code: str) -> str:
    # Preserve leading indentation: stripping it can change Python semantics.
    # Remove trailing whitespace on each line and blank newlines at the edges.
    return "\n".join(line.rstrip() for line in code.splitlines()).strip("\n")


# Generate a stable ID using the file path, language, and normalized code.
def code_identity(source_file, code, occurrence=1):
    # Set base from f'{source_file}:python:{normalize_code(code)}'.
    base = f"{source_file}:python:{normalize_code(code)}"
    # Only add an occurrence suffix for duplicate blocks to preserve existing first-
    # block IDs.
    return digest(base if occurrence == 1 else f"{base}:occurrence:{occurrence}")


def extract_frontmatter(text: str) -> tuple[list[str], list[str]]:
    """Read the supported tag fields and keep physical source line numbers."""
    # Remove a UTF-8 byte order mark and normalize line endings before splitting the
    # note.
    lines = text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    # Drop the extra empty element produced by a final newline.
    if lines[-1] == "":
        # Remove an item from lines.
        lines.pop()
    # Frontmatter is only recognized when the first line is a YAML delimiter.
    if not lines or lines[0] != "---":
        # Return (lines, []).
        return lines, []
    # Find the closing delimiter; treat an unclosed header as ordinary content.
    try:
        # Use lines.index('---', 1) to obtain end.
        end = lines.index("---", 1)
    except ValueError:  # Handle ValueError from the preceding operation.
        # Return (lines, []).
        return lines, []
    # Store extracted tags and track whether a YAML list of tags is being read.
    tags = []
    # Set reading_list to False.
    reading_list = False
    # Inspect only the lines between the opening and closing frontmatter delimiters.
    for line in lines[1:end]:
        # Keep hash markers inside quotes and drop YAML comments.
        parts = re.findall(r"""'[^']*'|"[^"]*"|#[^\n]*|[^"'#]+""", line)
        # Discard comments outside quoted strings and trim surrounding whitespace.
        field = "".join(part for part in parts if not part.startswith("#")).strip()
        # Take this branch when not field.
        if not field:
            # Advance to the next iteration.
            continue
        # Recognize top-level tag: or tags: fields, regardless of letter case.
        match = re.fullmatch(r"tags?\s*:\s*(.*)", field, re.I) if not line[0].isspace() else None
        # Take this branch when match.
        if match:
            # Get the value after the colon; an empty value signals a possible following
            # list.
            value = match[1]
            # Set reading_list from not value.
            reading_list = not value
            # Extract tags from scalar values or complete inline lists, ignoring an
            # unfinished bracketed list.
            if not value.startswith("[") or value.endswith("]"):
                # Call tags.extend with re.findall('[\\w][\\w/-]*', value).
                tags.extend(re.findall(r"[\w][\w/-]*", value))
        # Read a dash-prefixed entry belonging to the active tag list.
        elif reading_list and field.startswith("- "):
            # Call tags.extend with re.findall('[\\w][\\w/-]*', field[2:]).
            tags.extend(re.findall(r"[\w][\w/-]*", field[2:]))
        else:  # Use the alternative path when the preceding condition does not apply.
            # Stop reading list entries when an unrelated field is encountered.
            reading_list = False
    # Replace frontmatter with empty lines so later source line numbers remain accurate.
    return [""] * (end + 1) + lines[end + 1:], tags

# Recognize opening Markdown fences made of backticks or tildes, and capture their
# language label.
FENCE = re.compile(r"^(`{3,}|~{3,})\s*([^\s`]*)[^`]*$")

# Recognize unordered Markdown list items and capture the text after the bullet.
BULLET = re.compile(r"^[-+*]\s+(.+)$")


# Clean a note line and return its text and inline hashtags separately.
def _note_content(raw):
    # Pasted Markdown can contain an encoded space and a hard-break backslash.
    line = re.sub(r"^(?:(?:&#x20;|&#32;|&nbsp;)\s*)+", "", raw.strip())
    # Remove a trailing Markdown hard-break backslash and trailing whitespace.
    line = line.removesuffix("\\").rstrip()
    # Return the cleaned line without tags, followed by the tags found in the original
    # cleaned line.
    return TAG.sub("", line).strip(), TAG.findall(line)


# Move forward to the next nonempty line without changing the original line list.
def _next_content(lines, index):
    # Repeat while index < len(lines) and (not lines[index].strip()).
    while index < len(lines) and not lines[index].strip():
        # Update index.
        index += 1
    # Return index.
    return index


# Extract the value after a bold label, such as **Term:** or **Definition:**.
def _label(text, name):
    # Set prefix from f'**{name}:**'.
    prefix = f"**{name}:**"
    # Compare case-insensitively, but keep the original capitalization of the value.
    if text.lower().startswith(prefix):
        # Return text[len(prefix):].strip().
        return text[len(prefix):].strip()
    # Return None.
    return None


# Check whether a line looks like ordinary note text rather than another Markdown
# structure.
def _plain_text(raw, content):
    # Return the values of content, raw, re.
    return (
        content  # Complete the inputs for the returned value.
        # Reject indented code, including lines beginning with four spaces or a tab.
        and not raw.startswith(("    ", "\t"))
        # Reject headings, quotes, fences, bold-leading text, tables, HTML-like text,
        # and delimiters.
        and not content.startswith(("#", ">", "`", "~", "**", "|", "<", "---"))
        # Reject unordered and numbered list items.
        and not re.match(r"^(?:[-+*]|\d+[.)])\s", content)
    )


def _read_term(lines, index):
    """Return the term, definition line, and inline tags for any supported format."""
    # Set raw from lines[index].
    raw = lines[index]
    # Use _note_content(raw) to obtain (content, tags).
    content, tags = _note_content(raw)
    # Skip details labels and bullet points; they belong to an existing term, not a new
    # one.
    if _label(content, "details") is not None or BULLET.match(content):
        # Return None.
        return None
    # Bold-label format: separate **Term:** and **Definition:** lines.
    term = _label(content, "term")
    # Take this branch when term is not None.
    if term is not None:
        # Find the next nonempty line and check it for a Definition label.
        definition_index = _next_content(lines, index + 1)
        # Take this branch when definition_index < len(lines).
        if definition_index < len(lines):
            # Use _note_content(lines[definition_index]) to obtain (definition, definition_tags).
            definition, definition_tags = _note_content(lines[definition_index])
            # Return the term, labeled definition, definition index, and tags from both
            # lines.
            return term, _label(definition, "definition"), definition_index, tags + definition_tags
    # Inline format: term and definition separated by :: on one line, excluding certain
    # headings and quotes.
    elif "::" in content and not raw.lstrip().startswith(("# ", "## ", ">")):
        # Split only at the first :: so additional separators remain in the definition.
        term, definition = content.split("::", 1)
        # Return (term, definition, index, tags).
        return term, definition, index, tags
    # Plain-text format: a standalone term followed by a definition; reject sentence-
    # ending punctuation in the term.
    elif _plain_text(raw, content) and not content.endswith((".", "!", "?", ":", ";")):
        # A standalone term must be separated from its definition by a blank line.
        definition_index = _next_content(lines, index + 1)
        # Require at least one blank line between the term and its definition.
        if index + 1 < definition_index < len(lines):
            # Set raw_definition from lines[definition_index].
            raw_definition = lines[definition_index]
            # Use _note_content(raw_definition) to obtain (definition, definition_tags).
            definition, definition_tags = _note_content(raw_definition)
            # Ensure the next content line looks like a plain definition rather than
            # another inline term.
            if _plain_text(raw_definition, definition) and "::" not in definition:
                # Return (content, definition, definition_index, tags + definition_tags).
                return content, definition, definition_index, tags + definition_tags
    # No supported term format was recognized at this line.
    return None


def _read_details(lines, index):
    """Read an optional Details label and the consecutive bullets under it."""
    # Collect detail strings and look ahead past blank lines.
    details = []
    # Use _next_content(lines, index) to obtain next_index.
    next_index = _next_content(lines, index)
    # Take this branch when next_index < len(lines).
    if next_index < len(lines):
        # Use _note_content(lines[next_index]) to obtain (content, _).
        content, _ = _note_content(lines[next_index])
        # Check for the optional bold Details label.
        labeled_detail = _label(content, "details")
        # Take this branch when labeled_detail is not None.
        if labeled_detail is not None:
            # Keep text written directly after the label, if present.
            if labeled_detail:
                # Append labeled_detail to details.
                details.append(labeled_detail)
            # Move past the label to the first potential bullet.
            next_index = _next_content(lines, next_index + 1)
            # Set index from next_index.
            index = next_index
    # Collect successive unordered bullet items, allowing blank lines between them.
    while next_index < len(lines):
        # Use BULLET.match(lines[next_index].strip()) to obtain bullet.
        bullet = BULLET.match(lines[next_index].strip())
        # Stop at the first non-bullet content line so it can be parsed separately.
        if not bullet:
            # Leave this loop.
            break
        # Save the bullet text without the Markdown bullet marker.
        details.append(bullet[1])
        # Set index from next_index + 1.
        index = next_index + 1
        # Use _next_content(lines, index) to obtain next_index.
        next_index = _next_content(lines, index)
    # Return (details, index).
    return details, index


# Build a term record while keeping original display text separate from normalized
# identity keys.
def _term_record(source_file, line, tags, term, definition, details):
    # Use normalize_text(term) to obtain term_key.
    term_key = normalize_text(term)
    # Use normalize_text(definition) to obtain definition_key.
    definition_key = normalize_text(definition)
    # Reject entries that are empty after normalization.
    if not term_key or not definition_key:
        # Return None.
        return None
    # Preserve the IDs used by saved quiz progress across note formats.
    record = ParsedTerm(
        # The ID depends on the relative file path and normalized term, not the
        # definition.
        source_id=digest(f"{source_file}:{term_key}"),
        source_file=source_file,  # Supply source_file.
        source_line=line,  # Supply source_line.
        # Remove duplicate tags while retaining their original order.
        tags=list(dict.fromkeys(tags)),
        term=term.strip(),  # Supply term.
        definition=definition.strip(),  # Supply definition.
        # Store separate hashes for the normalized term and definition.
        term_hash=digest(term_key),
        definition_hash=digest(definition_key),  # Supply definition_hash.
    )
    # Only include the optional details field when there is supporting text.
    if details:
        # Set record['details'] from details.
        record["details"] = details
    # Return record.
    return record


def _read_fence(lines, index, marker):
    """Consume through a matching closing fence and preserve the body verbatim."""
    # Require the same fence character and at least as many markers as the opening
    # fence.
    closing = re.compile(re.escape(marker[0]) + "{" + str(len(marker)) + ",}")
    # Search subsequent lines for the closing fence.
    for end in range(index + 1, len(lines)):
        # Take this branch when closing.fullmatch(lines[end].strip()).
        if closing.fullmatch(lines[end].strip()):
            # Return the code body and the index immediately following the closing
            # fence.
            return "\n".join(lines[index + 1:end]), end + 1
    # Ignore an unclosed fence and consume the rest of the note.
    return "", len(lines)


# Choose a code revision hash without losing meaningful changes caused by whitespace
# normalization.
def _code_revision(original, lookup):
    # Keep legacy hashes for formatting edits that leave Python semantics unchanged.
    if original != lookup:
        # Compare abstract syntax trees only when normalization changed the code text.
        try:
            # If the syntax trees differ, hash the original code so the difference is
            # detected.
            if ast.dump(ast.parse(original)) != ast.dump(ast.parse(lookup)):
                # Return digest(original).
                return digest(original)
        # If either version cannot be parsed, use the original text rather than assume
        # equivalence.
        except (SyntaxError, ValueError):
            # Return digest(original).
            return digest(original)
    # Otherwise hash normalized code to keep compatible revision hashes.
    return digest(lookup)


# Create a record for a nonempty Python block.
def _code_record(source_file, line, tags, original, occurrences):
    # Use normalized code to group identical blocks in the same note.
    lookup = normalize_code(original)
    # Take this branch when not lookup.
    if not lookup:
        # Return None.
        return None
    # Increment the occurrence count before generating the ID for this copy.
    occurrence = occurrences[lookup] = occurrences.get(lookup, 0) + 1
    # Return ParsedCode(…).
    return ParsedCode(
        source_id=code_identity(source_file, original, occurrence),  # Supply source_id.
        source_file=source_file,  # Supply source_file.
        source_line=line,  # Supply source_line.
        # Copy the active tag list so later section changes cannot modify this record.
        tags=tags.copy(),
        language="python",  # Supply language.
        # Keep the original code separately from its normalized identity and revision
        # hash.
        original_code=original,
        code_hash=_code_revision(original, lookup),  # Supply code_hash.
        occurrence=occurrence,  # Supply occurrence.
    )


def parse_markdown(text: str, source_file: str) -> tuple[list[ParsedTerm], list[ParsedCode]]:
    """Extract study terms and fenced Python blocks from a Markdown note."""
    # Extract file-wide metadata and preserve the physical line positions.
    lines, file_tags = extract_frontmatter(text)
    # Use a dictionary to deduplicate terms by ID, a list for code blocks, and a
    # dictionary to count duplicate code.
    terms, blocks, occurrences = {}, [], {}
    # Start with the file-wide tags; section tags can change as the note is read.
    tags = file_tags.copy()
    # Track whether consecutive tag-only lines belong to the same group.
    collecting_tags = False
    # Set index to 0.
    index = 0
    # Read the note from top to bottom, advancing the index as content is consumed.
    while index < len(lines):
        # Use lines[index].strip() to obtain line.
        line = lines[index].strip()
        # Convert the zero-based Python index to a one-based source line number.
        line_number = index + 1
        # Skip empty lines without ending the current tag group.
        if not line:
            # Update index.
            index += 1
            # Advance to the next iteration.
            continue
        # Separate the current line into note text and inline tags.
        content, inline_tags = _note_content(line)
        # A line containing only tags defines or extends the active section tag group.
        if inline_tags and not content:
            # Each new group replaces the previous section's tags.
            if not collecting_tags:
                # Use file_tags.copy() to obtain tags.
                tags = file_tags.copy()
            # Merge tags without duplicates while preserving their order.
            tags = list(dict.fromkeys(tags + inline_tags))
            # Set collecting_tags to True.
            collecting_tags = True
            # Update index.
            index += 1
            # Advance to the next iteration.
            continue
        # A content line ends tag collection, but the collected tags remain active.
        collecting_tags = False
        # Check for a fenced block before trying to interpret the line as a study term.
        opening = FENCE.fullmatch(line)
        # Take this branch when opening.
        if opening:
            # Consume the entire fenced block to avoid parsing its contents as ordinary
            # note text.
            original, index = _read_fence(lines, index, opening[1])
            # Only Python and py fences are saved as coding exercises.
            if opening[2].lower() in ("python", "py"):
                # Use _code_record(source_file, line_number, tags, original, occurrences) to obtain block.
                block = _code_record(source_file, line_number, tags, original, occurrences)
                # Store the code block if it contains nonempty normalized code.
                if block:
                    # Append block to blocks.
                    blocks.append(block)
            # Advance to the next iteration.
            continue
        # Try the supported term formats and advance at least one line to avoid getting
        # stuck.
        parsed = _read_term(lines, index)
        # Update index.
        index += 1
        # Take this branch when parsed is None.
        if parsed is None:
            # Advance to the next iteration.
            continue
        # Unpack the term, its definition, the definition line index, and record-
        # specific tags.
        term, definition, definition_index, term_tags = parsed
        # Ignore incomplete term-definition pairs.
        if not term or not definition:
            # Advance to the next iteration.
            continue
        # Read supporting details and advance past the definition and any consumed
        # details.
        details, index = _read_details(lines, definition_index + 1)
        # Build the term record, combining section tags with tags found on the term or
        # definition.
        record = _term_record(
            source_file, definition_index + 1, tags + term_tags, term, definition, details  # Complete the inputs for record.
        )
        # Take this branch when record.
        if record:
            # Store by stable ID; a later occurrence of the same normalized term
            # replaces the earlier record.
            terms[record["source_id"]] = record
    # Return (list(terms.values()), blocks).
    return list(terms.values()), blocks


def scan_vault(vault, files=None):
    """Scan all notes or a selected list of files."""
    # Resolve the vault root to an absolute path and ensure it is a directory.
    root = Path(vault).resolve()
    # Take this branch when not root.is_dir().
    if not root.is_dir():
        # Report Value Error.
        raise ValueError(f"Markdown directory does not exist: {root}")
    # Recursively find Markdown files, or build paths for the user-selected files.
    paths = list(root.rglob("*.md")) if files is None else [root / p for p in files]
    # Aggregate parsed records across all files.
    terms, blocks = [], []
    # Track unreadable files and the relative paths included in the scan scope.
    failed, scope = set(), set()
    # Read each path from paths.
    for path in paths:
        # Resolve each path, including symbolic links, before validating it.
        path = path.resolve()
        # Reject paths outside the vault to prevent scanning unrelated files.
        if not path.is_relative_to(root):
            # Report Value Error.
            raise ValueError(f"Markdown file is outside the configured vault: {path}")
        # Use portable relative paths with forward slashes for source IDs.
        relative = path.relative_to(root).as_posix()
        # Skip hidden files and files inside hidden directories.
        if any(part.startswith(".") for part in Path(relative).parts):
            # Advance to the next iteration.
            continue
        # Track the requested path even if the file has been deleted or is not Markdown.
        scope.add(relative)
        # Skip non-Markdown file extensions.
        if path.suffix.lower() != ".md":
            # Advance to the next iteration.
            continue
        # Handle File Not Found Error, OSError, Unicode Error during this operation.
        try:
            # Read UTF-8 text, automatically removing a leading byte order mark if
            # present.
            text = path.read_text(encoding="utf-8-sig")
            # Parse the current note, then add both kinds of records to the combined
            # results.
            parsed_terms, parsed_blocks = parse_markdown(text, relative)
            # Call terms.extend with parsed_terms.
            terms.extend(parsed_terms)
            # Call blocks.extend with parsed_blocks.
            blocks.extend(parsed_blocks)
        except FileNotFoundError:  # Handle FileNotFoundError from the preceding operation.
            # Deleted notes should not be treated as unreadable files.
            continue
        # Record unreadable files separately and log the reason without stopping the
        # scan.
        except (OSError, UnicodeError) as exc:
            # Call failed.add with relative.
            failed.add(relative)
            # Call log.warning with 'Skipped unreadable Markdown %s: %s'.
            log.warning("Skipped unreadable Markdown %s: %s", relative, exc)
    # Call log.info with 'Scanned %s files: %s terms, %s Python blocks'.
    log.info("Scanned %s files: %s terms, %s Python blocks", len(paths), len(terms), len(blocks))
    # Return records, the targeted scan scope (None for a full scan), and unreadable
    # paths.
    return terms, blocks, None if files is None else scope, failed

# Run parser example tests only when this module is executed directly, not when
# imported.
if __name__ == "__main__":
    # Load subprocess.
    import subprocess
    # Load sys.
    import sys
    # Run the example tests from the project root, even when launched elsewhere.
    project_root = Path(__file__).resolve().parents[2]
    # Launch unittest with the current Python interpreter and the example parser test
    # filename.
    result = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests",  # Complete the inputs for result.
         "-p", "test_example_parser.py"],  # Complete the inputs for result.
        cwd=project_root,  # Supply cwd.
    )
    # Print a success message only when the test process exits successfully.
    if result.returncode == 0:
        # Show 'Parser tests passed.' in the terminal.
        print("Parser tests passed.")
    # Forward the test process exit code to the caller or shell.
    raise SystemExit(result.returncode)
