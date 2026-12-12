"""Guess whether a text is Bokmål ("nb"), nynorsk ("nn") or English ("en").

Standard library only: counts words from small marker lists. Used to pick the
language line in the answer prompt and to check the language of an answer.
"""

import re

EN_WORDS = frozenset(
    "the of and is are was were what which who whom when where why how does do did can could "
    "must should shall will would may might an to in on with from as be been being "
    "have has had not no my your their his her its our we they you he she it this that these those "
    "there any all about into than then or if but employee employer employees employers worker "
    "workers law act am work works working entitled get got need".split()
)
NN_WORDS = frozenset(
    "ikkje kva kven kor korleis eg frå berre vere dei ein eit mykje ho også sjølv kvar kvifor "
    "nokon noko nokre eller utan etter vil må skal kan har får gjeld gjer "
    "tilsette arbeidsgivar arbeidsgjevar arbeidstakar arbeidstakaren arbeidsgivaren arbeidsgjevaren "
    "verneombod verneombodet arbeidstida arbeidsmiljølova lova oppseiing oppseiinga ho "
    "mora fødselen sluttar utbetalast gjennomsnittsberekast alminnelege skuleplikta "
    "krevje setje pålegge følgje meiner manglar innehalde rettar fristar plikter plikta "
    "eigen eigne andre andra sjukepleiarar fagforeininga ledige timar veka ungdom "
    "sine sin si både då dersom mellom fordi slik slike ulike kvart kvar".split()
)
# EN_WORDS leaves out words that are also Norwegian (for, at, by, a)
# words that are the same in both written standards are left out of both lists
NB_WORDS = frozenset(
    "ikke hva hvem hvor hvordan jeg fra bare være de en et mye hun også selv hvilken hvorfor "
    "når noen noe noen eller uten etter vil må skal kan har får gjelder gjør arbeidsgiver "
    "arbeidstaker arbeidstakeren arbeidsgiveren verneombud verneombudet arbeidstiden "
    "arbeidsmiljøloven loven oppsigelse oppsigelsen sine sin si både da dersom mellom fordi "
    "slik slike ulike hver krever sette pålegge følge mener mangler inneholde rettigheter "
    "frister plikt plikter ansatte ledige timer uken ungdom".split()
)
# distinct spellings only: drop words that appear in both lists
_BOTH = NN_WORDS & NB_WORDS
NN_ONLY = NN_WORDS - _BOTH
NB_ONLY = NB_WORDS - _BOTH

_WORD = re.compile(r"[a-zæøåA-ZÆØÅ]+")
# word endings that are typical nynorsk (-ast passive, -leg/-lege adjectives, -ane/-ar plurals are too weak)
_NN_ENDING = re.compile(r"(ast|leg|lege|ingar|ande)$")


def detect_language(text):
    words = [w.lower() for w in _WORD.findall(text)]
    en = sum(w in EN_WORDS for w in words)
    nn = sum(w in NN_ONLY for w in words)
    nb = sum(w in NB_ONLY for w in words)
    nn += sum(1 for w in words if w not in NB_ONLY and len(w) > 5 and _NN_ENDING.search(w))
    if en > nn + nb and en >= 2:
        return "en"
    if nn > nb:
        return "nn"
    return "nb"
