import type { Candidate } from '../types'

const fmt = (x: number | null) => (x === null ? 'n/a' : Math.round(x))

function Bar({ label, v, cls }: { label: string; v: number | null; cls: string }) {
  return (
    <div className="bar-row" title={`${label}: ${fmt(v)}`}>
      <span className="bar-label">{label}</span>
      <div className="bar"><div className={`fill ${cls}`} style={{ width: `${v ?? 0}%` }} /></div>
      <span className="bar-val">{fmt(v)}</span>
    </div>
  )
}

export default function Leaderboard({ ranking, onOpen }: { ranking: Candidate[]; onOpen: (c: Candidate) => void }) {
  return (
    <section className="card">
      <h2>Ranking</h2>
      <ol className="board">
        {ranking.map(c => {
          const injected = c.injection_findings.some(f => f.severity === 'high')
          return (
            <li key={c.candidate_id}>
              <button className="row" onClick={() => onOpen(c)}>
                <span className={`rank r${c.rank}`}>{c.rank}</span>
                <span className="who">
                  <b>{c.name}</b>
                  <span className="muted small">{c.filename}{c.github_username ? ` · @${c.github_username}` : ' · no GitHub'}</span>
                  <span className="badges">
                    {injected && <span className="badge danger">Prompt injection</span>}
                    {!injected && c.injection_penalty > 0 && <span className="badge warn">Hidden text</span>}
                    {c.red_flags.length > 0 && <span className="badge">{c.red_flags.length} flag{c.red_flags.length > 1 ? 's' : ''}</span>}
                  </span>
                </span>
                <span className="bars">
                  <Bar label="Resume" v={c.resume_score} cls="b1" />
                  <Bar label="GitHub" v={c.github_score} cls="b2" />
                  <Bar label="Verified" v={c.verification_score} cls="b3" />
                </span>
                <span className="final">{c.final_score.toFixed(1)}<small>{c.injection_penalty > 0 ? ` (−${Math.round(c.injection_penalty)})` : ''}</small></span>
              </button>
            </li>
          )
        })}
      </ol>
    </section>
  )
}
