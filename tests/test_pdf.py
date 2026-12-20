import unittest

from rag.handbooks import split_any
from rag.pdf import clean_pages

HEADER = "Personalhåndbok for ansatte i Eksempel kommune"


def page(n, *lines):
    return "\n".join([HEADER, "Revidert: 01.01.2020", *lines, str(n)])


PAGES = [
    page(1, "Innholdsfortegnelse:", "1.0 Personalfunksjonen ........................ 2",
         "1.1. Målsetting ................................. 2",
         "9.4.1 Lokal minstelønn for enkelte stillingsgrupper 43"),
    page(2, "1.0  Personalfunksjonen", "Vi skal sikre en trygg arbeidsplass.",
         "1.1. Målsetting", "Dette er ting du må kjenne til:", "1) Hvilke lover som gjelder.",
         "2 dager varsel gis ved fravær.", "1 Uten rimelig grunn nekter eller med forsett"),
    page(3, "15.6.1 Tiltak for seniorer", "Seniorer får ekstra fridager.",
         "3. Arbeidsgiver skal sørge for opplæring."),
    page(4, "2.0 Arbeidstid", "Normal arbeidstid er 37,5 timer."),
]


class CleanPagesTest(unittest.TestCase):
    def setUp(self):
        self.text = clean_pages(PAGES)

    def test_drops_headers_footers_and_page_numbers(self):
        self.assertNotIn(HEADER, self.text)
        self.assertNotIn("Revidert", self.text)
        self.assertNotIn("\n3\n", f"\n{self.text}\n")

    def test_drops_contents_lines(self):
        self.assertNotIn("....", self.text)
        self.assertNotIn("minstelønn", self.text)

    def test_numbered_titles_become_headings(self):
        lines = self.text.splitlines()
        self.assertIn("# 1.0 Personalfunksjonen", lines)
        self.assertIn("## 1.1 Målsetting", lines)
        self.assertIn("### 15.6.1 Tiltak for seniorer", lines)
        self.assertIn("# 2.0 Arbeidstid", lines)

    def test_sentences_and_lists_are_not_headings(self):
        lines = self.text.splitlines()
        self.assertIn("1) Hvilke lover som gjelder.", lines)
        self.assertIn("2 dager varsel gis ved fravær.", lines)
        self.assertIn("1 Uten rimelig grunn nekter eller med forsett", lines)
        self.assertIn("3. Arbeidsgiver skal sørge for opplæring.", lines)

    def test_short_document_keeps_its_lines(self):
        self.assertEqual(clean_pages(["Keep records.\nSign here."]), "Keep records.\nSign here.")

    def test_splitter_cuts_by_section(self):
        passages = split_any(self.text)
        headings = [h for _, h, _ in passages]
        self.assertIn("1.1 Målsetting", headings)
        body = {h: t for _, h, t in passages}
        self.assertIn("trygg arbeidsplass", body["1.0 Personalfunksjonen"])
        self.assertIn("37,5 timer", body["2.0 Arbeidstid"])


if __name__ == "__main__":
    unittest.main()
