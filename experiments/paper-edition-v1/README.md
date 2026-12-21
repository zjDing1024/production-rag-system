# Correct figure, wrong edition

MuSiQue Figure 1 depicts a connected chain on the left (three hops)
in [arXiv v1, PDF p. 1](https://arxiv.org/pdf/2108.00573v1#page=1),
but on the right (two hops) in [arXiv v3, PDF p. 1](https://arxiv.org/pdf/2108.00573v3#page=1)
and [TACL, PDF p. 2, printed p. 540](https://aclanthology.org/2022.tacl-1.31.pdf#page=2).
The latter pair share substantive figure content, not artifact identity.

The [author repository](https://github.com/StonyBrookNLP/musique) explains
connected single-hop composition and declares [CC BY 4.0](https://github.com/StonyBrookNLP/musique/blob/main/LICENSE).
The TACL article also marks CC BY 4.0. This original Python replay stores
paraphrased facts, not upstream code, questions, PDF pages or figures.

```sh
python -I -B experiments/paper-edition-v1/replay.py
python -B -m unittest discover -s tests -p 'test_paper_edition.py'
```

Both arms receive the same requests, candidates and evidence. The baseline
checks same-work figure identity and value support without binding the answer
to an edition or PDF page. The strict check binds both and distinguishes
missing editions, incorrect artifact IDs and incorrect page locators.
Unscoped side questions require clarification; the general purpose can be
answered using an identified edition. Gold is used only for scoring.

Exact decisions out of 10: baseline **5/10**, strict **10/10** in both
orders. Baseline falsely accepts wrong artifact, missing target, ambiguous
panel and wrong PDF page. It rejects an incomplete comparison for the
wrong reason. Authored cases, trusted metadata, no model calls or serving
changes. No claims about parsing PDFs or free-text retrieval.
