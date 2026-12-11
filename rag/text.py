"""Tokenizing and light Norwegian stemming for keyword search."""

import re

# Section references such as 10-6 stay one token; other tokens are runs of
# letters and digits (so æøå are kept).
_TOKEN = re.compile(r"\d+(?:-\d+)+|[^\W_]+")

STOPWORDS = frozenset("""
og i jeg det at en et den til er som på de med han av ikke ikkje der så var meg seg men ett har om vi min mitt ha hadde hun nå over da ved fra du ut sin dem oss opp man kan hans hvor eller hva skal selv sjøl her alle vil bli ble blei blitt kunne inn når være kom noen noe ville dere som deres kun ja etter ned skulle denne for deg si sine sitt mot å meget hvis hvem
the of and to in is that for it as with be on by are or an this at from not which
""".split())

# Longest first, so "arbeidstakerne" loses "ene" rather than "e".
_SUFFIXES = ("ene", "ane", "er", "en", "et", "a", "e")
MIN_STEM = 4


def stem(token):
    """Strip up to two common Norwegian suffix, keeping at least MIN_STEM letters."""
    if not token.isalpha():
        return token
    for _ in range(2):  # twice, so "arbeidstakere" and "arbeidstaker" meet
        for suffix in _SUFFIXES:
            if token.endswith(suffix) and len(token) - len(suffix) >= MIN_STEM:
                token = token[: -len(suffix)]
                break
        else:
            break
    return token


def tokenize(text):
    """Lowercase, split, drop stopwords, stem."""
    out = []
    for tok in _TOKEN.findall(text.lower()):
        if tok in STOPWORDS:
            continue
        out.append(stem(tok))
    return out
