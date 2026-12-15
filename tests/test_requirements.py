import copy
import json
import unittest
from pathlib import Path

from rag import requirements as rq

FIX = Path(__file__).parent / "fixtures" / "requirements"
KEYS = [("T/§1", "(1)"), ("T/§1", "(2)"), ("T/§2", "(1)")]


class RequirementTests(unittest.TestCase):
    def setUp(self):
        self.reqs = rq.load_requirements(FIX / "hms.json")
        with open(FIX / "chunks.json", encoding="utf-8") as f:
            self.chunks = json.load(f)

    def errors(self, reqs=None):
        return rq.validate_requirements(self.reqs if reqs is None else reqs, self.chunks, keys=KEYS)

    def mutated(self, index, **changes):
        reqs = copy.deepcopy(self.reqs)
        reqs[index].update(changes)
        return reqs

    def test_fixture_is_valid(self):
        self.assertEqual(len(self.reqs), 3)
        self.assertEqual(self.errors(), [])

    def test_real_key_list_is_the_default(self):
        errors = rq.validate_requirements(self.reqs, self.chunks)
        self.assertTrue(any("not in the agreed" in e for e in errors))
        self.assertTrue(any("is missing" in e for e in errors))

    def test_unknown_chunk(self):
        self.assertTrue(any("unknown chunk id" in e for e in self.errors(self.mutated(0, chunk_id="X/§9"))))

    def test_law_text_must_be_in_chunk(self):
        errors = self.errors(self.mutated(0, law_text=["Noe helt annet."]))
        self.assertTrue(any("not found in the chunk" in e for e in errors))

    def test_law_text_must_be_list(self):
        self.assertTrue(any("law_text" in e for e in self.errors(self.mutated(0, law_text="Arbeidsgiver skal ha rutiner."))))

    def test_several_excerpts_allowed(self):
        reqs = self.mutated(0, law_text=["Arbeidsgiver skal", "ha rutiner."])
        self.assertEqual(self.errors(reqs), [])

    def test_url_mismatch(self):
        self.assertTrue(any("url" in e for e in self.errors(self.mutated(0, url="https://other.test"))))

    def test_duplicate_id(self):
        self.assertTrue(any("duplicate id" in e for e in self.errors(self.mutated(1, id="t-01"))))

    def test_missing_key_and_extra_key(self):
        self.assertTrue(any("is missing" in e for e in self.errors(self.reqs[:2])))
        self.assertTrue(any("not in the agreed" in e for e in self.errors(self.mutated(0, point="(9)"))))

    def test_wrong_order(self):
        reqs = [self.reqs[1], self.reqs[0], self.reqs[2]]
        self.assertTrue(any("order" in e for e in self.errors(reqs)))

    def test_missing_field_and_evidence_size(self):
        reqs = copy.deepcopy(self.reqs)
        del reqs[0]["citation"]
        self.assertTrue(any("missing field 'citation'" in e for e in self.errors(reqs)))
        self.assertTrue(any("evidence" in e for e in self.errors(self.mutated(0, evidence=["bare en"]))))

    def test_bad_applies_when(self):
        for rule in ({"min_employees": 0, "note": "x"}, {"special_danger": "ja", "note": "x"},
                     {"min_employees": 5}, {"foo": 1, "note": "x"}, "alltid"):
            self.assertTrue(any("applies_when" in e for e in self.errors(self.mutated(0, applies_when=rule))), rule)

    def test_applies(self):
        always, utvalg, danger = self.reqs
        self.assertTrue(rq.applies(always, {"employees": 1}))
        self.assertFalse(rq.applies(utvalg, {"employees": 29}))
        self.assertTrue(rq.applies(utvalg, {"employees": 30}))
        self.assertFalse(rq.applies(danger, {"employees": 50, "special_danger": False}))
        self.assertTrue(rq.applies(danger, {"employees": 50, "special_danger": True}))

    def test_special_danger_defaults_to_true(self):
        self.assertTrue(rq.applies(self.reqs[2], {"employees": 3}))

    def test_company_flags(self):
        cams = {"applies_when": {"uses_cameras": True, "note": "Bare med kamera."}}
        self.assertFalse(rq.applies(cams, {"employees": 10, "uses_cameras": False}))
        self.assertTrue(rq.applies(cams, {"employees": 10, "uses_cameras": True}))
        self.assertTrue(rq.applies(cams, {"employees": 10}))  # a missing flag counts as true
        self.assertEqual(rq._rule_errors(cams["applies_when"]), [])
        self.assertTrue(rq._rule_errors({"third_country": "ja", "note": "x"}))


if __name__ == "__main__":
    unittest.main()
