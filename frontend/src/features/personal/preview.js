// Placeholder numbers for the Personal dashboard until progress tracking is
// built. Everything here is sample data; cards using it are labelled "Preview".
// Real memory and mistake groups come from /api/memories instead.

export const previewAssessments = [
  { date: '2026-08-24', grammar: 44, vocabulary: 40, fluency: 42 },
  { date: '2026-08-31', grammar: 47, vocabulary: 43, fluency: 45 },
  { date: '2026-09-07', grammar: 49, vocabulary: 47, fluency: 46 },
  { date: '2026-09-14', grammar: 52, vocabulary: 49, fluency: 50 },
  { date: '2026-09-21', grammar: 55, vocabulary: 51, fluency: 52 },
  { date: '2026-09-28', grammar: 57, vocabulary: 53, fluency: 55 },
  { date: '2026-10-05', grammar: 60, vocabulary: 55, fluency: 57 },
  { date: '2026-10-12', grammar: 62, vocabulary: 57, fluency: 59 },
]

export const previewSkillChange = { grammar: 3, vocabulary: 2, fluency: 4 }

export const previewActivity = {
  minutesThisWeek: 96,
  weeklyGoalMinutes: 105,
  streakDays: 6,
  sessionsThisMonth: 18,
}

// Finer skills inside grammar, vocabulary and fluency, 0–100.
export const previewSubskills = [
  { skill: 'grammar', name: 'Verb tenses', score: 58 },
  { skill: 'grammar', name: 'Sentence structure', score: 66 },
  { skill: 'vocabulary', name: 'Word choice', score: 54 },
  { skill: 'vocabulary', name: 'Collocations', score: 49 },
  { skill: 'fluency', name: 'Connecting ideas', score: 61 },
  { skill: 'fluency', name: 'Complete answers', score: 57 },
]

export const previewMilestones = [
  { code: 'A2', date: '2026-06-02' },
  { code: 'B1', date: '2026-08-31' },
  { code: 'B2', date: '2026-09-28' },
]
