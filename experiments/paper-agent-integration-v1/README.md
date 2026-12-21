# Edition-bound document Agent

This integrates the earlier [paper edition audit](../paper-edition-v1/README.md)
into the existing bounded `DocumentAgent.answer` flow, rather than just scoring
a candidate JSON after generation. The new opt-in CLI is:

```sh
PYTHONPATH=src python -m rag_foundation.paper_document_agent musique-tacl-panel
PYTHONPATH=src python -m rag_foundation.paper_document_agent musique-unspecified-panel
python -B experiments/paper-agent-integration-v1/replay.py --check
PYTHONPATH=src python -m unittest discover -s tests -p test_paper_document_agent.py
```

The trusted request map pins a document edition and exact upstream artifact
locator, independently of the catalog record. The existing scope preflight
runs before BM25; the packed reviewed summary span is checked before the base
Agent returns an internal candidate receipt. The adapter checks the owner and
candidate locators before rendering, then checks the rendered locator against
the same expected URL before returning the released answer. The existing Agent
source bytes remain unchanged because archived experiments hash-lock that file. Local summary character offsets
and summary hash do not identify PDF bytes or a span within the PDF itself.
The fixed ambiguous request stops before retrieval. This is not a free-text
intent classifier.

Eight authored cases reuse the three reviewed Figure 1 facts: three explicit
edition requests answer, while missing edition (same value in v3), wrong PDF
page, relabeled artifact, ambiguity, and corrupted render stop. The fixed
oracle checks value, locator and retrieval/ranking/render call counts; the
report is a real trace from the Agent. No live model or network calls. Existing
default intent set and receipts are unchanged. One-citation only; not a
general PDF extractor, semantic verifier, or authenticated artifact archive.

Sources: [Trivedi et al., MuSiQue](https://aclanthology.org/2022.tacl-1.31/),
[arXiv v1](https://arxiv.org/pdf/2108.00573v1#page=1),
[arXiv v3](https://arxiv.org/pdf/2108.00573v3#page=1),
[version of record PDF](https://aclanthology.org/2022.tacl-1.31.pdf#page=2).
[Author project](https://github.com/StonyBrookNLP/musique) ([CC BY 4.0](https://github.com/StonyBrookNLP/musique/blob/main/LICENSE)).
Crossref's [REST metadata format](https://github.com/Crossref/rest-api-doc/blob/master/api_format.md)
distinguishes work relations and content-version metadata; the
[documentation license](https://github.com/CrossRef/rest-api-doc/blob/master/LICENSE)
is CC BY 4.0. Related works are not interchangeable page locators. These
projects informed the design only; no upstream code, figures, benchmark
examples or PDF pages were copied, and no Crossref endpoint was invoked.
