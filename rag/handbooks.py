"""Split a handbook (markdown) into passages that carry an id such as B-4.1."""

import re

from rag.testsets import _HEADING

_ANY_HEADING = re.compile(r"^#{1,6}\s+(.*)$", re.MULTILINE)


def split_passages(markdown):
    """Return (passage_id, heading, text) for each heading with an id.

    The text runs up to the next heading of any level. Passages with no body
    text are skipped.
    """
    headings = list(_ANY_HEADING.finditer(markdown))
    out = []
    for i, m in enumerate(headings):
        idm = _HEADING.match(m.group(0))
        if not idm:
            continue
        end = headings[i + 1].start() if i + 1 < len(headings) else len(markdown)
        body = markdown[m.end():end].strip()
        if body:
            out.append((idm.group(1), m.group(1).strip(), body))
    return out
