import { Link } from 'react-router-dom'
import { useFormat } from '@/hooks/usePreferences'
import { describe } from '@/lib/activity'
import { cx } from '@/lib/cx'
import type { AuditEntry } from '@/types/api'

export function Timeline({ entries, showDocument = false }: { entries: AuditEntry[]; showDocument?: boolean }) {
  const format = useFormat()
  return (
    <ol className="relative mt-4 flex flex-col gap-3.5 before:absolute before:inset-y-2 before:left-[3px] before:w-px before:bg-rule">
      {entries.map((entry) => {
        const { text, object, detail, tone } = describe(entry, format.format)
        return (
          <li key={entry.id} className="relative pl-5">
            <span
              aria-hidden
              className={cx(
                'absolute top-[7px] left-0 size-[7px] rounded-full ring-4 ring-paper',
                tone === 'good' ? 'bg-sage' : tone === 'bad' ? 'bg-crimson' : 'bg-rule-strong',
              )}
            />
            <p className="break-words">
              <span className="font-medium">{entry.performed_by}</span> {text}{' '}
              {!showDocument || !entry.document_name ? (
                object
              ) : entry.document_id ? (
                <Link to={`/review/${entry.document_id}`} className="underline decoration-rule-strong underline-offset-3 hover:decoration-ink">
                  {entry.document_name}
                </Link>
              ) : (
                entry.document_name
              )}
            </p>
            {detail && <p className="text-sm break-words whitespace-pre-line text-ink-2">{detail}</p>}
            <time dateTime={entry.timestamp} title={format.dateTime(entry.timestamp)} className="text-xs text-ink-3">
              {format.relative(entry.timestamp)}
            </time>
          </li>
        )
      })}
    </ol>
  )
}
