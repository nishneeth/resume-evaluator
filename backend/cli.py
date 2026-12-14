"""CLI: python cli.py --jd samples/jd.txt --resumes samples/ [--token GH_TOKEN] [--out report.md]"""
import argparse, glob, os, uuid, json
from src.graph import build_graph
from src.llm import is_mock


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jd", required=True)
    ap.add_argument("--resumes", required=True, help="folder of PDFs")
    ap.add_argument("--token", default=os.getenv("GITHUB_TOKEN", ""))
    ap.add_argument("--out", default="report.md")
    a = ap.parse_args()
    def read(p, mode="rb"):
        with open(p, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as fh:
            return fh.read()

    files = [{"id": uuid.uuid4().hex[:8], "filename": os.path.basename(p), "data": read(p)}
             for p in sorted(glob.glob(os.path.join(a.resumes, "*.pdf")))]
    if not files:
        raise SystemExit(f"No PDF resumes found in {a.resumes}")
    print(f"{len(files)} resumes | LLM mode: {'OFFLINE MOCK (no GOOGLE_API_KEY)' if is_mock() else 'Gemini'}")
    out = build_graph().invoke({"jd_text": read(a.jd, "r"), "files": files, "github_token": a.token, "results": []})
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write(out["report_md"])
    # splitext, not str.replace: an --out without '.md' must never overwrite the report with JSON
    with open(os.path.splitext(a.out)[0] + ".json", "w", encoding="utf-8") as fh:
        json.dump(out["ranking"], fh, indent=2, default=str)
    for c in out["ranking"]:
        print(f"#{c['rank']} {c['name']:<18} final={c['final_score']:>5}  resume={c['resume_score']} gh={c.get('github_score')} "
              f"ver={c.get('verification_score')} inj=-{c['injection_penalty']:.0f} flags={len(c['red_flags'])}")
    print("report ->", a.out)


if __name__ == "__main__":
    main()
