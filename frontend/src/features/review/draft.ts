import { formatDay, formatNumber, type DateFormat } from '@/lib/format'
import type { Clause, DatedNote, LineItem, ReviewField } from '@/types/api'

/** What the form holds for one field: text for simple fields, rows for structured ones. */
export type Draft = string | string[] | LineItem[] | Clause[] | DatedNote[]
export type Drafts = Record<string, Draft>

const STRUCTURED = ['line_items', 'text_list', 'clauses', 'dated_notes']
export const isStructured = (field: ReviewField) => STRUCTURED.includes(field.type)

/** The stored value as it is shown in the form, in the workspace's own formats. */
export function toDraft(field: ReviewField, value: unknown, format: DateFormat): Draft {
  if (isStructured(field)) {
    const rows = Array.isArray(value) ? value : []
    if (field.type !== 'dated_notes') return rows as Draft
    return (rows as DatedNote[]).map((row) => ({ ...row, date: formatDay(row.date, format) }))
  }
  if (value === null || value === undefined) return ''
  if (field.type === 'date') return formatDay(String(value), format)
  if (field.type === 'amount' && typeof value === 'number') return money(value)
  return String(value)
}

/** Two decimals always, so 1,571.00 can never be misread as 1.571. */
export const money = (value: number) => {
  const decimals = (String(value).split('.')[1] ?? '').length
  return formatNumber(value, Math.max(2, Math.min(6, decimals)))
}

export const sameDraft = (a: Draft, b: Draft) => JSON.stringify(a) === JSON.stringify(b)

/** Edits that differ from what is stored. The server checks and normalises them. */
export function changesOf(fields: ReviewField[], drafts: Drafts, format: DateFormat) {
  return fields
    .filter((field) => {
      const draft = drafts[field.name]
      return draft !== undefined && !sameDraft(draft, toDraft(field, field.value, format))
    })
    .map((field) => ({ name: field.name, value: drafts[field.name] as unknown as never }))
}
