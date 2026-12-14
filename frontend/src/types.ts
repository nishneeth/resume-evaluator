export interface Finding { kind: string; text: string; page: number; severity: 'low' | 'medium' | 'high'; detail: string; instruction_like: boolean }
export interface CriterionScore { criterion: string; score: number; evidence: string }
export interface Repo { name: string; url: string; languages: string[]; own_commits: number; is_fork: boolean; has_tests: boolean; has_ci: boolean; readme_chars: number; last_push: string; stars: number; suspicion: string[]; summary: string; quality: number }
export interface Candidate {
  candidate_id: string; filename: string; name: string; github_username: string | null
  resume_score: number; github_score: number | null; verification_score: number | null
  injection_penalty: number; final_score: number; rank: number; red_flags: string[]
  injection_findings: Finding[]; explanation: string; tie_break_note: string
  resume: { criterion_scores: CriterionScore[]; strengths: string[]; gaps: string[]; summary: string; claimed_projects: string[] } | null
  github: { score: number; authenticity: number; strengths: string[]; concerns: string[]; summary: string } | null
  repos: Repo[]
  verification: { verified_claims: string[]; unverified_claims: string[]; contradictions: string[]; verification_score: number } | null
}
export interface ProgressEvent { t: number; node: string; candidate?: string | null; status: 'start' | 'done' | 'error'; detail?: string }
export interface JobResult { ranking: Candidate[]; report_md: string; rubric: { role: string; criteria: { name: string; weight: number; must_have: boolean }[] } }
