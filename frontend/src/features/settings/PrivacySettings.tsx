import { Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useClearWorkspace, useSystemStatus } from '@/api/queries'
import { Section } from '@/components/layout/Page'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { FormField } from '@/components/ui/Form'
import { useToast } from '@/components/ui/toastContext'
import { formatBytes, plural } from '@/lib/format'
import type { Preferences } from '@/types/api'
import { SettingRow } from './SettingRow'
import type { SectionProps } from './types'

export function PrivacySettings({ draft, set, savedName }: SectionProps & { savedName: string }) {
  const storage = useSystemStatus().data?.storage
  const [clearing, setClearing] = useState(false)
  return (
    <>
      <Section title="Where documents are kept">
        <p className="max-w-prose pt-3 text-ink-2">
          Files, page images, extracted text and corrections are stored in a folder on this computer. DocuLens has no cloud service and sends no usage
          data. Anyone who can sign in to this computer account can open that folder, because the files are not encrypted by DocuLens.
        </p>
        <dl className="figures mt-4 grid max-w-xl grid-cols-3 gap-4 border-y border-rule py-3">
          <Amount label="Documents" value={storage ? String(storage.documents) : ''} />
          <Amount label="Original files" value={storage ? formatBytes(storage.originals_bytes) : ''} />
          <Amount label="Page images and records" value={storage ? formatBytes(storage.derived_bytes + (storage.database_bytes ?? 0)) : ''} />
        </dl>
      </Section>
      <Section title="Retention" className="mt-10">
        <SettingRow
          label="Remove old documents"
          description="Counted from the day a document was approved or rejected. Documents still waiting for review are never removed."
        >
          {(props) => (
            <select
              {...props}
              className="control"
              value={draft.retention_days ?? ''}
              onChange={(event) => set({ retention_days: (Number(event.target.value) || null) as Preferences['retention_days'] })}
            >
              <option value="">Keep everything</option>
              <option value="30">After 30 days</option>
              <option value="90">After 90 days</option>
              <option value="180">After 6 months</option>
              <option value="365">After 1 year</option>
              <option value="730">After 2 years</option>
            </select>
          )}
        </SettingRow>
        <SettingRow
          label="What to remove"
          description={
            draft.retention_scope === 'originals'
              ? 'The original file and its page images are removed. The approved fields and history stay.'
              : 'The file, its page images, the fields and the corrections are all removed.'
          }
        >
          {(props) => (
            <select
              {...props}
              className="control"
              disabled={!draft.retention_days}
              value={draft.retention_scope}
              onChange={(event) => set({ retention_scope: event.target.value as Preferences['retention_scope'] })}
            >
              <option value="originals">Original files only</option>
              <option value="documents">Whole documents</option>
            </select>
          )}
        </SettingRow>
      </Section>
      <Section title="Clear workspace" className="mt-10">
        <div className="flex flex-wrap items-center justify-between gap-4 py-4">
          <p className="max-w-prose text-ink-2">
            Delete every document, field, correction and review. Settings are kept. To delete single documents, use the Documents page.
          </p>
          <Button icon={Trash2} className="text-crimson!" onClick={() => setClearing(true)}>
            Clear workspace
          </Button>
        </div>
      </Section>
      {clearing && <ClearDialog name={savedName} count={storage?.documents} onClose={() => setClearing(false)} />}
    </>
  )
}

function Amount({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-sm text-ink-2">{label}</dt>
      <dd className="mt-0.5 text-lg font-semibold">{value || '\u00a0'}</dd>
    </div>
  )
}

function ClearDialog({ name, count, onClose }: { name: string; count?: number; onClose: () => void }) {
  const [typed, setTyped] = useState('')
  const clear = useClearWorkspace()
  const toast = useToast()
  return (
    <Dialog
      open
      onClose={onClose}
      title="Clear this workspace?"
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button
            variant="danger"
            disabled={typed.trim() !== name}
            busy={clear.isPending}
            onClick={() =>
              clear.mutate(typed.trim(), {
                onSuccess: ({ deleted }) => {
                  toast.success(`Workspace cleared. ${plural(deleted, 'document', 'documents')} deleted.`)
                  onClose()
                },
                onError: toast.error,
              })
            }
          >
            Clear workspace
          </Button>
        </>
      }
    >
      <p className="mb-4 text-ink-2">
        {count === undefined ? 'Every document' : plural(count, 'document', 'documents')} and all related records will be deleted from this computer.
        This cannot be undone, and approved records you have not exported will be lost.
      </p>
      <FormField label={`Type “${name}” to confirm`}>
        {(props) => (
          <input {...props} type="text" autoComplete="off" className="control" value={typed} onChange={(event) => setTyped(event.target.value)} />
        )}
      </FormField>
    </Dialog>
  )
}
