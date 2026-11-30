"""Regression tests for frontmatter boundaries and tag syntax."""

# Load unittest.
import unittest

# Use extract_frontmatter from quiz_backend.notes.parser.
from quiz_backend.notes.parser import extract_frontmatter


# Define Frontmatter Regression Tests.
class FrontmatterRegressionTests(unittest.TestCase):
    # Verify that inline comment is ignored but a quoted tag marker is read.
    def test_inline_comment_is_ignored_but_a_quoted_tag_marker_is_read(self):
        # Set note to the supplied text.
        note = (
            '---\ntags: ["#study/python", review] # private comment\n---\nCell:: Unit'  # Complete the inputs for note.
        )
        # Verify extract_frontmatter(note) matches (['', '', '', 'Cell:: Unit'], ['study/python', 'review']).
        self.assertEqual(
            extract_frontmatter(note),  # Complete the inputs for self.assertEqual.
            (["", "", "", "Cell:: Unit"], ["study/python", "review"]),  # Complete the inputs for self.assertEqual.
        )

    # Verify that comments do not end a block tag list.
    def test_comments_do_not_end_a_block_tag_list(self):
        # Set note to the supplied text.
        note = "---\ntags:\n  - study/python # private comment\n  # between items\n  - review\n---\n"
        # Verify extract_frontmatter(note) matches ([''] * 6, ['study/python', 'review']).
        self.assertEqual(
            extract_frontmatter(note), ([""] * 6, ["study/python", "review"])  # Complete the inputs for self.assertEqual.
        )

    # Verify that unclosed header returns unmodified lines and no file tags.
    def test_unclosed_header_returns_unmodified_lines_and_no_file_tags(self):
        # Prepare lines for this operation.
        lines = ["---", "tags: [header-only]", "Cell:: Unit  "]
        # Verify extract_frontmatter('\n'.join(lines)) matches (lines, []).
        self.assertEqual(extract_frontmatter("\n".join(lines)), (lines, []))

    # Verify that malformed flow field contributes no partial tags.
    def test_malformed_flow_field_contributes_no_partial_tags(self):
        # Set note to the supplied text.
        note = "---\ntags: [quiz, python\ntag: review\n---\nCell:: Unit"
        # Verify extract_frontmatter(note) matches (['', '', '', '', 'Cell:: Unit'], ['review']).
        self.assertEqual(
            extract_frontmatter(note), (["", "", "", "", "Cell:: Unit"], ["review"])  # Complete the inputs for self.assertEqual.
        )

    # Verify that bom at start of decoded text allows a header.
    def test_bom_at_start_of_decoded_text_allows_a_header(self):
        # Set note to '\ufeff---\ntags: [quiz]\n---\nCell:: Unit'.
        note = "\ufeff---\ntags: [quiz]\n---\nCell:: Unit"
        # Verify extract_frontmatter(note) matches (['', '', '', 'Cell:: Unit'], ['quiz']).
        self.assertEqual(
            extract_frontmatter(note), (["", "", "", "Cell:: Unit"], ["quiz"])  # Complete the inputs for self.assertEqual.
        )

    # Verify that indented marker inside yaml scalar does not close header.
    def test_indented_marker_inside_yaml_scalar_does_not_close_header(self):
        # Set note to the supplied text.
        note = "---\nsummary: |\n  ---\n  Example text\ntags: [quiz]\n---\nCell:: Unit"
        # Verify extract_frontmatter(note) matches ([''] * 6 + ['Cell:: Unit'], ['quiz']).
        self.assertEqual(
            extract_frontmatter(note), ([""] * 6 + ["Cell:: Unit"], ["quiz"])  # Complete the inputs for self.assertEqual.
        )

    # Verify that indented opening marker is body text.
    def test_indented_opening_marker_is_body_text(self):
        # Prepare lines for this operation.
        lines = ["    ---", "tags: [quiz]", "---", "Cell:: Unit"]
        # Verify extract_frontmatter('\n'.join(lines)) matches (lines, []).
        self.assertEqual(extract_frontmatter("\n".join(lines)), (lines, []))

    # Verify that unicode line separator inside body is preserved.
    def test_unicode_line_separator_inside_body_is_preserved(self):
        # Set body to 'Term:: Café\u2028Ελληνικά  '.
        body = "Term:: Café\u2028Ελληνικά  "
        # Set note from '---\ntags: [study]\n---\n' + body + '\n'.
        note = "---\ntags: [study]\n---\n" + body + "\n"
        # Verify extract_frontmatter(note) matches (['', '', '', body], ['study']).
        self.assertEqual(extract_frontmatter(note), (["", "", "", body], ["study"]))
