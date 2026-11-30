"""Compatibility tests for the Markdown frontmatter extraction contract."""

# Load unittest.
import unittest

# Use extract_frontmatter, parse_markdown from quiz_backend.notes.parser.
from quiz_backend.notes.parser import extract_frontmatter, parse_markdown


class FrontmatterCompatibilityTests(unittest.TestCase):
    """Feed short notes straight into the parser and check both metadata and the positions used by Obsidian."""
    def test_empty_document_has_no_lines_or_tags(self):
        """An empty vault note should produce two empty lists."""
        # Verify extract_frontmatter('') matches ([], []).
        self.assertEqual(extract_frontmatter(""), ([], []))

    def test_later_horizontal_rule_is_markdown_body(self):
        """Only a delimiter on the first line can open a metadata header."""
        # Set note to '# Study note\n\n---\nCell:: Unit  \n'.
        note = "# Study note\n\n---\nCell:: Unit  \n"
        # Verify extract_frontmatter(note) matches (['# Study note', '', '---', 'Cell:: Unit  '], []).
        self.assertEqual(
            extract_frontmatter(note),  # Complete the inputs for self.assertEqual.
            (["# Study note", "", "---", "Cell:: Unit  "], []),  # Complete the inputs for self.assertEqual.
        )

    def test_empty_and_comment_only_headers_keep_physical_lines(self):
        """Each consumed header line must leave a placeholder so links still reach the original line."""
        # Read each header from (('---', '---'), ('---', '# Metadata', '', '---')).
        for header in (("---", "---"), ("---", "# Metadata", "", "---")):
            # Keep self.subTest(header=header) active for this block.
            with self.subTest(header=header):
                # Use '\n'.join((*header, 'Cell:: Unit', '', '')) to obtain note.
                note = "\n".join((*header, "Cell:: Unit", "", ""))
                # Verify extract_frontmatter(note) matches ([''] * len(header) + ['Cell:: Unit', ''], []).
                self.assertEqual(
                    extract_frontmatter(note),  # Complete the inputs for self.assertEqual.
                    ([""] * len(header) + ["Cell:: Unit", ""], []),  # Complete the inputs for self.assertEqual.
                )

    def test_flow_tags_and_scalar_alias_preserve_spelling_and_order(self):
        """Both tag field spellings contribute names in reading order, including their original case."""
        # Set note to the supplied text.
        note = '---\ntitle: Study\ntags: ["#Study/Python", review]\nTag: Review\n---\n'
        # Verify extract_frontmatter(note) matches ([''] * 5, ['Study/Python', 'review', 'Review']).
        self.assertEqual(
            extract_frontmatter(note), ([""] * 5, ["Study/Python", "review", "Review"])  # Complete the inputs for self.assertEqual.
        )

    def test_block_list_reads_unicode_tags_and_skips_unrelated_fields(self):
        """Unicode and nested tag names survive extraction, while entries under aliases stay out of the tag list."""
        # Set note to the supplied text.
        note = "---\ntags:\n  - café/Ελληνικά\n  - review\naliases:\n  - Other\n---\n"
        # Verify extract_frontmatter(note) matches ([''] * 7, ['café/Ελληνικά', 'review']).
        self.assertEqual(
            extract_frontmatter(note), ([""] * 7, ["café/Ελληνικά", "review"])  # Complete the inputs for self.assertEqual.
        )

    def test_newline_styles_keep_body_content_and_parser_line_numbers(self):
        """Run the same note with three line endings and check that tags, indentation and source positions agree."""
        # Prepare header for this operation.
        header = ["---", "tags: [study/python]", "---"]
        # Prepare body for this operation.
        body = [
            "Term:: Définition  ",  # Complete the inputs for body.
            "",
            "```python",  # Complete the inputs for body.
            "if True:",  # Complete the inputs for body.
            '    print("café")  ',  # Complete the inputs for body.
            "```",
        ]
        # Read each newline from ('\n', '\r\n', '\r').
        for newline in ("\n", "\r\n", "\r"):
            # Keep self.subTest(newline=repr(newline)) active for this block.
            with self.subTest(newline=repr(newline)):
                # Use newline.join([*header, *body, '']) to obtain note.
                note = newline.join([*header, *body, ""])
                # Verify extract_frontmatter(note) matches ([''] * 3 + body, ['study/python']).
                self.assertEqual(
                    extract_frontmatter(note), ([""] * 3 + body, ["study/python"])  # Complete the inputs for self.assertEqual.
                )
                # Use parse_markdown(note, 'lesson.md') to obtain ((term,), (block,)).
                (term,), (block,) = parse_markdown(note, "lesson.md")
                # Verify (term['source_line'], block['source_line']) matches (4, 6).
                self.assertEqual((term["source_line"], block["source_line"]), (4, 6))
                # Verify (term['tags'], block['tags']) matches (['study/python'], ['study/python']).
                self.assertEqual(
                    (term["tags"], block["tags"]), (["study/python"], ["study/python"])  # Complete the inputs for self.assertEqual.
                )
