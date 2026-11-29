// The date and time styles used across the app, in the browser's own language.
export const shortDate = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' })
export const fullDate = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
export const clockTime = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' })
