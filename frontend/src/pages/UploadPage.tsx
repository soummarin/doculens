import { ScanSearch, Upload } from 'lucide-react'
import { useState } from 'react'
import { isInProgress, useDocuments, useMeta, useSettings } from '@/api/queries'
import { Page, Section } from '@/components/layout/Page'
import { Button, ButtonLink } from '@/components/ui/Button'
import { FormField } from '@/components/ui/Form'
import { DropZone } from '@/features/upload/DropZone'
import { UploadRow } from '@/features/upload/UploadRow'
import { useUploads } from '@/features/upload/uploadContext'
import { formatBytes, plural } from '@/lib/format'

export function UploadPage() {
  const { items, add, remove, clear, send } = useUploads()
  const preferences = useSettings().data?.preferences
  const { data: meta } = useMeta()
  const [type, setType] = useState('')
  const [language, setLanguage] = useState('')

  const ids = items.flatMap((item) => (item.document ? [item.document.id] : []))
  const { data: live } = useDocuments({ id: ids, page_size: 100 }, { enabled: ids.length > 0 })
  const current = new Map(live?.items.map((document) => [document.id, document]))

  const limit = preferences?.max_upload_mb
  const tooLarge = (file: File) =>
    limit && file.size > limit * 1024 * 1024 ? `This file is larger than the ${limit} MB limit. You can raise it in Settings.` : undefined
  const ready = items.filter((item) => item.state === 'ready')
  const sendable = ready.filter((item) => !tooLarge(item.file))
  const documents = items.flatMap((item) => (item.document ? [current.get(item.document.id) ?? item.document] : []))
  const working = items.some((item) => item.state === 'sending') || documents.some((document) => isInProgress(document.status))
  const reviewable = documents.filter((document) => document.status === 'needs_review')
  const options = { document_type: type || undefined, language: language || undefined }
  const summary = [
    ready.length && `${plural(ready.length, 'file', 'files')} ready, ${formatBytes(ready.reduce((sum, item) => sum + item.file.size, 0))}`,
    reviewable.length && `${plural(reviewable.length, 'document is', 'documents are')} ready for review`,
  ].filter(Boolean)

  return (
    <Page
      title="Upload documents"
      intro="Files are copied into this workspace and read on this computer. Nothing is sent anywhere else."
      width="narrow"
    >
      <DropZone onFiles={add} limitMb={limit} compact={items.length > 0} />

      {items.length > 0 && (
        <>
          <Section
            title="Files"
            className="mt-8"
            aside={
              !working && (
                <Button size="sm" variant="quiet" onClick={clear}>
                  Clear list
                </Button>
              )
            }
          >
            <ul>
              {items.map((item) => (
                <UploadRow
                  key={item.id}
                  item={item}
                  problem={item.state === 'ready' ? tooLarge(item.file) : undefined}
                  live={item.document && current.get(item.document.id)}
                  onRemove={() => remove(item.id)}
                  onSend={() => send([item.id], options)}
                  onSendAnyway={() => send([item.id], { ...options, allow_duplicate: true })}
                />
              ))}
            </ul>
          </Section>

          {ready.length > 0 && (
            <fieldset className="mt-6 grid gap-4 sm:grid-cols-2">
              <legend className="sr-only">How to read these files</legend>
              <FormField label="Document type" hint="Choose one only if every file in this batch is the same type.">
                {(props) => (
                  <select {...props} className="control" value={type} onChange={(event) => setType(event.target.value)}>
                    <option value="">
                      {preferences?.default_document_type && preferences.default_document_type !== 'auto'
                        ? `Workspace default (${meta?.document_types.find((option) => option.type === preferences.default_document_type)?.label ?? ''})`
                        : 'Detect automatically'}
                    </option>
                    {meta?.document_types.map((option) => (
                      <option key={option.type} value={option.type}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                )}
              </FormField>
              <FormField label="Language" hint="Helps most with scanned pages.">
                {(props) => (
                  <select {...props} className="control" value={language} onChange={(event) => setLanguage(event.target.value)}>
                    <option value="">
                      {preferences?.default_language && preferences.default_language !== 'auto'
                        ? `Workspace default (${meta?.languages.find((option) => option.code === preferences.default_language)?.label ?? ''})`
                        : 'Detect automatically'}
                    </option>
                    {meta?.languages.map((option) => (
                      <option key={option.code} value={option.code}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                )}
              </FormField>
            </fieldset>
          )}

          <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
            <p role="status" className="figures text-ink-2">
              {working ? 'You can leave this page. Reading continues in the background.' : summary.join('. ')}
            </p>
            <div className="flex flex-wrap gap-2">
              {!working && reviewable.length > 0 && (
                <ButtonLink
                  to={reviewable.length === 1 ? `/review/${reviewable[0]!.id}` : '/review'}
                  variant={ready.length ? 'secondary' : 'primary'}
                  icon={ScanSearch}
                >
                  {reviewable.length === 1 ? 'Review document' : `Review ${reviewable.length} documents`}
                </ButtonLink>
              )}
              {ready.length > 0 && (
                <Button
                  variant="primary"
                  icon={Upload}
                  disabled={!sendable.length}
                  onClick={() =>
                    send(
                      sendable.map((item) => item.id),
                      options,
                    )
                  }
                >
                  Upload {plural(sendable.length, 'file', 'files')}
                </Button>
              )}
            </div>
          </div>
        </>
      )}
    </Page>
  )
}
