"""FastAPI server. Run: uvicorn main:app --reload --port 8000"""
import asyncio, json, uuid, threading
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, Response

from src.graph import build_graph
from src.llm import is_mock
from src import progress
from src.export import to_csv, to_pdf

app = FastAPI(title="Resume Evaluator Agent")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])
GRAPH = build_graph()
MAX_FILES, MAX_BYTES = 30, 8 * 1024 * 1024


def _run(job_id: str, state: dict):
    try:
        out = GRAPH.invoke(state)
        progress.JOBS[job_id]["result"] = {"ranking": out["ranking"], "report_md": out["report_md"], "rubric": out["rubric"]}
    except Exception as e:
        progress.JOBS[job_id]["error"] = str(e)
        progress.emit(job_id, node="pipeline", status="error", detail=str(e)[:300])
    finally:
        progress.JOBS[job_id]["done"] = True


@app.get("/api/health")
def health():
    return {"ok": True, "llm": "offline-mock" if is_mock() else "gemini"}


JD_EXTS = (".txt", ".md", ".pdf")


@app.post("/api/jd/extract")
async def extract_jd(file: UploadFile = File(...)):
    """Return the text of an uploaded job description (.txt / .md / .pdf) so the UI can fill its text box."""
    name = (file.filename or "").lower()
    data = await file.read()
    if not name.endswith(JD_EXTS):
        raise HTTPException(400, "Job description must be a .txt, .md or .pdf file")
    if len(data) > 2 * 1024 * 1024:
        raise HTTPException(400, "Job description file must be under 2MB")
    if name.endswith(".pdf"):
        if not data.startswith(b"%PDF"):
            raise HTTPException(400, "Not a valid PDF")
        import pymupdf
        try:
            with pymupdf.open(stream=data, filetype="pdf") as doc:
                text = "\n".join(page.get_text() for page in doc)
        except Exception:
            raise HTTPException(400, "Could not read this PDF")
    else:
        text = data.decode("utf-8-sig", errors="replace")
    text = text.strip()
    if len(text) < 20:
        raise HTTPException(400, "No readable text found in this file (scanned/image PDFs are not supported)")
    return {"text": text, "filename": file.filename}


@app.post("/api/evaluate")
async def evaluate(jd_text: str = Form(...), github_token: str = Form(""), files: list[UploadFile] = File(...)):
    if len(jd_text.strip()) < 20:
        raise HTTPException(400, "Job description too short")
    if not files or len(files) > MAX_FILES:
        raise HTTPException(400, f"Upload 1-{MAX_FILES} PDF resumes")
    items = []
    for f in files:
        data = await f.read()
        if len(data) > MAX_BYTES or not data.startswith(b"%PDF"):
            raise HTTPException(400, f"{f.filename}: must be a PDF under {MAX_BYTES // 1024 // 1024}MB")
        items.append({"id": uuid.uuid4().hex[:8], "filename": f.filename or "resume.pdf", "data": data})
    job_id = uuid.uuid4().hex[:10]
    progress.new_job(job_id, [i["filename"] for i in items])
    state = {"job_id": job_id, "jd_text": jd_text, "files": items, "github_token": github_token.strip(), "results": []}
    threading.Thread(target=_run, args=(job_id, state), daemon=True).start()
    return {"job_id": job_id, "files": [i["filename"] for i in items]}


@app.get("/api/jobs/{job_id}")
def job(job_id: str):
    j = progress.JOBS.get(job_id)
    if not j:
        raise HTTPException(404, "unknown job")
    return {"done": j["done"], "error": j["error"], "result": j["result"], "files": j["files"]}


@app.get("/api/jobs/{job_id}/report.{fmt}")
def report(job_id: str, fmt: str):
    j = progress.JOBS.get(job_id)
    if not j or not j["result"]:
        raise HTTPException(404, "no finished result for this job")
    res = j["result"]
    if fmt == "csv":
        body, mime = to_csv(res["ranking"]), "text/csv; charset=utf-8"
    elif fmt == "pdf":
        body, mime = to_pdf(res["ranking"], res.get("rubric")), "application/pdf"
    else:
        raise HTTPException(400, "format must be pdf or csv")
    return Response(body, media_type=mime,
                    headers={"Content-Disposition": f'attachment; filename="candidate-ranking.{fmt}"'})


@app.get("/api/jobs/{job_id}/events")
async def events(job_id: str):
    j = progress.JOBS.get(job_id)
    if not j:
        raise HTTPException(404, "unknown job")

    async def gen():
        i = 0
        while True:
            evs = j["events"]
            while i < len(evs):
                yield f"data: {json.dumps(evs[i])}\n\n"
                i += 1
            if j["done"] and i >= len(j["events"]):
                yield "event: done\ndata: {}\n\n"
                return
            await asyncio.sleep(0.25)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
