import { useEffect } from 'react'
import type { Candidate } from '../types'

const List = ({ items, empty = 'none' }: { items?: string[]; empty?: string }) =>
  items && items.length ? <ul>{items.map((x, i) => <li key={i}>{x}</li>)}</ul> : <p className="muted">{empty}</p>

export default function CandidateDrawer({ c, onClose }: { c: Candidate; onClose: () => void }) {
  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [onClose])

  return (
    <div className="overlay" onClick={onClose}>
      <aside className="drawer" onClick={e => e.stopPropagation()} role="dialog" aria-label={`${c.name} details`}>
        <button className="x close" onClick={onClose} aria-label="close">×</button>
        <h2>#{c.rank} {c.name}</h2>
        <p className="muted">{c.explanation.split('\n')[0]}</p>
        {c.tie_break_note && <p className="note">{c.tie_break_note}</p>}

        {c.red_flags.length > 0 && (<><h3>Red flags</h3><ul className="flags">{c.red_flags.map((f, i) => <li key={i}>{f}</li>)}</ul></>)}

        {c.injection_findings.length > 0 && (
          <>
            <h3>Injection / hidden content findings</h3>
            {c.injection_findings.map((f, i) => (
              <div key={i} className={`finding ${f.severity}`}>
                <b>{f.kind}</b> <span className="muted small">p{f.page} · {f.severity}</span>
                <div className="quote">"{f.text}"</div>
                <div className="muted small">{f.detail}</div>
              </div>
            ))}
            <p className="muted small">Hidden text was removed before scoring; the model never saw it as instructions.</p>
          </>
        )}

        <h3>Resume vs rubric</h3>
        <table>
          <thead><tr><th>Criterion</th><th>Score</th><th>Evidence</th></tr></thead>
          <tbody>
            {(c.resume?.criterion_scores ?? []).map(s => (
              <tr key={s.criterion}><td>{s.criterion}</td><td>{s.score}/10</td><td className="small">{s.evidence}</td></tr>
            ))}
          </tbody>
        </table>
        <div className="two">
          <div><h4>Strengths</h4><List items={c.resume?.strengths} /></div>
          <div><h4>Gaps</h4><List items={c.resume?.gaps} /></div>
        </div>

        <h3>GitHub evidence {c.github && <span className="muted small">authenticity {c.github.authenticity}/10</span>}</h3>
        {c.github ? <p>{c.github.summary}</p> : <p className="muted">No GitHub evidence available.</p>}
        {c.repos.map(r => (
          <div key={r.name} className="repo">
            <a href={r.url} target="_blank" rel="noreferrer noopener">{r.name}</a>
            <span className="muted small"> q{r.quality}/10 · {r.own_commits} own commits · {r.languages.join(', ') || 'no langs'}
              {r.has_tests ? ' · tests' : ''}{r.has_ci ? ' · CI' : ''}{r.is_fork ? ' · fork' : ''}</span>
            <div className="small">{r.summary}</div>
            {r.suspicion.map(s => <span key={s} className="badge warn">{s}</span>)}
          </div>
        ))}

        <h3>Claim verification</h3>
        {c.verification ? (
          <>
            <h4>Verified</h4><List items={c.verification.verified_claims} />
            <h4>Unverified</h4><List items={c.verification.unverified_claims} />
            <h4>Contradictions</h4><List items={c.verification.contradictions} />
          </>
        ) : <p className="muted">Not possible without accessible GitHub evidence.</p>}
      </aside>
    </div>
  )
}
