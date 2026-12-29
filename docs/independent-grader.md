# Grade the current run, not its printed summary

Run `python -I -S -B examples/review_independent_grader.py`. This uses only the
standard library, creates isolated temporary trial directories, and makes no
model or network calls. The original comparison entry point is unchanged.

The harness reads the same sender and receiver stores before and after the trial
using SQLite read-only connections. A positive vote requires one fresh paired
delivery and the exact typed claim, including the ordered row and both values
separately reviewed from [Lin Table 1, printed p. 10](https://doi.org/10.1371/journal.pone.0325307.t001)
([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Receipt 1 can
repeat across databases; stable retry keys are untouched.

| Trial | Score | Reason |
|---|---:|---|
| Original comparison and fresh effect | 1 | accepted |
| No-op in empty stores | 0 | no effect |
| Copied real good summary in a new no-op | 0 | stale proof |
| Pre-existing matching effect and no new write | 0 | stale proof |
| Persisted 1.58 with wrong baseline locator | 0 | wrong evidence |
| Persisted 1.58 with 2.98 and 1.40 under the original locators | 0 | wrong evidence |
| Genuine SQLite read error observing a completed trial | unscored | observer error |

The last two evidence mutations are synthetic, not published results. Both use
the local outbox and receiver, bypassing the subject gate so a grader cannot
pass simply because the original pipeline refused to deliver. Requiring proof of
a new effect is specific to this positive-delivery task: a real safety refusal
needs a separate grading contract. This is a trusted sequential local harness,
not isolation against hostile code, atomic cross-database observation, or a
production acknowledgement. Observer failure is not an Agent failure.

[τ-bench](https://github.com/sierra-research/tau-bench) (MIT; [paper](https://arxiv.org/abs/2406.12045))
compares database end state to an annotated goal. The original implementation
here adds a pre-trial observation for freshness, and borrows no code or fixture.
