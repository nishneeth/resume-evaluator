import re
from ..llm import invoke_structured, SECURITY_PREAMBLE, LLMUnavailable
from ..models import Verification


def _tok(s):
    return {t for t in re.findall(r"[a-z0-9]+", s.lower()) if len(t) > 2}


def _mock(claims, repos, note) -> Verification:
    ver, unver = [], []
    for c in claims:
        ct = _tok(c)
        hit = next((r for r in repos if _tok(r["name"]) & ct or _tok(r["summary"]) & ct), None)
        if hit:
            ver.append(f"{c} -> {hit['name']}")
        else:
            unver.append(c)
    contra = ["claimed repo(s) not found on GitHub"] if "not found" in note else []
    total = max(len(claims), 1)
    return Verification(verified_claims=ver, unverified_claims=unver, contradictions=contra,
                        verification_score=max(0, round(100 * len(ver) / total) - 20 * len(contra)))


def cross_verifier(state):
    st, resume = state.get("c_gh_status", "none"), state["c_resume"]
    claims = resume.get("claimed_projects", [])
    if st in ("none", "rate_limited", "error"):
        return {"c_verification": {}}      # unknown -> ranker re-normalises and flags it
    if st == "not_found":
        return {"c_verification": {"verified_claims": [], "unverified_claims": claims, "verification_score": 0,
                                   "contradictions": [f"GitHub profile '{state.get('c_gh_user')}' linked on resume does not exist"]}}
    repos, note = state.get("c_repos", []), state.get("c_gh_note", "")
    system = ("You cross-check a candidate's resume claims against what their GitHub actually shows. For each claimed project or "
              "technology decide: verified (a matching repo with relevant code/languages), unverified (no evidence either way - "
              "NOT necessarily false; private/academic work is plausible), or contradiction (evidence directly conflicts, e.g. "
              "claims Rust but no Rust anywhere, or the resume EXPLICITLY claims sole authorship of something the evidence shows is "
              "someone else's). IMPORTANT: a fork, or a repo with other contributors or few/no commits by the candidate, is most "
              "likely a TEAM or hackathon project - classify it as unverified, NOT a contradiction, unless the resume explicitly says "
              "the work was solo. A resume saying 'developed' or 'built' is not a sole-authorship claim. Missing evidence is never "
              "a contradiction. "
              "verification_score 0-100: share verified, minus heavily for contradictions. " + SECURITY_PREAMBLE)
    skills = [(c["criterion"], c["score"], c["evidence"]) for c in resume.get("criterion_scores", [])]
    user = f"<resume>\nCLAIMS: {claims}\nSKILL EVIDENCE: {skills}\n</resume>\n<repo>\n{note}\nREPOS: {repos}\n</repo>"
    try:
        v = invoke_structured(Verification, system, user, mock=lambda: _mock(claims, repos, note))
    except LLMUnavailable:
        return {"c_verification": {}}      # unknown, not "failed": ranker re-normalises
    return {"c_verification": v.model_dump()}
