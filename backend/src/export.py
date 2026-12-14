"""Export a finished ranking as CSV or PDF (used by the API download endpoints)."""
from __future__ import annotations
import csv, io, os
from datetime import datetime
from xml.sax.saxutils import escape

CSV_COLUMNS = ["rank", "name", "filename", "github_username", "final_score", "resume_score", "github_score",
               "verification_score", "injection_penalty", "red_flag_count", "red_flags", "strengths", "gaps",
               "github_summary", "tie_break_note"]


def _num(x):
    return "" if x is None else round(float(x), 1)


def to_csv(ranking: list[dict]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_COLUMNS)
    for c in ranking:
        r, g = c.get("resume") or {}, c.get("github") or {}
        w.writerow([c["rank"], c["name"], c["filename"], c.get("github_username") or "", _num(c["final_score"]),
                    _num(c["resume_score"]), _num(c.get("github_score")), _num(c.get("verification_score")),
                    _num(c.get("injection_penalty", 0)), len(c["red_flags"]), " | ".join(c["red_flags"]),
                    " | ".join(r.get("strengths", [])), " | ".join(r.get("gaps", [])), g.get("summary", ""),
                    c.get("tie_break_note", "")])
    return buf.getvalue().encode("utf-8-sig")      # BOM so Excel opens non-ASCII names correctly


def _fonts() -> tuple[str, str]:
    """Use Arial (full Unicode coverage for dashes, arrows, accented names) when present, else built-in Helvetica."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    win = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    reg, bold = os.path.join(win, "arial.ttf"), os.path.join(win, "arialbd.ttf")
    if os.path.exists(reg) and os.path.exists(bold):
        try:
            pdfmetrics.registerFont(TTFont("Arial", reg))
            pdfmetrics.registerFont(TTFont("Arial-Bold", bold))
            pdfmetrics.registerFontFamily("Arial", normal="Arial", bold="Arial-Bold", italic="Arial", boldItalic="Arial-Bold")
            return "Arial", "Arial-Bold"
        except Exception:
            pass
    return "Helvetica", "Helvetica-Bold"


def to_pdf(ranking: list[dict], rubric: dict | None = None) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether

    font, bold = _fonts()
    st = {
        "h1": ParagraphStyle("h1", fontName=bold, fontSize=18, leading=22, spaceAfter=4),
        "h2": ParagraphStyle("h2", fontName=bold, fontSize=12.5, leading=16, spaceBefore=10, spaceAfter=3),
        "p": ParagraphStyle("p", fontName=font, fontSize=9, leading=12),
        "muted": ParagraphStyle("m", fontName=font, fontSize=8.5, leading=11, textColor=colors.HexColor("#555555")),
        "cell": ParagraphStyle("c", fontName=font, fontSize=8.5, leading=10.5),
        "cellb": ParagraphStyle("cb", fontName=bold, fontSize=8.5, leading=10.5),
        "flag": ParagraphStyle("f", fontName=font, fontSize=8.5, leading=11, textColor=colors.HexColor("#a11a1a"),
                               leftIndent=8),
    }
    P = lambda text, s="p": Paragraph(escape(str(text)), st[s])           # all candidate text is escaped
    L = lambda label, text: Paragraph(f"<b>{escape(label)}:</b> {escape(str(text))}", st["p"])
    items = lambda xs: "; ".join(x.strip().rstrip(".") for x in xs[:5])
    fmt = lambda x: "n/a" if x is None else f"{float(x):.0f}"
    pen = lambda c: f"−{c.get('injection_penalty', 0):.0f}" if c.get("injection_penalty") else "0"

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm, title="Candidate Ranking")
    story = [P("Candidate Ranking", "h1")]
    role = (rubric or {}).get("role")
    story.append(P(f"{'Role: ' + role + '  ·  ' if role else ''}{len(ranking)} candidates  ·  "
                   f"generated {datetime.now():%Y-%m-%d %H:%M}  ·  final = 0.45 resume + 0.35 GitHub + 0.20 verification "
                   f"− injection penalty", "muted"))
    story.append(Spacer(1, 8))

    head = ["#", "Candidate", "Final", "Resume", "GitHub", "Verif.", "Inj.", "Flags"]
    rows = [[P(h, "cellb") for h in head]]
    for c in ranking:
        rows.append([P(c["rank"], "cell"), Paragraph(f"<b>{escape(c['name'])}</b><br/>{escape(c['filename'])}", st["cell"]),
                     P(f"{c['final_score']:.1f}", "cellb"), P(fmt(c["resume_score"]), "cell"),
                     P(fmt(c.get("github_score")), "cell"), P(fmt(c.get("verification_score")), "cell"),
                     P(pen(c), "cell"), P(len(c["red_flags"]), "cell")])
    t = Table(rows, colWidths=[10 * mm, 110 * mm, 22 * mm, 22 * mm, 22 * mm, 22 * mm, 20 * mm, 18 * mm], repeatRows=1)
    style = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef0f4")),
             ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#d5d8de")),
             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    for i, c in enumerate(ranking, 1):
        if c.get("injection_penalty", 0) > 0:
            style.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#fdeeee")))
    t.setStyle(TableStyle(style))
    story.append(t)

    for c in ranking:
        r, g = c.get("resume") or {}, c.get("github") or {}
        block = [P(f"{c['rank']}. {c['name']}", "h2"),
                 P(f"Resume {fmt(c['resume_score'])}  |  GitHub {fmt(c.get('github_score'))}  |  Verification "
                   f"{fmt(c.get('verification_score'))}  |  Injection penalty {pen(c)}  "
                   f"=>  Final {c['final_score']:.1f}", "muted")]
        if r.get("strengths"):
            block.append(L("Strengths", items(r["strengths"])))
        if r.get("gaps"):
            block.append(L("Gaps", items(r["gaps"])))
        if g.get("summary"):
            block.append(L("GitHub", g["summary"]))
        if c.get("tie_break_note"):
            block.append(L("Tie-break", c["tie_break_note"]))
        story.append(KeepTogether(block))
        if c["red_flags"]:
            flags = [P("• " + f, "flag") for f in c["red_flags"]]
            story += [KeepTogether([P("Red flags", "cellb"), flags[0]])] + flags[1:]   # never orphan a heading
        if c.get("repos"):
            repos = [P(f"• {x['name']}  (quality {x['quality']}/10, own commits {x['own_commits']}, tests "
                       f"{'yes' if x['has_tests'] else 'no'}, CI {'yes' if x['has_ci'] else 'no'})  {x['url']}", "muted")
                     for x in c["repos"]]
            story += [KeepTogether([P("Repositories analysed", "cellb"), repos[0]])] + repos[1:]
    doc.build(story)
    return buf.getvalue()
