import { useMeta } from '@/api/queries'
import { Section } from '@/components/layout/Page'
import { formatDate, type DateFormat } from '@/lib/format'
import { SettingRow } from './SettingRow'
import type { SectionProps } from './types'

const DATE_FORMATS: DateFormat[] = ['DD/MM/YYYY', 'MM/DD/YYYY', 'YYYY-MM-DD', 'D MMM YYYY']

export function GeneralSettings({ draft, set, errors }: SectionProps) {
  const { data: meta } = useMeta()
  const today = new Date().toISOString()
  return (
    <>
      <Section title="Workspace">
        <SettingRow label="Workspace name" error={errors.workspace_name}>
          {(props) => (
            <input
              {...props}
              type="text"
              maxLength={80}
              className="control"
              value={draft.workspace_name}
              onChange={(event) => set({ workspace_name: event.target.value })}
            />
          )}
        </SettingRow>
        <SettingRow
          label="Your name"
          description="Written next to the corrections and decisions you make. There are no accounts or passwords, so this is not proof of identity."
          error={errors.reviewer_name}
        >
          {(props) => (
            <input
              {...props}
              type="text"
              maxLength={80}
              autoComplete="name"
              className="control"
              placeholder="Local user"
              value={draft.reviewer_name}
              onChange={(event) => set({ reviewer_name: event.target.value })}
            />
          )}
        </SettingRow>
      </Section>
      <Section title="Reading and display" className="mt-10">
        <SettingRow label="Document language" description="Used when a document is uploaded without choosing a language.">
          {(props) => (
            <select
              {...props}
              className="control"
              value={draft.default_language}
              onChange={(event) => set({ default_language: event.target.value as typeof draft.default_language })}
            >
              <option value="auto">Detect automatically</option>
              {meta?.languages.map((language) => (
                <option key={language.code} value={language.code}>
                  {language.label}
                </option>
              ))}
            </select>
          )}
        </SettingRow>
        <SettingRow
          label="Date format"
          description="How dates are shown, and how a date such as 03/04/2026 is understood when the document does not make it clear."
        >
          {(props) => (
            <select
              {...props}
              className="control"
              value={draft.date_format}
              onChange={(event) => set({ date_format: event.target.value as DateFormat })}
            >
              {DATE_FORMATS.map((format) => (
                <option key={format} value={format}>
                  {format} ({formatDate(today, format)})
                </option>
              ))}
            </select>
          )}
        </SettingRow>
        <SettingRow label="Currency" description="Used to settle a symbol shared by several currencies, such as $.">
          {(props) => (
            <select {...props} className="control" value={draft.default_currency} onChange={(event) => set({ default_currency: event.target.value })}>
              {meta?.currencies.map((currency) => (
                <option key={currency.code} value={currency.code}>
                  {currency.code}, {currency.label}
                </option>
              ))}
            </select>
          )}
        </SettingRow>
      </Section>
    </>
  )
}
