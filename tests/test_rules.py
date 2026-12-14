import unittest
from unittest.mock import Mock

from rag.pdf import pdf_to_text
from rag.rules import document_title, duty_text, extract_requirements, split_clauses


def tiny_pdf():
    stream = b"BT /F1 12 Tf 20 160 Td (1 Test) Tj 0 -20 Td (Keep records.) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    data = b"%PDF-1.4\n"
    refs = b"0000000000 65535 f \n"
    for number, obj in enumerate(objects, 1):
        refs += b"%010d 00000 n \n" % len(data)
        data += b"%d 0 obj\n%s\nendobj\n" % (number, obj)
    return data + b"xref\n0 6\n%strailer\n<< /Root 1 0 R /Size 6 >>\nstartxref\n%d\n%%%%EOF" % (refs, len(data))


class RuleTests(unittest.TestCase):
    def test_headings(self):
        text = "# Bok\n## 4.2 Fri\nA\nB\n### § 3 Lønn\nC\n# Vedlegg\nD\nArtikkel 5. Tid\nE"
        self.assertEqual(split_clauses(text, "bok"), [
            ("rule:bok/4.2", "4.2", "Fri", "A\nB"),
            ("rule:bok/§3", "§ 3", "Lønn", "C"),
            ("rule:bok/Artikkel5", "Artikkel 5", "Tid", "E")])
        # A repeated number is body text, so numbered lists do not block an upload.
        self.assertEqual(split_clauses("§ 3 X\n§3 Y\n1 A\nB\n1 C", "bok"), [
            ("rule:bok/§3", "§ 3", "X", "§3 Y"), ("rule:bok/1", "1", "A", "B\n1 C")])

    def test_document_title(self):
        self.assertEqual(document_title("SYNTETISK\n# Eksempelstandard ES 100 – Personal – Krav\n## 4 A", "fil"),
                         "Eksempelstandard ES 100")
        self.assertEqual(document_title("# Overenskomsten for lager\n1 A", "fil"), "Overenskomsten for lager")
        # A numbered heading is a clause, not the title; no heading before it falls back to the file name.
        self.assertEqual(document_title("# 1 Omfang\n# Vedlegg", "fil"), "fil")
        self.assertEqual(document_title("Ingen overskrift", "fil"), "fil")

    def test_quote_may_cross_a_line_break(self):
        clauses = split_clauses("1 A\nLagre alt\nsom kommer inn.", "bok")
        rows = extract_requirements(clauses, "Bok", Mock(return_value={"requirements": [
            {"requirement": "A", "quote": "Lagre alt som kommer inn."}]}))
        self.assertEqual(rows[0]["law_text"], ["Lagre alt som kommer inn."])

    def test_quotes_are_local_and_exact(self):
        clauses = split_clauses("1 A\nLagre alt.\n2 B\nLagre mer.", "bok")
        model = Mock(side_effect=[{"requirements": [
            {"requirement": "A", "quote": "Lagre alt.", "evidence": ["arkiv"]},
            {"requirement": "B", "quote": "Lagre mer."},
            {"requirement": "C", "quote": "lagre alt."}, {"requirement": "D"}]}, []])
        rows = extract_requirements(clauses, "Min bok", model)
        self.assertEqual(model.call_count, 2)
        self.assertEqual(rows[0]["citation"], "Min bok 1")
        self.assertEqual(rows[0]["law_text"], ["Lagre alt."])
        self.assertEqual(rows[-1]["id"], "bok-04")
        self.assertEqual([r["unquoted"] for r in rows], [False, True, True, True])
        self.assertTrue(all(not r["law_text"] for r in rows[1:]))

    def test_notes_and_advice_are_hidden_from_the_model(self):
        self.assertEqual(duty_text("A skal skje. B bør skje. MERKNAD C kan skje.\n\nD skal skje."),
                         "A skal skje.\n\nD skal skje.")
        model = Mock(return_value={"requirements": []})
        extract_requirements(split_clauses("1 A\nPolicyen bør være kort.", "bok"), "Bok", model)
        model.assert_not_called()

    def test_pdf(self):
        self.assertIn("Keep records.", pdf_to_text(tiny_pdf()))
        with self.assertRaises(ValueError):
            pdf_to_text(b"invalid")
