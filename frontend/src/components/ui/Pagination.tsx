import { ChevronLeft, ChevronRight } from 'lucide-react'
import { formatNumber } from '@/lib/format'
import { IconButton } from './Button'

export function Pagination({
  page,
  pages,
  total,
  pageSize,
  onPage,
  noun,
}: {
  page: number
  pages: number
  total: number
  pageSize: number
  onPage: (page: number) => void
  noun: string
}) {
  if (total === 0) return null
  const first = (page - 1) * pageSize + 1
  return (
    <nav aria-label="Pages" className="flex items-center justify-between gap-4 py-3 text-ink-2">
      <p className="figures text-sm">
        {formatNumber(first)} to {formatNumber(Math.min(total, page * pageSize))} of {formatNumber(total)} {noun}
      </p>
      {pages > 1 && (
        <div className="flex items-center gap-1">
          <IconButton icon={ChevronLeft} label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)} />
          <span className="figures px-1 text-sm">
            Page {page} of {pages}
          </span>
          <IconButton icon={ChevronRight} label="Next page" disabled={page >= pages} onClick={() => onPage(page + 1)} />
        </div>
      )}
    </nav>
  )
}
