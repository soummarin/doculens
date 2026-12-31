/** Short names for the types generated from the API schema (`npm run types`). */
import type { components } from './schema'

type S = components['schemas']

export type AnalyticsResponse = S['AnalyticsResponse']
export type Attempt = S['Attempt']
export type AuditEntry = S['AuditEntry']
export type CheckResult = S['CheckResult']
export type ConfidenceFactor = S['ConfidenceFactor']
export type DashboardResponse = S['DashboardResponse']
export type DayCount = S['DayCount']
export type DocumentStatus = S['DocumentStatus']
export type DocumentSummary = S['DocumentSummary']
export type DocumentType = S['DocumentType']
export type EvidenceBox = S['EvidenceBox']
export type ExportRequest = S['ExportRequest']
export type FieldChange = S['FieldChange']
export type Issue = S['IssueOut']
export type Meta = S['Meta']
export type DocumentPage = S['Page_DocumentSummary_']
export type PageInfo = S['PageInfo']
export type PageText = S['PageText']
export type Preferences = Required<S['Preferences']>
export type QueueNeighbours = S['QueueNeighbours']
export type ReprocessRequest = S['ReprocessRequest']
export type ReviewField = S['ReviewField']
export type ReviewWorkspace = S['ReviewWorkspace']
export type SamplesResponse = S['SamplesResponse']
export type SettingsResponse = Omit<S['SettingsResponse'], 'preferences'> & { preferences: Preferences }
export type SystemStatus = S['SystemStatus']
export type Totals = S['Totals']
export type TypeCount = S['TypeCount']
export type UploadResponse = S['UploadResponse']

export interface LineItem {
  description: string
  quantity: number | string | null
  unit_price: number | string | null
  amount: number | string | null
  code?: string
}
export interface Clause {
  heading: string
  category: string
  text: string
  page?: number
}
export interface DatedNote {
  date: string
  context: string
  page?: number
}
