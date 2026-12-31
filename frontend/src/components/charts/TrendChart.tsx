import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useFormat } from '@/hooks/usePreferences'
import { plural } from '@/lib/format'
import type { DayCount } from '@/types/api'

const PROCESSED = 'var(--color-chart-processed)'
const FAILED = 'var(--color-chart-failed)'
const AXIS = { fontSize: 12, fill: 'var(--color-ink-2)' }

/** Documents finished per period. The same figures are available as a table below the chart. */
export default function TrendChart({ series, height = 220 }: { series: DayCount[]; height?: number }) {
  const format = useFormat()
  const name = (point: DayCount) => (point.start === point.end ? format.day(point.start) : `${format.day(point.start)} to ${format.day(point.end)}`)
  const short = (iso: string) => {
    const [, month, day] = iso.split('-').map(Number)
    return format.format === 'MM/DD/YYYY' ? `${month}/${day}` : `${day}/${month}`
  }
  const peak = Math.max(...series.map((point) => point.processed + point.failed))
  // Whole, round steps, at most five of them, ending just above the tallest bar.
  const unit = 10 ** Math.floor(Math.log10(Math.max(peak / 5, 1)))
  const step = [1, 2, 5, 10].map((multiple) => multiple * unit).find((size) => size * 5 >= peak) ?? 10 * unit
  const ticks = Array.from({ length: Math.max(Math.ceil(peak / step), 1) + 1 }, (_, index) => index * step)

  return (
    <figure aria-label="Documents processed and failed over time">
      <div aria-hidden style={{ height }}>
        <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 600, height }}>
          <BarChart accessibilityLayer={false} data={series} margin={{ top: 8, right: 0, bottom: 0, left: -24 }} barCategoryGap="28%">
            <CartesianGrid vertical={false} stroke="var(--color-rule)" />
            <XAxis
              dataKey="start"
              tickFormatter={short}
              tick={AXIS}
              tickLine={false}
              axisLine={{ stroke: 'var(--color-rule-strong)' }}
              minTickGap={18}
            />
            <YAxis allowDecimals={false} domain={[0, ticks.at(-1)!]} ticks={ticks} tick={AXIS} tickLine={false} axisLine={false} interval={0} />
            <Tooltip
              cursor={{ fill: 'var(--color-stone)', opacity: 0.6 }}
              isAnimationActive={false}
              content={({ active, payload }) => {
                const point = payload?.[0]?.payload as DayCount | undefined
                if (!active || !point) return null
                return (
                  <div className="rounded-md bg-ink px-2.5 py-1.5 text-xs text-paper">
                    <p className="font-semibold">{name(point)}</p>
                    <p className="figures">{plural(point.processed, 'document', 'documents')} processed</p>
                    {point.failed > 0 && <p className="figures">{plural(point.failed, 'attempt', 'attempts')} failed</p>}
                  </div>
                )
              }}
            />
            <Bar
              dataKey="processed"
              stackId="day"
              fill={PROCESSED}
              maxBarSize={22}
              radius={[2, 2, 0, 0]}
              stroke="var(--color-surface)"
              strokeWidth={1}
              isAnimationActive={false}
            />
            <Bar
              dataKey="failed"
              stackId="day"
              fill={FAILED}
              maxBarSize={22}
              radius={[2, 2, 0, 0]}
              stroke="var(--color-surface)"
              strokeWidth={1}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <details className="group mt-2 text-sm">
        <summary className="inline-flex list-none items-center rounded-sm text-ink-2 underline decoration-rule-strong underline-offset-3 hover:text-ink">
          <span className="group-open:hidden">Show as a table</span>
          <span className="hidden group-open:inline">Hide the table</span>
        </summary>
        <div className="scroll-slim mt-2 max-h-64 overflow-y-auto">
          <table className="figures w-full text-left">
            <thead className="text-ink-2">
              <tr>
                <th className="py-1 font-medium">Period</th>
                <th className="py-1 text-right font-medium">Processed</th>
                <th className="py-1 text-right font-medium">Failed</th>
              </tr>
            </thead>
            <tbody>
              {series.map((point) => (
                <tr key={point.start} className="border-t border-rule">
                  <td className="py-1">{name(point)}</td>
                  <td className="py-1 text-right">{point.processed}</td>
                  <td className="py-1 text-right">{point.failed}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  )
}
