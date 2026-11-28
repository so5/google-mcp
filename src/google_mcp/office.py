"""Docs, Sheets and Slides operations."""
import json

from . import policy
from .errors import ToolError
from .ids import extract_id


def _truncate(app, text: str) -> str:
    limit = app.config.max_read_chars
    if len(text) > limit:
        return text[:limit] + f"\n... (truncated: {len(text)} chars in total, showing {limit})"
    return text


def _replies(result: dict) -> str:
    return _json_short(result.get("replies", []))


def _json_short(value, limit=20_000) -> str:
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + "...(truncated)"


# --- Docs ---------------------------------------------------------------------

def _para_text(para: dict) -> str:
    return "".join(e.get("textRun", {}).get("content", "") for e in para.get("elements", [])).rstrip("\n")


def docs_text(doc: dict, with_indexes: bool = False) -> str:
    lines = []

    def walk(content):
        for el in content:
            if "paragraph" in el:
                p = el["paragraph"]
                text = _para_text(p)
                style = p.get("paragraphStyle", {}).get("namedStyleType", "")
                if style.startswith("HEADING_"):
                    text = "#" * int(style[-1]) + " " + text
                elif style == "TITLE":
                    text = "# " + text
                if "bullet" in p:
                    text = "- " + text
                if with_indexes:
                    text = f"[{el.get('startIndex', 0)}-{el.get('endIndex', 0)}] {text}"
                lines.append(text)
            elif "table" in el:
                for row in el["table"].get("tableRows", []):
                    cells = []
                    for cell in row.get("tableCells", []):
                        cells.append(" ".join(_para_text(c["paragraph"]) for c in cell.get("content", [])
                                              if "paragraph" in c))
                    lines.append("| " + " | ".join(cells) + " |")

    walk(doc.get("body", {}).get("content", []))
    return "\n".join(lines)


def docs_read(app, document_id: str, with_indexes: bool = False) -> str:
    doc = app.services.get("docs").documents().get(documentId=extract_id(document_id)).execute()
    return _truncate(app, docs_text(doc, with_indexes))


def docs_replace_text(app, document_id: str, find: str, replace: str, match_case: bool = True) -> str:
    if not find:
        raise ToolError("find must not be empty")
    res = app.services.get("docs", write=True).documents().batchUpdate(
        documentId=extract_id(document_id),
        body={"requests": [{"replaceAllText": {"containsText": {"text": find, "matchCase": match_case},
                                               "replaceText": replace}}]}).execute()
    n = res.get("replies", [{}])[0].get("replaceAllText", {}).get("occurrencesChanged", 0)
    return f"replaced {n} occurrence(s)"


def docs_batch_update(app, document_id: str, requests: list) -> str:
    policy.check_batch("docs", requests, app.config.batch_max_requests)
    res = app.services.get("docs", write=True).documents().batchUpdate(
        documentId=extract_id(document_id), body={"requests": requests}).execute()
    return f"applied {len(requests)} request(s). replies: {_replies(res)}"


# --- Sheets -------------------------------------------------------------------

def sheets_info(app, spreadsheet_id: str) -> str:
    res = app.services.get("sheets").spreadsheets().get(
        spreadsheetId=extract_id(spreadsheet_id),
        fields="properties.title, sheets.properties(sheetId, title, index, gridProperties)").execute()
    return json.dumps(res, ensure_ascii=False, indent=2)


def sheets_read(app, spreadsheet_id: str, range: str) -> str:
    res = app.services.get("sheets").spreadsheets().values().get(
        spreadsheetId=extract_id(spreadsheet_id), range=range).execute()
    return _truncate(app, json.dumps(res.get("values", []), ensure_ascii=False))


def _check_input_option(option: str) -> None:
    if option not in ("RAW", "USER_ENTERED"):
        raise ToolError("value_input_option must be RAW or USER_ENTERED")


def _check_values(values) -> None:
    if not isinstance(values, list) or not all(isinstance(r, list) for r in values):
        raise ToolError("values must be a list of rows (a list of lists)")
    policy.check_cell_values(values)


def sheets_write(app, spreadsheet_id: str, range: str, values: list, value_input_option: str = "RAW") -> str:
    _check_input_option(value_input_option)
    _check_values(values)
    res = app.services.get("sheets", write=True).spreadsheets().values().update(
        spreadsheetId=extract_id(spreadsheet_id), range=range, valueInputOption=value_input_option,
        body={"values": values}).execute()
    return f"updated {res.get('updatedCells', 0)} cell(s) in {res.get('updatedRange', range)}"


def sheets_append(app, spreadsheet_id: str, range: str, values: list, value_input_option: str = "RAW") -> str:
    _check_input_option(value_input_option)
    _check_values(values)
    res = app.services.get("sheets", write=True).spreadsheets().values().append(
        spreadsheetId=extract_id(spreadsheet_id), range=range, valueInputOption=value_input_option,
        insertDataOption="INSERT_ROWS", body={"values": values}).execute()
    return f"appended to {res.get('updates', {}).get('updatedRange', range)}"


def sheets_batch_update(app, spreadsheet_id: str, requests: list) -> str:
    policy.check_batch("sheets", requests, app.config.batch_max_requests)
    res = app.services.get("sheets", write=True).spreadsheets().batchUpdate(
        spreadsheetId=extract_id(spreadsheet_id), body={"requests": requests}).execute()
    return f"applied {len(requests)} request(s). replies: {_replies(res)}"


# --- Slides -------------------------------------------------------------------

def _shape_text(el: dict) -> str:
    runs = el.get("shape", {}).get("text", {}).get("textElements", [])
    return "".join(r.get("textRun", {}).get("content", "") for r in runs).strip()


def slides_text(pres: dict) -> str:
    out = []
    for i, slide in enumerate(pres.get("slides", []), 1):
        out.append(f"--- slide {i} (objectId: {slide['objectId']})")
        for el in slide.get("pageElements", []):
            kind = next((k for k in ("shape", "table", "image", "line", "sheetsChart", "video") if k in el), "?")
            text = _shape_text(el) if kind == "shape" else ""
            out.append(f"  [{el['objectId']}] {kind}" + (f": {text}" if text else ""))
    return "\n".join(out)


def slides_read(app, presentation_id: str) -> str:
    pres = app.services.get("slides").presentations().get(presentationId=extract_id(presentation_id)).execute()
    return _truncate(app, slides_text(pres))


def slides_replace_text(app, presentation_id: str, find: str, replace: str, match_case: bool = True) -> str:
    if not find:
        raise ToolError("find must not be empty")
    res = app.services.get("slides", write=True).presentations().batchUpdate(
        presentationId=extract_id(presentation_id),
        body={"requests": [{"replaceAllText": {"containsText": {"text": find, "matchCase": match_case},
                                               "replaceText": replace}}]}).execute()
    n = res.get("replies", [{}])[0].get("replaceAllText", {}).get("occurrencesChanged", 0)
    return f"replaced {n} occurrence(s)"


def slides_batch_update(app, presentation_id: str, requests: list) -> str:
    pid = extract_id(presentation_id)

    def page_ids() -> set:
        pres = app.services.get("slides").presentations().get(
            presentationId=pid, fields="slides.objectId, layouts.objectId, masters.objectId").execute()
        return {p["objectId"] for k in ("slides", "layouts", "masters") for p in pres.get(k, [])}

    policy.check_batch("slides", requests, app.config.batch_max_requests, page_ids)
    res = app.services.get("slides", write=True).presentations().batchUpdate(
        presentationId=pid, body={"requests": requests}).execute()
    return f"applied {len(requests)} request(s). replies: {_replies(res)}"
