# Validation summary

Run of 2026-11-12: each original cube on a local SSAS Multidimensional engine, the converted model on a local Tabular
engine, same SQL data. `md2tab/compare.py` compares every converted measure with every related attribute.

| Status | Adventure Works Enterprise | Adventure Works Standard | Packt Sales | WideWorldImporters |
|---|---|---|---|---|
| pass | 3463 | 3326 | 1664 | 815 |
| fail | 0 | 0 | 0 | 0 |
| unverified | 35 | 31 | 14 | 0 |
| known-gap | 241 | 159 | 173 | 54 |
| grain | 12 | 11 | 2 | 0 |
| skipped | 11 | 11 | 12 | 7 |

- `known-gap`: explained by an item of the conversion report. `unverified`: the measure is touched by a SCOPE that
  was not converted. `grain`: members with the same caption are merged by name in Tabular. `skipped`: attribute with
  more than 400 members.
- `pass` includes cells that are empty on both sides.
- WideWorldImporters, extra check of the KPIs that read the current date: 12 same, 8 different (`[Date]` Purchase and
  Transaction KPIs, where MD returns empty and the converted model returns a value). The report marks them `review`.
- Packt Sales and WideWorldImporters are not included in this repository; Adventure Works is, with the committed
  [example](../examples/adventure-works/README.md).
