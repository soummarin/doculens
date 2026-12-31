import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useAnalytics } from '@/api/queries'
import { CountBars } from '@/components/charts/CountBars'
import TrendChart from '@/components/charts/TrendChart'
import { TrendLegend } from '@/components/charts/TrendLegend'
import { Page, Section } from '@/components/layout/Page'
import { ButtonLink } from '@/components/ui/Button'
import { EmptyState, ErrorState, LoadingRegion, Skeleton } from '@/components/ui/Feedback'
import { useFormat, useTypeLabels } from '@/hooks/usePreferences'
import { cx } from '@/lib/cx'
import { formatDuration, formatNumber, formatPercent, isoDay, plural } from '@/lib/format'
import type { AnalyticsResponse } from '@/types/api'

const PRESETS = [
  { days: 7, label: '7 days' },
  { days: 30, label: '30 days' },
  { days: 90, label: '90 days' },
  { days: 365, label: '12 months' },
]

function daysAgo(days: number) {
  const date = new Date()
  date.setDate(date.getDate() - days)
  return isoDay(date)
}

export default function AnalyticsPage() {
  const [params, setParams] = useSearchParams()
  const today = isoDay(new Date())
  const to = params.get('to') ?? today
  const from = params.get('from') ?? daysAgo(29)
  const set = (next: { from: string; to: string }) => setParams(next, { replace: true })
  const { data, error, refetch, isPlaceholderData } = useAnalytics(from, to)
  const quiet = data && !data.attempts_finished && !data.decisions && !data.documents_uploaded

  return (
    <Page title="Analytics" intro="Figures come from this workspace's own records.">
      <RangePicker from={from} to={to} today={today} onChange={set} />
      {error ? (
        <ErrorState error={error} title="Analytics could not be loaded" onRetry={() => void refetch()} />
      ) : !data ? (
        <LoadingRegion label="Loading analytics">
          <Skeleton className="h-24" />
          <Skeleton className="mt-10 h-72" />
        </LoadingRegion>
      ) : quiet ? (
        <EmptyState title="Nothing happened in this period" actions={<ButtonLink to="/upload">Upload documents</ButtonLink>}>
          {data.backlog > 0
            ? `${plural(data.backlog, 'document is', 'documents are')} waiting for review from an earlier date. Choose a wider range to see them.`
            : 'Choose a wider range, or upload documents to start measuring.'}
        </EmptyState>
      ) : (
        <div aria-busy={isPlaceholderData} className={cx('transition-opacity', isPlaceholderData && 'opacity-60')}>
          <Report data={data} />
        </div>
      )}
    </Page>
  )
}

function RangePicker({
  from,
  to,
  today,
  onChange,
}: {
  from: string
  to: string
  today: string
  onChange: (range: { from: string; to: string }) => void
}) {
  // Kept apart from the address until both ends make sense together.
  const [custom, setCustom] = useState({ from, to })
  const [seen, setSeen] = useState(`${from}${to}`)
  if (seen !== `${from}${to}`) {
    setSeen(`${from}${to}`)
    setCustom({ from, to })
  }
  const change = (next: { from: string; to: string }) => {
    setCustom(next)
    if (next.from && next.to && next.from <= next.to) onChange(next)
  }
  const invalid = Boolean(custom.from && custom.to && custom.from > custom.to)
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 pb-6">
      <div role="group" aria-label="Period" className="flex rounded-md border border-rule-strong bg-surface p-0.5">
        {PRESETS.map((preset) => {
          const on = to === today && from === daysAgo(preset.days - 1)
          return (
            <button
              key={preset.days}
              type="button"
              aria-pressed={on}
              onClick={() => onChange({ from: daysAgo(preset.days - 1), to: today })}
              className={cx('h-7.5 rounded-sm px-3 transition-colors', on ? 'bg-ink text-paper' : 'text-ink-2 hover:bg-stone hover:text-ink')}
            >
              {preset.label}
            </button>
          )
        })}
      </div>
      <div className="flex items-center gap-2">
        <input
          type="date"
          aria-label="From"
          aria-invalid={invalid || undefined}
          className="control w-auto"
          value={custom.from}
          max={today}
          onChange={(event) => change({ ...custom, from: event.target.value })}
        />
        <span className="text-ink-2">to</span>
        <input
          type="date"
          aria-label="To"
          aria-invalid={invalid || undefined}
          className="control w-auto"
          value={custom.to}
          max={today}
          onChange={(event) => change({ ...custom, to: event.target.value })}
        />
      </div>
      {invalid && (
        <p role="alert" className="text-sm text-crimson">
          The start date is after the end date.
        </p>
      )}
    </div>
  )
}

function Report({ data }: { data: AnalyticsResponse }) {
  const format = useFormat()
  const typeLabel = useTypeLabels()
  const total = data.types.reduce((sum, type) => sum + type.count, 0)
  const per = { day: 'day', week: 'week', month: 'month' }[data.bucket] ?? data.bucket
  return (
    <>
      <dl className="grid grid-cols-2 border-y border-ink md:grid-cols-3 xl:grid-cols-5 xl:divide-x xl:divide-rule">
        <Fact
          label="Documents processed"
          value={formatNumber(data.documents_processed)}
          note={`${plural(data.processed, 'run', 'runs')}, ${formatNumber(data.documents_uploaded)} uploaded`}
        />
        <Fact
          label="Approval rate"
          value={formatPercent(data.approval_rate)}
          note={
            data.decisions ? `${formatNumber(data.approved)} of ${plural(data.decisions, 'decision', 'decisions')}` : 'No decisions in this period'
          }
        />
        <Fact
          label="Failure rate"
          value={formatPercent(data.failure_rate)}
          note={
            data.attempts_finished ? `${formatNumber(data.failed)} of ${plural(data.attempts_finished, 'run', 'runs')}` : 'No runs in this period'
          }
        />
        <Fact
          label="Median processing time"
          value={formatDuration(data.median_duration_ms)}
          note={
            data.average_duration_ms === null
              ? 'Nothing measured yet'
              : `Half of all runs were faster. Average ${formatDuration(data.average_duration_ms)}`
          }
        />
        <Fact
          label="Waiting for review now"
          value={formatNumber(data.backlog)}
          note={data.oldest_waiting_since ? `Oldest from ${format.date(data.oldest_waiting_since)}` : 'Nothing is waiting'}
        />
      </dl>

      <Section title={`Processing runs per ${per}`} className="mt-10" aside={<TrendLegend />}>
        <div className="pt-4">
          <TrendChart series={data.series} height={260} />
        </div>
      </Section>

      <div className="mt-10 grid gap-x-12 gap-y-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
        <Section title="Document types">
          <div className="pt-2.5">
            {data.types.length ? (
              <CountBars
                label="Documents by type"
                rows={data.types.map((type) => ({
                  key: type.type,
                  label: type.label,
                  count: type.count,
                  note: formatPercent(type.count / total),
                  to: `/documents?type=${type.type}`,
                }))}
              />
            ) : (
              <p className="pt-1.5 text-ink-2">No documents were processed in this period.</p>
            )}
          </div>
        </Section>
        <div className="space-y-10">
          {data.timings.length > 0 && <Timings rows={data.timings} />}
          <Section title="Most corrected fields">
            {data.corrections.length ? (
              <table aria-label="Most corrected fields" className="w-full text-left">
                <thead className="text-sm text-ink-2">
                  <tr>
                    <th scope="col" className="py-2 font-medium">
                      Field
                    </th>
                    <th scope="col" className="py-2 font-medium">
                      Type
                    </th>
                    <th scope="col" className="py-2 text-right font-medium">
                      Corrected
                    </th>
                    <th scope="col" className="py-2 text-right font-medium">
                      Share
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {data.corrections.map((row) => (
                    <tr key={row.document_type + row.field_name} className="border-t border-rule">
                      <td className="py-2 font-medium">{row.field_label}</td>
                      <td className="py-2">{typeLabel(row.document_type)}</td>
                      <td className="figures py-2 text-right">
                        {formatNumber(row.corrections)} of {formatNumber(row.extracted)}
                      </td>
                      <td className="figures py-2 text-right text-ink-2">{formatPercent(row.extracted ? row.corrections / row.extracted : null)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="py-4 text-ink-2">No fields were corrected in this period. When reviewers change a value, the field is counted here.</p>
            )}
          </Section>
        </div>
      </div>
    </>
  )
}

const READING = { digital: 'Digital text', scanned: 'Scans and photos' }

function Timings({ rows }: { rows: AnalyticsResponse['timings'] }) {
  return (
    <Section title="Processing time">
      <p className="pt-3 text-sm text-ink-2">Scans and photos need text recognition, which takes most of the time.</p>
      <table aria-label="Processing time" className="mt-1 w-full text-left">
        <thead className="text-sm text-ink-2">
          <tr>
            <th scope="col" className="py-2 font-medium">
              Read from
            </th>
            {['Runs', 'Median', 'Average', 'Slowest'].map((name) => (
              <th key={name} scope="col" className="py-2 text-right font-medium">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.kind} className="border-t border-rule">
              <td className="py-2 font-medium">{READING[row.kind]}</td>
              <td className="figures py-2 text-right">{formatNumber(row.runs)}</td>
              <td className="figures py-2 text-right">{formatDuration(row.median_ms)}</td>
              <td className="figures py-2 text-right">{formatDuration(row.average_ms)}</td>
              <td className="figures py-2 text-right">{formatDuration(row.slowest_ms)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Section>
  )
}

function Fact({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="flex flex-col py-4 pr-4 xl:not-first:pl-4">
      <dt className="text-sm text-ink-2">{label}</dt>
      <dd className={cx('figures mt-1 text-2xl font-semibold tracking-[-0.02em]', !value && 'text-ink-3')}>{value || 'None'}</dd>
      <dd className="mt-0.5 text-sm text-ink-2">{note}</dd>
    </div>
  )
}
