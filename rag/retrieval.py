"""Text used to index a law chunk."""


def chunk_text(chunk):
    """short_title + paragraph + paragraph_title + chapter + text."""
    parts = [chunk.get("short_title"), chunk.get("paragraph"),
             chunk.get("paragraph_title"), chunk.get("chapter"), chunk.get("text")]
    return " ".join(str(p) for p in parts if p)
