"""Extract text from an uploaded PDF without writing it to disk."""

from io import BytesIO

from pypdf import PdfReader


def pdf_to_text(data):
    if b"%PDF-" not in data[:1024]:
        raise ValueError("Kan ikke lese PDF-filen.")
    try:
        reader = PdfReader(BytesIO(data))
        text = "\n\n".join(page.extract_text() for page in reader.pages).strip()
    except Exception as exc:  # malformed or encrypted files raise several parser errors
        raise ValueError("Kan ikke lese PDF-filen. Velg en åpen PDF med tekst.") from exc
    if not text:
        raise ValueError("Fant ingen tekst i PDF-filen. Skannede bilder må tekstgjenkjennes først.")
    return text
