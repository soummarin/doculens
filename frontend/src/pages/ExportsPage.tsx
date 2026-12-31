import { FileOutput, ScanSearch, Search } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useDashboard, useDocuments, useExport, useMeta } from '@/api/queries'
import { Page } from '@/components/layout/Page'
import { Button, ButtonLink } from '@/components/ui/Button'
import { EmptyState, ErrorState, LoadingRegion, Skeleton } from '@/components/ui/Feedback'
import { Checkbox, RadioRows } from '@/components/ui/Form'
import { Pagination } from '@/components/ui/Pagination'
import { useToast } from '@/components/ui/toastContext'
import { FORMATS, LAYOUTS, type ExportFormat, type ExportLayout } from '@/features/exports/exportChoices'
import { useDebounced } from '@/hooks/useDebounced'
import { useFormat, useTypeLabels } from '@/hooks/usePreferences'
import { cx } from '@/lib/cx'
import { formatMoney, plural } from '@/lib/format'

const PAGE_SIZE = 25

export function ExportsPage() {
  const { data: meta } = useMeta()
  const format = useFormat()
  const typeLabel = useTypeLabels()
  const toast = useToast()
  const waiting = useDashboard().data?.totals.needs_review ?? 0
  const [text, setText] = useState('')
  const [type, setType] = useState('')
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set())
  const [fileFormat, setFileFormat] = useState<ExportFormat>('xlsx')
  const [layout, setLayout] = useState<ExportLayout>('documents')
  const run = useExport()
  const q = useDebounced(text.trim())
  const { data, error, refetch } = useDocuments({
    status: ['approved'],
    q,
    type: type ? [type] : [],
    sort: 'processed',
    order: 'desc',
    page,
    page_size: PAGE_SIZE,
  })
  const items = data?.items ?? []
  const chosen = items.filter((item) => selected.has(item.id)).length
  const filtered = Boolean(q || type)

  const choose = (ids: string[], on: boolean) =>
    setSelected((current) => {
      const next = new Set(current)
      ids.forEach((id) => (on ? next.add(id) : next.delete(id)))
      return next
    })

  if (data && data.total === 0 && !filtered)
    return (
      <Page title="Exports" intro="Approved records, ready for your spreadsheet or accounting tool.">
        <EmptyState
          title="No approved records yet"
          actions={
            waiting > 0 ? (
              <ButtonLink to="/review" variant="primary" icon={ScanSearch}>
                Review {plural(waiting, 'document', 'documents')}
              </ButtonLink>
            ) : (
              <ButtonLink to="/upload">Upload documents</ButtonLink>
            )
          }
        >
          Only records that someone has checked and approved can be exported.
        </EmptyState>
      </Page>
    )

  return (
    <Page title="Exports" intro="Approved records, ready for your spreadsheet or accounting tool.">
      <div className="grid items-start gap-x-12 gap-y-8 lg:grid-cols-[minmax(0,1fr)_21rem]">
        <section aria-label="Approved records" className="min-w-0">
          <div className="flex flex-wrap gap-2 pb-4">
            <div className="relative w-full sm:w-72">
              <Search aria-hidden className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-ink-3" strokeWidth={1.75} />
              <input
                type="search"
                aria-label="Search approved records"
                placeholder="Name, number or amount"
                className="control pl-8.5"
                value={text}
                onChange={(event) => {
                  setText(event.target.value)
                  setPage(1)
                }}
              />
            </div>
            <select
              aria-label="Type"
              className="control w-auto"
              value={type}
              onChange={(event) => {
                setType(event.target.value)
                setPage(1)
              }}
            >
              <option value="">All types</option>
              {meta?.document_types.map((option) => (
                <option key={option.type} value={option.type}>
                  {option.plural}
                </option>
              ))}
            </select>
          </div>
          {error && !data ? (
            <ErrorState error={error} title="Approved records could not be loaded" onRetry={() => void refetch()} />
          ) : !data ? (
            <LoadingRegion label="Loading approved records" className="flex flex-col gap-2 border-t border-ink pt-3">
              {Array.from({ length: 6 }, (_, row) => (
                <Skeleton key={row} className="h-10" />
              ))}
            </LoadingRegion>
          ) : !items.length ? (
            <EmptyState
              title="No approved records match"
              actions={
                <Button
                  onClick={() => {
                    setText('')
                    setType('')
                  }}
                >
                  Clear filters
                </Button>
              }
            />
          ) : (
            <>
              <table aria-label="Approved records" className="w-full table-fixed text-left">
                <thead className="border-y border-ink text-sm text-ink-2">
                  <tr>
                    <th scope="col" className="w-9 py-2">
                      <Checkbox
                        aria-label="Select every record on this page"
                        className="block"
                        checked={chosen === items.length}
                        indeterminate={chosen > 0 && chosen < items.length}
                        onChange={(event) =>
                          choose(
                            items.map((item) => item.id),
                            event.target.checked,
                          )
                        }
                      />
                    </th>
                    <th scope="col" className="py-2 font-medium">
                      Record
                    </th>
                    <th scope="col" className="w-32 py-2 font-medium max-md:hidden">
                      Type
                    </th>
                    <th scope="col" className="w-32 py-2 text-right font-medium">
                      Amount
                    </th>
                    <th scope="col" className="w-32 py-2 text-right font-medium max-sm:hidden">
                      Approved
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) => (
                    <tr
                      key={item.id}
                      className={cx('border-b border-rule transition-colors', selected.has(item.id) ? 'bg-stone/80' : 'hover:bg-stone/50')}
                    >
                      <td className="py-2.5">
                        <Checkbox
                          id={`pick-${item.id}`}
                          className="block"
                          checked={selected.has(item.id)}
                          onChange={(event) => choose([item.id], event.target.checked)}
                          aria-label={`Select ${item.party ?? item.filename}`}
                        />
                      </td>
                      <td className="py-2.5 pr-4">
                        <Link to={`/review/${item.id}`} className="block truncate font-medium hover:underline">
                          <bdi>{item.party ?? item.filename}</bdi>
                        </Link>
                        <span className="block truncate text-sm text-ink-2">
                          <bdi>{item.reference ?? item.filename}</bdi>
                        </span>
                      </td>
                      <td className="truncate py-2.5 max-md:hidden">{typeLabel(item.document_type)}</td>
                      <td className="figures truncate py-2.5 text-right">{formatMoney(item.amount, item.currency)}</td>
                      <td className="py-2.5 text-right text-ink-2 max-sm:hidden">{format.date(item.approved_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <Pagination
                page={data.page}
                pages={data.pages}
                total={data.total}
                pageSize={PAGE_SIZE}
                noun={data.total === 1 ? 'record' : 'records'}
                onPage={setPage}
              />
            </>
          )}
        </section>

        <section aria-label="Export options" className="flex flex-col gap-5 lg:sticky lg:top-20">
          <RadioRows legend="Format" name="format" value={fileFormat} onChange={setFileFormat} options={FORMATS} />
          {fileFormat === 'csv' && <RadioRows legend="Rows" name="layout" value={layout} onChange={setLayout} options={LAYOUTS} />}
          <div className="flex flex-col gap-2">
            <Button
              variant="primary"
              icon={FileOutput}
              disabled={!selected.size}
              busy={run.isPending}
              onClick={() =>
                run.mutate(
                  { document_ids: [...selected], format: fileFormat, layout },
                  { onSuccess: (name) => toast.success(`Exported ${name}`), onError: toast.error },
                )
              }
            >
              {selected.size ? `Export ${plural(selected.size, 'record', 'records')}` : 'Export'}
            </Button>
            <p role="status" className="text-sm text-ink-2">
              {selected.size ? 'The file is made on this computer and saved to your downloads folder.' : 'Select the records to include.'}
            </p>
          </div>
        </section>
      </div>
    </Page>
  )
}
