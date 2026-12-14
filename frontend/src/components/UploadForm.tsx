import { useRef, useState } from 'react'
import { extractJd } from '../api'

const SAMPLE_JD = `Backend / GenAI Engineer (Entry level)

Requirements (must have):
- Strong proficiency in Python
- Experience with REST API design using FastAPI or Flask
- Solid SQL fundamentals
- Git and testing practices

Nice to have:
- LangChain or LangGraph experience
- Docker and CI/CD
- React for internal tools
- Real projects on GitHub demonstrating original work`

interface Props { busy: boolean; onSubmit: (jd: string, files: File[], token: string) => void }

export default function UploadForm({ busy, onSubmit }: Props) {
  const [jd, setJd] = useState('')
  const [files, setFiles] = useState<File[]>([])
  const [token, setToken] = useState('')
  const [drag, setDrag] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const jdInput = useRef<HTMLInputElement>(null)
  const [jdFile, setJdFile] = useState<{ name?: string; loading?: boolean; error?: string }>({})

  const loadJd = async (f: File | undefined) => {
    if (!f) return
    setJdFile({ name: f.name, loading: true })
    try {
      setJd(await extractJd(f))
      setJdFile({ name: f.name })
    } catch (e) {
      setJdFile({ name: f.name, error: (e as Error).message })
    } finally {
      if (jdInput.current) jdInput.current.value = ''   // allow re-selecting the same file
    }
  }

  const add = (list: FileList | null) => {
    if (!list) return
    const pdfs = Array.from(list).filter(f => f.name.toLowerCase().endsWith('.pdf'))
    setFiles(prev => [...prev, ...pdfs.filter(p => !prev.some(q => q.name === p.name && q.size === p.size))])
  }
  const ok = jd.trim().length >= 20 && files.length > 0 && !busy

  return (
    <section className="card">
      <h2>1. Job description</h2>
      <textarea value={jd} onChange={e => setJd(e.target.value)} rows={9} placeholder="Paste the job description…" />
      <div className="jd-actions">
        <button className="secondary" type="button" disabled={busy || jdFile.loading} onClick={() => jdInput.current?.click()}>
          {jdFile.loading ? 'Reading…' : 'Upload JD file'}
        </button>
        <span className="muted small">.pdf, .txt or .md</span>
        <button className="link" type="button" onClick={() => { setJd(SAMPLE_JD); setJdFile({}) }}>Use sample JD</button>
        <input ref={jdInput} type="file" accept=".pdf,.txt,.md,application/pdf,text/plain,text/markdown" hidden
          onChange={e => loadJd(e.target.files?.[0])} />
      </div>
      {jdFile.name && !jdFile.loading && (
        jdFile.error
          ? <p className="small error-text" role="alert">{jdFile.name}: {jdFile.error}</p>
          : <p className="muted small">Loaded from {jdFile.name}. You can edit the text above.</p>
      )}

      <h2>2. Resumes (PDF)</h2>
      <div className={`drop ${drag ? 'drag' : ''}`} onClick={() => input.current?.click()}
        onDragOver={e => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
        onDrop={e => { e.preventDefault(); setDrag(false); add(e.dataTransfer.files) }}>
        Drop PDFs here or click to browse
        <input ref={input} type="file" accept="application/pdf" multiple hidden onChange={e => add(e.target.files)} />
      </div>
      {files.length > 0 && (
        <ul className="files">
          {files.map(f => (
            <li key={f.name + f.size}>{f.name}
              <button className="x" aria-label={`remove ${f.name}`} onClick={() => setFiles(files.filter(x => x !== f))}>×</button>
            </li>
          ))}
        </ul>
      )}

      <h2>3. GitHub token <span className="muted">(optional, raises rate limit 60 → 5000/h)</span></h2>
      <input type="password" value={token} onChange={e => setToken(e.target.value)} placeholder="ghp_…" autoComplete="off" />

      <button className="primary" disabled={!ok} onClick={() => onSubmit(jd, files, token)}>
        {busy ? 'Evaluating…' : `Evaluate ${files.length || ''} candidate${files.length === 1 ? '' : 's'}`}
      </button>
    </section>
  )
}
