from ..llm import invoke_structured, SECURITY_PREAMBLE, LLMUnavailable
from ..models import GitHubAssessment, RepoFinding
from ..tools.github_client import GitHub, GitHubError, analyze_repo, parse_github_url


def heuristic_quality(f: dict, rubric: dict) -> int:
    """Deterministic 0-10 repo quality from facts (tests, CI, README, own commits, JD-relevant languages, red flags)."""
    kws = {k.lower() for k in rubric.get("keywords", [])}
    langs = {l.lower() for l in f["languages"]}
    q = 3 + (2 if f["has_tests"] else 0) + (1 if f["has_ci"] else 0) + (1 if f["readme_chars"] > 500 else 0)
    q += min(2, f["own_commits"] // 5) + (1 if langs & kws else 0) - 2 * len(f["suspicion"])
    return max(0, min(10, q))


def _mock(facts: list[dict], rubric: dict) -> GitHubAssessment:
    score, notes, concerns = 25.0, {}, []
    for f in facts:
        notes[f["name"]] = f"quality~{f['_q']}/10; flags: {', '.join(f['suspicion']) or 'none'}"
        score += f["_q"] * 7.0 / max(len(facts), 1)
        concerns += [f"{f['name']}: {s}" for s in f["suspicion"]]
    return GitHubAssessment(score=int(max(0, min(100, score))), authenticity=max(0, 10 - len(concerns) * 2), strengths=[],
                            concerns=concerns[:8], repo_notes=notes, summary="Offline heuristic GitHub assessment.")


def _empty(status, user="", note=""):
    return {"c_gh_status": status, "c_gh_user": user, "c_gh_note": note, "c_repos": [], "c_github": {}}


def github_investigator(state):
    parsed, rubric = state["c_parsed"], state["c_rubric"]
    urls = parsed.github_urls
    if not urls:
        return _empty("none", note="No GitHub link on resume")
    user, claimed = None, []
    for u in urls:
        try:
            o, r = parse_github_url(u)
        except ValueError:
            continue
        user = user or o
        if r:
            claimed.append((o, r))
    if not user:
        return _empty("none", note="GitHub link unparsable")

    with GitHub(state.get("c_token") or None) as gh:
        return _investigate(gh, user, claimed, rubric)


def _investigate(gh: GitHub, user: str, claimed: list[tuple[str, str]], rubric: dict):
    try:
        prof = gh.user(user)
        all_repos = gh.repos(user)
    except GitHubError as e:
        return _empty("rate_limited" if gh.rate_limited else "not_found", user, f"{user}: {e}")
    except Exception as e:
        return _empty("error", user, f"{user}: {e}")

    cap = 5 if "Authorization" in gh.c.headers else 3   # unauthenticated limit is 60 req/h
    chosen: list[tuple[str, bool]] = [(r, True) for o, r in claimed if o.lower() == user.lower()]
    rest = sorted((r for r in all_repos if not r["fork"]), key=lambda r: (r["stargazers_count"], r["pushed_at"]), reverse=True)
    for r in rest:
        if len(chosen) >= cap:
            break
        if r["name"] not in [c[0] for c in chosen]:
            chosen.append((r["name"], False))

    facts, readmes, codes, miss = [], {}, {}, []
    for name, claimed_flag in chosen[:cap]:
        try:
            f, rd, code = analyze_repo(gh, user, name, user, claimed_flag)
            f["_q"] = heuristic_quality(f, rubric)
            facts.append(f)
            readmes[name], codes[name] = rd, code
        except GitHubError:
            miss.append(name)
    note = f"{user}: {prof.get('public_repos', 0)} public repos, account since {prof.get('created_at', '')[:10]}"
    if miss:
        note += f"; claimed repos not found: {', '.join(miss)}"
    if not facts:
        concerns = ["no analyzable public repositories"] + ([f"claimed repos not found: {', '.join(miss)}"] if miss else [])
        a = GitHubAssessment(score=5, authenticity=5, strengths=[], concerns=concerns, summary="No analyzable original repos.")
        return {"c_gh_status": "rate_limited" if gh.rate_limited else "ok", "c_gh_user": user, "c_gh_note": note,
                "c_repos": [], "c_github": a.model_dump()}

    evidence = ""
    for f in facts:
        n = f["name"]
        evidence += f"\n<repo name='{n}'>\nFACTS: {f}\nREADME:\n{readmes[n][:1500]}\nCODE SAMPLES:\n{codes[n][:3000]}\n</repo>\n"
    system = ("You evaluate a candidate's GitHub evidence for a JD rubric. Use FACTS (deterministic: commit authorship, tests, CI, "
              "suspicion flags) as ground truth; use README/code to judge originality, engineering quality (structure, error "
              "handling, tests, docs) and relevance to the rubric. Penalise tutorial clones, boilerplate-only READMEs, "
              "bulk single-commit uploads, and projects irrelevant to the JD. Forks and repos with other contributors may be "
              "legitimate team/hackathon work: judge such repos by the quality and relevance of what is visible and note the "
              "uncertainty, do not treat them as dishonest. authenticity 10 = clearly self-authored original "
              "work. repo_notes: one line per repo name. " + SECURITY_PREAMBLE)
    try:
        assess = invoke_structured(GitHubAssessment, system, f"RUBRIC:\n{rubric}\n\nPROFILE: {note}\n{evidence}",
                                   mock=lambda: _mock(facts, rubric))
    except LLMUnavailable as e:
        return _empty("error", user, f"{user}: GitHub fetched but LLM assessment failed ({str(e)[:80]})")
    repos = [RepoFinding(name=f["name"], url=f["url"], languages=f["languages"][:6], own_commits=f["own_commits"],
                         is_fork=f["is_fork"], has_tests=f["has_tests"], has_ci=f["has_ci"], readme_chars=f["readme_chars"],
                         last_push=f["last_push"][:10], stars=f["stars"], suspicion=f["suspicion"],
                         summary=assess.repo_notes.get(f["name"], f.get("description", "")),
                         quality=f.get("_q", 0)).model_dump() for f in facts]
    return {"c_gh_status": "ok", "c_gh_user": user, "c_gh_note": note, "c_repos": repos, "c_github": assess.model_dump()}
