import type { JobResult, ProgressEvent } from './types'

export async function health(): Promise<{ ok: boolean; llm: string } | null> {
  try { return await (await fetch('/api/health')).json() } catch { return null }
}

export async function extractJd(file: File): Promise<string> {
  const fd = new FormData()
  fd.append('file', file)
  const r = await fetch('/api/jd/extract', { method: 'POST', body: fd })
  if (!r.ok) throw new Error((await r.json().catch(() => ({ detail: r.statusText }))).detail || 'Could not read file')
  return (await r.json()).text
}

export const reportUrl = (jobId: string, fmt: 'pdf' | 'csv') => `/api/jobs/${jobId}/report.${fmt}`

export async function startEvaluation(jd: string, files: File[], token: string): Promise<string> {
  const fd = new FormData()
  fd.append('jd_text', jd)
  fd.append('github_token', token)
  files.forEach(f => fd.append('files', f))
  const r = await fetch('/api/evaluate', { method: 'POST', body: fd })
  if (!r.ok) throw new Error((await r.json().catch(() => ({ detail: r.statusText }))).detail || 'Request failed')
  return (await r.json()).job_id
}

export function streamEvents(jobId: string, onEvent: (e: ProgressEvent) => void, onDone: () => void): () => void {
  const es = new EventSource(`/api/jobs/${jobId}/events`)
  es.onmessage = m => onEvent(JSON.parse(m.data))
  es.addEventListener('done', () => { es.close(); onDone() })
  es.onerror = () => { es.close(); onDone() }
  return () => es.close()
}

export async function fetchJob(jobId: string): Promise<{ done: boolean; error: string | null; result: JobResult | null }> {
  const r = await fetch(`/api/jobs/${jobId}`)
  if (!r.ok) throw new Error(r.status === 404 ? 'job not found (backend restarted?)' : r.statusText)
  return r.json()
}
