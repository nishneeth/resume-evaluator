from ..tools.pdf_layout import parse_pdf


def ingest(state):
    try:
        parsed = parse_pdf(state["c_data"])
    except Exception as e:  # corrupt / non-PDF upload
        from ..tools.pdf_layout import ParsedResume, Finding
        parsed = ParsedResume(raw_text="", visible_text="", findings=[Finding("unreadable", str(e)[:200], 0, "low")])
    return {"c_parsed": parsed}
