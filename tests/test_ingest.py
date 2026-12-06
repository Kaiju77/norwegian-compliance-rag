import io
import os
import tarfile
import tempfile
import unittest

from rag.ingest import guess_language, iter_archive_documents, parse_document, split_units

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def load(name, **kw):
    with open(os.path.join(FIX, name), "rb") as f:
        return parse_document(f.read(), **kw)


class LawTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chunks, cls.skipped = load("law-nb.xml")
        cls.by_id = {c.id: c for c in cls.chunks}

    def test_metadata(self):
        c = self.by_id["LOV-2005-06-17-62/§10-6"]
        self.assertEqual(c.doc_id, "LOV-2005-06-17-62")
        self.assertEqual(c.doc_title, "Lov om arbeidsmiljø, arbeidstid og stillingsvern mv. (arbeidsmiljøloven)")
        self.assertEqual(c.short_title, "Arbeidsmiljøloven")
        self.assertEqual(c.kind, "lov")
        self.assertEqual(c.language, "nb")
        self.assertEqual(c.in_force_from, "2006-01-01")
        self.assertEqual(c.last_changed, "2026-07-01")

    def test_citation(self):
        c = self.by_id["LOV-2005-06-17-62/§10-6"]
        self.assertEqual(c.paragraph, "§ 10-6")
        self.assertEqual(c.paragraph_title, "Overtid")
        self.assertEqual(c.chapter, "Kapittel 10. Arbeidstid")
        self.assertEqual(c.url, "https://lovdata.no/lov/2005-06-17-62/§10-6")
        self.assertIsNone(c.part)

    def test_ledd_in_order(self):
        lines = self.by_id["LOV-2005-06-17-62/§10-6"].text.split("\n")
        self.assertEqual(len(lines), 12)
        for n, line in enumerate(lines, 1):
            self.assertTrue(line.startswith(f"({n}) "), line)

    def test_lettered_list_and_continuation(self):
        text = self.by_id["LOV-2005-06-17-62/§1-2"].text
        i_a, i_b, i_cont, i_3 = (text.index(s) for s in ("a. sjøfart", "b. militær", "Departementet kan gi", "(3) Kongen"))
        self.assertTrue(i_a < i_b < i_cont < i_3)
        self.assertIn("a. å sikre et arbeidsmiljø", self.by_id["LOV-2005-06-17-62/§1-1"].text)

    def test_repealed_skipped_and_counted(self):
        self.assertEqual(self.skipped, 1)
        self.assertFalse([c for c in self.chunks if "§2-4" in c.id])

    def test_amendment_history_and_footnotes_dropped(self):
        for c in self.chunks:
            self.assertNotIn("Endret ved", c.text)
            self.assertNotIn("ikr.", c.text)
        c = self.by_id["LOV-2005-06-17-62/§10-12"]
        self.assertNotIn("Sjette (nå åttende)", c.text)
        self.assertEqual(c.paragraph_title, "Unntak")

    def test_repeated_name_gets_unique_id(self):
        ids = [c.id for c in self.chunks]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn("LOV-2005-06-17-62/§10-6@kapittel-20-paragraf-6", ids)
        dup = self.by_id["LOV-2005-06-17-62/§10-6@kapittel-20-paragraf-6"]
        self.assertEqual(dup.chapter, "Kapittel 20. Overgangsbestemmelser")
        self.assertEqual(dup.url, "https://lovdata.no/lov/2005-06-17-62/§10-6")


class RegulationTests(unittest.TestCase):
    def test_table_rows_become_lines(self):
        chunks, _ = load("forskrift-no.xml")
        c = {c.id: c for c in chunks}["FOR-1996-12-06-1127/§5"]
        lines = c.text.split("\n")
        self.assertEqual(lines[0].split(" ")[0], "Internkontrollen")
        self.assertEqual(lines[1], "Internkontroll innebærer at virksomheten skal: | Dokumentasjon")
        rows = [l for l in lines if " | " in l]
        self.assertEqual(len(rows), 9)  # header + 8 numbered rows
        self.assertTrue(rows[4].startswith("4. fastsette mål for helse, miljø og sikkerhet | må dokumenteres"))
        self.assertEqual(c.kind, "forskrift")
        self.assertEqual(c.url, "https://lovdata.no/forskrift/1996-12-06-1127/§5")
        self.assertEqual(c.short_title, "Internkontrollforskriften")

    def test_lang_no_uses_word_guess(self):
        chunks, _ = load("forskrift-no.xml")
        self.assertEqual({c.language for c in chunks}, {"nb"})

    def test_nynorsk_trusted_from_html_lang(self):
        chunks, _ = load("forskrift-nn.xml")
        self.assertEqual({c.language for c in chunks}, {"nn"})
        c = {c.id: c for c in chunks}["FOR-2024-03-14-435/§3"]
        self.assertIn("1. Produktbeskriving", c.text)  # list label then headline
        self.assertTrue(c.text.index("1. ") < c.text.index("2. ") < c.text.index("3. "))

    def test_document_without_paragraphs(self):
        chunks, skipped = load("forskrift-dokument.xml")
        self.assertEqual(skipped, 0)
        self.assertEqual(len(chunks), 1)
        c = chunks[0]
        self.assertEqual(c.id, "FOR-1977-12-23-8568/dokument")
        self.assertEqual(c.paragraph, "")
        self.assertIn("7 3/4 pst. p.a.", c.text)
        self.assertEqual(c.url, "https://lovdata.no/forskrift/1977-12-23-8568")


class SplitTests(unittest.TestCase):
    def test_split_units_at_ledd_boundaries(self):
        units = ["en to tre", "fire fem", "seks sju åtte ni"]
        self.assertEqual(split_units(units, 5), ["en to tre\nfire fem", "seks sju åtte ni"])
        self.assertEqual(split_units(units, 100), ["\n".join(units)])
        self.assertEqual(split_units(["a b c d e f"], 2), ["a b c d e f"])  # one long ledd stays whole

    def test_long_paragraph_gets_parts(self):
        chunks, _ = load("law-nb.xml", max_words=60)
        parts = [c for c in chunks if c.id.startswith("LOV-2005-06-17-62/§10-6#")]
        self.assertGreater(len(parts), 1)
        self.assertEqual([c.part for c in parts], list(range(1, len(parts) + 1)))
        self.assertEqual({c.paragraph for c in parts}, {"§ 10-6"})
        self.assertEqual({c.url for c in parts}, {"https://lovdata.no/lov/2005-06-17-62/§10-6"})
        joined = "\n".join(c.text for c in parts)
        whole, _ = load("law-nb.xml")
        self.assertEqual(joined, [c for c in whole if c.id == "LOV-2005-06-17-62/§10-6"][0].text)
        for c in parts:
            self.assertTrue(c.text.startswith("("))  # parts start at a ledd
        ids = [c.id for c in chunks]
        self.assertEqual(len(ids), len(set(ids)))


class IdTagTests(unittest.TestCase):
    def test_id_tag_separates_two_files_with_same_doc_id(self):
        plain, _ = load("law-nb.xml")
        tagged, _ = load("law-nb.xml", id_tag="nb")
        self.assertFalse({c.id for c in plain} & {c.id for c in tagged})
        self.assertIn("LOV-2005-06-17-62@nb/§10-6", {c.id for c in tagged})
        self.assertEqual({c.doc_id for c in tagged}, {"LOV-2005-06-17-62"})


class LanguageTests(unittest.TestCase):
    def test_guess(self):
        self.assertEqual(guess_language("Dei skal ikkje bruke eit slikt middel, og ho kan ikkje gjere det."), "nn")
        self.assertEqual(guess_language("De skal ikke bruke et slikt middel, og hun kan ikke gjøre det."), "nb")
        self.assertEqual(guess_language(""), "nb")


class ArchiveTests(unittest.TestCase):
    def test_iter_archive_documents(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "a.tar.bz2")
            with tarfile.open(path, "w:bz2") as tar:
                for name, data in [("nl/a.xml", b"<x/>"), ("sf/b.xml", b"<y/>"), ("del/c.xml", b"<z/>"), ("nl/readme.txt", b"hi")]:
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    tar.addfile(info, io.BytesIO(data))
            got = list(iter_archive_documents(path))
        self.assertEqual(got, [("nl/a.xml", b"<x/>"), ("sf/b.xml", b"<y/>")])


if __name__ == "__main__":
    unittest.main()
