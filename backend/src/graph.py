"""LangGraph wiring: JD analysis -> parallel per-candidate subgraph (Send fan-out) -> rank -> report."""
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send

from .state import GraphState, CandState
from .progress import traced
from .nodes.jd_analyzer import jd_analyzer
from .nodes.ingest import ingest
from .nodes.injection_guard import injection_guard
from .nodes.resume_scorer import resume_scorer
from .nodes.github_investigator import github_investigator
from .nodes.cross_verifier import cross_verifier
from .nodes.finalize import finalize
from .nodes.ranker import ranker
from .nodes.reporter import reporter


def build_candidate_graph():
    g = StateGraph(CandState)
    g.add_node("ingest", traced("ingest", ingest))
    g.add_node("injection_guard", traced("injection_guard", injection_guard))
    g.add_node("resume_scorer", traced("resume_scorer", resume_scorer))
    g.add_node("github_investigator", traced("github_investigator", github_investigator))
    g.add_node("cross_verifier", traced("cross_verifier", cross_verifier))
    g.add_node("finalize", traced("finalize", finalize))
    g.add_edge(START, "ingest")
    g.add_edge("ingest", "injection_guard")
    g.add_edge("injection_guard", "resume_scorer")          # parallel branches
    g.add_edge("injection_guard", "github_investigator")
    g.add_edge(["resume_scorer", "github_investigator"], "cross_verifier")   # join
    g.add_edge("cross_verifier", "finalize")
    g.add_edge("finalize", END)
    return g.compile()


def fan_out(state: GraphState):
    return [Send("candidate", {"c_id": f["id"], "c_filename": f["filename"], "c_data": f["data"],
                               "c_rubric": state["rubric"], "c_token": state.get("github_token", ""), "c_job": state.get("job_id", "")})
            for f in state["files"]]


def build_graph():
    g = StateGraph(GraphState)
    g.add_node("jd_analyzer", traced("jd_analyzer", jd_analyzer))
    g.add_node("candidate", build_candidate_graph())
    g.add_node("ranker", traced("ranker", ranker))
    g.add_node("reporter", traced("reporter", reporter))
    g.add_edge(START, "jd_analyzer")
    g.add_conditional_edges("jd_analyzer", fan_out, ["candidate"])
    g.add_edge("candidate", "ranker")
    g.add_edge("ranker", "reporter")
    g.add_edge("reporter", END)
    return g.compile()
