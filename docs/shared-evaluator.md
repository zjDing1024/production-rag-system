# Reusing the local independent evaluator

The former Lin and Solar graders independently reimplemented fresh-effect validation.
Both now call `rag_foundation.independent_evaluator`, with case-owned answer and evidence
contracts. The previous two public reviewer commands and result formats remain unchanged.

- [Inspect AI](https://github.com/UKGovernmentBEIS/inspect_ai) (UK AI Security Institute, MIT)
  separates task execution, independently specified targets and
  [scoring policy](https://inspect.aisi.org.uk/scoring-policy.html) /
  [custom scorers](https://inspect.aisi.org.uk/custom-scorers.html).
  Our original lightweight evaluator borrows this separation conceptually;
  it does not install or integrate Inspect AI.
- [τ-bench](https://github.com/sierra-research/tau-bench) (MIT) similarly encourages
  checking actual state rather than a worker's claimed completion.

The shared logic reads two SQLite stores in read-only mode, distinguishes observer
error from incorrect output, requires initially empty stores for fresh delivery,
checks one sender release/attempt and corresponding recipient receipt/effect,
and verifies the expected stream/revision-derived key. The contract specifies the
expected revision, sender attempt count, answer and ordered evidence predicate.
An optional terminal contract also binds the current run and serialized request
to one newly observed terminal row and checks status, publication and attempts.
The independent terminal-attempt count is not the sender-attempt count.

Lin's legacy delivery-only contract checks the fixed stream/revision, exact
breaths/min answer, two ordered roles, DOI/page/row/column and integer hundredths;
no new terminal journal is implied. Solar requires its existing unique run,
serialized request, revision 1, one terminal attempt, zero model calls, ordered
source/page/row/metric/value and reported score unit. Correct refusal requires the
expected reason and a fresh terminal row with no publication, no release and
unchanged empty stores. Missing/read-failed journal is unscored; a no-op is failed.
Both gold contracts remain separate from the worker.

Run:

```sh
python -I -S -B examples/review_independent_grader.py
python -I -S -B examples/review_solar_transfer.py
PYTHONPATH=src python -B -m unittest discover -s tests -p test_shared_evaluator.py -v
```

The existing seven Lin cases and seven Solar cases are unchanged in observed
outcome. Five additional actual-store tests reject correct Lin content from the
wrong stream or wrong unit, a Solar refusal with a recipient effect, and a
delivery with an invalid sender attempt count or missing receipt. A missing
journal after an actual refusal is unscored and not recreated. No model calls.

**Boundary:** trusted sequential replay, not a hostile isolation layer; the
caller provides a trusted prior snapshot and correct case contract. The Lin
stream is fixed, not a unique per-run journal identity. The sender projection is
a join over release/outbox and assumes the trusted schema/transactions; it is
not a general corruption audit (for example, orphan rows can be invisible).
Independent reads across files are not atomic and do not prove real-network
delivery or exactly-once effects. The two reviewed-paper contracts are locked,
not blinded model benchmarks.
