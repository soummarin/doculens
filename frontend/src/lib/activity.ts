import { STATUS_LABELS } from '@/components/ui/statusLabels'
import type { AuditEntry, DocumentStatus } from '@/types/api'
import { formatDay, formatNumber, type DateFormat } from './format'

/** A stored value as a person would write it. Rows are already summarised by the API. */
export function showValue(value: unknown, format: DateFormat): string {
  if (value === null || value === undefined || value === '') return 'blank'
  if (typeof value === 'number') return formatNumber(value)
  if (Array.isArray(value)) return value.map((item) => showValue(item, format)).join(', ')
  if (typeof value === 'object') return 'a different value'
  return formatDay(String(value), format).replaceAll('\n', ', ')
}

export interface Activity {
  /** Reads after the name of whoever did it, and before the name of the document. */
  text: string
  /** Stands in for the document's name where the document is already on screen. */
  object?: string
  detail?: string
  tone?: 'good' | 'bad'
}

export function describe(entry: AuditEntry, format: DateFormat): Activity {
  const detail = entry.note ?? undefined
  const object = 'this document'
  switch (entry.action) {
    case 'uploaded':
      return { text: 'uploaded', object }
    case 'processed':
      return { text: 'read', object, detail }
    case 'processing_failed':
      return { text: 'could not read', object, detail, tone: 'bad' }
    case 'reprocess_requested':
      return { text: 'asked for a new reading of', object, detail }
    case 'field_corrected':
      return {
        text: `changed ${entry.field_label ?? entry.field_name} in`,
        object,
        detail: `${showValue(entry.previous_value, format)} to ${showValue(entry.new_value, format)}`,
      }
    case 'approved':
      return { text: 'approved', object, detail, tone: 'good' }
    case 'rejected':
      return { text: 'rejected', object, detail }
    case 'reopened':
      return { text: 'reopened', object }
    case 'exported':
      return { text: 'exported', object, detail: entry.new_value ? `As ${String(entry.new_value)}` : undefined }
    case 'downloaded':
      return { text: 'downloaded the original of', object }
    case 'deleted':
      return { text: 'deleted', object, detail }
    case 'retention_applied':
      return { text: 'applied the retention rule to', object, detail }
    case 'workspace_cleared':
      return { text: 'cleared the workspace', detail }
    case 'status_changed':
      return { text: `set the status to ${(STATUS_LABELS[entry.new_value as unknown as DocumentStatus] ?? String(entry.new_value)).toLowerCase()}` }
    case 'settings_changed':
      return { text: `changed ${entry.field_label?.toLowerCase() ?? 'a setting'} in settings` }
    default:
      return { text: entry.action.replaceAll('_', ' '), object, detail }
  }
}
