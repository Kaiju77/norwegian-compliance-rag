"""Read the main document of a Word file in memory."""

import io
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MAX_XML = 16 * 1024 * 1024


def read_docx(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            with archive.open("word/document.xml") as stream:
                xml = stream.read(MAX_XML + 1)
        if len(xml) > MAX_XML or b"<!DOCTYPE" in xml.replace(b"\0", b""):
            raise ValueError
        root = ET.fromstring(xml)
    except (zipfile.BadZipFile, RuntimeError, ET.ParseError, LookupError, OSError, EOFError, zlib.error) as e:
        raise ValueError("Kan ikke lese Word-filen.") from e

    lines = []
    spaces = {W + "tab": "\t", W + "br": "\n", W + "cr": "\n"}
    for p in root.iter(W + "p"):
        style = p.find(f"{W}pPr/{W}pStyle")
        name = style.get(W + "val", "") if style is not None else ""
        heading = re.fullmatch(r"(?:Heading|Overskrift)\s*([1-6])", name, re.I)
        prefix = "#" * int(heading[1]) + " " if heading else ""
        text = "".join((node.text or "") if node.tag == W + "t" else spaces.get(node.tag, "")
                       for node in p.iter()).strip()
        if text:
            lines.append(prefix + text)
    return "\n\n".join(lines)
