import { Check, Minus, RotateCw, TriangleAlert, X, type LucideIcon } from 'lucide-react'
import { useSystemStatus } from '@/api/queries'
import { Section } from '@/components/layout/Page'
import { Button } from '@/components/ui/Button'
import { ErrorState, LoadingRegion, Skeleton } from '@/components/ui/Feedback'
import { cx } from '@/lib/cx'
import { formatBytes, plural } from '@/lib/format'
import type { CheckResult } from '@/types/api'

const LOOK: Record<CheckResult['status'], { icon: LucideIcon; tone: string; word: string }> = {
  ok: { icon: Check, tone: 'text-sage', word: 'Working' },
  warning: { icon: TriangleAlert, tone: 'text-ochre', word: 'Needs attention' },
  unavailable: { icon: X, tone: 'text-crimson', word: 'Not available' },
  off: { icon: Minus, tone: 'text-ink-3', word: 'Off' },
}

export function SystemStatusPanel() {
  const { data, error, refetch, isFetching } = useSystemStatus()
  if (error && !data) return <ErrorState error={error} title="The status could not be checked" onRetry={() => void refetch()} />
  if (!data)
    return (
      <LoadingRegion label="Checking the system" className="flex flex-col gap-3">
        {Array.from({ length: 6 }, (_, row) => (
          <Skeleton key={row} className="h-12" />
        ))}
      </LoadingRegion>
    )
  const { storage } = data
  return (
    <>
      <Section
        title="Checks"
        aside={
          <Button size="sm" variant="quiet" icon={RotateCw} busy={isFetching} onClick={() => void refetch()}>
            Check again
          </Button>
        }
      >
        <ul>
          <Row name="Local server" check={data.api} />
          <Row name="Database" check={data.database} />
          <Row
            name="Document processing"
            check={data.worker}
            extra={data.queue_length ? `${plural(data.queue_length, 'document', 'documents')} in the queue.` : undefined}
          />
          <Row name="Text recognition" check={data.ocr} />
          <Row name="Photo reader" check={data.photo_ocr} />
          <Row
            name="Local language model"
            check={data.local_model}
            extra={data.selected_model ? `Selected model: ${data.selected_model}.` : undefined}
          />
        </ul>
      </Section>
      <Section title="Recognition languages" className="mt-10">
        <ul>
          {data.languages.map((language) => (
            <li key={language.code} className="flex items-center justify-between gap-4 border-b border-rule py-2.5">
              <span className="font-medium">{language.label}</span>
              <span className="text-ink-2">
                {!language.installed ? 'Not installed' : language.enabled ? 'Installed and in use' : 'Installed, not in use'}
              </span>
            </li>
          ))}
        </ul>
        {data.other_language_packs > 0 && (
          <p className="pt-2 text-sm text-ink-2">
            {plural(data.other_language_packs, 'other language pack is', 'other language packs are')} installed that DocuLens does not use.
          </p>
        )}
      </Section>
      <Section title="Storage" className="mt-10">
        <dl className="figures">
          {[
            ['Original files', formatBytes(storage.originals_bytes)],
            ['Page images', formatBytes(storage.derived_bytes)],
            ['Database', storage.database_bytes === null ? 'Not measured' : formatBytes(storage.database_bytes)],
            ['Version', data.version],
          ].map(([label, value]) => (
            <div key={label} className="flex justify-between gap-4 border-b border-rule py-2.5">
              <dt className="font-medium">{label}</dt>
              <dd className="text-ink-2">{value}</dd>
            </div>
          ))}
        </dl>
      </Section>
    </>
  )
}

function Row({ name, check, extra }: { name: string; check: CheckResult; extra?: string }) {
  const { icon: Icon, tone, word } = LOOK[check.status]
  return (
    <li className="grid grid-cols-[1.25rem_minmax(0,1fr)] gap-x-2.5 border-b border-rule py-3 sm:grid-cols-[1.25rem_12rem_minmax(0,1fr)]">
      <Icon aria-hidden className={cx('mt-0.5 size-4', tone)} strokeWidth={2.4} />
      <p className="font-medium">
        {name}
        <span className="sr-only">: {word}</span>
      </p>
      <div className="max-sm:col-start-2">
        <p>{check.summary}</p>
        {(check.detail || extra) && <p className="text-sm break-words text-ink-2">{[check.detail, extra].filter(Boolean).join(' ')}</p>}
      </div>
    </li>
  )
}
