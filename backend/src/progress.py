"""In-process job/event store so the API can stream per-node agent progress to the React UI (SSE)."""
from __future__ import annotations
import time, functools, threading
from typing import Callable

JOBS: dict[str, dict] = {}
_lock = threading.Lock()


def new_job(job_id: str, files: list[str]):
    JOBS[job_id] = {"events": [], "done": False, "error": None, "result": None, "files": files, "created": time.time()}


def emit(job_id: str | None, **ev):
    import os
    if os.getenv("VERBOSE") == "1":
        print(f"[{time.strftime('%H:%M:%S')}] {ev.get('node'):<20} {ev.get('candidate') or '-':<36} {ev.get('status')} {ev.get('detail', '')[:110]}", flush=True)
    if job_id and job_id in JOBS:
        with _lock:
            JOBS[job_id]["events"].append({"t": round(time.time(), 2), **ev})


def _detail(node: str, out: dict) -> str:
    try:
        if node == "jd_analyzer":
            return f"{len(out['rubric']['criteria'])} criteria for '{out['rubric']['role']}'"
        if node == "ingest":
            p = out["c_parsed"]
            return f"{p.pages} page(s), {len(p.visible_text)} visible chars, GitHub: {', '.join(p.github_urls) or 'none'}"
        if node == "injection_guard":
            i = out["c_injection"]
            return f"{len(i['findings'])} finding(s), penalty -{i['penalty']:.0f}"
        if node == "resume_scorer":
            return f"resume score {out['c_resume']['overall']}"
        if node == "github_investigator":
            return f"{out['c_gh_status']}: {out['c_gh_note']} ({len(out['c_repos'])} repos analysed)"
        if node == "cross_verifier":
            v = out["c_verification"]
            return f"verification {v.get('verification_score', 'n/a')}, {len(v.get('contradictions', []))} contradiction(s)"
        if node == "ranker":
            return f"{len(out['ranking'])} candidates ranked"
    except Exception:
        pass
    return ""


def traced(node: str, fn: Callable) -> Callable:
    @functools.wraps(fn)
    def wrapper(state):
        job = state.get("job_id") or state.get("c_job")
        cand = state.get("c_filename")
        emit(job, node=node, candidate=cand, status="start")
        try:
            out = fn(state)
        except Exception as e:
            emit(job, node=node, candidate=cand, status="error", detail=str(e)[:200])
            raise
        emit(job, node=node, candidate=cand, status="done", detail=_detail(node, out))
        return out
    return wrapper
