"""Thin GitHub REST client + deterministic repo-authenticity heuristics (no LLM here)."""
from __future__ import annotations
import os, re, base64
from datetime import datetime, timezone
import httpx

API = "https://api.github.com"
TUTORIAL_NAMES = re.compile(
    r"(todo|to-do|calculator|weather|netflix|spotify|amazon|youtube|tic.?tac.?toe|portfolio|landing|clone|"
    r"hello.?world|tutorial|bootcamp|course|react-app|my-app|test-?repo|practice|assignment)", re.I)
BOILERPLATE_README = re.compile(
    r"(getting started with create react app|this project was bootstrapped with|"
    r"you can learn more in the \[create react app|vite \+ react|this template provides a minimal setup)", re.I)
SRC_EXT = (".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".go", ".rs", ".cpp", ".c", ".cs", ".kt", ".swift", ".rb", ".php", ".ipynb")


class GitHubError(Exception):
    pass


class GitHub:
    def __init__(self, token: str | None = None):
        token = token or os.getenv("GITHUB_TOKEN") or None
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                   "User-Agent": "resume-evaluator-agent"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self.c = httpx.Client(base_url=API, headers=headers, timeout=15)
        self.rate_limited = False
        self.last_other_logins = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.c.close()

    def _get(self, path: str, **kw):
        r = self.c.get(path, **kw)
        if r.status_code in (403, 429) and r.headers.get("x-ratelimit-remaining") == "0":
            self.rate_limited = True
            raise GitHubError("GitHub rate limit reached (set GITHUB_TOKEN for 5000 req/h)")
        if r.status_code == 404:
            raise GitHubError("not found")
        r.raise_for_status()
        return r

    def user(self, username: str) -> dict:
        return self._get(f"/users/{username}").json()

    def repos(self, username: str) -> list[dict]:
        return self._get(f"/users/{username}/repos", params={"per_page": 100, "sort": "pushed"}).json()

    def repo(self, owner: str, name: str) -> dict:
        return self._get(f"/repos/{owner}/{name}").json()

    def languages(self, owner: str, name: str) -> list[str]:
        try:
            return list(self._get(f"/repos/{owner}/{name}/languages").json().keys())
        except Exception:
            return []

    def readme(self, owner: str, name: str) -> str:
        try:
            r = self._get(f"/repos/{owner}/{name}/readme", headers={"Accept": "application/vnd.github.raw"})
            return r.text[:6000]
        except Exception:
            return ""

    def own_commit_stats(self, owner: str, name: str, author: str) -> tuple[int, int, str, str, int]:
        """(own, total sampled, first date, last date, unlinked) from latest 100 commits.
        `unlinked` = commits whose git email is not attached to any GitHub account (author is null): these are
        ambiguous, NOT evidence that someone else wrote them."""
        self.last_other_logins = 0        # reset so a failed lookup never reuses the previous repo's count
        try:
            allc = self._get(f"/repos/{owner}/{name}/commits", params={"per_page": 100}).json()
        except Exception:
            return 0, 0, "", "", 0
        own = [c for c in allc if ((c.get("author") or {}).get("login") or "").lower() == author.lower()]
        unlinked = [c for c in allc if not c.get("author")]
        dates = [c["commit"]["author"]["date"] for c in allc if c.get("commit")]
        self.last_other_logins = len({(c.get("author") or {}).get("login", "").lower() for c in allc
                                      if c.get("author") and (c["author"].get("login") or "").lower() != author.lower()})
        return len(own), len(allc), (min(dates) if dates else ""), (max(dates) if dates else ""), len(unlinked)

    def tree(self, owner: str, name: str, branch: str) -> list[str]:
        try:
            t = self._get(f"/repos/{owner}/{name}/git/trees/{branch}", params={"recursive": "1"}).json()
            return [x["path"] for x in t.get("tree", []) if x.get("type") == "blob"]
        except Exception:
            return []

    def file(self, owner: str, name: str, path: str, limit: int = 3500) -> str:
        try:
            j = self._get(f"/repos/{owner}/{name}/contents/{path}").json()
            if j.get("encoding") == "base64":
                return base64.b64decode(j["content"]).decode("utf-8", "ignore")[:limit]
        except Exception:
            pass
        return ""


def parse_github_url(url: str) -> tuple[str, str | None]:
    m = re.match(r"https?://github\.com/([^/\s]+)(?:/([^/\s#?]+))?", url, re.I)
    if not m:
        raise ValueError(url)
    return m.group(1), (m.group(2) if m.group(2) else None)


def sample_source_files(paths: list[str], k: int = 3) -> list[str]:
    """Pick up to k meaningful source files (skip tests, configs, vendored dirs), prefer shallow + larger-named ones."""
    bad = ("node_modules/", "dist/", "build/", "vendor/", ".min.", "package-lock", "test", "spec", "__init__", "migrations/")
    cands = [p for p in paths if p.lower().endswith(SRC_EXT) and not any(b in p.lower() for b in bad)]
    cands.sort(key=lambda p: (p.count("/"), -len(p)))
    return cands[:k]


def analyze_repo(gh: GitHub, owner: str, name: str, author: str, claimed_in_resume: bool) -> tuple[dict, str, str]:
    """Return (heuristic facts dict, readme text, code sample text)."""
    meta = gh.repo(owner, name)
    langs = gh.languages(owner, name)
    readme = gh.readme(owner, name)
    own, total, first, last, unlinked = gh.own_commit_stats(owner, name, author)
    paths = gh.tree(owner, name, meta.get("default_branch", "main"))
    low = [p.lower() for p in paths]
    has_tests = any(re.search(r"(^|/)(tests?|__tests__|spec)(/|$)|test_.*\.py|\.test\.|_test\.", p) for p in low)
    has_ci = any(p.startswith(".github/workflows/") or p in (".travis.yml", "jenkinsfile", ".gitlab-ci.yml") for p in low)
    sus: list[str] = []
    others = getattr(gh, "last_other_logins", 0)
    if meta.get("fork"):
        sus.append("forked repo - possible team project (or copied work); not by itself evidence of dishonesty")
    if total and own == 0 and not meta.get("fork"):
        if unlinked == total:
            sus.append("commits not linked to this GitHub account (git email not attached) - authorship unverifiable")
        else:
            sus.append(f"no sampled commits by this user; {others} other contributor(s) - possible team project hosted elsewhere")
    if own == 1 and total <= 2:
        sus.append("single-commit repo (bulk upload)")
    if TUTORIAL_NAMES.search(name) and not has_tests:
        sus.append("tutorial-style repo name")
    if readme and BOILERPLATE_README.search(readme) and len(readme) < 1800:
        sus.append("README is unmodified framework boilerplate")
    if not readme:
        sus.append("no README")
    if first and last:
        try:
            d0 = datetime.fromisoformat(first.replace("Z", "+00:00"))
            d1 = datetime.fromisoformat(last.replace("Z", "+00:00"))
            if own >= 5 and (d1 - d0).days == 0:
                sus.append("all commits within a single day")
        except Exception:
            pass
    code = ""
    for p in sample_source_files(paths):
        code += f"\n### {p}\n{gh.file(owner, name, p)}\n"
    facts = dict(name=name, url=meta.get("html_url", f"https://github.com/{owner}/{name}"), languages=langs,
                 own_commits=own, total_commits_sampled=total, other_contributors=others, unlinked_commits=unlinked, is_fork=bool(meta.get("fork")), has_tests=has_tests,
                 has_ci=has_ci, readme_chars=len(readme), last_push=meta.get("pushed_at", ""),
                 stars=meta.get("stargazers_count", 0), size_kb=meta.get("size", 0), file_count=len(paths),
                 suspicion=sus, description=meta.get("description") or "", claimed_in_resume=claimed_in_resume)
    return facts, readme, code
