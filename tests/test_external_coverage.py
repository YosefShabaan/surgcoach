"""Synthetic rows only."""
import pytest

from surgcoach.data.external_coverage import FREEZE_FIELDS, ExternalRow, coverage, freeze_gaps


def row(op="x1", second=0, media="verified", action="Clipping", history=True, **kw):
    return ExternalRow(op, second, media, action, history, **kw)


def test_every_row_has_one_status_and_empty_operations_stay_visible():
    report = coverage([row(), row(second=1, history=False), row("x2", media="unchecked"),
                       row("x3", media="failed", action=None), row("x3", 1, action=None), row("x4", action="Cutting")])
    assert report["status"] == {"eligible": 3, "media_failed": 1, "media_unchecked": 1, "no_listed_action": 1}
    assert sum(report["status"].values()) == report["rows"] == 6
    assert (report["operations"], report["operations_without_eligible_rows"]) == (4, 2)
    assert report["eligible_with_complete_history"] == 2
    assert report["operations_by_action"] == {"Clipping": 1, "Cutting": 1}
    assert "x1" not in str(report) and "x1" not in repr(row())


@pytest.mark.parametrize("rows", [
    [row(split="train")], [row(split="val")], [row(media="ok")], [row(second=-1)], [row(second=True)],
    [row(), row(action="Cutting")]])
def test_invalid_input_is_rejected(rows):
    with pytest.raises(ValueError):
        coverage(rows)


def test_freeze_form():
    full = dict.fromkeys(FREEZE_FIELDS, "x") | {"checkpoint_selected_on": "val"}
    assert freeze_gaps(full) == []
    assert freeze_gaps({}) == list(FREEZE_FIELDS)
    assert freeze_gaps(full | {"class_list": []}) == ["class_list"]
    assert freeze_gaps(full | {"checkpoint_selected_on": "ood_test"}) == ["checkpoint_selected_on must be val"]
