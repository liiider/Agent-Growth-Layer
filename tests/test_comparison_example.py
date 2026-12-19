from pathlib import Path

from examples.comparison_reviews import example


def test_shortage_at_the_receiving_role_and_a_later_exception_are_both_visible():
    result = example()
    assert result["simulation"] and result["training"] == 3 and result["assessed"] == 4
    assert result["roles"] == ["dispatch", "warehouse"]
    assert result["eligible_alone"] == [] and result["requested"] == 7
    assert result["matched"] == "left" and result["uncertain"] is None
    assert result["after_conflict"] == [] and result["conflicts"] == 1
    assert result["recheck"] == ["new-1"]
    manifest = Path("MANIFEST.in").read_text(encoding="utf8")
    assert "include examples/comparison_reviews.py" in manifest
