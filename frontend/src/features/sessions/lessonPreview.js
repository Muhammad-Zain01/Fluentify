// Presentation-only content from the supplied reference, never persisted as
// conversation history or reported as measured learning performance.
export const lessonPreview = {
  title: 'Common Phrases for Work',
  description: 'Practice professional phrases in a natural conversation.',
  phrases: [
    { text: 'as discussed', example: '“As discussed earlier…”' },
    { text: 'follow up', example: '“I’ll follow up with you…”' },
    { text: 'on the same page', example: '“We’re on the same page…”' },
    { text: 'touch base', example: '“Let’s touch base tomorrow.”' },
    { text: 'keep me posted', example: '“Keep me posted on any updates.”' },
  ],
  vocabulary: [
    { word: 'project', type: 'noun', meaning: 'a planned piece of work' },
    { word: 'deadline', type: 'noun', meaning: 'the time limit for completing something' },
    { word: 'update', type: 'noun', meaning: 'new information about progress' },
    { word: 'collaborate', type: 'verb', meaning: 'to work together with others' },
    { word: 'client', type: 'noun', meaning: 'a person or company you work for' },
  ],
  messages: [
    { role: 'assistant', time: '10:02 AM', text: 'Hi Zain! Let’s practice some common phrases for work.\n\nImagine you’re in a meeting with a colleague. Can you tell me how you would confirm that you both understand the plan?\nTry using the phrase “on the same page” in your response.' },
    { role: 'user', time: '10:03 AM', text: 'Sure! I just want to make sure we’re on the same page about the next steps.' },
    { role: 'assistant', time: '10:03 AM', text: 'Great! That sounds natural. 👏\n\nNow, a follow-up question. Your colleague asked you to send the report next week. How would you say that you’ll follow up after you finish it? Try using “follow up” in your answer.' },
    { role: 'user', time: '10:04 AM', text: 'I’ll send the report by Friday, and then follow up with you next week.' },
    { role: 'assistant', time: '10:04 AM', text: 'Perfect! Nice use of that phrase. 👍\n\nNext, let’s practice another useful phrase. How would you tell your colleague to keep you updated on the progress?\nTry using “keep me posted” in your response.' },
  ],
}

export function phraseMatches(messages) {
  const text = messages.filter(item => item.role === 'user').map(item => item.text).join(' ').toLowerCase()
  return lessonPreview.phrases.map(phrase => new RegExp(`\\b${phrase.text.replaceAll(' ', '\\s+')}\\b`, 'i').test(text))
}
