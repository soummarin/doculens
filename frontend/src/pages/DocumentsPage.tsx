import { FileOutput, FlaskConical, RotateCw, Search, Trash2, Upload, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useAddSamples, useDocuments, useMeta } from '@/api/queries'
import { Page } from '@/components/layout/Page'
import { Button, ButtonLink } from '@/components/ui/Button'
import { EmptyState, ErrorState, LoadingRegion, Skeleton } from '@/components/ui/Feedback'
import { Pagination } from '@/components/ui/Pagination'
import { Tooltip } from '@/components/ui/Tooltip'
import { useToast } from '@/components/ui/toastContext'
import { DeleteDialog } from '@/features/documents/DeleteDialog'
import { DocumentTable } from '@/features/documents/DocumentTable'
import { DATE_CHOICES, PAGE_SIZE, STATUS_CHOICES, useDocumentFilters } from '@/features/documents/filters'
import { PreviewDialog } from '@/features/documents/PreviewDialog'
import { ReprocessDialog } from '@/features/documents/ReprocessDialog'
import { ExportDialog } from '@/features/exports/ExportDialog'
import { useDebounced } from '@/hooks/useDebounced'
import { plural } from '@/lib/format'
import type { DocumentSummary } from '@/types/api'

type Open = { kind: 'preview'; document: DocumentSummary } | { kind: 'delete' | 'reprocess' | 'export'; documents: DocumentSummary[] }

export function DocumentsPage() {
  const filters = useDocumentFilters()
  const { data, error, refetch, isPlaceholderData } = useDocuments(filters.query)
  const [selected, setSelected] = useState<ReadonlyMap<string, DocumentSummary>>(new Map())
  const [open, setOpen] = useState<Open | null>(null)

  // Deleting the last row of the last page would otherwise leave an empty page.
  const { update } = filters
  useEffect(() => {
    if (data && !isPlaceholderData && data.pages > 0 && data.page > data.pages) update({ page: String(data.pages) })
  }, [data, isPlaceholderData, update])

  const select = (documents: DocumentSummary[], on: boolean) =>
    setSelected((current) => {
      const next = new Map(current)
      documents.forEach((document) => (on ? next.set(document.id, document) : next.delete(document.id)))
      return next
    })
  const clearSelection = () => setSelected(new Map())

  return (
    <Page
      title="Documents"
      intro="Everything in this workspace, with the original files."
      actions={
        <ButtonLink to="/upload" variant="primary" icon={Upload}>
          Upload documents
        </ButtonLink>
      }
    >
      <FilterBar filters={filters} />
      {selected.size > 0 && (
        <SelectionBar
          documents={[...selected.values()]}
          onClear={clearSelection}
          onOpen={(kind) => setOpen({ kind, documents: [...selected.values()] })}
        />
      )}

      {error && !data ? (
        <ErrorState error={error} title="Documents could not be loaded" onRetry={() => void refetch()} />
      ) : !data ? (
        <TableSkeleton />
      ) : data.items.length === 0 ? (
        filters.active ? (
          <EmptyState title="No documents match these filters" actions={<Button onClick={filters.clear}>Clear filters</Button>}>
            Try a different search or a wider date range.
          </EmptyState>
        ) : (
          <NoDocuments />
        )
      ) : (
        <div aria-busy={isPlaceholderData} className={isPlaceholderData ? 'opacity-60 transition-opacity' : 'transition-opacity'}>
          <DocumentTable
            items={data.items}
            selected={selected}
            onSelect={select}
            sort={filters.query.sort!}
            order={filters.query.order!}
            onSort={(sort, order) => filters.update({ sort, order })}
            onPreview={(document) => setOpen({ kind: 'preview', document })}
            onDelete={(documents) => setOpen({ kind: 'delete', documents })}
            onReprocess={(documents) => setOpen({ kind: 'reprocess', documents })}
            onExport={(documents) => setOpen({ kind: 'export', documents })}
          />
          <Pagination
            page={data.page}
            pages={data.pages}
            total={data.total}
            pageSize={PAGE_SIZE}
            noun={data.total === 1 ? 'document' : 'documents'}
            onPage={(page) => filters.update({ page: String(page) })}
          />
        </div>
      )}

      {open?.kind === 'preview' && <PreviewDialog document={open.document} onClose={() => setOpen(null)} />}
      {open?.kind === 'delete' && (
        <DeleteDialog documents={open.documents} onClose={() => setOpen(null)} onDeleted={() => select(open.documents, false)} />
      )}
      {open?.kind === 'reprocess' && <ReprocessDialog documents={open.documents} onClose={() => setOpen(null)} onStarted={clearSelection} />}
      {open?.kind === 'export' && <ExportDialog ids={open.documents.map((document) => document.id)} onClose={() => setOpen(null)} />}
    </Page>
  )
}

function FilterBar({ filters }: { filters: ReturnType<typeof useDocumentFilters> }) {
  const { data: meta } = useMeta()
  const { params, query, update, when, statusKey, active, clear } = filters
  const applied = query.q ?? ''
  const [text, setText] = useState(applied)
  const [seen, setSeen] = useState(applied)
  if (applied !== seen) {
    // The address changed from outside, for example through the search box in the top bar.
    setSeen(applied)
    if (applied !== text.trim()) setText(applied)
  }
  const settled = useDebounced(text.trim())
  useEffect(() => {
    if (settled === text.trim() && settled !== applied) update({ q: settled || null })
    // Only the settled text should trigger a search.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settled])

  return (
    <div role="search" aria-label="Filter documents" className="flex flex-wrap items-center gap-2 pb-4">
      <div className="relative w-full sm:w-72">
        <Search aria-hidden className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-ink-3" strokeWidth={1.75} />
        <input
          type="search"
          aria-label="Search this list"
          placeholder="Name, number or amount"
          value={text}
          onChange={(event) => setText(event.target.value)}
          className="control pl-8.5"
        />
      </div>
      <select
        aria-label="Type"
        className="control w-auto max-sm:flex-1"
        value={query.type?.[0] ?? ''}
        onChange={(event) => update({ type: event.target.value })}
      >
        <option value="">All types</option>
        {meta?.document_types.map((type) => (
          <option key={type.type} value={type.type}>
            {type.plural}
          </option>
        ))}
      </select>
      <select
        aria-label="Status"
        className="control w-auto max-sm:flex-1"
        value={statusKey}
        onChange={(event) => update({ status: STATUS_CHOICES.find((choice) => choice.key === event.target.value)?.values ?? null })}
      >
        <option value="">All statuses</option>
        {STATUS_CHOICES.map((choice) => (
          <option key={choice.key} value={choice.key}>
            {choice.label}
          </option>
        ))}
      </select>
      <select
        aria-label="Processed"
        className="control w-auto max-sm:flex-1"
        value={when}
        onChange={(event) => update({ when: event.target.value, from: null, to: null })}
      >
        {DATE_CHOICES.map((choice) => (
          <option key={choice.key} value={choice.key}>
            {choice.key ? choice.label : 'Processed any date'}
          </option>
        ))}
      </select>
      {when === 'custom' && (
        <span className="flex items-center gap-2">
          <input
            type="date"
            aria-label="Processed from"
            className="control w-auto"
            value={params.get('from') ?? ''}
            max={params.get('to') ?? undefined}
            onChange={(event) => update({ from: event.target.value })}
          />
          <span className="text-ink-2">to</span>
          <input
            type="date"
            aria-label="Processed to"
            className="control w-auto"
            value={params.get('to') ?? ''}
            min={params.get('from') ?? undefined}
            onChange={(event) => update({ to: event.target.value })}
          />
        </span>
      )}
      {active && (
        <Button variant="quiet" icon={X} onClick={clear}>
          Clear
        </Button>
      )}
    </div>
  )
}

function SelectionBar({
  documents,
  onClear,
  onOpen,
}: {
  documents: DocumentSummary[]
  onClear: () => void
  onOpen: (kind: 'delete' | 'reprocess' | 'export') => void
}) {
  const exportable = documents.every((document) => document.status === 'approved')
  const busy = documents.some((document) => ['queued', 'processing'].includes(document.status))
  return (
    <div
      role="region"
      aria-label="Selected documents"
      className="sticky top-14 z-20 mb-3 flex animate-pop flex-wrap items-center gap-2 rounded-md bg-ink py-2 pr-2 pl-3.5 text-paper"
    >
      <p className="figures mr-auto font-medium">{plural(documents.length, 'document', 'documents')} selected</p>
      <Tooltip text="Only approved documents can be exported" disabled={exportable}>
        <span>
          <DarkButton icon={FileOutput} disabled={!exportable} onClick={() => onOpen('export')}>
            Export
          </DarkButton>
        </span>
      </Tooltip>
      <DarkButton icon={RotateCw} disabled={busy} onClick={() => onOpen('reprocess')}>
        Process again
      </DarkButton>
      <DarkButton icon={Trash2} onClick={() => onOpen('delete')}>
        Delete
      </DarkButton>
      <DarkButton icon={X} onClick={onClear}>
        Clear selection
      </DarkButton>
    </div>
  )
}

function DarkButton(props: React.ComponentProps<typeof Button>) {
  return <Button size="sm" variant="quiet" className="text-paper! hover:bg-white/12!" {...props} />
}

function NoDocuments() {
  const samples = useAddSamples()
  const toast = useToast()
  return (
    <EmptyState
      title="No documents yet"
      actions={
        <>
          <ButtonLink to="/upload" variant="primary" icon={Upload}>
            Upload documents
          </ButtonLink>
          <Button icon={FlaskConical} busy={samples.isPending} onClick={() => samples.mutate(undefined, { onError: toast.error })}>
            Add sample documents
          </Button>
        </>
      }
    >
      Drop files anywhere in this window, or choose them from your computer. PDF, PNG, JPG and TIFF files are supported.
    </EmptyState>
  )
}

function TableSkeleton() {
  return (
    <LoadingRegion label="Loading documents" className="border-t border-ink">
      {Array.from({ length: 8 }, (_, row) => (
        <div key={row} className="flex items-center gap-4 border-b border-rule py-2.5">
          <Skeleton className="size-4" />
          <Skeleton className="h-11 w-8.5" />
          <Skeleton className="h-4 w-1/3" />
          <Skeleton className="ml-auto h-4 w-24" />
        </div>
      ))}
    </LoadingRegion>
  )
}
