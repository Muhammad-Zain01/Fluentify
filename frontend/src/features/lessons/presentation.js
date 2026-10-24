// How lessons are labelled and grouped in the UI. Lessons, their progress and
// the study plan come from the backend (`/api/lessons`, `/api/study-plans`).

export const LESSON_FAMILIES = [
  { value: 'fix', label: 'Fix mistakes', short: 'Fix', tone: 'success', description: 'Repair one recurring mistake with clues and repetition.' },
  { value: 'grow', label: 'Vocabulary & expressions', short: 'Grow', tone: 'purple', description: 'Learn vocabulary, phrasal verbs and richer expressions, then use them independently.' },
  { value: 'style', label: 'Conversation styles', short: 'Style', tone: 'primary', description: 'Say it in the right tone: business, casual, polite.' },
  { value: 'roleplay', label: 'Role-plays', short: 'Role-play', tone: 'warning', description: 'Handle real situations, then replay your weakest moment.' },
]

export const LESSON_LEVELS = { A2: 'Elementary', B1: 'Intermediate', B2: 'Upper intermediate', C1: 'Advanced' }

export const LESSON_TRACKS = {
  vocabulary: 'Vocabulary in context', phrasal_verbs: 'Phrasal verbs', expressions: 'Advanced expressions',
  precise_verbs: 'Precise verbs', collocations: 'Collocations', conversations: 'Challenging conversations',
  tone: 'Tone and social judgment', grammar: 'Advanced grammar', challenges: 'Integrated challenges', foundation: 'Foundation',
}

export const LESSON_LENGTHS = [10, 15, 20]

export const LESSON_SITUATIONS = [
  { value: 'everyday', label: 'Everyday life' },
  { value: 'work', label: 'Work' },
  { value: 'travel', label: 'Travel' },
  { value: 'interview', label: 'Job interview' },
]

export const LESSON_INTENSITY = [
  { value: 'gentle', label: 'Gentle' },
  { value: 'standard', label: 'Standard' },
  { value: 'challenging', label: 'Challenging' },
]

export const PLAN_SIZES = [3, 5, 7]

export function familyInfo(value) {
  return LESSON_FAMILIES.find(family => family.value === value) || { value, label: 'Lesson', short: 'Lesson', tone: 'neutral', description: '' }
}

export function minutesLabel(minutes) {
  return `${minutes} min`
}

/** Library lessons filtered by family and a title / goal search. */
export function filterLessons(items, { family = 'all', query = '', level = 'all', track = 'all' } = {}) {
  const needle = query.trim().toLowerCase()
  return items.filter(lesson => (family === 'all' || lesson.family === family)
    && (level === 'all' || lesson.level === level)
    && (track === 'all' || (lesson.track || 'foundation') === track)
    && (!needle || `${lesson.title} ${lesson.goal} ${lesson.unit || ''} ${(lesson.expressions || []).join(' ')}`.toLowerCase().includes(needle)))
    .sort((a, b) => (a.sequence || Number.MAX_SAFE_INTEGER) - (b.sequence || Number.MAX_SAFE_INTEGER))
}

/** Whether targets are hidden now: only lessons that require independent use, during their unhelped task. */
export function unhelpedLessonTask(state, lesson) {
  if (state.complete || !(lesson?.success?.independent_distinct > 0)) return false
  return state.phase?.key === (lesson.family === 'roleplay' ? 'roleplay' : 'check')
}

/** The main action for a lesson: continue an open attempt, review when due, practise again, or start. */
export function lessonAction(status) {
  if (status?.open?.percent > 0) return 'Continue'
  if (status?.review?.due) return 'Review now'
  if (status?.completed) return 'Practise again'
  return 'Start lesson'
}

/** What starting a lesson card does: reopen its attempt, start a due review, or start a new attempt. */
export function startChoice(status) {
  if (status?.open?.percent > 0) return { resume: status.open.session_id }
  return { kind: status?.review?.due ? 'review' : 'lesson' }
}

export function summarizeLessons(lessons) {
  return lessons.reduce((summary, lesson) => {
    const status = lesson.status
    if (status.completed) summary.completed += 1
    else if (status.open?.percent > 0) summary.inProgress += 1
    if (status.review?.mastered) summary.mastered += 1
    if (lesson.custom) summary.custom += 1
    return summary
  }, { completed: 0, inProgress: 0, mastered: 0, custom: 0 })
}

export function reviewLabel(review) {
  if (!review) return null
  if (review.mastered) return 'Mastered'
  if (review.due) return 'Review due'
  return `Next review ${formatShortDate(review.next_review_on)}`
}

export function formatShortDate(isoDate) {
  if (!isoDate) return ''
  const [year, month, day] = isoDate.split('-').map(Number)
  return new Date(year, month - 1, day).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

/** The plan's day for today, or the first day when the plan starts later. */
export function planToday(plan) {
  if (!plan) return null
  const index = Math.min(Math.max(plan.today, 1), plan.days) - 1
  return plan.schedule[index] || null
}

export function slotLabel(slot) {
  if (slot.kind === 'review') return slot.review_stage ? `Review ${slot.review_stage}` : 'Review'
  return 'New'
}

/** Time against the lesson's usual length; the clock is the session's active practice time. */
export function lessonTiming(minutes, elapsedSeconds) {
  const estimate = minutes * 60
  return {
    estimate,
    percent: Math.min(100, (elapsedSeconds / estimate) * 100),
    remainingMinutes: Math.max(0, Math.ceil((estimate - elapsedSeconds) / 60)),
    over: elapsedSeconds > estimate,
  }
}

/** The learner's local date (YYYY-MM-DD), so plan days and due reviews match their calendar. */
export function localToday(now = new Date()) {
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}
