import { ArrowRight, FileOutput, ScanSearch, TriangleAlert, Upload } from 'lucide-react'
import { lazy, Suspense } from 'react'
import { Link } from 'react-router-dom'
import { useDashboard } from '@/api/queries'
import { CountBars } from '@/components/charts/CountBars'
import { TrendLegend } from '@/components/charts/TrendLegend'
import { Page, Section } from '@/components/layout/Page'
import { Timeline } from '@/components/Timeline'
import { ButtonLink } from '@/components/ui/Button'
import { ErrorState, LoadingRegion, Skeleton } from '@/components/ui/Feedback'
import { Status } from '@/components/ui/Status'
import { StatusLedger } from '@/features/dashboard/StatusLedger'
import { Welcome } from '@/features/dashboard/Welcome'
import { useFormat, useTypeLabels } from '@/hooks/usePreferences'
import { useTitle } from '@/hooks/useTitle'
import { formatMoney, isArabic, plural } from '@/lib/format'
import type { DashboardResponse, DocumentSummary } from '@/types/api'

const TrendChart = lazy(() => import('@/components/charts/TrendChart'))

export function DashboardPage() {
  const { data, error, refetch } = useDashboard()
  useTitle('Overview')
  if (error && !data)
    return (
      <Page title="Overview">
        <ErrorState error={error} title="The overview could not be loaded" onRetry={() => void refetch()} />
      </Page>
    )
  if (!data) return <Loading />
  if (data.totals.documents === 0 && data.activity.length === 0) return <Welcome />
  return <Overview data={data} />
}

function Overview({ data }: { data: DashboardResponse }) {
  const { totals, oldest_waiting: oldest } = data
  const format = useFormat()
  const trend = data.trend.some((day) => day.processed + day.failed > 0)

  return (
    <Page
      title="Overview"
      intro={
        totals.needs_review && oldest
          ? `${plural(totals.needs_review, 'document is', 'documents are')} waiting for your review. The oldest was added ${format.relative(oldest.uploaded_at).toLowerCase()}.`
          : totals.in_progress
            ? `${plural(totals.in_progress, 'document is', 'documents are')} being read. They will appear here for review.`
            : 'Nothing is waiting for your review.'
      }
      actions={
        <>
          {oldest && (
            <ButtonLink to={`/review/${oldest.id}`} icon={ScanSearch}>
              Start reviewing
            </ButtonLink>
          )}
          <ButtonLink to="/upload" variant="primary" icon={Upload}>
            Upload documents
          </ButtonLink>
        </>
      }
    >
      <StatusLedger totals={totals} />
      <div className="mt-10 grid gap-x-12 gap-y-10 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="flex min-w-0 flex-col gap-10">
          <Section
            title="Recent documents"
            aside={
              <Link to="/documents" className="link text-sm">
                All documents
              </Link>
            }
          >
            {data.recent.length ? (
              <RecentTable items={data.recent} />
            ) : (
              <p className="py-6 text-ink-2">Every document has been deleted. Upload one to start again.</p>
            )}
          </Section>
          <div className="grid gap-x-10 gap-y-10 md:grid-cols-[minmax(0,1.45fr)_minmax(0,1fr)]">
            <Section title="Last 14 days" aside={trend && <TrendLegend />}>
              <div className="pt-4">
                {trend ? (
                  <Suspense fallback={<Skeleton className="h-[220px]" />}>
                    <TrendChart series={data.trend} />
                  </Suspense>
                ) : (
                  <p className="text-ink-2">No documents were processed in the last 14 days.</p>
                )}
              </div>
            </Section>
            <Section title="Document types">
              <div className="pt-2.5">
                {data.types.length ? (
                  <CountBars
                    label="Documents by type"
                    rows={data.types.map((type) => ({ key: type.type, label: type.label, count: type.count, to: `/documents?type=${type.type}` }))}
                  />
                ) : (
                  <p className="pt-1.5 text-ink-2">Types appear once a document has been read.</p>
                )}
              </div>
            </Section>
          </div>
        </div>
        <div className="flex min-w-0 flex-col gap-10">
          <NextSteps data={data} />
          <Section title="Activity">
            {data.activity.length ? (
              <Timeline entries={data.activity} showDocument />
            ) : (
              <p className="py-4 text-ink-2">Uploads, corrections and decisions are listed here.</p>
            )}
          </Section>
        </div>
      </div>
    </Page>
  )
}

/** Only what can be done right now, each with its real count. */
function NextSteps({ data: { totals, oldest_waiting: oldest } }: { data: DashboardResponse }) {
  const steps = [
    oldest && {
      to: `/review/${oldest.id}`,
      icon: ScanSearch,
      text: `Review ${plural(totals.needs_review, 'document', 'documents')}`,
      detail: 'Starts with the oldest',
    },
    totals.failed > 0 && {
      to: '/documents?status=failed',
      icon: TriangleAlert,
      text: `Look at ${plural(totals.failed, 'failed document', 'failed documents')}`,
      detail: 'See what went wrong and try again',
    },
    totals.approved > 0 && {
      to: '/exports',
      icon: FileOutput,
      text: `Export ${plural(totals.approved, 'approved record', 'approved records')}`,
      detail: 'CSV, JSON or Excel',
    },
    { to: '/upload', icon: Upload, text: 'Upload documents', detail: 'PDF, PNG, JPG or TIFF' },
  ].filter((step) => !!step)
  return (
    <Section title="Next steps">
      <ul className="divide-y divide-rule border-b border-rule">
        {steps.map(({ to, icon: Icon, text, detail }) => (
          <li key={to}>
            <Link to={to} className="group flex items-center gap-3 py-2.5 transition-colors hover:bg-stone/50">
              <Icon aria-hidden className="size-4.5 shrink-0 text-ember" strokeWidth={1.75} />
              <span className="min-w-0 flex-1">
                <span className="block font-medium">{text}</span>
                <span className="block text-sm text-ink-2">{detail}</span>
              </span>
              <ArrowRight
                aria-hidden
                className="size-4 text-ink-3 transition-transform group-hover:translate-x-0.5 group-hover:text-ink"
                strokeWidth={1.75}
              />
            </Link>
          </li>
        ))}
      </ul>
    </Section>
  )
}

function RecentTable({ items }: { items: DocumentSummary[] }) {
  const format = useFormat()
  const typeLabel = useTypeLabels()
  return (
    <table aria-label="Recent documents" className="w-full table-fixed text-left">
      <thead className="text-sm text-ink-2">
        <tr>
          <th scope="col" className="py-2 font-medium">
            Document
          </th>
          <th scope="col" className="w-32 py-2 pr-3 font-medium max-md:hidden">
            Type
          </th>
          <th scope="col" className="w-36 py-2 pr-3 font-medium max-sm:w-32">
            Status
          </th>
          <th scope="col" className="w-36 py-2 text-right font-medium max-sm:hidden">
            Amount
          </th>
          <th scope="col" className="w-32 py-2 text-right font-medium max-lg:hidden">
            Added
          </th>
        </tr>
      </thead>
      <tbody>
        {items.map((item) => (
          <tr key={item.id} className="relative border-t border-rule transition-colors hover:bg-stone/50">
            <td className="py-2.5 pr-4">
              <Link
                to={`/review/${item.id}`}
                className="block truncate font-medium after:absolute after:inset-0"
                dir={isArabic(item.party) ? 'auto' : undefined}
                style={{ textAlign: 'left' }}
              >
                {item.party ?? item.filename}
              </Link>
              <span className="block truncate text-sm text-ink-2">{item.party ? item.filename : (item.error_message ?? '\u00a0')}</span>
            </td>
            <td className="truncate py-2.5 pr-3 max-md:hidden">{typeLabel(item.document_type)}</td>
            <td className="truncate py-2.5 pr-3">
              <Status status={item.status} job={item.job} />
            </td>
            <td className="figures py-2.5 text-right max-sm:hidden">{formatMoney(item.amount, item.currency)}</td>
            <td className="py-2.5 text-right text-ink-2 max-lg:hidden">{format.relative(item.uploaded_at)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function Loading() {
  return (
    <LoadingRegion label="Loading overview" className="mx-auto w-full max-w-[84rem] px-4 pt-7 sm:px-8">
      <Skeleton className="h-8 w-64" />
      <Skeleton className="mt-2.5 h-4 w-96 max-w-full" />
      <Skeleton className="mt-7 h-24" />
      <div className="mt-10 grid gap-12 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="flex flex-col gap-3">
          {Array.from({ length: 7 }, (_, row) => (
            <Skeleton key={row} className="h-10" />
          ))}
        </div>
        <Skeleton className="h-72" />
      </div>
    </LoadingRegion>
  )
}
