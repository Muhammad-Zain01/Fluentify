// Presentation-only fixtures. Never write these to session storage or tutor context.
export const dashboardPreview = {
  metrics: [
    { title: 'Total Sessions', value: 28, trend: '+12%', tone: 'primary', icon: 'sessions', history: [14, 16, 15, 19, 21, 20, 25, 28] },
    { title: 'Speaking Score', value: 78, suffix: '/ 100', trend: '+6%', tone: 'error', icon: 'speaking', history: [28, 41, 45, 52, 57, 63, 72, 78] },
    { title: 'Grammar Accuracy', value: 86, suffix: '%', trend: '+4%', tone: 'success', icon: 'grammar', history: [74, 76, 75, 79, 81, 80, 84, 86] },
    { title: 'Vocabulary Learned', value: 342, trend: '+18%', tone: 'purple', icon: 'vocabulary', history: [180, 205, 224, 251, 270, 296, 318, 342] },
  ],
  scores: [28, 41, 45, 52, 57, 63, 72, 78],
  categories: [
    { name: 'Conversation', value: 38 },
    { name: 'Pronunciation', value: 22 },
    { name: 'Grammar', value: 18 },
    { name: 'Listening', value: 12 },
    { name: 'Vocabulary', value: 10 },
  ],
  vocabulary: [
    { name: 'Nouns', value: 42, description: 'project, deadline, client' },
    { name: 'Verbs', value: 28, description: 'collaborate, describe, improve' },
    { name: 'Adjectives', value: 18, description: 'confident, clear, professional' },
    { name: 'Phrases', value: 12, description: 'touch base, follow up, on the same page' },
  ],
  lessons: [
    { title: 'Everyday Conversations', description: 'Practice real-life English dialogues', when: 'Today', time: '10:00 AM', tone: 'primary', icon: 'conversation' },
    { title: 'Business English Basics', description: 'Learn useful phrases for work', when: 'Tomorrow', time: '11:00 AM', tone: 'warning', icon: 'business' },
    { title: 'Travel and Culture', description: 'Talk about your travel experiences', when: 'In 3 days', time: '10:00 AM', tone: 'purple', icon: 'travel' },
  ],
  sessions: [
    { title: 'Ordering Food at a Restaurant', daysAgo: 1, duration: 15, score: 82, icon: 'conversation' },
    { title: 'Talking About Your Hobbies', daysAgo: 3, duration: 12, score: 76, icon: 'hobbies' },
    { title: 'Job Interview Practice', daysAgo: 6, duration: 18, score: 80, icon: 'conversation' },
    { title: 'Describing a City', daysAgo: 8, duration: 14, score: 71, icon: 'business' },
  ],
}

export function previewProgress(now, weeks = 8) {
  return dashboardPreview.scores.map((score, index) => {
    const date = new Date(now)
    date.setDate(date.getDate() - (7 - index) * 7)
    return { score, label: date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }) }
  }).slice(-weeks)
}
