# The draft can be rendered and still must not publish

Run the same read-only SQLite WAL adapter with a reviewed, numeric Table 1 fixture:

```sh
python -B experiments/sqlite-paper-transfer-v1/replay.py --case late_recovery
python -B experiments/sqlite-paper-transfer-v1/replay.py --case late_churn
python -B experiments/sqlite-paper-transfer-v1/replay.py --check
```

The original ten MuSiQue/SQLite receipts remain byte-for-byte unchanged.
Here the fixture plugs a reviewed numeric row decoder and fixed source map
into the same pagination, scope, provenance and last-head checks. This is
a transfer test, not blind evaluation, model inference or general PDF parsing.

## Source check

Lewis et al., Table 1, PDF p. 6: RAG-Sequence standard TriviaQA reports
56.1 EM in [arXiv v1](https://arxiv.org/pdf/2005.11401v1#page=6)
and 56.8 in both [arXiv v4](https://arxiv.org/pdf/2005.11401v4#page=6)
and [NeurIPS proceedings](https://proceedings.neurips.cc/paper/2020/file/6b493230205f780e1bc26945df7481e5-Paper.pdf#page=6).
TriviaQA-Wiki is 68.0 in all three. EM values use typed integer tenths of a
percentage point. Work, model, table, split, metric, edition, and locator are
bound separately. These are transcribed table values, not rerun benchmarks;
the reason for the paper revision was not established. The reviewed fixture
transcribes four cells and does not bundle PDF content or upstream code.

[Hugging Face Transformers RAG docs](https://github.com/huggingface/transformers/blob/main/docs/source/en/model_doc/rag.md)
describe retrieval-conditioned generation and the Sequence/Token variants
([Apache-2.0](https://github.com/huggingface/transformers/blob/main/LICENSE)).
This project uses neither that implementation nor its pretrained weights.
[SQLite](https://sqlite.org/isolation.html) (public domain) supplies the actual
database behavior for the synthetic writer schedule.

## Acceptance

The ten fixed runs produce **four releases and six stops**. Stable proceedings,
Wiki, v1 and successful late recovery release. Wrong split, missing split,
missing proceedings, relabeled v4, removal after render, and repeated writes
stop. In the late cases, a real independent writer commits after the citation
has been rendered, but before the last head read. The receipt independently
records before and after heads. A stale render is not an external publication.
On recovery the second attempt restarts at page one and publishes only
revision 2. A second late write consumes the retry budget; zero releases.
Latest is as of the final check, not atomic at delivery.

[Raw replay output](report.json) includes exact reasons, released citations,
page observations, writer commits, and render counts. No model calls.
