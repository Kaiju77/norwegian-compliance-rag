import io
import unittest
import zipfile

from rag.docx import read_docx
from rag.handbooks import split_any, split_passages


class HandbookTests(unittest.TestCase):
    def test_examples(self):
        md = "# Tittel\nInfo\n## B-4.1 HMS\nRutiner"
        self.assertEqual(split_any(md), split_passages(md))

    def test_outline(self):
        md = "Innledning\n# HMS\n## A\nTekst\n## B\n### C\nMer\n# Ny\nSlutt"
        self.assertEqual(split_any(md), [("P1", "", "Innledning"), ("1.1", "A", "Tekst"),
                                         ("1.2.1", "C", "Mer"), ("2", "Ny", "Slutt")])
        self.assertEqual(split_any("# Bare tittel"), [])

    def test_long(self):
        block = "a" * 900
        self.assertEqual(split_any("# A\n## B\n" + block + "\n\n" + block),
                         [("1.1a", "B", block), ("1.1b", "B", block)])

    def test_plain(self):
        self.assertEqual(split_any("x" * 801), [("P1", "", "x" * 800), ("P2", "", "x")])
        self.assertEqual(split_any(" \n"), [])

    def test_short_paragraph_before_a_long_one(self):
        block = "x" * 1450
        self.assertEqual(split_any("# HMS\n" + "a" * 100 + "\n\n" + block),
                         [("1a", "HMS", "a" * 100), ("1b", "HMS", block)])

    def test_word(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            z.writestr("word/document.xml", """
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
            <w:body><w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>HMS</w:t></w:r></w:p>
            <w:p><w:r><w:t>Øv</w:t></w:r><w:r><w:t>else</w:t></w:r></w:p>
            <w:p><w:pPr><w:pStyle w:val="Heading 6"/></w:pPr><w:r><w:t>År</w:t></w:r></w:p>
            </w:body></w:document>""")
        self.assertEqual(read_docx(data.getvalue()), "# HMS\n\nØvelse\n\n###### År")
        with self.assertRaises(ValueError):
            read_docx(b"bad")
