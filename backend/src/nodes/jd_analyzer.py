import re
from ..llm import invoke_structured, SECURITY_PREAMBLE
from ..models import JDRubric, Criterion

TECH = ["python", "java", "javascript", "typescript", "react", "node", "fastapi", "flask", "django", "sql", "postgres",
        "mongodb", "docker", "kubernetes", "aws", "azure", "gcp", "git", "rest", "api", "langchain", "langgraph", "llm",
        "machine learning", "pytorch", "tensorflow", "nlp", "c++", "go", "rust", "redis", "kafka", "testing", "ci/cd", "linux"]


def _mock(jd: str) -> JDRubric:
    low = jd.lower()
    crit = []
    for t in TECH:
        if re.search(r"(?<![a-z])" + re.escape(t) + r"(?![a-z])", low):
            line = next((l for l in low.splitlines() if t in l), "")
            must = bool(re.search(r"must|required|proficien|strong|experience (in|with)", line))
            crit.append(Criterion(name=t, weight=9 if must else 5, must_have=must, description=line.strip()[:120]))
    if not crit:
        crit = [Criterion(name="software engineering", weight=8, must_have=True)]
    return JDRubric(role=(jd.strip().splitlines() or ["Role"])[0][:80], criteria=crit, keywords=[c.name for c in crit])


def jd_analyzer(state):
    jd = state["jd_text"]
    system = ("You turn a job description into an evaluation rubric for ranking entry-level candidates. "
              "Produce 6-12 criteria (skills, project experience, fundamentals), weights 1-10 reflecting JD emphasis, "
              "and mark must_have only for explicitly required items. " + SECURITY_PREAMBLE)
    rubric = invoke_structured(JDRubric, system, f"<untrusted>\n{jd}\n</untrusted>", mock=lambda: _mock(jd))
    return {"rubric": rubric.model_dump()}
