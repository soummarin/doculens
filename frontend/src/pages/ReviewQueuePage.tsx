import { ScanSearch, Upload } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import { useDashboard, useDocuments } from '@/api/queries'
import { Page } from '@/components/layout/Page'
import { ButtonLink } from '@/components/ui/Button'
import { Confidence } from '@/components/ui/Confidence'
import { EmptyState, ErrorState, LoadingRegion, Notice, Skeleton } from '@/components/ui/Feedback'
import { Pagination } from '@/components/ui/Pagination'
import { Thumbnail } from '@/features/documents/Thumbnail'
import { useFormat, useTypeLabels } from '@/hooks/usePreferences'
import { formatMoney, plural } from '@/lib/format'
import type { DocumentSummary } from '@/types/api'

const PAGE_SIZE = 20

export function ReviewQueuePage() {
  const [params, setParams] = useSearchParams()
  const page = Number(params.get('page')) || 1
  const { data, error, refetch } = useDocuments({ status: ['needs_review'], sort: 'uploaded', order: 'asc', page, page_size: PAGE_SIZE })
  const totals = useDashboard().data?.totals
  const first = data?.items[0]

  return (
    <Page
      title="Review"
      intro={
        data?.total
          ? `${plural(data.total, 'document', 'documents')} to check against the original, oldest first.`
          : 'Documents to check against the original appear here.'
      }
      actions={
        first && (
          <ButtonLink to={`/review/${first.id}`} variant="primary" icon={ScanSearch}>
            Start reviewing
          </ButtonLink>
        )
      }
    >
      {totals && totals.failed > 0 && (
        <Notice
          tone="warning"
          className="mb-5"
          actions={
            <ButtonLink to="/documents?status=failed" size="sm">
              See what went wrong
            </ButtonLink>
          }
        >
          {plural(totals.failed, 'document could not be read and is', 'documents could not be read and are')} not in this list.
        </Notice>
      )}
      {error && !data ? (
        <ErrorState error={error} title="The review list could not be loaded" onRetry={() => void refetch()} />
      ) : !data ? (
        <LoadingRegion label="Loading review list" className="border-t border-ink">
          {Array.from({ length: 6 }, (_, row) => (
            <div key={row} className="flex items-center gap-4 border-b border-rule py-3">
              <Skeleton className="h-11 w-8.5" />
              <Skeleton className="h-4 w-1/3" />
              <Skeleton className="ml-auto h-4 w-28" />
            </div>
          ))}
        </LoadingRegion>
      ) : data.items.length === 0 ? (
        <EmptyState
          title={totals?.in_progress ? 'Documents are still being read' : 'Nothing to review'}
          actions={
            !totals?.in_progress && (
              <ButtonLink to="/upload" icon={Upload}>
                Upload documents
              </ButtonLink>
            )
          }
        >
          {totals?.in_progress ? 'They will appear here as soon as they are ready.' : 'Every document that was read has been approved or rejected.'}
        </EmptyState>
      ) : (
        <>
          <ol className="border-t border-ink">
            {data.items.map((item) => (
              <QueueRow key={item.id} item={item} />
            ))}
          </ol>
          <Pagination
            page={data.page}
            pages={data.pages}
            total={data.total}
            pageSize={PAGE_SIZE}
            noun="documents"
            onPage={(next) => setParams({ page: String(next) })}
          />
        </>
      )}
    </Page>
  )
}

function QueueRow({ item }: { item: DocumentSummary }) {
  const format = useFormat()
  const typeLabel = useTypeLabels()
  const errors = item.error_count ?? 0
  const warnings = item.warning_count ?? 0
  return (
    <li className="relative flex items-center gap-4 border-b border-rule py-3 transition-colors hover:bg-stone/50">
      <Thumbnail document={item} />
      <div className="min-w-0 flex-1">
        <Link to={`/review/${item.id}`} className="block truncate font-medium after:absolute after:inset-0">
          <bdi>{item.party ?? item.filename}</bdi>
        </Link>
        <p className="truncate text-sm text-ink-2">
          {typeLabel(item.document_type)}
          {item.reference && (
            <>
              {' '}
              <bdi>{item.reference}</bdi>
            </>
          )}
          , added {format.relative(item.uploaded_at).toLowerCase()}
        </p>
      </div>
      <p className="w-44 text-sm max-lg:hidden">
        {errors > 0 ? (
          <span className="font-medium text-crimson">{plural(errors, 'problem', 'problems')} to fix</span>
        ) : warnings > 0 ? (
          <span className="text-ochre">{plural(warnings, 'thing', 'things')} to check</span>
        ) : (
          <span className="text-ink-2">No problems found</span>
        )}
      </p>
      <Confidence score={item.overall_confidence} className="w-20 max-sm:hidden" />
      <p className="figures w-32 truncate text-right max-md:hidden">{formatMoney(item.amount, item.currency)}</p>
    </li>
  )
}
