import type { ProgressEvent } from '../types'

const STEPS = ['ingest', 'injection_guard', 'resume_scorer', 'github_investigator', 'cross_verifier', 'finalize']
const LABEL: Record<string, string> = {
  ingest: 'Parse PDF', injection_guard: 'Injection guard', resume_scorer: 'Score resume',
  github_investigator: 'Inspect GitHub', cross_verifier: 'Cross-verify', finalize: 'Assemble',
}

export default function ProgressFeed({ files, events }: { files: string[]; events: ProgressEvent[] }) {
  const global = events.filter(e => !e.candidate)
  const state = (cand: string, step: string) => {
    const ev = events.filter(e => e.candidate === cand && e.node === step)
    const last = ev[ev.length - 1]
    return last ? last.status : 'wait'
  }
  const detail = (cand: string, step: string) => events.filter(e => e.candidate === cand && e.node === step && e.detail).pop()?.detail

  return (
    <section className="card">
      <h2>Agent pipeline</h2>
      <ul className="global">
        {global.map((e, i) => (
          <li key={i} className={e.status}>
            <b>{e.node}</b> {e.status === 'start' ? 'running…' : e.detail}
          </li>
        ))}
      </ul>
      {files.map(f => (
        <div key={f} className="cand-progress">
          <div className="cand-name">{f}</div>
          <div className="steps">
            {STEPS.map(s => (
              <span key={s} className={`step ${state(f, s)}`} title={detail(f, s) || ''}>{LABEL[s]}</span>
            ))}
          </div>
          <div className="muted small">{STEPS.map(s => detail(f, s)).filter(Boolean).slice(-2).join(' · ')}</div>
        </div>
      ))}
    </section>
  )
}
