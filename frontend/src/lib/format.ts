import type { Preferences } from '@/types/api'

export type DateFormat = Preferences['date_format']

const pad = (value: number) => String(value).padStart(2, '0')
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

function arrange(year: number, month: number, day: number, format: DateFormat) {
  switch (format) {
    case 'MM/DD/YYYY':
      return `${pad(month)}/${pad(day)}/${year}`
    case 'YYYY-MM-DD':
      return `${year}-${pad(month)}-${pad(day)}`
    case 'D MMM YYYY':
      return `${day} ${MONTHS[month - 1]} ${year}`
    default:
      return `${pad(day)}/${pad(month)}/${year}`
  }
}

/** A calendar date printed in a document. It has no time zone, so none is applied. */
export function formatDay(iso: string | null | undefined, format: DateFormat) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso ?? '')
  return match ? arrange(Number(match[1]), Number(match[2]), Number(match[3]), format) : (iso ?? '')
}

export function formatDate(timestamp: string | null | undefined, format: DateFormat) {
  if (!timestamp) return ''
  const date = new Date(timestamp)
  return arrange(date.getFullYear(), date.getMonth() + 1, date.getDate(), format)
}

export function formatTime(timestamp: string) {
  const date = new Date(timestamp)
  return `${pad(date.getHours())}:${pad(date.getMinutes())}`
}

export const formatDateTime = (timestamp: string, format: DateFormat) => `${formatDate(timestamp, format)}, ${formatTime(timestamp)}`

/** "Just now", "12 minutes ago", "Yesterday", then the date. */
export function formatRelative(timestamp: string, format: DateFormat, now = new Date()) {
  const then = new Date(timestamp)
  const seconds = (now.getTime() - then.getTime()) / 1000
  if (seconds < 45) return 'Just now'
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) return plural(minutes, 'minute', 'minutes') + ' ago'
  const days = Math.round((startOfDay(now) - startOfDay(then)) / 86_400_000)
  if (days <= 0) return plural(Math.round(minutes / 60), 'hour', 'hours') + ' ago'
  if (days === 1) return `Yesterday, ${formatTime(timestamp)}`
  if (days < 7) return `${days} days ago`
  return formatDate(timestamp, format)
}

const startOfDay = (date: Date) => new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime()

/** Local calendar day as YYYY-MM-DD, for date inputs and query parameters. */
export const isoDay = (date: Date) => `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`

export function formatMoney(amount: number | null | undefined, currency: string | null | undefined) {
  if (amount === null || amount === undefined) return ''
  if (!currency) return formatNumber(amount, 2)
  try {
    return new Intl.NumberFormat('en-GB', { style: 'currency', currency, currencyDisplay: 'narrowSymbol' }).format(amount) + suffix(currency)
  } catch {
    return `${formatNumber(amount, 2)} ${currency}`
  }
}

// "$" is shared by several currencies, so the code is added unless the symbol is unmistakable.
const DISTINCT = new Set(['EUR', 'GBP', 'INR', 'TRY'])
function suffix(currency: string) {
  const symbol = new Intl.NumberFormat('en-GB', { style: 'currency', currency, currencyDisplay: 'narrowSymbol' })
    .formatToParts(0)
    .find((part) => part.type === 'currency')?.value
  return DISTINCT.has(currency) || symbol === currency ? '' : ` ${currency}`
}

export function formatNumber(value: number, decimals?: number) {
  return new Intl.NumberFormat('en-GB', { minimumFractionDigits: decimals, maximumFractionDigits: decimals ?? 6 }).format(value)
}

export function formatBytes(bytes: number) {
  if (bytes < 1000) return `${bytes} B`
  const units = ['KB', 'MB', 'GB', 'TB']
  let value = bytes / 1000
  let unit = 0
  while (value >= 999.5 && unit < units.length - 1) {
    value /= 1000
    unit += 1
  }
  return `${value < 10 ? value.toFixed(1) : Math.round(value)} ${units[unit]}`
}

export function formatDuration(ms: number | null | undefined) {
  if (ms === null || ms === undefined) return ''
  if (ms < 1000) return `${Math.round(ms)} ms`
  const seconds = ms / 1000
  if (seconds < 60) return `${seconds < 10 ? seconds.toFixed(1) : Math.round(seconds)} s`
  return `${Math.floor(seconds / 60)} min ${Math.round(seconds % 60)} s`
}

export const formatPercent = (ratio: number | null | undefined) => (ratio === null || ratio === undefined ? '' : `${Math.round(ratio * 100)}%`)

export const plural = (count: number, one: string, many: string) => `${formatNumber(count)} ${count === 1 ? one : many}`

export const isArabic = (text: string | null | undefined) => /[\u0600-\u06ff]/.test(text ?? '')

const KINDS: Record<string, string> = {
  'application/pdf': 'PDF',
  'image/png': 'PNG',
  'image/jpeg': 'JPEG',
  'image/tiff': 'TIFF',
}
export const kindLabel = (mime: string) => KINDS[mime] ?? 'File'
