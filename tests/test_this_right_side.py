"""THIS on the right side of an assignment: an error cell in MD, never the value before the assignment.

Measured on MD with tools/freeze_probe.py and tools/this_cells.py (variants tr-*, 2026-12-23, synthetic scope-demo cube,
docs/this-right-side.md). Before the fix the converter read THIS as the previous value and reported nothing.
"""
import pytest

from test_utility_scope import DBL, PART, Q, S, SEVEN, STORE, STORES, convert, item, scope

import mdx_map

DM, CM = "[Measures].[Dbl]", "[Measures].CurrentMember"
REASON = "the right side names THIS"


@pytest.mark.parametrize("script, measure", [
    (scope("THIS", Q), "Quantity"),                                        # tr-this
    (scope("THIS * 2", Q), "Quantity"),                                    # tr-this-twice
    (scope("(THIS) * 2", Q), "Quantity"),
    (scope("this + 1", Q), "Quantity"),
    (scope("IIF(IsEmpty(THIS), 1, 2)", Q), "Quantity"),
    (scope("CoalesceEmpty(THIS, 3)", Q), "Quantity"),
    (scope("(THIS, [Store].[Store].[All]) * 2", Q), "Quantity"),
    (scope(f"Sum({STORES}, THIS)", Q), "Quantity"),
    (scope("THIS.Value * 2", Q), "Quantity"),
    (scope(f"({S}, THIS)", Q), "Quantity"),
    (scope("THIS * 1.1", Q, STORE), "Quantity"),                           # tr-this-store
    (scope("THIS * 2", Q, STORES), "Quantity"),
    (scope("THIS * 2", Q, "[Store].[Region].&[1]"), "Quantity"),
    (scope("THIS * 2", Q, "[Version].[Version].&[1]"), "Quantity"),
    (scope("THIS * 2", f"{{{Q}, {S}}}"), "Sales Amount"),
    (SEVEN + scope("THIS * 2", Q), "Quantity"),                            # tr-seven-this-twice
    (PART + scope("THIS * 2", Q, STORE), "Quantity"),
    (SEVEN + scope("THIS * 2", Q) + PART, "Quantity"),                     # ue-reader-twice
])
def test_this_on_the_right_side_is_refused(script, measure):
    _, steps, reasons = convert(script)
    assert measure not in steps and REASON in reasons


@pytest.mark.parametrize("subcube", [(DM,), (DM, STORE)])
def test_this_on_a_calculated_measure_is_refused(subcube):
    _, steps, reasons = convert(DBL + scope("THIS * 2", *subcube), calc=["Dbl"])
    assert "Dbl" not in steps and REASON in reasons


def test_the_reason_claims_errors_in_the_totals_for_a_stored_measure_only():
    """tr-this-store: also the region and the total. tr-calc-this-store: store 1 only, the total keeps the formula."""
    _, _, reasons = convert(DBL + scope("THIS * 2", DM, STORE), calc=["Dbl"])
    assert "an error in those cells (" in reasons and "for a stored measure also in every total above them" in reasons


def test_the_right_side_is_found_in_every_form_of_an_assignment():
    for text in ("THIS = THIS * 2", f"({Q}, {STORE}) = this", f"IF {Q} = 1 THEN THIS = THIS + 1 END IF"):
        assert mdx_map.assigns_this(text), text
    for text in ("THIS = 7", f"IF {Q} = 1 THEN THIS = 7 END IF", "THIS = 'THIS'", "FREEZE(THIS)", f"SCOPE({Q})"):
        assert not mdx_map.assigns_this(text), text


def test_a_measure_that_reads_the_refused_one_is_refused():
    _, steps, reasons = convert(scope("THIS * 2", Q) + scope(Q, S))        # tr-read-this
    assert not steps and "reads [Quantity], which is not converted" in reasons


def test_this_on_a_utility_member_refuses_the_group():
    items, _, reasons = convert(item(2, "THIS * 2", Q))                    # us-this-alone
    assert items is None and REASON in reasons


@pytest.mark.parametrize("value", [CM, Q])
@pytest.mark.parametrize("subcube, script", [((), ""), ((STORE,), ""), ((), SEVEN)])
def test_the_measure_itself_is_the_value_before_the_assignment(value, subcube, script):
    _, steps, _ = convert(script + scope(f"{value} * 2", Q, *subcube))     # tr-current*, tr-own*, tr-seven-*
    assert ("[Quantity Step 1]" if script else "[Quantity Base]") in steps["Quantity"]["steps"][-1]["dax"]


def test_the_word_in_a_string_or_a_name_is_not_the_keyword():
    _, steps, _ = convert(scope(f"IIF([Store].[Store].CurrentMember.Name = 'THIS', 1, {S})", Q))
    assert '"THIS"' in steps["Quantity"]["steps"][-1]["dax"]
    for text in ("[Measures].[This]", "([Store].[Store].&[THIS], 1)", '"THIS"', "Measures.This", "1 /* THIS */",
                 "[Measures].[Thisness] + ThisYear", "[It's].[a] + 'x THIS'"):
        assert not mdx_map.names_this(text), text
    for text in ("THIS", "this*2", "(THIS)", "'a' + THIS", "[a]*THIS", "THIS.Value"):
        assert mdx_map.names_this(text), text
