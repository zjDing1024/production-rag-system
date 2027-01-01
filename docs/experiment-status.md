# Local experiment status Agent tool chain

The deterministic status orchestrator reads real files using a narrowly scoped tool
interface, assembles a structured receipt and delivers it through the existing
local SQLite outbox/receiver. Independent scoring compares the stored answer to
frozen gold and validates the observed receipt, tool-path sequence and input
fingerprints. No model, external delivery, or user experiment files are involved.

Design references (no imported implementation): [MLflow Tracking](https://mlflow.org/docs/latest/ml/tracking/)
separates runs, parameters/metrics and artifacts; [MLflow license](https://github.com/mlflow/mlflow/blob/master/LICENSE.txt)
Apache-2.0. [Snakemake output summaries](https://snakemake.readthedocs.io/en/stable/executing/cli.html)
distinguish missing/outdated outputs; [Snakemake license](https://github.com/snakemake/snakemake/blob/main/LICENSE.md)
MIT. The generation pointer uses the idea of checking a version before/after a
read, not a copied algorithm or a transactional filesystem.

## Run

```sh
python -I -S -B examples/review_experiment_status.py
PYTHONPATH=src python -B -m unittest discover -s tests -p test_experiment_status.py -v
```

The fixture creates temporary invented generation directories and databases.
Gold SHA-256: cd206b65ad9a4bdac04022eb1400b3e53dc91b2b5c3f8a1de831285666f89c2c.
Gold was authored before execution; this is a locked deterministic replay, not a
blind benchmark. The worker never receives the gold.

* Active pointer (monotonic epoch, immutable generation ID) -> manifest (run, total) ->
  bounded progress (up to 100 ordered samples) -> evaluation -> publisher-declared
  latest evaluated pointer's manifest/evaluation (if present) -> active pointer again.
* 14 read calls maximum, 8192 bytes per read (plus one byte for overflow detection).
  Fixed names and generation validation, reject aliases/symlinks and out-of-scope
  IDs. No file writes in the reader. Trace records relative path, byte count and
  SHA-256 or missing/error.
* Training ETA is a rounded-up range from the last two positive interval rates
  (not a confidence interval), requires three samples, freshness <=5 minutes,
  monotonic timestamps/counts, no resets. Completion isn't evaluation.
* Final gate must match run and generation, completed count, explicit pass/fail
  and report time not earlier than the completed active progress sample. Historical
  evaluation is a publisher-designated artifact verified against its manifest,
  not a search over all runs. It is not mislabeled active.
* If pointer changes, reread at most once; on continued instability, report
  unknown. Matching epochs assume generations are immutable and never reused.

## Observed acceptance

11 correct receipts: running (invented 24/60, training-only ETA 6–12 min), stale,
reset, insufficient, complete/no report, wrong run report, explicit current
pass, explicit current fail, missing source, actual pointer switch (old result
historical, new run active), continued switch including label returning with new
epoch. Stable reads use five calls; missing source four; transition cases twelve.
All static inputs were byte-identical across calls; in transition tests the
fixture owner (not worker) replaces the pointer, and remaining inputs are unchanged.
Three negative controls rejected: false final pass, truncated trace, missing
delivery; one absent observer unscored. Receipt keys and sender/receiver effect
state validated via the shared evaluator.

## Limits

Trusted workspace and fixture owner, not adversarial sandbox or TOCTOU protection.
No locking or atomic multi-file transaction; claims are as of the last verified
pointer and rely on immutable published generations. Missing or invalid input
withholds current claims, not inferred failure. Historical reports are only
as authoritative as their stated fixture gate. Trace checks demonstrate integrity
and fixture-sequence agreement, not resistance to a malicious worker forging
a trace. No arbitrary log parsing, actual model training, measured forecast
accuracy, real user task state or personal proficiency is claimed.
