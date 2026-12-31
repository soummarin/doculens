import type { ReactNode } from 'react'
import { useAttempts, useHistory, usePageText } from '@/api/queries'
import { Timeline } from '@/components/Timeline'
import { Confidence } from '@/components/ui/Confidence'
import { ErrorState, LoadingRegion, Skeleton } from '@/components/ui/Feedback'
import { STATUS_LABELS } from '@/components/ui/statusLabels'
import { useFormat, useTypeLabels } from '@/hooks/usePreferences'
import { formatBytes, formatDuration, formatPercent, kindLabel, plural } from '@/lib/format'
import type { Attempt, ReviewWorkspace } from '@/types/api'

const Lines = ({ label }: { label: string }) => (
  <LoadingRegion label={label} className="flex flex-col gap-2.5 pt-4">
    {[90, 75, 82, 60, 88].map((width) => (
      <Skeleton key={width} className="h-4" />
    ))}
  </LoadingRegion>
)

export function TextPanel({ id }: { id: string }) {
  const { data, error, refetch } = usePageText(id, true)
  if (error) return <ErrorState error={error} title="The text could not be loaded" onRetry={() => void refetch()} />
  if (!data) return <Lines label="Loading text" />
  return (
    <div className="flex flex-col gap-6 pt-4">
      {data.map((page) => (
        <section key={page.page_number} aria-label={`Text of page ${page.page_number}`}>
          <h3 className="border-b border-rule pb-1.5 text-sm text-ink-2">
            Page {page.page_number}, {readBy(page.method)}
          </h3>
          {page.text.trim() ? (
            <p dir="auto" className="pt-3 font-source text-base leading-relaxed break-words whitespace-pre-wrap">
              {page.text}
            </p>
          ) : (
            <p className="pt-3 text-ink-2">No text was found on this page.</p>
          )}
        </section>
      ))}
    </div>
  )
}

const readBy = (method: string) => (method === 'ocr' ? 'read by text recognition' : 'text taken from the file')

export function HistoryPanel({ id }: { id: string }) {
  const { data, error, refetch } = useHistory(id, true)
  const attempts = useAttempts(id, true).data
  if (error) return <ErrorState error={error} title="The history could not be loaded" onRetry={() => void refetch()} />
  if (!data) return <Lines label="Loading history" />
  return (
    <div className="flex flex-col gap-8 pb-4">
      <Timeline entries={data} />
      {attempts && attempts.length > 0 && <Attempts attempts={attempts} />}
    </div>
  )
}

export function Attempts({ attempts }: { attempts: Attempt[] }) {
  const format = useFormat()
  return (
    <section aria-label="Processing attempts">
      <h3 className="border-b border-rule-strong pb-1.5 font-semibold">Processing attempts</h3>
      <table className="figures w-full text-left text-sm">
        <thead className="text-ink-2">
          <tr>
            <th scope="col" className="py-1.5 pr-4 font-medium">
              Attempt
            </th>
            <th scope="col" className="py-1.5 pr-4 font-medium">
              Started
            </th>
            <th scope="col" className="py-1.5 font-medium">
              Result
            </th>
            <th scope="col" className="py-1.5 text-right font-medium">
              Took
            </th>
          </tr>
        </thead>
        <tbody>
          {attempts.map((attempt) => (
            <tr key={attempt.id} className="border-t border-rule align-top">
              <td className="py-1.5">{attempt.attempt_number}</td>
              <td className="py-1.5 pr-2">{attempt.started_at ? format.dateTime(attempt.started_at) : 'Waiting'}</td>
              <td className="py-1.5 pr-2">
                {RESULTS[attempt.status] ?? attempt.status}
                {attempt.error_details && <span className="block text-ink-2">{attempt.error_details}</span>}
              </td>
              <td className="py-1.5 text-right">{formatDuration(attempt.duration_ms)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}

const RESULTS: Record<string, string> = {
  queued: 'Queued',
  processing: 'Running',
  completed: 'Finished',
  succeeded: 'Finished',
  failed: 'Failed',
  interrupted: 'Interrupted',
}

export function DetailsPanel({ workspace }: { workspace: ReviewWorkspace }) {
  const { document, classification, pages } = workspace
  const format = useFormat()
  const typeLabel = useTypeLabels()
  const scanned = pages.filter((page) => page.method === 'ocr')
  const last = workspace.attempts[0]
  return (
    <div className="flex flex-col gap-7 pt-3 pb-4">
      <dl>
        <Detail label="File">{document.filename}</Detail>
        <Detail label="Format">
          {kindLabel(document.mime_type)}, {formatBytes(document.file_size)}
          {pages.length > 0 && `, ${plural(pages.length, 'page', 'pages')}`}
        </Detail>
        <Detail label="Status">{STATUS_LABELS[document.status]}</Detail>
        <Detail label="Added">{format.dateTime(document.uploaded_at)}</Detail>
        {document.processed_at && (
          <Detail label="Processed">
            {format.dateTime(document.processed_at)}
            {last?.duration_ms ? `, in ${formatDuration(last.duration_ms)}` : ''}
          </Detail>
        )}
        <Detail label="Language">
          {LANGUAGES[workspace.language ?? ''] ?? 'Not recognised'}
          {workspace.requested_language && ', chosen by you'}
        </Detail>
        <Detail label="Text">
          {!pages.length
            ? 'Not read yet'
            : !scanned.length
              ? 'Taken from the file, no text recognition needed'
              : scanned.length === pages.length
                ? 'Read by text recognition (OCR)'
                : `Text recognition on ${plural(scanned.length, 'page', 'pages')}, the rest taken from the file`}
        </Detail>
        {scanned.map((page) => (
          <Detail key={page.page_number} label={`Page ${page.page_number} scan`}>
            {page.ocr_confidence === null
              ? 'No text recognised'
              : `${formatPercent(page.ocr_confidence)} average word confidence reported by Tesseract`}
            {page.straightened && ', straightened before reading'}
          </Detail>
        ))}
        {workspace.engine && <Detail label="Fields found by">{engineName(workspace.engine)}</Detail>}
      </dl>
      <section aria-label="Why this type">
        <h3 className="flex items-center justify-between gap-3 border-b border-rule-strong pb-1.5 font-semibold">
          {classification.method === 'user'
            ? `${typeLabel(classification.type)}, chosen by you`
            : `Why ${typeLabel(classification.type).toLowerCase()}`}
          <Confidence score={classification.confidence} className="font-normal" />
        </h3>
        {classification.signals.length ? (
          <ul className="text-sm">
            {classification.signals.map((signal, index) => (
              <li key={index} className="flex justify-between gap-4 border-b border-rule py-1.5">
                <bdi className="first-letter:uppercase">{signal.label}</bdi>
                {signal.points !== null && signal.points !== undefined && (
                  <span className="figures text-ink-2">{signal.points > 0 ? `+${signal.points}` : signal.points}</span>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <p className="pt-2 text-ink-2">
            {classification.method === 'user' ? 'The type was set by hand, so no signals were weighed.' : 'No typical wording was found.'}
          </p>
        )}
      </section>
    </div>
  )
}

const engineName = (engine: string) =>
  engine === 'rules' ? 'Built-in rules' : engine.replace(/^rules\s*\+\s*/, 'Built-in rules, with suggestions from ')

const LANGUAGES: Record<string, string> = { en: 'English', fr: 'French', ar: 'Arabic' }

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[8rem_minmax(0,1fr)] gap-3 border-b border-rule py-2">
      <dt className="text-ink-2">{label}</dt>
      <dd className="break-words">{children}</dd>
    </div>
  )
}
