import json
import unittest
from pathlib import Path

from rag.language import detect_language

QUESTIONS = Path(__file__).resolve().parent.parent / "testsets" / "questions.jsonl"


class LanguageTests(unittest.TestCase):
    def test_all_labelled_questions(self):
        wrong = []
        with open(QUESTIONS, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    q = json.loads(line)
                    if detect_language(q["question"]) != q["language"]:
                        wrong.append((q["id"], q["language"], q["question"]))
        self.assertEqual(wrong, [])

    def test_hand_cases(self):
        cases = [
            ("Arbeidstakeren har rett til permisjon, og arbeidsgiveren kan ikke nekte det.", "nb"),
            ("Arbeidsgiveren skal sørge for at verneombudet får opplæring.", "nb"),
            ("Arbeidstakaren har rett til permisjon, og arbeidsgivaren kan ikkje nekte det.", "nn"),
            ("Arbeidsgjevaren skal sjå til at verneombodet får opplæring, og dei tilsette skal vere med.", "nn"),
            ("The employer must give notice of at least one month.", "en"),
            ("Employees are entitled to leave.", "en"),
            ("", "nb"),
        ]
        for text, expected in cases:
            self.assertEqual(detect_language(text), expected, text)


if __name__ == "__main__":
    unittest.main()
