# THIS on the right side of an assignment (measured 2026-12-23)

`SCOPE([Measures].[Quantity]); THIS = THIS * 2; END SCOPE;` deploys and processes on MD, but every cell that evaluates the
right side is an error: **"The THIS statement cannot be used in an expression."** It is not the value before the
assignment. For a stored measure every total above those cells is an error too; a calculated measure is not aggregated, so
its totals keep their value. A client shows `#Error`; a data reader (and `tools/freeze_probe.py`) shows an empty cell, which is why it was
first noted as "empty". The converter read `THIS` as the previous value and reported nothing. It refuses it now.

The value before the assignment is `[Measures].CurrentMember` or the measure itself. Both convert and are equal.

Measured with `tools/freeze_probe.py` (variants `tr-*`, 18 rows each: total, regions, stores, products, years, version
Actual) and `tools/this_cells.py` (value, empty or error per cell). Raw output:
[measurements/this-right-side-2026-12-23.txt](measurements/this-right-side-2026-12-23.txt). `Q` is Quantity (total
40 716), `S` Sales Amount, `[Dbl]` the calculated measure `Q * 2`. "Before" is the converter at 0cec609, grand total.

## Refused

| variant | script | MD | converter before |
|---|---|---|---|
| `tr-this` | `Q = THIS` | error in every cell | 40 716 |
| `tr-this-twice`, `-paren` | `Q = THIS * 2`, `(THIS) * 2` | error in every cell | 81 432 |
| `tr-this-plus`, `-plus-other` | `Q = THIS + 1`, `THIS + S` | error in every cell | 40 717, 674 826 |
| `tr-this-coalesce`, `-iif-value` | `CoalesceEmpty(THIS, 3)`, `IIF(THIS > 10, 1, 2)` | error in every cell | 40 716, 1 |
| `tr-this-tuple`, `-measure-tuple`, `-sum`, `-value` | `(THIS, Store.[All]) * 2`, `(S, THIS)`, `Sum(<stores>, THIS)`, `THIS.Value * 2` | error in every cell | 40 716 (already refused) |
| `tr-this-store` | `Q, store 1 = THIS * 1.1` | error in store 1, its region and the total; other stores keep their value | 41 439.5 |
| `tr-this-region`, `-stores`, `-version` | one region, every store, version Actual `= THIS * 2` | error in the assigned cells and every total above them | 55 350, 81 432, 81 432 |
| `tr-seven-this`, `-seven-this-twice`, `tr-one-scope` | `Q = 7`, then `THIS` or `THIS * 2` | error in every cell | 7, 14, 14 |
| `tr-part-this` | `Q, store 1 = 5`, then `THIS * 2` there | error in store 1 and above | 33 491 |
| `tr-this-two-measures` | `{Q, S} = THIS * 2` | error in both measures | 81 432 / 1 268 220 |
| `tr-read-this` | `Q = THIS * 2`; `S = Q` | error in both measures | 81 432 in both |
| `tr-calc-this`, `-this-only` | `[Dbl] = THIS * 2`, `= THIS` | error in every cell of `[Dbl]` | 162 864, 81 432 |
| `tr-calc-this-store` | `[Dbl], store 1 = THIS * 1.1` | error in store 1 only | 15 917 in store 1 |
| `tr-calc-source-this` | `Q = THIS * 2`, `[Dbl]` reads Q | error in both | 81 432 / 162 864 |
| `us-this-alone`, `us-own-this`, `ue-reader-twice` | on a utility member; before an assignment of one store | error in the cells `THIS * 2` writes | refused for another reason |

`tr-this-outside`, `tr-this-inner` and `tr-this-no-measure` (an assignment outside SCOPE, a tuple on the left, no measure)
are errors too and were refused before, for the shape of the statement.

The report row `SCOPE assignments` (or `utility dimension`) gives the reason. As with every refused assignment the stored
measure keeps its plain aggregation, a calculated measure that reads it is marked `review`, and an assignment that reads
it is refused. `gap_check.py` rejects the decision `reproduced` for such a statement: what the model should show instead
is a `question` for the owner, or an `accepted-difference`.

## Refused although MD shows a value

| variant | script | MD |
|---|---|---|
| `tr-this-iif` | `IIF(IsEmpty(THIS), 1, 2)` | 2: the error does not count as empty |
| `tr-this-iif-unused` | `IIF(1 = 1, 5, THIS)` | 5: the branch is never evaluated |
| `tr-this-then-seven`, `tr-store-this-then-five` | a later assignment overwrites all the cells | 7; 33 486 |

The converter was equal in these four before; in the first one only because no measured cell was empty. It does not try to
prove that `THIS` is never evaluated.

## Converted, equal in all 18 rows

| variant | script | total |
|---|---|---|
| `tr-current`, `tr-own` | `Q = [Measures].CurrentMember * 2`, `Q = Q * 2` | 81 432 |
| `tr-current-store`, `tr-own-store` | the same `* 1.1` on store 1 | 41 439.5 |
| `tr-seven-current`, `tr-seven-own` | after `Q = 7` | 14 |
| `tr-current-two-measures` | `{Q, S} = [Measures].CurrentMember * 2` | 81 432 / 1 268 220 |
| `tr-calc-current`, `tr-calc-own`, both also `-store` | the same on `[Dbl]` | 162 864; 81 432 with store 1 changed |
| `tr-this-string` | `IIF('THIS' = 'x', 1, 5)` | 5 |

The word in a string, in a bracketed name or in a comment is not the keyword. Before the fix it was replaced inside strings
and names too (`Name = 'THIS'` compared with `"[Measures].CurrentMember"`).

`THIS` in the formula of a calculated member (`tr-calc-formula-this`) is the same error in MD; the converter already left a
`BLANK()` placeholder there.

## Limits

- After the fix nothing was measured again on the engines: the refusals are tested in `tests/test_this_right_side.py`, and
  every other probe variant gives the same result as before (`tr-this-string` with the string kept as it is).
- One MD version (the SQL Server 2025 engine), measures with aggregate Sum and one calculated measure.
- `[Measures].CurrentMember` on a member of a utility dimension stays refused (it reads the member it assigns). That shape
  was not measured by itself.
