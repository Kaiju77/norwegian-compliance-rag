# Vision

## What it is

A compliance assistant that answers questions about Norwegian laws and regulations, built as a retrieval-augmented (RAG) system. You ask in Bokmål, Nynorsk or English ("Hvor lenge kan en ansatt jobbe overtid per uke?"). It finds the relevant paragraphs in the law and answers with exact citations (law, chapter, §, paragraph). When the sources do not cover the question, it says so instead of guessing.

It sets itself apart from generic "chat with your documents" tools in four ways:

1. **Norwegian first**: handles Bokmål, Nynorsk and English, and uses retrieval tuned for Norwegian.
2. **Built for trust**: every claim has a citation, and it says so when the sources don't cover a question.
3. **Data stays in Norway or the EU**: it can run on Norwegian or EU hosting with open models.
4. **Measured**: a Norwegian question-and-answer test set, with scores published for each change.

## Who it is for

- First, people who handle compliance, HR and safety (HMS) at large Norwegian companies, and anyone else who needs a quick, sourced answer about Norwegian regulation.
- Second, Kai's CV: a project that technical interviewers and Norwegian employers recognise as serious work.

## Decided

- 2026-12-06: The product is a RAG system aimed at large Norwegian companies, and it should also work as a strong CV piece.
- 2026-12-06: The first version is a compliance assistant over public Norwegian laws and regulations. It starts with Lovdata's free data and needs no company data. A company's own documents may come later.

## Still open

- Which language model generates the answers: a hosted API (costs money, sends text abroad unless EU-hosted) or an open model run locally or in Norway/EU. To be asked before the answering step is built.
- Which laws to include in the first version (suggestion: arbeidsmiljøloven, internkontrollforskriften, other HMS rules, then Finanstilsynet circulars).
- Whether it will ever be put on the internet as a public demo (needs Kai's yes).
- Interface: web page, Teams/Slack bot, or both.
