import { ArrowDown, ArrowUp, Download, Ellipsis, Eye, FileOutput, RotateCw, ScanSearch, Trash2 } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { API } from '@/api/client'
import { isInProgress } from '@/api/queries'
import { IconButton } from '@/components/ui/Button'
import { Confidence } from '@/components/ui/Confidence'
import { Checkbox } from '@/components/ui/Form'
import { Menu, type MenuItem } from '@/components/ui/Menu'
import { Status } from '@/components/ui/Status'
import { useFormat, useTypeLabels } from '@/hooks/usePreferences'
import { cx } from '@/lib/cx'
import { formatBytes, formatMoney, kindLabel, plural } from '@/lib/format'
import type { DocumentSummary } from '@/types/api'
import { Thumbnail } from './Thumbnail'

export interface TableActions {
  onPreview: (document: DocumentSummary) => void
  onDelete: (documents: DocumentSummary[]) => void
  onReprocess: (documents: DocumentSummary[]) => void
  onExport: (documents: DocumentSummary[]) => void
}

interface Props extends TableActions {
  items: DocumentSummary[]
  selected: ReadonlyMap<string, DocumentSummary>
  onSelect: (documents: DocumentSummary[], on: boolean) => void
  sort: string
  order: string
  onSort: (sort: string, order: string) => void
}

export function DocumentTable({ items, selected, onSelect, sort, order, onSort, ...actions }: Props) {
  const chosen = items.filter((item) => selected.has(item.id)).length
  const heading = { sort, order, onSort }
  return (
    <table aria-label="Documents" className="w-full table-fixed text-left">
      <thead className="border-y border-ink text-sm text-ink-2">
        <tr>
          <th scope="col" className="w-9 py-2">
            <Checkbox
              aria-label="Select every document on this page"
              checked={items.length > 0 && chosen === items.length}
              indeterminate={chosen > 0 && chosen < items.length}
              onChange={(event) => onSelect(items, event.target.checked)}
              className="block"
            />
          </th>
          <SortHeading name="name" first="asc" {...heading}>
            Document
          </SortHeading>
          <SortHeading name="type" first="asc" className="w-32 max-lg:hidden" {...heading}>
            Type
          </SortHeading>
          <SortHeading name="status" first="asc" className="w-40 max-sm:w-30" {...heading}>
            Status
          </SortHeading>
          <th scope="col" className="w-28 py-2 pr-3 font-medium max-xl:hidden">
            Confidence
          </th>
          <th scope="col" className="w-36 py-2 pr-3 text-right font-medium max-md:hidden">
            Amount
          </th>
          <SortHeading name="processed" first="desc" className="w-32 text-right max-lg:hidden" {...heading}>
            Processed
          </SortHeading>
          <SortHeading name="size" first="desc" className="w-24 text-right max-xl:hidden" {...heading}>
            Size
          </SortHeading>
          <th scope="col" className="w-11">
            <span className="sr-only">Actions</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {items.map((item) => (
          <Row key={item.id} item={item} selected={selected.has(item.id)} onSelect={onSelect} {...actions} />
        ))}
      </tbody>
    </table>
  )
}

function SortHeading({
  name,
  first,
  sort,
  order,
  onSort,
  className,
  children,
}: {
  name: string
  first: 'asc' | 'desc'
  sort: string
  order: string
  onSort: Props['onSort']
  className?: string
  children: string
}) {
  const active = sort === name
  const Icon = order === 'asc' ? ArrowUp : ArrowDown
  const next = active ? (order === 'asc' ? 'desc' : 'asc') : first
  return (
    <th
      scope="col"
      aria-sort={active ? (order === 'asc' ? 'ascending' : 'descending') : undefined}
      className={cx('py-2 pr-3 font-medium', className)}
    >
      <button
        type="button"
        onClick={() => onSort(name, next)}
        className={cx(
          'group inline-flex items-center gap-1 rounded-sm align-top font-medium hover:text-ink',
          className?.includes('text-right') && 'flex-row-reverse',
          active && 'text-ink',
        )}
      >
        {children}
        <Icon aria-hidden className={cx('size-3', !active && 'opacity-0 group-hover:opacity-50')} strokeWidth={2.2} />
      </button>
    </th>
  )
}

function Row({
  item,
  selected,
  onSelect,
  onPreview,
  onDelete,
  onReprocess,
  onExport,
}: { item: DocumentSummary; selected: boolean; onSelect: Props['onSelect'] } & TableActions) {
  const navigate = useNavigate()
  const format = useFormat()
  const typeLabel = useTypeLabels()
  const busy = isInProgress(item.status)
  const issues = (item.error_count ?? 0) + (item.warning_count ?? 0)

  const menu: (MenuItem | false)[] = [
    { label: item.status === 'needs_review' ? 'Review' : 'Open', icon: ScanSearch, onSelect: () => navigate(`/review/${item.id}`) },
    Boolean(item.page_count) && !busy && { label: 'Preview', icon: Eye, onSelect: () => onPreview(item) },
    { label: 'Download original', icon: Download, onSelect: () => window.location.assign(`${API}/documents/${item.id}/file`) },
    item.status === 'approved' && { label: 'Export', icon: FileOutput, onSelect: () => onExport([item]) },
    { label: 'Process again', icon: RotateCw, onSelect: () => onReprocess([item]), disabled: busy },
    { label: 'Delete', icon: Trash2, onSelect: () => onDelete([item]), danger: true },
  ]

  return (
    <tr className={cx('relative border-b border-rule transition-colors', selected ? 'bg-stone/80' : 'hover:bg-stone/50')}>
      <td className="py-2.5">
        <Checkbox
          aria-label={`Select ${item.filename}`}
          checked={selected}
          onChange={(event) => onSelect([item], event.target.checked)}
          className="relative z-10 block"
        />
      </td>
      <td className="py-2.5 pr-4">
        <div className="flex items-center gap-3">
          <Thumbnail document={item} onOpen={() => onPreview(item)} />
          <div className="min-w-0">
            <Link to={`/review/${item.id}`} className="block truncate font-medium after:absolute after:inset-0">
              <bdi>{item.party ?? item.filename}</bdi>
            </Link>
            <p className="flex items-center gap-2 text-sm text-ink-2">
              <span className="truncate">
                {item.match ? (
                  <bdi>{item.match}</bdi>
                ) : item.party ? (
                  item.filename
                ) : (
                  `${kindLabel(item.mime_type)}${item.page_count ? `, ${plural(item.page_count, 'page', 'pages')}` : ''}`
                )}
              </span>
              {item.is_sample && !item.match && <span className="shrink-0 rounded-sm bg-stone px-1.5 text-xs max-sm:hidden">Sample</span>}
            </p>
          </div>
        </div>
      </td>
      <td className="truncate py-2.5 pr-3 max-lg:hidden">{typeLabel(item.document_type)}</td>
      <td className="py-2.5 pr-3">
        <Status status={item.status} job={item.job} className="max-w-full" />
        {item.status === 'failed' && item.error_message && (
          <p className="truncate text-sm text-ink-2" title={item.error_message}>
            {item.error_message}
          </p>
        )}
        {item.status === 'needs_review' && issues > 0 && <p className="text-sm text-ink-2">{plural(issues, 'thing to check', 'things to check')}</p>}
      </td>
      <td className="py-2.5 pr-3 max-xl:hidden">
        <Confidence score={item.overall_confidence} />
      </td>
      <td className="figures truncate py-2.5 pr-3 text-right max-md:hidden">{formatMoney(item.amount, item.currency)}</td>
      <td className="py-2.5 pr-3 text-right text-ink-2 max-lg:hidden">
        {item.processed_at && <span title={format.dateTime(item.processed_at)}>{format.relative(item.processed_at)}</span>}
      </td>
      <td className="figures py-2.5 pr-3 text-right text-ink-2 max-xl:hidden">{formatBytes(item.file_size)}</td>
      <td className="py-2.5">
        <div className="relative z-10 flex justify-end">
          <Menu
            items={menu.filter((entry) => !!entry)}
            trigger={(props) => <IconButton icon={Ellipsis} label={`Actions for ${item.filename}`} {...props} />}
          />
        </div>
      </td>
    </tr>
  )
}
