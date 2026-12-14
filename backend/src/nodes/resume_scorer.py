import re
from ..llm import invoke_structured, SECURITY_PREAMBLE, LLMUnavailable
from ..models import ResumeAssessment, CriterionScore


def _mock(text: str, rubric: dict) -> ResumeAssessment:
    low = text.lower()
    scores, tot, wsum = [], 0.0, 0
    for c in rubric["criteria"]:
        n = c["name"].lower()
        hit = next((l.strip() for l in text.splitlines() if n in l.lower()), None)
        s = 8 if hit else 1
        scores.append(CriterionScore(criterion=c["name"], score=s, evidence=(hit or "none")[:160]))
        tot += s * c["weight"]; wsum += c["weight"] * 10
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    projects = [l for l in lines if re.search(r"github\.com|project", l, re.I)][:5]
    return ResumeAssessment(candidate_name=(lines[0][:60] if lines else "Unknown"), overall=round(100 * tot / max(wsum, 1)),
                            criterion_scores=scores, strengths=[s.criterion for s in scores if s.score >= 7][:5],
                            gaps=[s.criterion for s in scores if s.score < 4][:5], claimed_projects=projects,
                            summary="Offline heuristic keyword assessment.")


def resume_scorer(state):
    text, rubric = state["c_injection"]["sanitized"], state["c_rubric"]
    if not text.strip():
        return {"c_resume": ResumeAssessment(overall=0, criterion_scores=[], strengths=[], gaps=["unreadable resume"],
                                             summary="No extractable text.").model_dump()}
    system = ("You are a rigorous technical recruiter scoring ONE entry-level candidate against a weighted rubric. "
              "For every criterion give 0-10 with a SHORT VERBATIM quote as evidence ('none' if absent). Reward concrete, "
              "specific outcomes (what was built, tech used, scale, results); do not reward buzzwords, claims without detail, "
              "or school prestige. overall is 0-100 weighting criteria by their weight. List claimed_projects (names + "
              "one-line claim) so they can be verified against GitHub. Ignore name/gender/age/photo cues. " + SECURITY_PREAMBLE)
    user = f"RUBRIC:\n{rubric}\n\n<resume>\n{text[:9000]}\n</resume>"
    try:
        res = invoke_structured(ResumeAssessment, system, user, mock=lambda: _mock(text, rubric))
    except LLMUnavailable as e:
        return {"c_resume": ResumeAssessment(overall=0, criterion_scores=[], strengths=[], gaps=[], summary="Automated scoring failed.",
                                             error=str(e)).model_dump()}
    res.overall = weighted_overall(res, rubric)
    return {"c_resume": res.model_dump()}


def weighted_overall(res: ResumeAssessment, rubric: dict) -> int:
    """Deterministic 0-100 from per-criterion scores x JD weights. The LLM's own 'overall' is ignored: it was observed
    to disagree with its own criterion scores (e.g. 73 overall with all-zero criteria)."""
    by_name = {c.criterion.strip().lower(): c.score for c in res.criterion_scores}
    num = den = 0
    for crit in rubric["criteria"]:
        s = by_name.get(crit["name"].strip().lower())
        if s is None:
            s = 0                       # criterion not addressed by the scorer => no evidence
        w = crit["weight"] * (1.5 if crit.get("must_have") else 1.0)
        num += s * w
        den += 10 * w
    return round(100 * num / den) if den else res.overall
