import { Check, CircleAlert, FileImage, FileText, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import { isInProgress } from '@/api/queries'
import { Button, IconButton } from '@/components/ui/Button'
import { Status } from '@/components/ui/Status'
import { useTypeLabels } from '@/hooks/usePreferences'
import { cx } from '@/lib/cx'
import { formatBytes, formatPercent } from '@/lib/format'
import type { DocumentSummary } from '@/types/api'
import type { UploadItem } from './uploadContext'

export const extension = (name: string) => (/\.([a-z0-9]+)$/i.exec(name)?.[1] ?? 'file').toUpperCase()

export function UploadRow({
  item,
  problem,
  live,
  onRemove,
  onSend,
  onSendAnyway,
}: {
  item: UploadItem
  problem?: string
  live?: DocumentSummary
  onRemove: () => void
  onSend: () => void
  onSendAnyway: () => void
}) {
  const typeLabel = useTypeLabels()
  const document = live ?? item.document
  const image = item.file.type.startsWith('image/')
  const Icon = image ? FileImage : FileText
  const duplicate = item.error?.code === 'duplicate' ? (item.error.details as { document_id: string; filename: string } | undefined) : undefined
  const message = item.error?.message ?? problem

  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-rule py-3">
      <Icon aria-hidden className="size-5 shrink-0 text-ink-3" strokeWidth={1.5} />
      <div className="min-w-0 flex-1 basis-48">
        <p className="truncate font-medium">{item.file.name}</p>
        <p className="figures text-sm text-ink-2">
          {extension(item.file.name)}, {formatBytes(item.file.size)}
        </p>
      </div>

      <div className="flex min-h-8 items-center gap-3 max-sm:w-full max-sm:pl-9">
        {message ? null : item.state === 'ready' ? (
          <span className="text-ink-2">Ready to upload</span>
        ) : item.state === 'sending' ? (
          <Progress
            label={item.progress >= 1 ? 'Checking the file' : item.progress > 0 ? `Sending, ${formatPercent(item.progress)}` : 'Waiting to send'}
            share={item.progress}
          />
        ) : document && isInProgress(document.status) ? (
          <Progress label={<Status status={document.status} job={document.job} />} share={pageShare(document)} />
        ) : document?.status === 'failed' ? (
          <Link to={`/review/${document.id}`} className="hover:underline">
            <Status status="failed" />
          </Link>
        ) : document ? (
          <>
            <span className="flex items-center gap-1.5">
              <Check aria-hidden className="size-4 text-sage" strokeWidth={2.4} />
              {document.document_type ? `Read as ${typeLabel(document.document_type).toLowerCase()}` : 'Read'}
            </span>
            <Link to={`/review/${document.id}`} className="link">
              Review
            </Link>
          </>
        ) : null}
        {(item.state === 'ready' || item.state === 'refused') && <IconButton icon={X} label={`Remove ${item.file.name}`} onClick={onRemove} />}
      </div>

      {(message || document?.status === 'failed') && (
        <div role="alert" className="flex w-full flex-wrap items-center gap-x-3 gap-y-1.5 pl-9">
          <p className="flex items-start gap-1.5 text-crimson">
            <CircleAlert aria-hidden className="mt-1 size-3.5 shrink-0" strokeWidth={2.2} />
            {message ?? document?.error_message}
          </p>
          {duplicate && (
            <>
              <Link to={`/review/${duplicate.document_id}`} className="link">
                Open the existing one
              </Link>
              <Button size="sm" onClick={onSendAnyway}>
                Upload anyway
              </Button>
            </>
          )}
          {item.error?.code === 'offline' && (
            <Button size="sm" onClick={onSend}>
              Try again
            </Button>
          )}
        </div>
      )}
    </li>
  )
}

/** Pages read so far. Null while the total is unknown, which shows as an empty track. */
function pageShare(document: DocumentSummary) {
  const job = document.job
  if (!job?.pages_total) return null
  return job.stage === 'reading' ? job.pages_done / job.pages_total : 1
}

function Progress({ label, share }: { label: React.ReactNode; share: number | null }) {
  return (
    <div className="w-52">
      <div className="text-sm">{label}</div>
      <div aria-hidden className="mt-1.5 h-1 overflow-hidden rounded-full bg-stone-deep">
        <div className={cx('h-full bg-ember transition-[width] duration-300')} style={{ width: `${(share ?? 0) * 100}%` }} />
      </div>
    </div>
  )
}
