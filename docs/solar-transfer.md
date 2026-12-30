# Locked cross-document comparison replay

Two previously unused publisher tables, manually reviewed before execution:
* Huang, Zhang and Jiang (2023), [Table 8](https://doi.org/10.1371/journal.pone.0284604.t008), printed page 23, U.S. hourly solar robustness test: CEEMDAN-TCN vs CEEMDAN-ESN MAE 692.875 vs 872.435; RMSE 1160.891 vs 1121.479. The pair reverses ranking depending on metric; neither claim identifies the best among all rows.
* Siddiqa et al. (2025), [Table 5](https://doi.org/10.1371/journal.pone.0331516.t005), printed page 12: SolarTrans Plant 2 vs Plant 1 MAE 0.1544 vs 0.0782. The displayed difference is 0.0762. These tables do not specify a physical measurement unit for these scores; no kW conversion is established by the selected evidence.

Both articles use Creative Commons Attribution 4.0; manually transcribed numerical facts and locator metadata only, no full tables, PDF, training data or code copied. [τ-bench](https://github.com/sierra-research/tau-bench) (MIT), [paper](https://arxiv.org/abs/2406.12045) motivates grading by observed database state instead of self-reported success; the local implementation is original.

Run: `python -I -S -B examples/review_solar_transfer.py`. The independent gold JSON was written before the first execution (SHA-256 a910a0df65cb377c4895a54c2599be8f557091b80a190f4ae581999ec9ae944b); the worker sees reviewed records and structured requests, not the gold file. Builder saw gold: locked replay, not blinded validation. The typed request is trusted, not free-text parsing. Scope includes table, printed page, row and metric. WAL reader observes a single complete revision using paginated rows; each operand uses existing bounded retrieval and source gate. Decimal arithmetic preserves recorded precision.

One fresh local terminal decision per run is persisted after the worker returns. Independent read-only observer checks the run and request binding, current terminal decision, sender state and receiver effect/receipt, and exact answer plus both respective cells. A refusal must have the expected reason and unchanged empty release/effect storage; missing terminal evidence cannot count. The decision journal and outbox are not atomic across files; this is trusted sequential replay, not hostile isolation or a crash-safe terminal protocol.

| case | outcome |
|---|---|
| Huang MAE comparison | correct delivery, TCN lower, difference -179.560 |
| Huang RMSE comparison | correct delivery, ESN lower, difference 39.412 |
| Siddiqa gap | correct delivery, Plant 1 lower, difference 0.0762 |
| unspecified metric | correct refusal |
| unsupported kW | correct refusal |
| no-op on refusal | failed control |
| missing receiver observer | unscored |

Four regression tests additionally cover the locked replay, copied prior refusal, missing operand and synthetic paired value drift preserving the difference. No model calls or external delivery; no claim of general PDF extraction, real-world forecasting, automatic unit recovery or benchmark score.
