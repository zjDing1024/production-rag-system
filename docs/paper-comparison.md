# Release a comparison backed by two reviewed cells

Run `python -I -S -B examples/review_paper_comparison.py`. No model, download,
third-party package, original subject data or real recipient is used.

**Question:** By how much was the reported CapnoBase respiratory-rate MAE for
RQI-PCA using ECG+PPG lower than that for RQI-PCA using PPG alone?

Source: Lin et al. (2025), PLOS ONE, [Table 1](https://doi.org/10.1371/journal.pone.0325307.t001),
printed PDF page 10, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Two manually reviewed MAE cells give 2.97 (PPG only, No.4-6) and 1.39
(ECG+PPG, No.1-6) breaths/min. Their displayed difference is **1.58 breaths/min**,
not a confidence interval or an independent reproduction of the study.

The catalog reads all cells under one pinned WAL revision. Each operand runs
through the scoped document reviewer separately. The joint gate checks the
ordered row roles, metric and output unit, verifies both typed values and
locators, and subtracts integer hundredths without floating-point conversion.
The SQLite Agent rechecks the head before returning a release. The simulated
recipient persists the exact released answer and both source cells once.

| Input | Outcome |
|---|---|
| Correct MAE pair | 1 queue entry, 1 simulated effect, 1 receipt |
| ECG-only baseline (1.60; same table, column and unit) | Wrong baseline; no release |
| RMSE column (6.18 vs. 3.70; same rows and physical unit) | Wrong metric; no release |
| Percent output | Wrong unit; no release |
| Missing or duplicate operand | Insufficient or ambiguous evidence; no release |
| WAL writer removes candidate after comparison | Retry sees revision 2; no release |

The release rejects incompatible requested scopes even if their cells are real.
It trusts operator-reviewed values; it does not discover arbitrary claims,
parse PDFs, prove the catalog contents correct, or make the final head check
atomic with delivery.

Design references, not dependencies or copied code: [Docling TableCell](https://docling-project.github.io/docling/reference/docling_document/#docling_core.types.doc.document.TableCell)
([MIT](https://github.com/docling-project/docling/blob/main/LICENSE)) separates
cell offsets from page provenance. [Pint's tutorial](https://pint.readthedocs.io/en/stable/getting/tutorial.html)
([BSD-3-Clause](https://pypi.org/project/Pint/)) illustrates rejecting
dimensionally incompatible operations. This example uses a fixed unit contract,
not a general conversion engine.
