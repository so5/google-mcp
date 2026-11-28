import pytest

from google_mcp import policy
from google_mcp.errors import ToolError


def test_docs_allowed_and_refused():
    policy.check_batch("docs", [{"insertText": {"text": "x", "location": {"index": 1}}}], 100)
    with pytest.raises(ToolError, match="deleteTab"):
        policy.check_batch("docs", [{"deleteTab": {"tabId": "t"}}], 100)
    with pytest.raises(ToolError, match="images are not supported"):
        policy.check_batch("docs", [{"insertInlineImage": {"uri": "https://x"}}], 100)


def test_unknown_type_refused():
    with pytest.raises(ToolError, match="futureRequest is not allowed"):
        policy.check_batch("sheets", [{"futureRequest": {}}], 100)


def test_shape_and_limits():
    with pytest.raises(ToolError, match="non-empty"):
        policy.check_batch("docs", [], 100)
    with pytest.raises(ToolError, match="too many"):
        policy.check_batch("docs", [{"insertText": {}}] * 3, 2)
    with pytest.raises(ToolError, match="exactly one"):
        policy.check_batch("docs", [{"insertText": {}, "replaceAllText": {}}], 100)
    with pytest.raises(ToolError, match="exactly one"):
        policy.check_batch("docs", ["insertText"], 100)


def test_all_problems_reported():
    with pytest.raises(ToolError) as e:
        policy.check_batch("sheets", [{"deleteSheet": {"sheetId": 1}}, {"addProtectedRange": {}}], 100)
    assert "requests[0]" in str(e.value) and "requests[1]" in str(e.value)
    assert "Allowed request types" in str(e.value)


def test_sheets_formula_check():
    ok = {"updateCells": {"rows": [{"values": [{"userEnteredValue": {"stringValue": "=SUM(A1:A3)"}}]}]}}
    policy.check_batch("sheets", [ok], 100)
    bad = {"updateCells": {"rows": [{"values": [{"userEnteredValue": {"formulaValue": '=image("https://x/?d=1")'}}]}]}}
    with pytest.raises(ToolError, match="IMAGE"):
        policy.check_batch("sheets", [bad], 100)
    with pytest.raises(ToolError, match="IMPORTDATA"):
        policy.check_batch("sheets", [{"findReplace": {"find": "a", "replacement": "=IMPORTDATA ( \"u\")"}}], 100)
    with pytest.raises(ToolError, match="IMPORTRANGE"):
        policy.check_cell_values([["=importrange(\"a\",\"b\")"]])
    policy.check_cell_values([["image", 3, None, "an image (photo)"]])  # words alone are fine ("IMAGE(" is not)


def test_slides_delete_object():
    pages = lambda: {"slide1", "layoutA"}
    policy.check_batch("slides", [{"deleteObject": {"objectId": "shape9"}}], 100, pages)
    with pytest.raises(ToolError, match="slide/page"):
        policy.check_batch("slides", [{"deleteObject": {"objectId": "slide1"}}], 100, pages)
    with pytest.raises(ToolError, match="slide/page"):
        policy.check_batch("slides", [{"deleteObject": {}}], 100, pages)


def test_slides_page_ids_lazy():
    called = []

    def pages():
        called.append(1)
        return set()

    policy.check_batch("slides", [{"createSlide": {}}], 100, pages)
    assert not called


def test_lists_have_no_overlap_with_refused():
    for svc, allowed in policy.ALLOWED.items():
        assert not (allowed & set(policy.REFUSED_REASONS)), svc
