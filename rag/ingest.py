"""Turn Lovdata's XHTML law files into citable chunks (one chunk per paragraph, §).

No network or disk-layout knowledge in here beyond reading a tar archive;
the scripts do the downloading and writing.
"""

from __future__ import annotations

import re
import tarfile
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from typing import Iterator

MAX_WORDS = 1500

# Elements that start a new line of text. Everything else is inline.
_BLOCK_TAGS = {"article", "ol", "ul", "table", "p", "div", "section", "footer", "li", "h1", "h2", "h3", "h4", "h5", "h6"}
_SKIP_CLASSES = {"changesToParent", "footnotes", "footnote", "footnotereference", "legalArticleHeader"}
_HEADING_TAGS = {"h2", "h3", "h4", "h5", "h6"}

_NN_WORDS = {"ikkje", "eit", "ein", "dei", "kva", "korleis", "nokon", "noko", "mykje", "berre", "vera", "ho", "eg", "kvar", "saman"}
_NB_WORDS = {"ikke", "et", "en", "de", "hva", "hvordan", "noen", "noe", "mye", "bare", "være", "hun", "jeg", "hver", "sammen"}


@dataclass
class Chunk:
    id: str
    doc_id: str
    doc_title: str
    short_title: str
    kind: str  # "lov" or "forskrift"
    chapter: str
    paragraph: str
    paragraph_title: str
    text: str
    language: str  # "nb" or "nn"
    in_force_from: str | None
    last_changed: str | None
    url: str
    part: int | None = None  # 1, 2, ... only when a long paragraph was split

    def to_dict(self) -> dict:
        return asdict(self)


# --- text helpers -----------------------------------------------------------

def _tag(el: ET.Element) -> str:
    return el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""


def _classes(el: ET.Element) -> set[str]:
    return set((el.get("class") or "").split())


def _norm(text: str) -> str:
    return " ".join(text.split())  # also folds non-breaking spaces


def _plain(el: ET.Element) -> str:
    """Text of an element without footnote references."""
    parts: list[str] = []

    def walk(e: ET.Element) -> None:
        if e.text:
            parts.append(e.text)
        for c in e:
            if not (_classes(c) & _SKIP_CLASSES):
                walk(c)
            if c.tail:
                parts.append(c.tail)

    walk(el)
    return _norm("".join(parts))


def _render(el: ET.Element) -> list[str]:
    """Render an element as lines of text: block children become own lines,
    list items get their label ("a."), table rows are cells joined by " | "."""
    lines: list[str] = []
    buf: list[str] = []

    def flush() -> None:
        s = _norm("".join(buf))
        buf.clear()
        if s:
            lines.append(s)

    if el.text:
        buf.append(el.text)
    for c in el:
        tag = _tag(c)
        if _classes(c) & _SKIP_CLASSES:
            pass
        elif tag == "table":
            flush()
            for tr in c.iter():
                if _tag(tr) == "tr":
                    cells = [_plain(td) for td in tr if _tag(td) in ("td", "th")]
                    row = " | ".join(cells)
                    if row.strip(" |"):
                        lines.append(row)
        elif tag == "li":
            flush()
            sub = _render(c)
            label = c.get("data-name") or ""
            if sub and label:
                sub[0] = f"{label} {sub[0]}"
            lines.extend(sub)
        elif tag in _BLOCK_TAGS:
            flush()
            lines.extend(_render(c))
        else:  # inline
            buf.append(_plain(c))
        if c.tail:
            buf.append(c.tail)
    flush()
    return lines


def _words(text: str) -> int:
    return len(text.split())


def split_units(units: list[str], max_words: int) -> list[str]:
    """Group ledd (one string each) into parts of at most about max_words words,
    cutting only between ledd. A single ledd longer than the limit stays whole."""
    parts: list[list[str]] = []
    count = 0
    for u in units:
        w = _words(u)
        if parts and count + w <= max_words:
            parts[-1].append(u)
            count += w
        else:
            parts.append([u])
            count = w
    return ["\n".join(p) for p in parts]


def guess_language(text: str) -> str:
    """Bokmål or Nynorsk from a small word list. Ties go to Bokmål."""
    words = re.findall(r"[a-zæøå]+", text.lower()[:30000])
    nn = sum(1 for w in words if w in _NN_WORDS)
    nb = sum(1 for w in words if w in _NB_WORDS)
    return "nn" if nn > nb else "nb"


# --- document parsing -------------------------------------------------------

def _metadata(root: ET.Element) -> dict[str, str]:
    meta: dict[str, str] = {}
    for dd in root.iter():
        if _tag(dd) == "dd":
            cls = (dd.get("class") or "").strip()
            if cls and cls not in meta:
                meta[cls] = _norm("".join(dd.itertext()))
    return meta


def _refid(meta: dict[str, str], doc_id: str) -> str:
    if meta.get("refid"):
        return meta["refid"]
    kind, _, rest = doc_id.partition("-")
    return ("lov" if kind == "LOV" else "forskrift") + "/" + rest


def _unique_id(base: str, seen: set[str], element_id: str) -> str:
    cid = base
    if cid in seen and element_id:
        cid = f"{base}@{element_id}"
    n = 2
    while cid in seen:  # last resort, should not happen with real data
        cid = f"{base}@{element_id}-{n}"
        n += 1
    seen.add(cid)
    return cid


def parse_document(data: bytes | str, max_words: int = MAX_WORDS, id_tag: str = "") -> tuple[list[Chunk], int]:
    """Parse one Lovdata XHTML file. Returns (chunks, skipped).

    id_tag is put after the document id in chunk ids ("LOV-1814-05-17@nn/§1"); the
    caller uses it when two files share one document id (Grunnloven in Bokmål and Nynorsk).

    skipped counts repealed paragraphs ("(Opphevet)") and paragraphs with no text."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    root = ET.fromstring(data)
    meta = _metadata(root)
    doc_id = meta.get("legacyID", "")
    doc_title = meta.get("title", "")
    short = meta.get("titleShort", "").split(" – ")[0].strip() or doc_title
    kind = "lov" if doc_id.startswith("LOV") else "forskrift"
    id_prefix = f"{doc_id}@{id_tag}" if id_tag else doc_id
    refid = _refid(meta, doc_id)
    lang = (root.get("lang") or "").lower()
    main = next((e for e in root.iter() if _tag(e) == "main"), root)
    if lang not in ("nb", "nn"):
        lang = guess_language(_norm(" ".join(main.itertext())))

    common = dict(
        doc_id=doc_id, doc_title=doc_title, short_title=short, kind=kind, language=lang,
        in_force_from=meta.get("dateInForce") or None, last_changed=meta.get("lastChangeInForce") or None,
    )
    chunks: list[Chunk] = []
    skipped = 0
    seen: set[str] = set()

    def emit(base_id: str, element_id: str, chapter: str, paragraph: str, ptitle: str, units: list[str], url: str) -> None:
        cid = _unique_id(base_id, seen, element_id)
        texts = split_units(units, max_words)
        for n, t in enumerate(texts, 1):
            chunks.append(Chunk(
                id=cid if len(texts) == 1 else f"{cid}#{n}", chapter=chapter, paragraph=paragraph,
                paragraph_title=ptitle, text=t, url=url, part=n if len(texts) > 1 else None, **common))

    found_article = False

    def walk(el: ET.Element, chapter: str) -> None:
        nonlocal found_article
        for c in el:
            tag = _tag(c)
            if tag == "article" and "legalArticle" in _classes(c):
                found_article = True
                article(c, chapter)
            elif tag == "section":
                heading = next((_norm("".join(h.itertext())) for h in c if _tag(h) in _HEADING_TAGS), "")
                walk(c, heading or chapter)
            elif tag not in ("article", "ol", "ul", "table", "p"):
                walk(c, chapter)

    def article(a: ET.Element, chapter: str) -> None:
        nonlocal skipped
        value = title = ""
        for e in a.iter():
            cls = _classes(e)
            if "legalArticleValue" in cls and not value:
                value = _plain(e)
            elif "legalArticleTitle" in cls and not title:
                title = _plain(e)
        if title.strip("() ").lower() == "opphevet":
            skipped += 1
            return
        units: list[str] = []
        for c in a:
            if _classes(c) & _SKIP_CLASSES:
                continue
            block = "\n".join(_render(c)) if _tag(c) in _BLOCK_TAGS else _plain(c)
            if block.strip():
                units.append(block)
        if not units:
            skipped += 1
            return
        name = a.get("data-name") or value.replace(" ", "")
        base = f"{id_prefix}/{name}"
        emit(base, a.get("id") or "", chapter, value, title, units, f"https://lovdata.no/{refid}/{name}")

    walk(main, "")

    if not found_article:
        units = []
        for c in main:
            if _tag(c) == "h1" or (_classes(c) & _SKIP_CLASSES):
                continue
            block = "\n".join(_render(c)) if _tag(c) in _BLOCK_TAGS else _plain(c)
            if block.strip():
                units.append(block)
        if units:
            emit(f"{id_prefix}/dokument", "", "", "", "", units, f"https://lovdata.no/{refid}")
        else:
            skipped += 1
    return chunks, skipped


# --- archives ---------------------------------------------------------------

def iter_archive_documents(path: str, folders: tuple[str, ...] = ("nl", "sf")) -> Iterator[tuple[str, bytes]]:
    """Yield (member name, bytes) for each .xml file directly under the given
    folders of a .tar.bz2 archive, reading it as a stream (no unpacking)."""
    with tarfile.open(path, "r|bz2") as tar:
        for member in tar:
            if not member.isfile() or not member.name.endswith(".xml"):
                continue
            parts = member.name.replace("\\", "/").lstrip("./").split("/")
            if len(parts) == 2 and parts[0] in folders:
                f = tar.extractfile(member)
                if f is not None:
                    yield member.name, f.read()
