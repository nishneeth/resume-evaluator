from __future__ import annotations
import operator
from typing import Annotated, Any, TypedDict


class GraphState(TypedDict, total=False):
    job_id: str
    jd_text: str
    github_token: str
    files: list[dict]                       # [{id, filename, data(bytes)}]
    rubric: dict
    results: Annotated[list[dict], operator.add]   # one CandidateResult dict per candidate (fan-in reducer)
    ranking: list[dict]
    report_md: str


class CandState(TypedDict, total=False):
    """Per-candidate subgraph state. All keys prefixed c_ so they never collide with GraphState (parallel Send branches)."""
    c_id: str
    c_job: str
    c_filename: str
    c_data: bytes
    c_rubric: dict
    c_token: str
    c_parsed: Any
    c_injection: dict
    c_resume: dict
    c_gh_status: str          # ok | none | not_found | rate_limited | error
    c_gh_user: str
    c_gh_note: str
    c_github: dict
    c_repos: list[dict]
    c_verification: dict
    results: list[dict]       # only key shared with parent
