"""Deterministic weighted scoring + position-bias-safe pairwise tie-breaks.

Design (from research): score every candidate INDEPENDENTLY vs the rubric (no cross-candidate leakage), combine with fixed
transparent weights, then only for near-ties ask an LLM to compare the pair in BOTH orders; a swap happens only if the
verdict is consistent across orders (guards against LLM primacy/position bias).
"""
from ..llm import invoke_structured, is_mock, SECURITY_PREAMBLE
from ..models import PairwiseVerdict

WEIGHTS = {"resume": 0.45, "github": 0.35, "verification": 0.20}
NO_GITHUB_MULTIPLIER = 0.90      # unverifiable evidence: mild haircut, not zero (many students have private work)
TIE_BAND = 3.0


def compute_final(c: dict) -> float:
    parts = {"resume": c["resume_score"], "github": c.get("github_score"), "verification": c.get("verification_score")}
    avail = {k: v for k, v in parts.items() if v is not None}
    wsum = sum(WEIGHTS[k] for k in avail)
    base = sum(WEIGHTS[k] * v for k, v in avail.items()) / wsum if wsum else 0
    if c.get("github_score") is None:
        base *= NO_GITHUB_MULTIPLIER
    return round(max(0.0, base - c.get("injection_penalty", 0)), 1)


def _brief(c: dict) -> str:
    r, g, v = c.get("resume") or {}, c.get("github") or {}, c.get("verification") or {}
    return (f"Resume score {c['resume_score']}; strengths {r.get('strengths')}; gaps {r.get('gaps')}\n"
            f"GitHub score {c.get('github_score')}; {g.get('summary', 'n/a')}; concerns {g.get('concerns')}\n"
            f"Verified {len(v.get('verified_claims', []))} / contradictions {v.get('contradictions')}\nFlags {c['red_flags'][:5]}")


def _pair(rubric, a, b):
    system = ("Compare two candidates for the same role on EVIDENCE only against the rubric. Output winner A, B or tie. "
              "Order is arbitrary; do not favour either position. " + SECURITY_PREAMBLE)
    user = f"RUBRIC:\n{rubric}\n\n<untrusted>\nCANDIDATE A:\n{_brief(a)}\n\nCANDIDATE B:\n{_brief(b)}\n</untrusted>"
    return invoke_structured(PairwiseVerdict, system, user, mock=lambda: PairwiseVerdict(winner="tie", reason="offline"))


def ranker(state):
    cands = [dict(c) for c in state["results"]]
    for c in cands:
        c["final_score"] = compute_final(c)
    cands.sort(key=lambda c: (-c["final_score"], c["filename"]))
    rubric = state.get("rubric", {})
    if not is_mock():
        i = 0
        while i < len(cands) - 1:
            a, b = cands[i], cands[i + 1]
            if abs(a["final_score"] - b["final_score"]) <= TIE_BAND and not (a["injection_penalty"] or b["injection_penalty"]):
                try:
                    v1, v2 = _pair(rubric, a, b), _pair(rubric, b, a)
                    if v1.winner == "B" and v2.winner == "A":
                        cands[i], cands[i + 1] = b, a
                        b["tie_break_note"] = f"Won pairwise tie-break vs {a['name']} (consistent in both orders): {v1.reason[:400]}"
                    elif v1.winner == "A" and v2.winner == "B":
                        a["tie_break_note"] = f"Won pairwise tie-break vs {b['name']} (consistent in both orders): {v1.reason[:400]}"
                    else:
                        a["tie_break_note"] = b["tie_break_note"] = "Near-tie; pairwise verdicts inconsistent across orders, kept score order"
                except Exception:
                    pass
            i += 1
    for n, c in enumerate(cands, 1):
        c["rank"] = n
    return {"ranking": cands}
