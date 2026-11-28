import re
import unicodedata
from typing import Optional


class TextCleaner:
    """
    Cleans and normalizes extracted document text while preserving:
    - Paragraph boundaries
    - Section headings
    - Structured tables, bullet points, numbers
    - Identifiers, dates, URLs, names
    - Meaningful punctuation
    """

    def __init__(self):
        # Patterns for repeated extraction artifacts (e.g. repeated page headers/footers)
        self.page_number_pattern = re.compile(
            r'^\s*(?:Page\s+\d+(?:\s+of\s+\d+)?|[-—_]{2,}\s*\d+\s*[-—_]{2,}|\d+\s*/\s*\d+)\s*$',
            re.IGNORECASE | re.MULTILINE
        )
        # Form feed and vertical tabs
        self.form_feed_pattern = re.compile(r'[\x0c\x0b]')
        # Multiple blank lines (> 2 newlines reduced to 2)
        self.multi_newlines_pattern = re.compile(r'\n{3,}')
        # Runs of horizontal spaces/tabs (not newlines)
        self.spaces_pattern = re.compile(r'[^\S\r\n]{2,}')

    def clean(self, raw_text: Optional[str]) -> str:
        """
        Produce normalized, clean text from raw extracted text.
        """
        if not raw_text:
            return ""

        # 1. Unicode normalization (NFKC decomposes compatibility chars while preserving readable characters)
        text = unicodedata.normalize("NFKC", raw_text)

        # 2. Normalize line endings to standard Unix newline '\n'
        text = text.replace("\r\n", "\n").replace("\r", "\n")

        # 3. Remove non-printable / control characters (except tab '\t' and newline '\n')
        # Filter characters whose category starts with 'C' (Other/Control), except \t and \n
        text = "".join(
            ch for ch in text 
            if ch in ("\n", "\t") or not unicodedata.category(ch).startswith("C")
        )

        # 4. Remove form feeds and vertical tabs
        text = self.form_feed_pattern.sub("\n", text)

        # 5. Remove repeated page artifact patterns (e.g., "Page 1 of 5", "--- 2 ---")
        text = self.page_number_pattern.sub("", text)

        # 6. Process line by line to trim trailing space while preserving table layout and indentation
        cleaned_lines = []
        for line in text.split("\n"):
            # If line is part of a table (contains '|' or multiple tabs), preserve inner spacing
            if "|" in line or "\t" in line:
                cleaned_lines.append(line.rstrip())
            else:
                # Collapse excessive horizontal spaces within prose lines
                collapsed = self.spaces_pattern.sub(" ", line)
                cleaned_lines.append(collapsed.strip())

        reconstructed = "\n".join(cleaned_lines)

        # 7. Compress runs of 3+ newlines down to 2 newlines to preserve distinct paragraph boundaries
        reconstructed = self.multi_newlines_pattern.sub("\n\n", reconstructed)

        return reconstructed.strip()


# Singleton cleaner instance
cleaner = TextCleaner()


def clean_text(raw_text: Optional[str]) -> str:
    """Convenience functional interface for cleaning text."""
    return cleaner.clean(raw_text)
