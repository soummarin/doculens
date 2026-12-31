import { useState } from 'react'
import { useMeta, useReprocess } from '@/api/queries'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { FormField } from '@/components/ui/Form'
import { useToast } from '@/components/ui/toastContext'
import { plural } from '@/lib/format'
import type { DocumentSummary, ReprocessRequest } from '@/types/api'

/** Run the reading again, optionally with the type or language the software got wrong. */
export function ReprocessDialog({
  documents,
  corrected = false,
  onClose,
  onStarted,
}: {
  documents: DocumentSummary[]
  corrected?: boolean
  onClose: () => void
  onStarted?: () => void
}) {
  const { data: meta } = useMeta()
  const reprocess = useReprocess()
  const toast = useToast()
  const [type, setType] = useState('')
  const [language, setLanguage] = useState('')
  const [busy, setBusy] = useState(false)
  const reviewed = corrected || documents.some((document) => ['approved', 'rejected'].includes(document.status))

  const start = async () => {
    setBusy(true)
    const body = { document_type: type || undefined, language: language || undefined } as ReprocessRequest
    const results = await Promise.allSettled(documents.map((document) => reprocess.mutateAsync({ id: document.id, ...body })))
    const refused = results.find((result) => result.status === 'rejected')
    const started = results.filter((result) => result.status === 'fulfilled').length
    if (started) toast.success(started === 1 ? 'Processing again' : `Processing ${plural(started, 'document', 'documents')} again`)
    if (refused) toast.error(refused.reason)
    setBusy(false)
    if (started) {
      onStarted?.()
      onClose()
    }
  }

  return (
    <Dialog
      open
      onClose={onClose}
      title={documents.length === 1 ? 'Process this document again?' : `Process ${documents.length} documents again?`}
      description={
        reviewed
          ? 'The fields will be read again from the original file. Corrections and decisions made so far are replaced, and stay visible in the history.'
          : 'The fields will be read again from the original file.'
      }
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" onClick={() => void start()} busy={busy}>
            Process again
          </Button>
        </>
      }
    >
      <div className="grid gap-4 pt-1 sm:grid-cols-2">
        <FormField label="Document type">
          {(props) => (
            <select {...props} className="control" value={type} onChange={(event) => setType(event.target.value)}>
              <option value="">Same as before</option>
              <option value="auto">Detect again</option>
              {meta?.document_types.map((option) => (
                <option key={option.type} value={option.type}>
                  {option.label}
                </option>
              ))}
            </select>
          )}
        </FormField>
        <FormField label="Language">
          {(props) => (
            <select {...props} className="control" value={language} onChange={(event) => setLanguage(event.target.value)}>
              <option value="">Same as before</option>
              <option value="auto">Detect again</option>
              {meta?.languages.map((option) => (
                <option key={option.code} value={option.code}>
                  {option.label}
                </option>
              ))}
            </select>
          )}
        </FormField>
      </div>
    </Dialog>
  )
}
