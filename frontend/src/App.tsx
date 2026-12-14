import { useEffect, useRef, useState } from 'react'
import './App.css'
import { fetchJob, health, reportUrl, startEvaluation, streamEvents } from './api'
import type { Candidate, JobResult, ProgressEvent } from './types'
import UploadForm from './components/UploadForm'
import ProgressFeed from './components/ProgressFeed'
import Leaderboard from './components/Leaderboard'
import CandidateDrawer from './components/CandidateDrawer'

export default function App() {
  const [busy, setBusy] = useState(false)
  const [files, setFiles] = useState<string[]>([])
  const [events, setEvents] = useState<ProgressEvent[]>([])
  const [result, setResult] = useState<JobResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [open, setOpen] = useState<Candidate | null>(null)
  const [llm, setLlm] = useState<string | null | undefined>(undefined)
  const [jobId, setJobId] = useState<string | null>(null)
  const stop = useRef<(() => void) | null>(null)

  useEffect(() => { health().then(h => setLlm(h ? h.llm : null)) }, [])
  useEffect(() => () => stop.current?.(), [])

  const run = async (jd: string, picked: File[], token: string) => {
    setBusy(true); setError(null); setResult(null); setEvents([]); setOpen(null)
    setFiles(picked.map(f => f.name))
    try {
      const id = await startEvaluation(jd, picked, token)
      setJobId(id)
      stop.current = streamEvents(id, e => setEvents(prev => [...prev, e]), async () => {
        try {
          // the event stream can drop before the job finishes: keep polling until the backend says done
          let j = await fetchJob(id)
          while (!j.done) {
            await new Promise(r => setTimeout(r, 2000))
            j = await fetchJob(id)
          }
          if (j.error) setError(j.error)
          setResult(j.result)
        } catch (e) {
          setError(`Lost connection to backend: ${(e as Error).message}`)
        } finally {
          setBusy(false)
        }
      })
    } catch (e) {
      setError((e as Error).message); setBusy(false)
    }
  }

  return (
    <div className="app">
      <header>
        <h1>Resume Evaluator <span>agent</span></h1>
        <p className="muted">LangGraph pipeline · resume + GitHub evidence · prompt-injection defence</p>
        {llm === null && <p className="banner danger">Backend not reachable on :8000 — start it with uvicorn.</p>}
        {llm === 'offline-mock' && <p className="banner warn">Offline heuristic mode (no GOOGLE_API_KEY). Scores are keyword-based, not LLM-based.</p>}
      </header>
      <main>
        <UploadForm busy={busy} onSubmit={run} />
        <div className="right">
          {error && <p className="banner danger" role="alert">{error}</p>}
          {(busy || events.length > 0) && <ProgressFeed files={files} events={events} />}
          {result && <Leaderboard ranking={result.ranking} onOpen={setOpen} />}
          {result && jobId && (
            <div className="downloads">
              <span className="muted">Download results:</span>
              <a className="btn secondary" href={reportUrl(jobId, 'pdf')} download>PDF report</a>
              <a className="btn secondary" href={reportUrl(jobId, 'csv')} download>CSV (spreadsheet)</a>
            </div>
          )}
        </div>
      </main>
      {open && <CandidateDrawer c={open} onClose={() => setOpen(null)} />}
    </div>
  )
}
