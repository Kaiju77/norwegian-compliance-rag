"""Extract text from an uploaded PDF without writing it to disk.

Page headers and footers, page numbers and table-of-contents lines are dropped, and
numbered section titles ("7.1 Prøvetiden") become Markdown headings, so the handbook
splitter can cut the text by section (PLAN item 13).
"""

import re
from collections import Counter
from io import BytesIO

from pypdf import PdfReader

_PAGE_NUMBER = re.compile(r"^\d{1,4}$")
_TOC_LINE = re.compile(r"\.{5,}\s*\d{1,4}\s*$|^\d{1,2}(?:\.\d{1,2})+\.?\s+\S.*\s\d{1,3}$")
_NUMBERED_TITLE = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){1,3}|\d{1,2}(?=\.))\.?\s+(\S.*)$")


def _heading(line):
    """Return '#'-prefixed heading for a numbered title line, else None."""
    m = _NUMBERED_TITLE.match(line)
    if not m:
        return None
    number, title = m.group(1), m.group(2).strip()
    if (len(line) >= 80 or not title[0].isupper() or "..." in title
            or title.endswith((".", ",", ":", ";"))):
        return None
    parts = number.split(".")
    while len(parts) > 1 and parts[-1] == "0":
        parts.pop()
    return "#" * len(parts) + f" {number} {title}"


def clean_pages(pages):
    """Join page texts into Markdown: drop repeated header/footer lines, page numbers
    and contents lines, and mark numbered section titles as headings."""
    page_lines = [[line.strip() for line in (page or "").splitlines()] for page in pages]
    seen = Counter(line for lines in page_lines for line in set(lines) if line)
    repeat = max(3, 0.3 * len(page_lines))
    out = []
    for lines in page_lines:
        for line in lines:
            if not line:
                out.append("")
            elif seen[line] >= repeat or _PAGE_NUMBER.match(line) or _TOC_LINE.search(line):
                continue
            else:
                heading = _heading(line)
                out.extend(["", heading, ""] if heading else [line])
        out.append("")
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def pdf_to_text(data):
    if b"%PDF-" not in data[:1024]:
        raise ValueError("Kan ikke lese PDF-filen.")
    try:
        reader = PdfReader(BytesIO(data))
        text = clean_pages([page.extract_text() for page in reader.pages])
    except Exception as exc:  # malformed or encrypted files raise several parser errors
        raise ValueError("Kan ikke lese PDF-filen. Velg en åpen PDF med tekst.") from exc
    if not text:
        raise ValueError("Fant ingen tekst i PDF-filen. Skannede bilder må tekstgjenkjennes først.")
    return text
