"""Pydantic schemas shared by nodes (also used as Gemini structured-output schemas)."""
from __future__ import annotations
from typing import Literal, Optional
from pydantic import BaseModel, Field


class Criterion(BaseModel):
    name: str = Field(description="Short skill/competency name, e.g. 'Python', 'REST API design'")
    weight: int = Field(ge=1, le=10, description="Importance 1-10 as implied by the JD")
    must_have: bool = Field(description="True if JD marks it required")
    description: str = ""


class JDRubric(BaseModel):
    role: str
    seniority: str = "entry"
    criteria: list[Criterion]
    keywords: list[str] = Field(default_factory=list, description="Key technologies named in the JD")


class CriterionScore(BaseModel):
    criterion: str
    score: int = Field(ge=0, le=10)
    evidence: str = Field(description="Short verbatim quote from the resume supporting the score, or 'none'")


class ResumeAssessment(BaseModel):
    candidate_name: str = "Unknown"
    overall: int = Field(ge=0, le=100)
    criterion_scores: list[CriterionScore]
    strengths: list[str]
    gaps: list[str]
    claimed_projects: list[str] = Field(default_factory=list, description="Project names/claims on the resume")
    summary: str
    error: str = Field(default="", description="Set by the pipeline (not the LLM) when automated scoring failed")


class InjectionVerdict(BaseModel):
    is_injection: bool
    reason: str


class RepoFinding(BaseModel):
    name: str
    url: str
    languages: list[str] = []
    own_commits: int = 0
    is_fork: bool = False
    has_tests: bool = False
    has_ci: bool = False
    readme_chars: int = 0
    last_push: str = ""
    stars: int = 0
    suspicion: list[str] = Field(default_factory=list, description="Heuristic flags: tutorial-clone, single-commit, ...")
    summary: str = ""
    quality: int = Field(default=0, ge=0, le=10)


class GitHubAssessment(BaseModel):
    score: int = Field(ge=0, le=100, description="Relevance+quality of GitHub evidence vs JD rubric")
    authenticity: int = Field(ge=0, le=10, description="10 = clearly original, self-authored work")
    strengths: list[str]
    concerns: list[str]
    repo_notes: dict[str, str] = Field(default_factory=dict, description="repo name -> one-line quality judgement")
    summary: str


class Verification(BaseModel):
    verified_claims: list[str]
    unverified_claims: list[str]
    contradictions: list[str]
    verification_score: int = Field(ge=0, le=100)


class PairwiseVerdict(BaseModel):
    winner: Literal["A", "B", "tie"]
    reason: str


class CandidateResult(BaseModel):
    candidate_id: str
    filename: str
    name: str = "Unknown"
    github_username: Optional[str] = None
    resume_score: float = 0
    github_score: Optional[float] = None
    verification_score: Optional[float] = None
    injection_penalty: float = 0
    final_score: float = 0
    rank: int = 0
    red_flags: list[str] = []
    injection_findings: list[dict] = []
    resume: Optional[ResumeAssessment] = None
    github: Optional[GitHubAssessment] = None
    repos: list[RepoFinding] = []
    verification: Optional[Verification] = None
    explanation: str = ""
    tie_break_note: str = ""
