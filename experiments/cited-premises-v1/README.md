# Cited premise coverage (2026-12-16 MYT)

**Opt-in, offline. No serving defaults changed.** The [protocol](PROTOCOL.md)
separates a source being packed, cited, and sufficient for one reviewed premise.
This complements [Ragas Faithfulness](https://docs.ragas.io/en/v0.2.15/concepts/metrics/available_metrics/faithfulness/):
the pinned [implementation](https://github.com/vibrantlabsai/ragas/blob/v0.2.15/src/ragas/metrics/_faithfulness.py#L144-L202)
decomposes an answer into statements, checks them against the combined
retrieved context, and reports the fraction supported (empty decomposition:
NaN). That metric does not require that the linked passages support those
statements, or that omitted premises show up in the denominator. Ragas is
[Apache-2.0](https://github.com/vibrantlabsai/ragas/blob/v0.2.15/LICENSE).
No Ragas code or prompts were copied or installed.

Run from repository root (Python standard library only):
```sh
python -I -S -B experiments/cited-premises-v1/replay.py --check
PYTHONPATH=src python -B -m unittest discover -s tests -p test_cited_premises.py -v
```

### Results

All 12 [historical](../musique-schema-ab-v1/README.md) MuSiQue receipts reproduced
from the two hash-locked files. The paired inputs are three answerable and
three annotated-insufficient packets per arm (not 12 independent questions);
[MuSiQue Full](https://github.com/StonyBrookNLP/musique) data is CC BY 4.0.
No data/model download, new inference, or receipt rewriting.

| Metric | Legacy | Branched |
| --- | ---: | ---: |
| Positive full pack | 1/3 | 1/3 |
| Positive originally accepted | 1/3 | 2/3 |
| Positive covered by citations | 1/3 | 1/3 |
| Positive covered and no unreviewed extras | 0/3 | 0/3 |
| Positive covered and exact historical alias | 0/3 | 0/3 |
| Insufficient originally accepted | 2/3 | 3/3 |
| Those held back if fed the known benchmark label | 2/2 | 3/3 |

The positive packet 1445 cited both annotated paragraphs **and** three
unreviewed ones in both arms. Coverage is real relative to annotations, but
the exact alias still fails, so coverage cannot certify the answer. Packet
3183 had a structurally valid branched answer citing only distractors and is
classified as missing packed premises. The five negative blocks used the
known insufficiency label, **not** evidence inference or model abstention.
A packed ID not among the reviewed IDs is unreviewed, not automatically false.

All seven authored controls match the protocol: same-pack distractor,
missing pack, out-of-pack, duplicate and extra citations are distinguished;
complete and equivalent-source controls are retained. The verifier accepts
individually reviewed alternatives per premise. It is not a proof solver
and cannot reason about combinations of fragments required *within* a
premise, conflicts, unknown sources, or the truth of the final answer.
The caller must bind IDs to reviewed immutable sources; this pilot does not
make trusted annotations available to live queries. Full results:
[report.json](report.json). No claim of accuracy gains or production rollout.
