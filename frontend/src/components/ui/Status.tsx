import { Ban, Check, CircleDashed, Eye, LoaderCircle, TriangleAlert, type LucideIcon } from 'lucide-react'
import { cx } from '@/lib/cx'
import type { DocumentStatus, DocumentSummary } from '@/types/api'
import { STATUS_LABELS } from './statusLabels'

const LOOK: Record<DocumentStatus, { icon: LucideIcon; tone: string; spin?: boolean }> = {
  uploaded: { icon: CircleDashed, tone: 'text-ink-2' },
  queued: { icon: CircleDashed, tone: 'text-ink-2' },
  processing: { icon: LoaderCircle, tone: 'text-ink-2', spin: true },
  needs_review: { icon: Eye, tone: 'text-ember' },
  approved: { icon: Check, tone: 'text-sage' },
  rejected: { icon: Ban, tone: 'text-ink-2' },
  failed: { icon: TriangleAlert, tone: 'text-crimson' },
}

const STAGES: Record<string, string> = {
  waiting: 'Waiting to start',
  reading: 'Reading',
  classifying: 'Finding the type',
  extracting: 'Finding fields',
  local_model: 'Asking the local model',
  saving: 'Saving',
}

export function stageText(job: DocumentSummary['job']) {
  if (!job) return null
  if (job.stage === 'reading' && job.pages_total)
    return job.pages_total === 1 ? 'Reading the page' : `Reading page ${Math.min(job.pages_done + 1, job.pages_total)} of ${job.pages_total}`
  return STAGES[job.stage] ?? null
}

export function Status({ status, job, className }: { status: DocumentStatus; job?: DocumentSummary['job']; className?: string }) {
  const { icon: Icon, tone, spin } = LOOK[status]
  const stage = status === 'processing' ? stageText(job) : null
  return (
    <span className={cx('inline-flex items-center gap-1.5 whitespace-nowrap', className)}>
      <Icon aria-hidden className={cx('size-3.5 shrink-0', tone, spin && 'animate-spin-slow')} strokeWidth={2.2} />
      <span>{stage ?? STATUS_LABELS[status]}</span>
    </span>
  )
}
