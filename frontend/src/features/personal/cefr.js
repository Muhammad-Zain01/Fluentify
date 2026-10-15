// Estimate a CEFR level from the evaluator's 0–100 scores.
//
// Method: average grammar, vocabulary and fluency (ignoring missing ones) over
// recent assessments, then place that score in a band. Progress is how far the
// score is through its band; the rest is what remains to reach the next level.
// Bands start at these scores; they are a first calibration and easy to tune.
export const CEFR_LEVELS = [
  { code: 'A1', name: 'Beginner', min: 0 },
  { code: 'A2', name: 'Elementary', min: 20 },
  { code: 'B1', name: 'Intermediate', min: 35 },
  { code: 'B2', name: 'Upper intermediate', min: 50 },
  { code: 'C1', name: 'Advanced', min: 70 },
  { code: 'C2', name: 'Proficient', min: 85 },
]
const MAX_SCORE = 100
const SKILLS = ['grammar', 'vocabulary', 'fluency']

/** Mean of the available skill scores in one assessment, or null without any. */
export function overallScore(scores) {
  const values = SKILLS.map(skill => scores?.[skill]).filter(Number.isFinite)
  return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null
}

/** Mean overall score of the most recent assessments, so one bad session does not move the level. */
export function smoothedScore(assessments, recent = 5) {
  const values = assessments.slice(-recent).map(overallScore).filter(Number.isFinite)
  return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null
}

/** The level for a score, how far through it the learner is, and what is left to the next one. */
export function cefrLevel(score) {
  if (!Number.isFinite(score)) return null
  const clamped = Math.min(MAX_SCORE, Math.max(0, score))
  const index = CEFR_LEVELS.findLastIndex(level => clamped >= level.min)
  const level = CEFR_LEVELS[index]
  const next = CEFR_LEVELS[index + 1] || null
  const ceiling = next ? next.min : MAX_SCORE
  const progress = Math.round(((clamped - level.min) / (ceiling - level.min)) * 100)
  return {
    ...level,
    index,
    score: Math.round(clamped),
    progress: Math.min(100, progress),
    next,
    pointsToNext: next ? Math.max(0, Math.ceil(next.min - clamped)) : 0,
  }
}
