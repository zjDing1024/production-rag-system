# Review a public paper from table to local receipt

Run `python -B examples/review_paper_delivery.py`. The reviewed question is:
what MAE did Lin et al. report for ECG+PPG RQI-PCA on BIDMC?

Source: Lin et al., PLOS ONE, published June 17, 2025,
[article DOI 10.1371/journal.pone.0325307](https://doi.org/10.1371/journal.pone.0325307),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). In the 16-page
publisher PDF, [Table 2](https://doi.org/10.1371/journal.pone.0325307.t002)
is on PDF page 11: use the BIDMC row for RQI-PCA, not the CapnoBase row.
Its MAE is **3.29 breaths/min** and RMSE is 6.44.
[Table 1](https://doi.org/10.1371/journal.pone.0325307.t001), PDF page 10,
also has MAE 3.29, but for EFM on CapnoBase; its RMSE is 6.56. Check the
column headings: Table 1 puts RMSE first; Table 2 puts MAE first.

| Local review scenario | Agent decision | Queue rows | Receiver writes |
| --- | --- | ---: | ---: |
| Correct reviewed fact, both rows present | Cite Table 2 and return catalog revision 1 | 1 | 1 |
| Correct scope and number, Table 1 locator substituted | `citation_locator_mismatch` | 0 | 0 |
| Only true EFM/CapnoBase row available | `no_matching_scope` | 0 | 0 |

The existing WAL reader binds cohort, method, signals, metric, publication
edition and reviewed table locator before release. A local outbox then stages
the actual Agent response and delivers it to a synthetic recipient in a
separate SQLite file. A second request to deliver the confirmed result makes
no additional attempt. The verifier compares the actual stored response
and the source URL on the queued and received body. The receiver receipt is
not a citation check and doesn't prove anybody read the result.

**What still needs review:** a human must transcribe and verify the PDF row,
metric and unit, and configure the expected table independently of the row.
The example doesn't parse arbitrary PDFs, infer whether a passage entails a
claim, retrieve a free-text question, rerun the paper's analysis, or use a
network receiver. Revision 1 is the local catalog snapshot, not a document
edition or a receipt number. Only two manually reviewed facts and original
summaries are included, not paper pages or patient data.

[Docling](https://github.com/docling-project/docling)
([MIT](https://github.com/docling-project/docling/blob/main/LICENSE)) is a
design reference: its [document model](https://docling-project.github.io/docling/reference/docling_document/)
separates table cell offsets from page provenance. This example uses neither
Docling code nor automatic PDF extraction.
