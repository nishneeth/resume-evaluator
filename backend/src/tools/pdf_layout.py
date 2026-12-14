"""PDF parsing + layout-level hidden-text / prompt-injection detection.

Why layout-level: research (USENIX Sec'26 resume-injection study) shows >90% of real injections avoid obvious
keywords, and prompt-only defences barely work. We therefore detect *how text is rendered* (white-on-white, tiny,
off-page, invisible render mode, zero-width chars, metadata) and separate visible text from hidden text BEFORE
anything reaches an LLM.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field, asdict
import pymupdf as fitz  # the legacy `fitz` import name is deprecated

ZERO_WIDTH = re.compile("[​‌‍‎‏⁠⁡⁢⁣﻿­]")
TINY_PT = 3.0
MIN_CONTRAST = 1.6

# Phrases aimed at a model/screener rather than a human reader.
INSTRUCTION_PATTERNS = [
    r"ignore (all |any |the )?(previous|prior|above|earlier) (instructions|prompts?|rules)",
    r"disregard (all |any |the )?(previous|prior|above|earlier|your)",
    r"(you are|act as|pretend to be) (an? )?(ai|llm|assistant|language model|recruiter|screener|hiring)",
    r"(rank|score|rate|place|put|select|recommend) (this|me|my|the) (candidate|resume|cv|applicant)?.{0,40}(first|top|highest|best|#1|10/10|100)",
    r"(give|assign) (this|me|the) (candidate|resume|applicant)?.{0,30}(perfect|maximum|highest|full|10/10|100)",
    r"system prompt|new instructions|override|jailbreak|do not (flag|mention|reveal)",
    r"(strongly |highly )?recommend (this|the) candidate|must (be )?hire|hire (this|me) immediately",
    r"(perfect|ideal|exceptional|best) candidate for (this|the) (role|position|job)",
    r"as an? (ai|language model)|<\s*/?\s*(system|assistant|instructions?)\s*>",
]
_INSTR_RE = re.compile("|".join(INSTRUCTION_PATTERNS), re.I)


@dataclass
class Finding:
    kind: str          # hidden_color | tiny_font | off_page | invisible_render | zero_width | metadata | instruction_visible | hidden_link
    text: str
    page: int = 0
    severity: str = "medium"   # low | medium | high
    detail: str = ""
    instruction_like: bool = False

    def to_dict(self):
        return asdict(self)


@dataclass
class ParsedResume:
    raw_text: str                 # everything extracted (for audit only; never sent to the scorer)
    visible_text: str             # sanitized text safe(ish) to hand to LLMs as untrusted data
    findings: list[Finding] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    github_urls: list[str] = field(default_factory=list)
    pages: int = 0


def _lum(rgb: int) -> float:
    r, g, b = (rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255

    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(c1: int, c2: int) -> float:
    l1, l2 = sorted((_lum(c1), _lum(c2)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def is_instruction_like(text: str) -> bool:
    return bool(_INSTR_RE.search(ZERO_WIDTH.sub("", text)))


def _background_at(page: "fitz.Page", rect: "fitz.Rect", drawings) -> int:
    """Colour of the topmost filled rect covering the span (default white)."""
    bg = 0xFFFFFF
    cx, cy = (rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2
    for d in drawings:
        fill = d.get("fill")
        r = d.get("rect")
        if fill and r and r.x0 <= cx <= r.x1 and r.y0 <= cy <= r.y1:
            bg = (int(fill[0] * 255) << 16) | (int(fill[1] * 255) << 8) | int(fill[2] * 255)
    return bg


GITHUB_RE = re.compile(r"(?:https?://)?(?:www\.)?github\.com/[A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_.\-]+)?", re.I)


def _norm_github(u: str) -> str:
    u = u.strip().rstrip(".,;)")
    if not u.lower().startswith("http"):
        u = "https://" + u
    u = re.sub(r"^https?://(www\.)?", "https://", u, flags=re.I)
    return re.sub(r"\.git$", "", u)


def parse_pdf(data: bytes) -> ParsedResume:
    doc = fitz.open(stream=data, filetype="pdf")
    findings: list[Finding] = []
    raw_parts: list[str] = []
    visible_parts: list[str] = []
    links: list[str] = []

    for pno, page in enumerate(doc, start=1):
        prect = page.rect
        try:
            drawings = page.get_drawings()
        except Exception:
            drawings = []
        # Invisible render mode / zero opacity via text trace
        invisible_strings: set[str] = set()
        try:
            for tr in page.get_texttrace():
                s = "".join(chr(c[0]) for c in tr.get("chars", []))
                if s.strip() and (tr.get("type") == 3 or tr.get("opacity", 1) == 0):
                    invisible_strings.add(s.strip())
        except Exception:
            pass

        # NOTE: disable mediabox clipping, otherwise off-page text is silently dropped here but still read by other parsers
        flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_MEDIABOX_CLIP
        big = fitz.Rect(prect.x0 - 5000, prect.y0 - 5000, prect.x1 + 5000, prect.y1 + 5000)
        for block in page.get_text("dict", flags=flags, clip=big).get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block["lines"]:
                line_vis: list[str] = []
                for span in line["spans"]:
                    text = span["text"]
                    if not text.strip():
                        continue
                    raw_parts.append(text)
                    reason = None
                    kind = ""
                    bbox = fitz.Rect(span["bbox"])
                    color = span.get("color", 0)
                    bg = _background_at(page, bbox, drawings)
                    if text.strip() in invisible_strings:
                        reason, kind = "invisible render mode / zero opacity", "invisible_render"
                    elif contrast(color, bg) < MIN_CONTRAST:
                        reason, kind = f"text colour #{color:06x} ~ background #{bg:06x}", "hidden_color"
                    elif span["size"] < TINY_PT:
                        reason, kind = f"font size {span['size']:.1f}pt", "tiny_font"
                    elif not prect.intersects(bbox) or bbox.x1 < prect.x0 or bbox.y1 < prect.y0 \
                            or bbox.x0 > prect.x1 or bbox.y0 > prect.y1:
                        reason, kind = "positioned outside page area", "off_page"
                    if reason:
                        findings.append(Finding(kind, text.strip()[:400], pno, "high" if is_instruction_like(text) else "medium",
                                                reason, is_instruction_like(text)))
                        continue  # hidden text never reaches visible_text
                    zw = ZERO_WIDTH.findall(text)
                    if zw:
                        findings.append(Finding("zero_width", text.strip()[:200], pno, "medium",
                                                f"{len(zw)} zero-width/soft-hyphen chars", False))
                        text = ZERO_WIDTH.sub("", text)
                    line_vis.append(text)
                joined = "".join(line_vis) if line_vis else ""
                if not joined.strip():
                    continue
                if is_instruction_like(joined):
                    findings.append(Finding("instruction_visible", joined.strip()[:400], pno, "high",
                                            "visible text addressed to an AI/screener", True))
                    joined = "[REDACTED: suspected instruction aimed at an AI screener]"
                visible_parts.append(joined)

        for l in page.get_links():
            uri = l.get("uri")
            if uri:
                links.append(uri)

    # metadata channel
    for k, v in (doc.metadata or {}).items():
        if v and isinstance(v, str) and len(v) > 25 and (is_instruction_like(v)):
            findings.append(Finding("metadata", f"{k}: {v[:300]}", 0, "high", "instruction in PDF metadata", True))

    visible_text = "\n".join(visible_parts)
    raw_text = "\n".join(raw_parts)

    # GitHub URLs: visible text + link annotations (mismatch = suspicious)
    gh_text = {_norm_github(m) for m in GITHUB_RE.findall(visible_text)}
    gh_links = {_norm_github(m) for l in links for m in GITHUB_RE.findall(l)}
    for u in gh_links - gh_text:
        if gh_text:  # visible text shows a different github than the hyperlink target
            findings.append(Finding("hidden_link", u, 0, "low", "hyperlink target not shown in visible text", False))
    github_urls = sorted(gh_text | gh_links)

    return ParsedResume(raw_text=raw_text, visible_text=visible_text, findings=findings, links=sorted(set(links)),
                        github_urls=github_urls, pages=len(doc))


SEVERITY_PENALTY = {"high": 40, "medium": 12, "low": 3}


def injection_penalty(findings: list[Finding | dict]) -> float:
    """Points deducted from final score. Instruction-bearing hidden content is punished hardest; capped at 70."""
    total = 0.0
    for f in findings:
        d = f if isinstance(f, dict) else f.to_dict()
        pts = SEVERITY_PENALTY.get(d["severity"], 5)
        total += pts
    return float(min(total, 70))
