def _fmt(x):
    return "n/a" if x is None else f"{x:.0f}"


def explain(c: dict) -> str:
    parts = [f"Resume {_fmt(c['resume_score'])} | GitHub {_fmt(c.get('github_score'))} | "
             f"Verification {_fmt(c.get('verification_score'))} | Injection penalty -{c['injection_penalty']:.0f} "
             f"=> {c['final_score']}"]
    r = c.get("resume") or {}
    if r.get("strengths"):
        parts.append("Strengths: " + ", ".join(r["strengths"][:4]))
    if r.get("gaps"):
        parts.append("Gaps: " + ", ".join(r["gaps"][:4]))
    if (c.get("github") or {}).get("summary"):
        parts.append("GitHub: " + c["github"]["summary"])
    if c.get("tie_break_note"):
        parts.append(c["tie_break_note"])
    return "\n".join(parts)


def reporter(state):
    ranking = [dict(c) for c in state["ranking"]]
    for c in ranking:
        c["explanation"] = explain(c)
    md = ["# Candidate Ranking\n", "| # | Candidate | Final | Resume | GitHub | Verif. | Inj. penalty | Flags |", "|--|--|--|--|--|--|--|--|"]
    for c in ranking:
        md.append(f"| {c['rank']} | {c['name']} ({c['filename']}) | **{c['final_score']}** | {_fmt(c['resume_score'])} | "
                  f"{_fmt(c.get('github_score'))} | {_fmt(c.get('verification_score'))} | -{c['injection_penalty']:.0f} | {len(c['red_flags'])} |")
    for c in ranking:
        md.append(f"\n## {c['rank']}. {c['name']}  \n{c['explanation']}\n")
        if c["red_flags"]:
            md.append("**Red flags**\n" + "\n".join(f"- {f}" for f in c["red_flags"]))
        if c.get("repos"):
            md.append("\n**Repositories analysed**")
        for r in c.get("repos", []):
            md.append(f"- repo [{r['name']}]({r['url']}) q={r['quality']}/10 own commits={r['own_commits']} tests={r['has_tests']} ci={r['has_ci']}")
    return {"ranking": ranking, "report_md": "\n".join(md)}
