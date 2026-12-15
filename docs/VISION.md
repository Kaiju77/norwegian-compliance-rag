# Vision

## What it is

A RAG engine for Norwegian companies whose quality can be shown, not just claimed. It uses public Norwegian laws and regulations as its demo data.

**Showpiece, the gap check:** you give it a company's own procedures, for example an HMS handbook. It lists which legal requirements (for example in internkontrollforskriften and arbeidsmiljøloven) those procedures cover, partly cover or miss, with a citation on both sides: the § in the law and the passage in the handbook. Today this is done by hand or by consultants. We found no dedicated tool for it (searched 2026-12-06).

**Also:** a compliance assistant that answers questions about Norwegian laws and regulations, built as a retrieval-augmented (RAG) system. You ask in Bokmål, Nynorsk or English ("Hvor lenge kan en ansatt jobbe overtid per uke?"). It finds the relevant paragraphs in the law and answers with exact citations (law, chapter, §, paragraph). When the sources do not cover the question, it says so instead of guessing.

It sets itself apart from generic "chat with your documents" tools in four ways:

1. **Norwegian first**: handles Bokmål, Nynorsk and English, and uses retrieval tuned for Norwegian.
2. **Built for trust**: every claim has a citation, and it says so when the sources don't cover a question.
3. **Data stays in Norway or the EU**: it can run on Norwegian or EU hosting with open models.
4. **Measured**: a Norwegian question-and-answer test set, with scores published for each change.

## Who it is for

- First, people who handle compliance, HR and safety (HMS) at large Norwegian companies, and the consultancies who help them (such as Sopra Steria). They need to know where their own procedures fall short of the law.
- Second, Kai's CV: a project that technical interviewers and Norwegian employers recognise as serious work.

## Decided

- 2026-12-06: The product is a RAG system aimed at large Norwegian companies, and it should also work as a strong CV piece.
- 2026-12-06: The first version is a compliance assistant over public Norwegian laws and regulations. It starts with Lovdata's free data and needs no company data. A company's own documents may come later.
- 2026-12-06: Framing changed after checking the market. Plain legal Q&A over Norwegian law is already sold by Harvey, Legora and Saga (all via Rettsdata) and by Karnov (buying Juridika). AI tender tools exist too (Mercell). Kai's rule: attempt a gap that hasn't been done well, if we are capable. So the product is a provable-quality RAG engine with the **gap check** as its showpiece, and Q&A with citations as the base it is built on. Its demo company documents are made-up (synthetic) HMS handbooks with known gaps, clearly labelled as invented.

- 2026-12-11: The first test questions and the gap check cover internkontrollforskriften and arbeidsmiljøloven only. Search still runs over all of Lovdata's laws and regulations.

- 2026-12-11: Embeddings run locally on open models, free: the `sentence-transformers` library with NbAiLab nb-sbert-base and BAAI bge-m3, compared against keyword search (BM25).

- 2026-12-12: The answers and gap judgments come from an open model run locally through Ollama, on Kai's PC (Intel Arc B580 GPU, 12 GB), free. Use the best model the machine can handle. The model stays swappable, so a paid API run can be added later as a comparison.

- 2026-12-12: Law search favours the core laws (arbeidsmiljøloven and internkontrollforskriften) over sector regulations that say similar things, so the general rule is found first. Other laws are still searched and can still be cited.

- 2026-12-12: The web interface (PLAN item 6) runs locally and takes handbooks as Word (.docx) and text (.md, .txt) files. No PDF for now (it would need a new package).
- 2026-12-13: Public demo and write-up for the CV (PLAN item 7). The demo is a static page: gap reports and answers are worked out in advance on Kai's PC and published as plain files. No running model, no uploads, no cost. The whole repo goes public on Kai's GitHub, with the page on GitHub Pages; downloaded law data stays out of git.
- 2026-12-13: Answers cite only the core laws (arbeidsmiljøloven, internkontrollforskriften) when the model cites one of them; other laws it cites are shown under "Se også" and are not counted as citations. The README says that every test-set reference is a core law, so part of the precision gain is built in.
- 2026-12-14: Every company can upload its own rule documents as well as its handbooks: a licensed ISO standard (27001, 45003, 30201 and so on), a tariff agreement (tariffavtale), its own extra staff rules. The handbook is checked against those as well as the law, with the same citations on both sides. Uploaded rule documents stay on the company's machine and never go into the repo or the public demo. We test with made-up stand-in documents (an ISO-like standard and a tariff agreement) that we write ourselves. Raised by Kai's friend (IT services): ISO 27001, GDPR, tariff agreements, "feed it extra rules".
- 2026-12-14: When a rule document is uploaded, the model extracts its requirements and the user reviews and corrects that list (edit, delete, add) before the check runs. A wrong or missing requirement would silently spoil the report. (Kai: "whatever you recommend".)
- 2026-12-14: Uploads may be PDF as well as Word and text, read with the `pypdf` package (pure Python, free). This replaces the 2026-12-12 "no PDF for now" for both handbooks and rule documents.
- 2026-12-14: Of the HR/GDPR/drafting proposal, GDPR for employee data comes next (Kai: "whichever you prefer, GDPR maybe? But lets not start right away"). HR law and drafting wait. Not started: design waits for Kai to say go.
- 2026-12-15: The core-law rule (2026-12-12, 2026-12-13) is per framework: HMS keeps arbeidsmiljøloven and internkontrollforskriften; personvern has personopplysningsloven with the GDPR, arbeidsmiljøloven kap. 9 and the camera and e-mail regulations. The question tab favours both sets, so each kind of question finds its own law first. (Claude recommended it; Kai: "Yes, per framework … if that is recommended. I'm not sure yet". Easy to undo: it is one setting in `rag/answer.py`, and the HMS scores must stay the same.)

## Still open
- Interface: web page, Teams/Slack bot, or both.
