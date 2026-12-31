import { useMeta } from '@/api/queries'
import { cx } from '@/lib/cx'
import { formatPercent } from '@/lib/format'
import type { Meta } from '@/types/api'

export type Band = 'high' | 'medium' | 'low'

export function bandOf(score: number, bands: Meta['confidence_bands'] | undefined): Band {
  if (score >= (bands?.high ?? 0.85)) return 'high'
  return score >= (bands?.medium ?? 0.65) ? 'medium' : 'low'
}

export const BAND_WORDS: Record<Band, string> = { high: 'High', medium: 'Medium', low: 'Low' }
const FILL: Record<Band, string> = { high: 'bg-sage', medium: 'bg-mark', low: 'bg-crimson' }
const STEPS: Record<Band, number> = { high: 3, medium: 2, low: 1 }

/** Three steps and a number, so the level is readable without relying on colour. */
export function Confidence({ score, className }: { score: number | null | undefined; className?: string }) {
  const { data } = useMeta()
  if (score === null || score === undefined) return null
  const band = bandOf(score, data?.confidence_bands)
  return (
    <span className={cx('inline-flex items-center gap-1.5 whitespace-nowrap', className)}>
      <span aria-hidden className="flex items-end gap-0.5">
        {[1, 2, 3].map((step) => (
          <span key={step} className={cx('w-1 rounded-[1px]', step <= STEPS[band] ? FILL[band] : 'bg-stone-deep')} style={{ height: 4 + step * 3 }} />
        ))}
      </span>
      <span className="figures text-sm text-ink-2">
        <span className="sr-only">{BAND_WORDS[band]} confidence, </span>
        {formatPercent(score)}
      </span>
    </span>
  )
}
