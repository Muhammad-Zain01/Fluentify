import { changeLabel, levelChange, levelRemaining, reportComparison, STUDY_ROLES, studyPlanRows } from './presentation.js'

const METRIC_LABELS = {
  learner_messages: 'Learner messages',
  learner_words: 'Learner words',
  words_per_message: 'Words per message',
  filler_rate: 'Fillers per 100 words',
  vocabulary_variety: 'Vocabulary variety (moving-average type–token ratio, 0–1)',
  practice_words_used: 'Practice words used',
  practice_words_total: 'Total practice words',
  corrections: 'Corrections',
  repeat_mistakes: 'Repeat mistakes',
}

// Keep report text literal, including pipes and newlines inside Markdown tables.
function cell(value) {
  const text = value == null ? 'Not available'
    : Array.isArray(value) ? value.length ? value.map(item => typeof item === 'object' ? JSON.stringify(item) : item).join(', ') : 'None'
      : typeof value === 'object' ? JSON.stringify(value) : String(value)
  return text.replace(/[\\`*_{}[\]<>|#!]/g, '\\$&').replace(/\r\n?|\n/g, '<br>')
}

function table(headers, rows) {
  return [headers, headers.map(() => '---'), ...rows]
    .map(row => `| ${row.map(cell).join(' | ')} |`).join('\n')
}

function levelText(level) {
  return level ? `${level.code} (${level.name}), ${level.progress}% through; ${levelRemaining(level)}` : 'No evidence'
}

function dated(value) {
  const date = value ? new Date(value) : null
  return date && !Number.isNaN(date.getTime()) ? date.toISOString() : 'Not available'
}

/** Export the report currently displayed, including the data behind its charts. */
export function reportMarkdown(report, history = []) {
  if (report?.status !== 'completed') return ''
  const sections = ['# English performance report']
  const section = (title, body) => sections.push(`## ${title}\n\n${body}`)

  section('Report coverage', table(['Field', 'Value'], [
    ['Period start', dated(report.period_start)],
    ['Period end', dated(report.period_end)],
    ['Report completed', dated(report.completed_at)],
    ['Last learner message', dated(report.last_message_at)],
    ['Sessions', report.session_count],
    ['Learner messages', report.learner_messages],
    ['Learner words', report.learner_words],
  ]))

  section('Overall level', table(['Metric', 'Value'], [
    ['Displayed level', levelText(report.level)],
    ['Displayed CEFR value', report.level?.value],
    ['Measured CEFR value', report.measured_cefr],
  ]))
  section('Summary', report.summary ? cell(report.summary) : 'Not available')

  section('Skill scores', table(
    ['Skill', 'Score / 100', 'CEFR value', 'Level and progress', 'Score change since previous report (/100 points)', 'Assessment'],
    (report.skills ?? []).map(skill => [skill.label, skill.score, skill.cefr, levelText(skill.level),
      skill.change == null ? null : changeLabel(skill.change), skill.note]),
  ))

  section('Performance metrics', table(['Metric', 'Value'], Object.entries(report.metrics ?? {})
    .map(([key, value]) => [METRIC_LABELS[key] ?? key.replaceAll('_', ' '), value])))

  section('Recurring mistake patterns', report.top_patterns?.length
    ? table(['Pattern', 'Key', 'Detected findings'], report.top_patterns.map(item => [item.label, item.pattern, item.count]))
    : 'None recorded.')

  const plan = studyPlanRows(report)
  section('Study plan', plan.length
    ? table(['Skill', 'This week', 'Practice time', 'What to do'], plan.map(row => [row.label, STUDY_ROLES[row.role].label, `${row.time_share}%`, row.action]))
    : 'Not available.')
  section('What is working', report.strengths?.length ? report.strengths.map(item => [
    `### ${cell(item.title)}`,
    cell(item.detail),
    ...item.quotes.map(quote => `Example: ${cell(quote.quote)}`),
  ].join('\n\n')).join('\n\n') : 'None recorded.')
  section('Fix first', report.focus_areas?.length ? report.focus_areas.map((area, index) => [
    `### ${index + 1}. ${cell(area.title)}`,
    cell(area.why),
    ...area.practice.map(step => `- ${cell(step)}`),
    ...area.evidence.map(evidence => [
      `${cell(evidence.label)}: ${evidence.detected_examples} distinct quoted examples across ${evidence.session_count} conversations.${evidence.seen_previously ? ' Also in the previous report.' : ''}`,
      ...evidence.examples.map(example => `Example: ${cell(example.quote)}\n\nCorrection: ${cell(example.better)}`),
    ].join('\n\n')),
  ].join('\n\n')).join('\n\n') : 'No supported focus area identified.')

  const reports = [report, ...history.filter(item => item !== report
    && (item.id ? item.id !== report.id : item.completed_at !== report.completed_at))]
    .filter(item => item.status === 'completed' && item.level)
  const comparison = reportComparison(reports)
  if (comparison) {
    section('Level changes since the previous report', [
      `Compared with ${dated(comparison.previous.completed_at)}. 100 CEFR progress points = one whole level.`,
      table(['Metric', 'Previous CEFR value', 'Current CEFR value', 'Change (CEFR progress points)'],
        comparison.rows.map(row => [row.label, row.previous, row.latest,
          levelChange(row.previous, row.latest) == null ? null : changeLabel(levelChange(row.previous, row.latest))])),
    ].join('\n\n'))
  }
  if (reports.length) {
    const skills = new Map(reports.flatMap(item => (item.skills ?? []).map(skill => [skill.key, skill.label])))
    section('Report history', table(['Completed (UTC)', 'Overall CEFR value', ...[...skills.values()].map(label => `${label} CEFR value`)],
      [...reports].reverse().map(item => [dated(item.completed_at), item.level.value,
        ...[...skills.keys()].map(key => item.skills?.find(skill => skill.key === key)?.cefr)])))
  }
  return `${sections.join('\n\n')}\n`
}
