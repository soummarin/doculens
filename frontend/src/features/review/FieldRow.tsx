import { CircleAlert, PencilLine, Undo2 } from 'lucide-react'
import { useId } from 'react'
import { useMeta } from '@/api/queries'
import { Confidence } from '@/components/ui/Confidence'
import { useFormat } from '@/hooks/usePreferences'
import { cx } from '@/lib/cx'
import { isArabic, plural } from '@/lib/format'
import type { Clause, DatedNote, Issue, LineItem, ReviewField } from '@/types/api'
import { isStructured, sameDraft, toDraft, type Draft } from './draft'
import { ClausesEditor, DatedNotesEditor, LineItemsEditor, TextListEditor } from './RowEditors'

interface Props {
  field: ReviewField
  draft: Draft | undefined
  issues: Issue[]
  error?: string
  active: boolean
  readOnly: boolean
  onChange: (draft: Draft) => void
  onFocus: () => void
}

export function FieldRow({ field, draft, issues, error, active, readOnly, onChange, onFocus }: Props) {
  const id = useId()
  const { format } = useFormat()
  const { data: meta } = useMeta()
  const stored = toDraft(field, field.value, format)
  const value = draft ?? stored
  const edited = !sameDraft(value, stored)
  const original = toDraft(field, field.original_value, format)
  const structured = isStructured(field)
  const missing = field.required && (value === '' || (Array.isArray(value) && !value.length))
  const problem = error ?? issues.find((issue) => issue.severity === 'error')?.message
  const warnings = issues.filter((issue) => issue.severity === 'warning')
  const source = field.page && !edited && !field.is_corrected ? `Read from page ${field.page}` : null
  // What a screen reader says after the name and the value: first what is wrong, then how sure and from where.
  const notes = [
    problem && !(edited && !error) && `${id}-problem`,
    ...warnings.map((_, index) => `${id}-warning-${index}`),
    `${id}-state`,
    source && `${id}-source`,
    active && field.hint && `${id}-hint`,
  ]
    .filter(Boolean)
    .join(' ')

  const control = {
    id,
    readOnly,
    dir: isArabic(String(value)) ? ('rtl' as const) : undefined,
    'aria-required': field.required || undefined,
    'aria-invalid': problem && !edited ? (true as const) : undefined,
    'aria-describedby': notes,
  }

  return (
    <div
      id={`field-${field.name}`}
      onFocus={onFocus}
      className={cx(
        'relative -mx-3 rounded-md px-3 transition-colors duration-100',
        structured ? 'py-2.5' : 'py-1.5 max-sm:py-2.5',
        active && 'bg-mark-soft/45',
      )}
    >
      <div className={cx('grid items-start gap-x-3', !structured && 'sm:grid-cols-[8.25rem_minmax(0,1fr)]')}>
        <div className={cx('flex items-baseline justify-between gap-3', structured ? 'mb-1.5' : 'pb-1 sm:h-9 sm:items-center sm:pb-0')}>
          <label htmlFor={structured ? undefined : id} className="font-medium">
            {field.label}
            {field.required && (
              <span aria-hidden className="text-ember">
                {'\u00a0'}*
              </span>
            )}
          </label>
          <span id={`${id}-state`} className={cx('flex', !structured && 'sm:hidden')}>
            <State field={field} edited={edited} missing={missing} />
          </span>
          {source && (
            <span id={`${id}-source`} hidden>
              {source}
            </span>
          )}
        </div>
        <div className="min-w-0">
          <div className={cx(!structured && 'grid items-start gap-x-3 sm:grid-cols-[minmax(0,1fr)_4.75rem]')}>
            <div className="min-w-0">
              {field.type === 'line_items' ? (
                <LineItemsEditor label={field.label} rows={value as LineItem[]} readOnly={readOnly} onChange={onChange} />
              ) : field.type === 'text_list' ? (
                <TextListEditor label={field.label} rows={value as string[]} readOnly={readOnly} onChange={onChange} />
              ) : field.type === 'clauses' ? (
                <ClausesEditor label={field.label} rows={value as Clause[]} readOnly={readOnly} onChange={onChange} />
              ) : field.type === 'dated_notes' ? (
                <DatedNotesEditor label={field.label} rows={value as DatedNote[]} readOnly={readOnly} onChange={onChange} />
              ) : field.type === 'multiline' ? (
                <textarea
                  {...control}
                  rows={Math.min(6, Math.max(2, String(value).split('\n').length, Math.ceil(String(value).length / 58)))}
                  value={value as string}
                  onChange={(event) => onChange(event.target.value)}
                  className="control"
                />
              ) : field.type === 'currency' ? (
                <select
                  id={id}
                  aria-describedby={notes}
                  aria-invalid={control['aria-invalid']}
                  aria-required={control['aria-required']}
                  disabled={readOnly}
                  value={value as string}
                  onChange={(event) => onChange(event.target.value)}
                  className="control"
                >
                  <option value="">Not stated</option>
                  {value && !meta?.currencies.some((currency) => currency.code === value) && (
                    <option value={value as string}>{value as string}</option>
                  )}
                  {meta?.currencies.map((currency) => (
                    <option key={currency.code} value={currency.code}>
                      {currency.code}, {currency.label}
                    </option>
                  ))}
                </select>
              ) : (
                <input
                  {...control}
                  type="text"
                  autoComplete="off"
                  inputMode={field.type === 'amount' ? 'decimal' : undefined}
                  placeholder={!readOnly && field.type === 'date' ? format : undefined}
                  value={value as string}
                  onChange={(event) => onChange(event.target.value)}
                  className={cx('control', ['amount', 'date'].includes(field.type) && 'figures')}
                />
              )}
            </div>
            {!structured && (
              <span className="hidden h-9 items-center justify-end sm:flex">
                <State field={field} edited={edited} missing={missing} />
              </span>
            )}
          </div>

          {problem && !(edited && !error) && (
            <p id={`${id}-problem`} role={error ? 'alert' : undefined} className="mt-1.5 flex items-start gap-1.5 text-sm text-crimson">
              <CircleAlert aria-hidden className="mt-0.5 size-3.5 shrink-0" strokeWidth={2.2} />
              {problem}
            </p>
          )}
          {warnings.map((warning, index) => (
            <p key={warning.code + warning.message} id={`${id}-warning-${index}`} className="mt-1.5 flex items-start gap-1.5 text-sm text-ochre">
              <CircleAlert aria-hidden className="mt-0.5 size-3.5 shrink-0" strokeWidth={2.2} />
              {warning.message}
            </p>
          ))}

          {active && (
            <div className="flex flex-col gap-2 pt-2 text-sm">
              {field.hint && (
                <p id={`${id}-hint`} className="text-ink-2">
                  {field.hint}
                </p>
              )}
              <Evidence field={field} />
              {!sameDraft(value, original) && !readOnly && (
                <button
                  type="button"
                  onClick={() => onChange(original)}
                  className="inline-flex items-center gap-1.5 self-start rounded-sm text-left text-ink-2 hover:text-ink"
                >
                  <Undo2 aria-hidden className="size-3.5 shrink-0" strokeWidth={2} />
                  <span>
                    {structured ? (
                      'Go back to the rows that were read'
                    ) : original === '' ? (
                      'Go back to blank, as it was read'
                    ) : (
                      <>
                        Go back to “<bdi>{String(original).replaceAll('\n', ', ')}</bdi>”
                      </>
                    )}
                  </span>
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

function State({ field, edited, missing }: { field: ReviewField; edited: boolean; missing: boolean }) {
  if (edited) return <span className="text-sm whitespace-nowrap text-ember-deep">Not saved</span>
  if (field.is_corrected)
    return (
      <span className="inline-flex items-center gap-1 text-sm text-ink-2" title={field.corrected_by ? `Changed by ${field.corrected_by}` : undefined}>
        <PencilLine aria-hidden className="size-3.5" strokeWidth={1.75} />
        Corrected
      </span>
    )
  if (missing) return null
  if (field.confidence === null) return <span className="text-sm whitespace-nowrap text-ink-3">Not found</span>
  return <Confidence score={field.confidence} />
}

/** The document's own words, set in the serif, with how the score was reached. */
function Evidence({ field }: { field: ReviewField }) {
  if (!field.evidence_text && !field.confidence_factors.length)
    return (
      <p className="text-ink-2">
        {field.is_corrected
          ? 'This value was entered by a reviewer. It was not found in the document.'
          : 'Nothing in the document matched this field.'}
      </p>
    )
  const text = field.evidence_text ?? ''
  const short = text.length > 260 ? `${text.slice(0, 260).trimEnd()}…` : text
  return (
    <>
      {text && (
        <blockquote className="leading-relaxed">
          <p dir="auto" className="font-source text-base break-words">
            <span className="marked">{short}</span>
          </p>
          {field.page && <footer className="mt-0.5 text-ink-2">Read from page {field.page}</footer>}
        </blockquote>
      )}
      {field.confidence_factors.length > 0 && (
        <details className="group">
          <summary className="inline list-none rounded-sm text-ink-2 underline decoration-rule-strong underline-offset-3 hover:text-ink">
            How this score was reached
          </summary>
          <dl className="figures mt-1.5 max-w-sm">
            {field.confidence_factors.map((factor, index) => (
              <div key={factor.code + index} className="flex justify-between gap-6 border-b border-rule py-1">
                <dt className="text-ink-2">{factor.label}</dt>
                <dd>{index === 0 || factor.effect < 0 ? percent(factor.effect) : `+${percent(factor.effect)}`}</dd>
              </div>
            ))}
            <div className="flex justify-between gap-6 py-1 font-semibold">
              <dt>Score</dt>
              <dd>{percent(field.confidence ?? 0)}</dd>
            </div>
          </dl>
        </details>
      )}
    </>
  )
}

const percent = (value: number) => `${value < 0 ? '\u2212' : ''}${Math.abs(Math.round(value * 100))}`

export function IssueList({ issues, onSelect }: { issues: Issue[]; onSelect: (field: string) => void }) {
  if (!issues.length) return null
  const errors = issues.filter((issue) => issue.severity === 'error').length
  const warnings = issues.length - errors
  const title = [errors && `${plural(errors, 'problem', 'problems')} to fix`, warnings && `${plural(warnings, 'thing', 'things')} to check`]
    .filter(Boolean)
    .join(', ')
  return (
    <section
      aria-label="Validation"
      className={cx('rounded-md border px-3.5 py-2.5', errors ? 'border-crimson/30 bg-crimson-soft' : 'border-ochre/25 bg-ochre-soft')}
    >
      <h2 className="font-semibold">{title}</h2>
      <ul className="mt-0.5">
        {issues.map((issue) => (
          <li key={issue.code + issue.message}>
            {issue.field ? (
              <button
                type="button"
                onClick={() => onSelect(issue.field!)}
                className="rounded-sm text-left underline decoration-ink/25 underline-offset-3 hover:decoration-ink"
              >
                {issue.message}
              </button>
            ) : (
              issue.message
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}
