# Resume Evaluator Agent

LangGraph agent that ranks student resumes against a job description using **resume content + GitHub evidence**, with a
**layout-level prompt-injection defence**. FastAPI backend, React (Vite + TS) UI, CLI.

## Architecture

```
JD ──► jd_analyzer (weighted rubric)
          │  Send fan-out, one subgraph per candidate (parallel)
          ▼
   ┌─ ingest ─► injection_guard ─┬─► resume_scorer ────────┐
   │  (PyMuPDF spans+layout)     └─► github_investigator ──┴─► cross_verifier ─► finalize ─┐
   └──────────────────────────────────────────────────────────────────────────────────────┘
                                         ▼
                      ranker (weighted score + A/B & B/A tie-break) ─► reporter ─► ranking + report
```

| Node | What it does |
|---|---|
| jd_analyzer | JD → weighted rubric (must-have vs nice-to-have) |
| ingest | Extracts text *with* colour/size/bbox/render-mode per span, GitHub URLs from text **and** link annotations |
| injection_guard | Detects white-on-background text, <3pt fonts, off-page text, invisible render mode, zero-width chars, instructions in visible text/metadata, link-text mismatch. LLM classifier confirms hidden content. Hidden text is **stripped** before scoring; penalty up to −70 |
| resume_scorer | Independent per-criterion 0-10 scores with verbatim evidence quotes |
| github_investigator | REST API: authorship of commits, forks, tests/CI, README, languages, recency, tutorial-clone heuristics (deterministic) + LLM judgement of sampled code |
| cross_verifier | Resume claims vs GitHub: verified / unverified / contradiction (non-existent profile = contradiction) |
| ranker | `0.45 resume + 0.35 GitHub + 0.20 verification − injection penalty`; missing components re-normalised (no-GitHub ×0.9); near-ties (≤3 pts) get pairwise LLM compare in **both orders**, swapped only if consistent |
| reporter | Ranked table + per-candidate explanation + red flags |

## Design choices (from research)
- **Detect at the layout layer, not by prompt**: real-world studies (USENIX Sec '26) find >90% of hidden injections avoid obvious keywords and prompt-only defences barely help.
- **Untrusted-data channel separation**: all applicant text is wrapped in `<resume>/<repo>/<untrusted>` tags under a security preamble; structured (Pydantic) outputs only.
- **Independent scoring + tie-break only**: avoids LLM position bias in pairwise ranking.
- **Explainable**: every score carries evidence; every deduction is a visible red flag.
- Identity cues (name/gender/photo) are explicitly excluded in the scoring prompt.

## Run

```bash
# 1. config (project root)
cp .env.example .env        # set GOOGLE_API_KEY (Gemini), optional GITHUB_TOKEN, GEMINI_MODEL

# 2. backend
cd backend
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt      # (Linux/mac: .venv/bin/pip)
python samples/make_samples.py                                             # 6 synthetic resumes incl. attacks
.venv/Scripts/python -m pytest tests -q
.venv/Scripts/python cli.py --jd samples/jd.txt --resumes samples --out ../report.md
.venv/Scripts/python -m uvicorn main:app --port 8000

# 3. frontend
cd ../frontend && npm install && npm run dev      # http://localhost:5173
```

In the UI the job description can be pasted or uploaded (`.pdf`, `.txt`, `.md`; the text is loaded into the box for editing).
After ranking, results download as a **PDF report** (summary table + per-candidate details, red flags, repos) or a
**CSV** for Excel/Sheets (`GET /api/jobs/{id}/report.pdf|csv`). On Windows PowerShell, use `npm.cmd` if `npm` is blocked
by the script execution policy.

No `GOOGLE_API_KEY` → offline heuristic mode (keyword scoring) so the plumbing/UI can be exercised; `LLM_MODE=mock` forces it.
Without `GITHUB_TOKEN` the API allows 60 requests/hour, so repo analysis is capped at 3 repos per candidate.

## Known limitations
- Layout detection covers the common hiding tricks; image-only (scanned) resumes need OCR (not included) and are flagged unreadable.
- Background colour detection looks at filled rectangles only (not images).
- GitHub only: no GitLab/portfolio sites. Private/academic work shows as "unverified", not penalised as false.
- LLM scoring is probabilistic; use as decision support, with human review of flagged candidates.
