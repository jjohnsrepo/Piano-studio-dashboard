export const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
]

export function formatDate(dateStr) {
  if (!dateStr) return '—'
  const [year, month, day] = dateStr.split('-').map(Number)
  const date = new Date(year, month - 1, day)
  return date.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
}

export function todayISO() {
  const d = new Date()
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

export function mondayOfWeekISO(input) {
  const d = new Date(input)
  const local = new Date(d.getFullYear(), d.getMonth(), d.getDate())
  const day = local.getDay()
  const diff = day === 0 ? -6 : 1 - day
  local.setDate(local.getDate() + diff)
  const y = local.getFullYear()
  const m = String(local.getMonth() + 1).padStart(2, '0')
  const dd = String(local.getDate()).padStart(2, '0')
  return `${y}-${m}-${dd}`
}

export function billingYearForDate(input) {
  return Number(mondayOfWeekISO(input).slice(0, 4))
}

export function isThisWeek(dateStr) {
  if (!dateStr) return false
  const [year, month, day] = dateStr.split('-').map(Number)
  const lessonMonday = mondayOfWeekISO(new Date(year, month - 1, day))
  const todayMonday = mondayOfWeekISO(new Date())
  return lessonMonday === todayMonday
}
