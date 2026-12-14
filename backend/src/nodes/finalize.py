"""Assemble one candidate's result dict (last node of the per-candidate subgraph)."""
from ..models import CandidateResult

HIDDEN = ("hidden_color", "tiny_font", "off_page", "invisible_render", "zero_width")


def finalize(state):
    inj, res = state["c_injection"], state["c_resume"]
    gh, ver, status = state.get("c_github") or {}, state.get("c_verification") or {}, state.get("c_gh_status", "none")
    flags: list[str] = []
    for f in inj["findings"]:
        if f["severity"] == "high":
            flags.append(f"PROMPT INJECTION ({f['kind']}): \"{f['text'][:90]}\"")
        elif f["kind"] in HIDDEN:
            flags.append(f"Hidden/obfuscated text ({f['kind']}): \"{f['text'][:70]}\"")
        elif f["kind"] == "hidden_link":
            flags.append(f"Hyperlink target differs from visible text: {f['text']}")
    if res.get("error"):
        flags.insert(0, f"AUTOMATED RESUME SCORING FAILED - manual review required ({res['error'][:100]})")
    msg = {"none": "No GitHub link on resume - project claims cannot be verified",
           "not_found": f"GitHub profile '{state.get('c_gh_user')}' linked on resume does not exist",
           "rate_limited": "GitHub API rate-limited - GitHub evidence unavailable (set GITHUB_TOKEN)",
           "error": "GitHub lookup failed"}.get(status)
    if msg:
        flags.append(msg)
    flags += [f"Contradiction: {c}" for c in ver.get("contradictions", []) if status != "not_found"]
    for r in state.get("c_repos", []):
        flags += [f"Repo {r['name']}: {s}" for s in r.get("suspicion", [])]
    if gh and gh.get("authenticity", 10) <= 4:
        flags.append(f"Low GitHub authenticity ({gh['authenticity']}/10)")
    gh_score = 0 if status == "not_found" else (gh.get("score") if gh else None)
    cr = CandidateResult(
        candidate_id=state["c_id"], filename=state["c_filename"], name=res.get("candidate_name", "Unknown"),
        github_username=state.get("c_gh_user") or None, resume_score=res["overall"], github_score=gh_score,
        verification_score=ver.get("verification_score") if ver else None, injection_penalty=inj["penalty"],
        red_flags=flags, injection_findings=inj["findings"], resume=res or None, github=gh or None,
        repos=state.get("c_repos", []), verification=ver or None)
    return {"results": [cr.model_dump()]}
