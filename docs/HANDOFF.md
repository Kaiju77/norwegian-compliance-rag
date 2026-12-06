# Handoff

## Where things stand

- 2026-12-06: The project is set up and contains no code yet. Kai has decided the product is a provable-quality RAG engine over public Norwegian laws, with a gap check as its showpiece. The gap check compares a company's HMS procedures against the law. Plain legal Q&A is already crowded (see VISION.md "Decided").

## Next

- PLAN item 1: load the Lovdata data and split it into citable paragraph pieces. It is designed and ready for the builder.

## Known loose ends

- The Lovdata download URLs and file format in PLAN item 1 are from memory, so check them against the live API list first.
- The choice of language model is still open and must be asked before item 4.

## Practical notes

- Windows, Python 3.12, standard library only for now.
- Raw data goes in `data/raw/`, which is git-ignored.
