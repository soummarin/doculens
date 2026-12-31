import type { ExportRequest } from '@/types/api'

export type ExportFormat = ExportRequest['format']
export type ExportLayout = NonNullable<ExportRequest['layout']>

export const FORMATS: { value: ExportFormat; label: string; description: string }[] = [
  { value: 'xlsx', label: 'Excel workbook', description: 'Three sheets: documents, line items, and where each value was found' },
  { value: 'csv', label: 'CSV', description: 'One table that opens in any spreadsheet or accounting tool' },
  { value: 'json', label: 'JSON', description: 'Every field with its confidence, evidence and corrections' },
]

export const LAYOUTS: { value: ExportLayout; label: string; description: string }[] = [
  { value: 'documents', label: 'One row per document', description: 'Totals, dates and parties' },
  { value: 'line_items', label: 'One row per line item', description: 'Descriptions, quantities and prices' },
]
