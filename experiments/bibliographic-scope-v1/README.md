# Bibliographic date scope and citation replay

A title can name a work, an edition or a particular holding. A year can
describe its preface, blocks, impression or first publication. This replay
reads a frozen catalog of seven witness statements; it does not infer dates.

| Witness | What the source supports | Locator |
| --- | --- | --- |
| J1 | The NDL Jinling fascicle records a 1590 preface. | [Fascicle catalog](https://ndlsearch.ndl.go.jp/books/R100000039-I1287082), detailed publication field |
| K1, K2 | The 157-42 catalog records 1672; its exhibit identifies that year with the blocks. | [Catalog](https://ndlsearch.ndl.go.jp/books/R100000002-I000007558017) and [NDL exhibit](https://www.ndl.go.jp/nature/11), section 2 item ⑥ |
| K3 | NDL describes 157-42 as a later impression of those blocks, explicitly undated. | [NDL exhibit](https://www.ndl.go.jp/nature/11), section 2 item ⑥ |
| N1, N2 | The nominating China Academy of Chinese Medical Sciences Library dates the nominated Jinling edition and the first publication to 1593. | [Nomination hosted by UNESCO](https://media.unesco.org/sites/default/files/webform/mow001/china_materia_medica.pdf#page=7), pp. 1–2 and §4.3 |
| J2 | NDL's exhibit dates first publication to 1596. | [NDL English exhibit](https://www.ndl.go.jp/en/nature/11), section 1 |

K1/K2 are not independent institutional corroboration; neither are N1/N2.
The UNESCO host does not adjudicate the nominator's statement. The two
accounts disagree about first publication; this fixture does not resolve it.
Only original fact summaries and pointers are stored, not scans or copied text.
See the [NDL Search site policy](https://ndlsearch.ndl.go.jp/en/help/sitepolicy).

Design reference: Wikimedia's [Wikibase DataModel primer](https://www.mediawiki.org/wiki/Wikibase/DataModel/Primer)
separates qualifiers (scope of a statement) from references (its provenance).
The [PHP implementation](https://doc.wikimedia.org/Wikibase/master/php/lib_packages_wikibase_data-model_README.html)
is [GPL-2.0-or-later](https://github.com/wmde/WikibaseDataModel/blob/master/composer.json).
This small Python implementation uses neither the code nor the service.
Unlike the existing semver example, the bindings here are holding and date role.

```sh
python -I -B experiments/bibliographic-scope-v1/replay.py
python -B -m unittest discover -s tests -p 'test_bibliographic_scope.py'
```

Both arms get the same candidate rows and omissions. The scoped arm additionally
uses a prior inventory of evidence IDs, grouped by title/holding/date role;
gold outcomes are loaded only for exact scoring. The simple baseline returns
the first numeric same-title statement. We count a hit only if decision,
year set and required citation IDs all match. Scoped policy: **10/10** in
both orders; title-only: **1/10** forward, **0/10** reverse. The result is
a diagnostic of these 10 authored controls, not retrieval or model accuracy.
No model calls and no default behavior change.

The case pairs separate unspecified intent, explicit source-unknown dates,
no matching witness in the catalog, incomplete retrieval, and real source
disagreement. Dropping J2 alone turns a two-source conflict into incomplete,
not a supported 1593 answer. Inventory trust is an assumption; the catalog
cannot prove the absence of sources outside it or detect altered contents
under a reused witness ID.
