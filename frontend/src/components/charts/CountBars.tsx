import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { formatNumber } from '@/lib/format'

export interface CountRow {
  key: string
  label: ReactNode
  count: number
  to?: string
  note?: string
}

/** One hue, lengths compared on a shared baseline, every value written out. */
export function CountBars({ rows, label }: { rows: CountRow[]; label: string }) {
  const most = Math.max(...rows.map((row) => row.count), 1)
  return (
    <ul aria-label={label} className="flex flex-col">
      {rows.map((row) => {
        const body = (
          <>
            <span className="flex items-baseline justify-between gap-4">
              <span className="truncate group-hover:underline group-hover:decoration-rule-strong group-hover:underline-offset-3">{row.label}</span>{' '}
              <span className="figures shrink-0">
                <span className="font-semibold">{formatNumber(row.count)}</span>
                {row.note && <span className="sr-only">, </span>}
                {row.note && <span className="ml-1.5 text-sm text-ink-2">{row.note}</span>}
              </span>
            </span>
            <span
              aria-hidden
              className="mt-1.5 block h-1.5 rounded-r-sm bg-chart-single"
              style={{ width: `${Math.max((row.count / most) * 100, 1.5)}%` }}
            />
          </>
        )
        return (
          <li key={row.key}>
            {row.to ? (
              <Link to={row.to} className="group block rounded-sm py-2">
                {body}
              </Link>
            ) : (
              <div className="py-2">{body}</div>
            )}
          </li>
        )
      })}
    </ul>
  )
}
