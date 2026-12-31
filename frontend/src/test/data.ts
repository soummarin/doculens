/** Typed records for tests. Types come from the API schema, so a changed API breaks these first. */
import type {
  AnalyticsResponse,
  DashboardResponse,
  DocumentPage,
  DocumentSummary,
  Meta,
  Preferences,
  ReviewField,
  ReviewWorkspace,
  SettingsResponse,
  SystemStatus,
} from '@/types/api'

export const meta: Meta = {
  version: '1.0.0',
  document_types: [
    { type: 'invoice', label: 'Invoice', plural: 'Invoices' },
    { type: 'receipt', label: 'Receipt', plural: 'Receipts' },
    { type: 'contract', label: 'Contract', plural: 'Contracts' },
  ],
  languages: [
    { code: 'en', label: 'English' },
    { code: 'fr', label: 'French' },
    { code: 'ar', label: 'Arabic' },
  ],
  currencies: [
    { code: 'USD', label: 'US dollar' },
    { code: 'EUR', label: 'Euro' },
  ],
  confidence_bands: { high: 0.85, medium: 0.65 },
  confidence_note: 'Scores are estimates.',
}

export const preferences: Preferences = {
  workspace_name: 'Marlin Accounts',
  reviewer_name: 'Amina',
  default_language: 'auto',
  date_format: 'DD/MM/YYYY',
  default_currency: 'USD',
  default_document_type: 'auto',
  ocr_languages: ['en', 'fr', 'ar'],
  max_upload_mb: 25,
  max_pages: 50,
  local_model_enabled: false,
  local_model: null,
  retention_days: null,
  retention_scope: 'originals',
}

export const settings: SettingsResponse = { preferences, max_upload_mb_ceiling: 100, max_pages_ceiling: 300 }

export const status: SystemStatus = {
  version: '1.0.0',
  api: { status: 'ok', summary: 'Connected' },
  database: { status: 'ok', summary: 'SQLite is connected' },
  worker: { status: 'ok', summary: 'Running' },
  ocr: { status: 'ok', summary: 'Tesseract 5.5.6' },
  photo_ocr: { status: 'off', summary: 'Not in use (optional)' },
  local_model: { status: 'off', summary: 'Turned off' },
  languages: [
    { code: 'en', label: 'English', pack: 'eng', installed: true, enabled: true },
    { code: 'ar', label: 'Arabic', pack: 'ara', installed: false, enabled: true },
  ],
  other_language_packs: 0,
  local_models: [],
  selected_model: null,
  queue_length: 0,
  storage: { originals_bytes: 5_300_000, derived_bytes: 1_800_000, database_bytes: 464_000, documents: 2 },
}

export function document(change: Partial<DocumentSummary> = {}): DocumentSummary {
  return {
    id: 'doc-1',
    filename: 'invoice-1.pdf',
    mime_type: 'application/pdf',
    file_size: 3000,
    page_count: 1,
    document_type: 'invoice',
    status: 'needs_review',
    party: 'Halden Stationers',
    reference: 'HP-1',
    amount: 1571.36,
    currency: 'EUR',
    overall_confidence: 0.88,
    error_count: 0,
    warning_count: 0,
    error_message: null,
    is_sample: false,
    uploaded_at: '2026-05-04T09:00:00Z',
    processed_at: '2026-05-04T09:01:00Z',
    approved_at: null,
    job: null,
    match: null,
    ...change,
  }
}

export const page = (items: DocumentSummary[], change: Partial<DocumentPage> = {}): DocumentPage => ({
  items,
  total: items.length,
  page: 1,
  page_size: 20,
  pages: items.length ? 1 : 0,
  ...change,
})

export const emptyDashboard: DashboardResponse = {
  workspace_name: 'Marlin Accounts',
  totals: { documents: 0, processed: 0, in_progress: 0, needs_review: 0, approved: 0, rejected: 0, failed: 0 },
  trend: [],
  types: [],
  recent: [],
  activity: [],
  oldest_waiting: null,
}

export const dashboard: DashboardResponse = {
  ...emptyDashboard,
  totals: { documents: 6, processed: 5, in_progress: 0, needs_review: 3, approved: 2, rejected: 0, failed: 1 },
  trend: [{ start: '2026-05-04', end: '2026-05-04', processed: 5, failed: 1 }],
  types: [{ type: 'invoice', label: 'Invoices', count: 5 }],
  recent: [document()],
  activity: [
    {
      id: 1,
      document_id: 'doc-1',
      document_name: 'invoice-1.pdf',
      action: 'field_corrected',
      field_name: 'total_amount',
      field_label: 'Total',
      previous_value: 100 as never,
      new_value: 120 as never,
      note: null,
      performed_by: 'Amina',
      timestamp: '2026-05-04T09:05:00Z',
    },
  ],
  oldest_waiting: document(),
}

export function field(change: Partial<ReviewField> & Pick<ReviewField, 'name' | 'label'>): ReviewField {
  const value = change.value ?? null
  return {
    type: 'text',
    group: 'Details',
    required: false,
    hint: null,
    value,
    original_value: value,
    confidence: value === null ? null : 0.92,
    confidence_factors: value === null ? [] : [{ code: 'beside_label', label: 'Found directly beside its label', effect: 0.92 }],
    method: null,
    page: value === null ? null : 1,
    evidence_text: value === null ? null : `${change.label} ${String(value)}`,
    boxes: value === null ? [] : [{ page: 1, x: 0.1, y: 0.1, w: 0.2, h: 0.02, role: 'value' }],
    is_corrected: false,
    corrected_by: null,
    corrected_at: null,
    ...change,
  }
}

export function workspace(change: Partial<ReviewWorkspace> = {}): ReviewWorkspace {
  return {
    document: document(),
    classification: { type: 'invoice', method: 'rules', confidence: 0.95, signals: [{ label: 'the word “invoice”', points: 6 }] },
    language: 'en',
    requested_language: null,
    engine: 'rules',
    can_edit: true,
    file_available: true,
    pages: [{ page_number: 1, width: 595, height: 842, method: 'text', word_count: 90, ocr_confidence: null, straightened: false }],
    fields: [
      field({ name: 'invoice_number', label: 'Invoice number', required: true, value: 'HP-1' as never }),
      field({ name: 'invoice_date', label: 'Invoice date', type: 'date', required: true, value: '2026-03-04' as never }),
      field({ name: 'due_date', label: 'Due date', type: 'date' }),
      field({ name: 'total_amount', label: 'Total', type: 'amount', group: 'Amounts', required: true, value: 1571.36 as never }),
      field({
        name: 'line_items',
        label: 'Line items',
        type: 'line_items',
        group: 'Line items',
        value: [{ description: 'Paper', quantity: 2, unit_price: 10, amount: 20 }] as never,
        evidence_text: 'Paper 2 10.00 20.00',
      }),
    ],
    issues: [],
    warnings: [],
    decision: null,
    attempts: [],
    version: 1,
    ...change,
  }
}

export const analytics: AnalyticsResponse = {
  from_date: '2026-05-01',
  to_date: '2026-05-30',
  bucket: 'day',
  documents_uploaded: 6,
  attempts_finished: 6,
  processed: 5,
  documents_processed: 5,
  failed: 1,
  failure_rate: 1 / 6,
  average_duration_ms: 800,
  median_duration_ms: 400,
  timings: [
    { kind: 'digital' as const, runs: 3, median_ms: 49, average_ms: 60, slowest_ms: 90 },
    { kind: 'scanned' as const, runs: 2, median_ms: 2900, average_ms: 3100, slowest_ms: 3300 },
  ],
  decisions: 4,
  approved: 3,
  rejected: 1,
  approval_rate: 0.75,
  backlog: 2,
  oldest_waiting_since: '2026-05-04T09:00:00Z',
  corrected_fields: 1,
  series: [{ start: '2026-05-04', end: '2026-05-04', processed: 5, failed: 1 }],
  types: [{ type: 'invoice', label: 'Invoices', count: 5 }],
  corrections: [{ document_type: 'invoice', field_name: 'total_amount', field_label: 'Total', corrections: 1, extracted: 5 }],
}
