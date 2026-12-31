import { Link } from 'react-router-dom'
import { cx } from '@/lib/cx'
import { formatNumber } from '@/lib/format'
import type { Totals } from '@/types/api'

const PARTS = [
  { key: 'in_progress', label: 'In progress', to: '/documents?status=queued&status=processing', fill: 'bg-ink-3' },
  { key: 'needs_review', label: 'Needs review', to: '/documents?status=needs_review', fill: 'bg-ember' },
  { key: 'approved', label: 'Approved', to: '/documents?status=approved', fill: 'bg-sage' },
  { key: 'rejected', label: 'Rejected', to: '/documents?status=rejected', fill: 'bg-rule-strong' },
  { key: 'failed', label: 'Failed', to: '/documents?status=failed', fill: 'bg-crimson' },
] as const

/** One line of the ledger: where every document stands, to scale, with the counts underneath. */
export function StatusLedger({ totals }: { totals: Totals }) {
  const shown = PARTS.filter((part) => totals[part.key] > 0)
  return (
    <section aria-label="Processing status" className="border-y border-ink">
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-[1.25fr_1.1fr_repeat(5,1fr)]">
        <Figure label="Documents" value={totals.documents} to="/documents" lead />
        <Figure label="Processed" value={totals.processed} to="/documents?status=needs_review&status=approved&status=rejected" lead />
        {PARTS.map((part) => (
          <Figure key={part.key} label={part.label} value={totals[part.key]} to={part.to} swatch={part.fill} />
        ))}
      </div>
      <div aria-hidden className="flex h-2 gap-0.5">
        {shown.map((part) => (
          <span key={part.key} className={cx('min-w-1', part.fill)} style={{ flexGrow: totals[part.key], flexBasis: 0 }} />
        ))}
      </div>
    </section>
  )
}

function Figure({ label, value, to, swatch, lead = false }: { label: string; value: number; to: string; swatch?: string; lead?: boolean }) {
  return (
    <Link to={to} className={cx('group block py-4 pr-3 transition-colors hover:bg-stone/50', !lead && 'lg:border-l lg:border-rule lg:pl-4')}>
      <span className={cx('figures block text-2xl font-semibold tracking-[-0.02em]', !value && !lead && 'text-ink-3')}>{formatNumber(value)}</span>{' '}
      <span className="mt-0.5 flex items-center gap-1.5 text-sm text-ink-2 group-hover:text-ink">
        {swatch && <span aria-hidden className={cx('size-2 rounded-[2px]', swatch)} />}
        {label}
      </span>
    </Link>
  )
}
