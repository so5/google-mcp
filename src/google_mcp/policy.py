"""Allowlist checks for the *_batch_update tools (docs/design.md).

Only request types on the allowlist pass; anything else (including types Google adds later) is refused.
Pure functions, no network.
"""
import re

from .errors import ToolError

DOCS_ALLOWED = frozenset("""
insertText replaceAllText deleteContentRange updateTextStyle updateParagraphStyle createParagraphBullets
deleteParagraphBullets insertTable insertTableRow insertTableColumn deleteTableRow deleteTableColumn
mergeTableCells unmergeTableCells updateTableCellStyle updateTableRowStyle updateTableColumnProperties
pinTableHeaderRows insertPageBreak insertSectionBreak updateSectionStyle updateDocumentStyle createHeader
createFooter deleteHeader deleteFooter createFootnote createNamedRange deleteNamedRange
replaceNamedRangeContent addDocumentTab updateDocumentTabProperties
""".split())

SHEETS_ALLOWED = frozenset("""
updateCells repeatCell appendCells appendDimension insertDimension insertRange deleteDimension deleteRange
updateDimensionProperties moveDimension autoResizeDimensions mergeCells unmergeCells updateBorders
setDataValidation addConditionalFormatRule updateConditionalFormatRule deleteConditionalFormatRule
addNamedRange updateNamedRange deleteNamedRange addSheet updateSheetProperties duplicateSheet addChart
updateChartSpec updateEmbeddedObjectPosition updateEmbeddedObjectBorder deleteEmbeddedObject
updateSpreadsheetProperties sortRange findReplace copyPaste cutPaste pasteData textToColumns
trimWhitespace deleteDuplicates addBanding updateBanding deleteBanding setBasicFilter clearBasicFilter
addFilterView updateFilterView deleteFilterView addSlicer updateSlicerSpec addDimensionGroup
updateDimensionGroup deleteDimensionGroup
""".split())

SLIDES_ALLOWED = frozenset("""
createSlide updateSlidesPosition duplicateObject createShape createTable createLine createSheetsChart
replaceAllShapesWithSheetsChart refreshSheetsChart insertText deleteText replaceAllText updateTextStyle
updateParagraphStyle createParagraphBullets deleteParagraphBullets updateShapeProperties
updateLineProperties updateLineCategory rerouteLine updatePageProperties updateSlideProperties
updatePageElementTransform updatePageElementAltText updatePageElementsZOrder groupObjects ungroupObjects
insertTableRows insertTableColumns deleteTableRow deleteTableColumn mergeTableCells unmergeTableCells
updateTableCellProperties updateTableBorderProperties updateTableColumnProperties
updateTableRowProperties deleteObject
""".split())

# Refused on purpose (reason shown to the agent); everything not allowed is refused anyway.
REFUSED_REASONS = {
    "deleteTab": "deleting a tab is not allowed",
    "deleteSheet": "deleting a sheet is not allowed",
    "insertInlineImage": "images are not supported (Google would fetch an external URL)",
    "replaceImage": "images are not supported (Google would fetch an external URL)",
    "createImage": "images are not supported (Google would fetch an external URL)",
    "replaceAllShapesWithImage": "images are not supported (Google would fetch an external URL)",
    "updateImageProperties": "images are not supported",
    "createVideo": "videos are not supported",
    "updateVideoProperties": "videos are not supported",
    "deletePositionedObject": "not supported (images are out of scope)",
    "addProtectedRange": "protected ranges cannot be changed",
    "updateProtectedRange": "protected ranges cannot be changed",
    "deleteProtectedRange": "protected ranges cannot be changed",
}

ALLOWED = {"docs": DOCS_ALLOWED, "sheets": SHEETS_ALLOWED, "slides": SLIDES_ALLOWED}

_FETCHING_FUNCTION_RE = re.compile(r"\b(IMAGE|IMPORTDATA|IMPORTXML|IMPORTHTML|IMPORTFEED|IMPORTRANGE)\s*\(", re.I)


def find_fetching_formula(value) -> "str | None":
    """First function name in any string anywhere inside value that makes Sheets fetch an external URL."""
    if isinstance(value, str):
        for m in _FETCHING_FUNCTION_RE.finditer(value):
            if "=" in value[:m.start()]:        # a formula starts with "=", so prose like "an image (photo)" passes
                return m.group(1).upper()
        return None
    if isinstance(value, dict):
        for v in value.values():
            found = find_fetching_formula(v)
            if found:
                return found
    elif isinstance(value, list):
        for v in value:
            found = find_fetching_formula(v)
            if found:
                return found
    return None


def check_batch(service: str, requests, max_requests: int, page_ids=None) -> None:
    """Raise ToolError unless every request passes. `page_ids` (slides): callable returning the set of
    page (slide/layout/master) object IDs; it is called only when a deleteObject is present."""
    allowed = ALLOWED[service]
    if not isinstance(requests, list) or not requests:
        raise ToolError("requests must be a non-empty list of batchUpdate requests")
    if len(requests) > max_requests:
        raise ToolError(f"too many requests ({len(requests)}); the limit is {max_requests} per call")
    problems = []
    pages = None
    for i, req in enumerate(requests):
        if not isinstance(req, dict) or len(req) != 1:
            problems.append(f"requests[{i}]: must be an object with exactly one request type as its key")
            continue
        (kind, body), = req.items()
        if kind not in allowed:
            problems.append(f"requests[{i}]: {kind} is not allowed"
                            + (f" ({REFUSED_REASONS[kind]})" if kind in REFUSED_REASONS else ""))
            continue
        if service == "sheets":
            fn = find_fetching_formula(body)
            if fn:
                problems.append(f"requests[{i}]: {kind} contains {fn}(...), which makes Google fetch an external "
                                "URL; not allowed")
        if service == "slides" and kind == "deleteObject":
            if pages is None:
                pages = page_ids() if page_ids else set()
            oid = body.get("objectId") if isinstance(body, dict) else None
            if not oid or oid in pages:
                problems.append(f"requests[{i}]: deleteObject on a slide/page (or without an objectId) is not "
                                "allowed; only page elements (shapes, tables, ...) can be deleted")
    if problems:
        raise ToolError("batchUpdate refused:\n" + "\n".join(problems)
                        + f"\nAllowed request types: {', '.join(sorted(allowed))}")


def check_cell_values(values) -> None:
    """For sheets_write / sheets_append (2-D list of values)."""
    fn = find_fetching_formula(values)
    if fn:
        raise ToolError(f"values contain {fn}(...), which makes Google fetch an external URL; not allowed")
