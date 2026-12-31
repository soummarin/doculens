import { useMeta, useSystemStatus } from '@/api/queries'
import { Section } from '@/components/layout/Page'
import { Notice } from '@/components/ui/Feedback'
import { Checkbox } from '@/components/ui/Form'
import { formatBytes } from '@/lib/format'
import type { Preferences } from '@/types/api'
import { SettingRow } from './SettingRow'
import type { SectionProps } from './types'

export function ProcessingSettings({ draft, set, errors, limits }: SectionProps) {
  const { data: meta } = useMeta()
  const { data: status } = useSystemStatus()
  const models = status?.local_models ?? []
  const missingModel = draft.local_model && !models.some((model) => model.name === draft.local_model)

  return (
    <>
      <Section title="Documents">
        <SettingRow label="Document type" description="Used when a document is uploaded without choosing a type.">
          {(props) => (
            <select
              {...props}
              className="control"
              value={draft.default_document_type}
              onChange={(event) => set({ default_document_type: event.target.value as Preferences['default_document_type'] })}
            >
              <option value="auto">Detect automatically</option>
              {meta?.document_types.map((type) => (
                <option key={type.type} value={type.type}>
                  {type.label}
                </option>
              ))}
            </select>
          )}
        </SettingRow>
        <SettingRow label="Largest file, in MB" description={`Between 1 and ${limits.max_upload_mb_ceiling}.`} error={errors.max_upload_mb}>
          {(props) => (
            <input
              {...props}
              type="number"
              min={1}
              max={limits.max_upload_mb_ceiling}
              className="control figures"
              value={draft.max_upload_mb || ''}
              onChange={(event) => set({ max_upload_mb: event.target.valueAsNumber || 0 })}
            />
          )}
        </SettingRow>
        <SettingRow label="Most pages in one document" description={`Between 1 and ${limits.max_pages_ceiling}.`} error={errors.max_pages}>
          {(props) => (
            <input
              {...props}
              type="number"
              min={1}
              max={limits.max_pages_ceiling}
              className="control figures"
              value={draft.max_pages || ''}
              onChange={(event) => set({ max_pages: event.target.valueAsNumber || 0 })}
            />
          )}
        </SettingRow>
      </Section>

      <Section title="Text recognition (OCR)" className="mt-10">
        {status && status.ocr.status !== 'ok' && (
          <Notice tone="warning" title={status.ocr.summary} className="mt-4">
            {status.ocr.detail}
          </Notice>
        )}
        <fieldset className="grid gap-x-10 gap-y-2 border-b border-rule py-4 sm:grid-cols-[minmax(0,1fr)_17rem]">
          <legend className="contents">
            <span>
              <span className="block font-medium">Languages to recognise</span>
              <span className="mt-0.5 block max-w-prose text-sm text-ink-2">
                Used for scans and photos. Fewer languages are faster and make fewer mistakes.
              </span>
            </span>
          </legend>
          <div className="flex flex-col gap-2">
            {(status?.languages ?? meta?.languages.map((language) => ({ ...language, installed: true })) ?? []).map((language) => (
              <label key={language.code} className="flex items-center gap-2.5">
                <Checkbox
                  checked={draft.ocr_languages.includes(language.code)}
                  onChange={(event) =>
                    set({
                      ocr_languages: event.target.checked
                        ? [...draft.ocr_languages, language.code]
                        : draft.ocr_languages.filter((code) => code !== language.code),
                    })
                  }
                />
                {language.label}
                {!language.installed && <span className="text-sm text-crimson">Not installed</span>}
              </label>
            ))}
            {errors.ocr_languages && (
              <p role="alert" className="text-sm text-crimson">
                {errors.ocr_languages}
              </p>
            )}
          </div>
        </fieldset>
      </Section>

      <Section title="Local language model" className="mt-10">
        <p className="max-w-prose pt-3 text-ink-2">
          Optional. When a field is missing or the type is unclear, a model running in Ollama on this computer can suggest an answer. It must quote
          the line of the document it used, and its suggestions are always marked for checking.
        </p>
        <SettingRow
          label="Use a local model"
          description={status && [status.local_model.summary, status.local_model.detail].filter(Boolean).join('. ')}
        >
          {(props) => (
            <label className="flex h-9 items-center gap-2.5">
              <Checkbox
                {...props}
                checked={draft.local_model_enabled}
                onChange={(event) => set({ local_model_enabled: event.target.checked, local_model: draft.local_model ?? models[0]?.name ?? null })}
              />
              {draft.local_model_enabled ? 'On' : 'Off'}
            </label>
          )}
        </SettingRow>
        <SettingRow label="Model" description="Only models that run entirely on this computer are listed." error={errors.local_model}>
          {(props) => (
            <select
              {...props}
              className="control"
              disabled={!draft.local_model_enabled || (!models.length && !draft.local_model)}
              value={draft.local_model ?? ''}
              onChange={(event) => set({ local_model: event.target.value || null })}
            >
              <option value="">{models.length ? 'Choose a model' : 'No models found'}</option>
              {missingModel && <option value={draft.local_model!}>{draft.local_model} (not found)</option>}
              {models.map((model) => (
                <option key={model.name} value={model.name}>
                  {model.name}
                  {model.size_bytes ? `, ${formatBytes(model.size_bytes)}` : ''}
                </option>
              ))}
            </select>
          )}
        </SettingRow>
      </Section>
    </>
  )
}
