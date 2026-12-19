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


def _parts(body, limit):
    """Prefer a paragraph boundary, then a line or word, even for long plain text."""
    start = 0
    while start + limit < len(body):
        end = start + limit
        for sep in ("\n\n", "\n", " "):
            cut = body.rfind(sep, start, end + 1)
            if cut > start:
                end = cut
                break
        yield body[start:end].strip()
        start = end
        while start < len(body) and body[start].isspace():
            start += 1
    if start < len(body):
        yield body[start:]


def _suffix(number):
    letters = ""
    while number:
        number, digit = divmod(number - 1, 26)
        letters = chr(97 + digit) + letters
    return letters


def split_any(markdown):
    """Keep example ids. Number other sections by outline position, including empty parents."""
    if _HEADING.search(markdown):
        return split_passages(markdown)
    markdown = markdown.replace("\r\n", "\n").replace("\r", "\n")
    headings = list(_ANY_HEADING.finditer(markdown))
    intro = markdown[:headings[0].start()] if headings else markdown
    out = [(f"P{i}", "", text) for i, text in enumerate(_parts(intro.strip(), 800), 1)]
    outline = []
    counts = {}
    for i, match in enumerate(headings):
        level = len(match[0]) - len(match[0].lstrip("#"))
        while outline and outline[-1][0] >= level:
            outline.pop()
        parent = outline[-1][1] + "." if outline else ""
        counts[parent] = counts.get(parent, 0) + 1
        pid = parent + str(counts[parent])
        outline.append((level, pid))
        end = headings[i + 1].start() if i + 1 < len(headings) else len(markdown)
        parts = list(_parts(markdown[match.end():end].strip(), 1500))
        for j, part in enumerate(parts, 1):
            suffix = _suffix(j) if len(parts) > 1 else ""
            out.append((pid + suffix, match[1].strip(), part))
    return out


def _squash(text):
    return " ".join(text.split()).lower()


def quote_passages(passages, quotes):
    """Ids of the passages whose text contains any of the quotes (whitespace and case ignored)."""
    wanted = [_squash(q) for q in quotes if q.strip()]
    return [pid for pid, heading, text in passages
            if any(q in _squash(f"{heading} {text}") for q in wanted)]
