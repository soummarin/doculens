import { Plus, Trash2 } from 'lucide-react'
import { Button, IconButton } from '@/components/ui/Button'
import { cx } from '@/lib/cx'
import { formatNumber } from '@/lib/format'
import type { Clause, DatedNote, LineItem } from '@/types/api'
import { money } from './draft'

interface EditorProps<Row> {
  label: string
  rows: Row[]
  readOnly: boolean
  onChange: (rows: Row[]) => void
}

const replaceAt = <Row,>(rows: Row[], index: number, row: Row) => rows.map((item, at) => (at === index ? row : item))
const removeAt = <Row,>(rows: Row[], index: number) => rows.filter((_, at) => at !== index)
const bare =
  'h-8 min-w-0 rounded-sm border border-transparent bg-transparent px-1.5 transition-colors hover:not-read-only:border-rule-strong focus-visible:border-ember focus-visible:bg-surface focus-visible:outline-none'

function AddRow({ children, onClick }: { children: string; onClick: () => void }) {
  return (
    <Button size="sm" variant="quiet" icon={Plus} onClick={onClick} className="mt-1 -ml-1.5">
      {children}
    </Button>
  )
}

const NUMBERS = [
  { key: 'quantity', label: 'Qty', name: 'Quantity', width: 'w-14' },
  { key: 'unit_price', label: 'Unit price', name: 'Unit price', width: 'w-22' },
  { key: 'amount', label: 'Amount', name: 'Amount', width: 'w-24' },
] as const

export function LineItemsEditor({ label, rows, readOnly, onChange }: EditorProps<LineItem>) {
  const show = (value: LineItem['amount'], key: string) =>
    typeof value === 'number' ? (key === 'quantity' ? formatNumber(value) : money(value)) : (value ?? '')
  return (
    <div>
      {rows.length > 0 && (
        // Scrolls sideways where the panel is too narrow, so a description never shrinks to a few letters.
        <div className="scroll-slim overflow-x-auto">
          {' '}
          <table className="w-full min-w-105 table-fixed">
            <caption className="sr-only">{label}</caption>
            <thead className="text-sm text-ink-2">
              <tr className="border-b border-rule-strong">
                <th scope="col" className="py-1 pl-1.5 text-left font-medium">
                  Description
                </th>
                {NUMBERS.map((column) => (
                  <th key={column.key} scope="col" className={cx('py-1 pr-1.5 text-right font-medium', column.width)}>
                    {column.label}
                  </th>
                ))}
                {!readOnly && (
                  <th scope="col" className="w-8">
                    <span className="sr-only">Remove</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <tr key={index} className="border-b border-rule">
                  <td>
                    <input
                      aria-label={`Description, line ${index + 1}`}
                      dir="auto"
                      title={row.description}
                      value={row.description}
                      readOnly={readOnly}
                      onChange={(event) => onChange(replaceAt(rows, index, { ...row, description: event.target.value }))}
                      className={cx(bare, 'w-full text-left')}
                    />
                  </td>
                  {NUMBERS.map((column) => (
                    <td key={column.key}>
                      <input
                        aria-label={`${column.name}, line ${index + 1}`}
                        inputMode="decimal"
                        value={show(row[column.key], column.key)}
                        readOnly={readOnly}
                        onChange={(event) => onChange(replaceAt(rows, index, { ...row, [column.key]: event.target.value }))}
                        className={cx(bare, 'figures w-full text-right')}
                      />
                    </td>
                  ))}
                  {!readOnly && (
                    <td>
                      <IconButton
                        icon={Trash2}
                        label={`Remove line ${index + 1}`}
                        onClick={() => onChange(removeAt(rows, index))}
                        className="size-7"
                      />
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {readOnly ? (
        !rows.length && <None />
      ) : (
        <AddRow onClick={() => onChange([...rows, { description: '', quantity: null, unit_price: null, amount: null }])}>Add line</AddRow>
      )}
    </div>
  )
}

export function TextListEditor({ label, rows, readOnly, onChange }: EditorProps<string>) {
  return (
    <div className="flex flex-col gap-1.5">
      {rows.map((row, index) => (
        <div key={index} className="flex items-center gap-1">
          <input
            aria-label={`${label} ${index + 1}`}
            dir="auto"
            value={row}
            readOnly={readOnly}
            onChange={(event) => onChange(replaceAt(rows, index, event.target.value))}
            className="control"
          />
          {!readOnly && <IconButton icon={Trash2} label={`Remove ${row || `row ${index + 1}`}`} onClick={() => onChange(removeAt(rows, index))} />}
        </div>
      ))}
      {readOnly ? (
        !rows.length && <None />
      ) : (
        <div>
          <AddRow onClick={() => onChange([...rows, ''])}>Add another</AddRow>
        </div>
      )}
    </div>
  )
}

export function DatedNotesEditor({ label, rows, readOnly, onChange }: EditorProps<DatedNote>) {
  return (
    <div>
      <ul aria-label={label} className="border-t border-rule">
        {rows.map((row, index) => (
          <li key={index} className="flex items-start gap-1 border-b border-rule py-1">
            <input
              aria-label={`Date ${index + 1}`}
              value={row.date}
              readOnly={readOnly}
              onChange={(event) => onChange(replaceAt(rows, index, { ...row, date: event.target.value }))}
              className={cx(bare, 'figures w-24 shrink-0 font-medium')}
            />
            <textarea
              aria-label={`What date ${index + 1} is about`}
              dir="auto"
              rows={Math.min(3, Math.ceil((row.context.length || 1) / 48))}
              value={row.context}
              readOnly={readOnly}
              onChange={(event) => onChange(replaceAt(rows, index, { ...row, context: event.target.value }))}
              className={cx(bare, 'h-auto flex-1 resize-none py-1 font-source text-[0.9375rem]')}
            />
            {!readOnly && <IconButton icon={Trash2} label={`Remove date ${index + 1}`} onClick={() => onChange(removeAt(rows, index))} />}
          </li>
        ))}
      </ul>
      {readOnly ? !rows.length && <None /> : <AddRow onClick={() => onChange([...rows, { date: '', context: '' }])}>Add date</AddRow>}
    </div>
  )
}

export function ClausesEditor({ label, rows, readOnly, onChange }: EditorProps<Clause>) {
  return (
    <div>
      <ul aria-label={label} className="border-t border-rule">
        {rows.map((row, index) => (
          <li key={index} className="border-b border-rule">
            <details className="group">
              <summary className="flex list-none items-baseline justify-between gap-3 rounded-sm py-2 hover:bg-stone/40">
                <span className="font-medium group-open:underline group-open:decoration-rule-strong group-open:underline-offset-3">
                  <bdi>{row.heading || 'New clause'}</bdi>
                </span>
                <span className="shrink-0 text-sm text-ink-2">{row.category}</span>
              </summary>
              <div className="flex flex-col gap-2 pb-3">
                <input
                  aria-label={`Heading of clause ${index + 1}`}
                  dir="auto"
                  value={row.heading}
                  readOnly={readOnly}
                  onChange={(event) => onChange(replaceAt(rows, index, { ...row, heading: event.target.value }))}
                  className="control"
                />
                <textarea
                  aria-label={`Text of clause ${index + 1}`}
                  dir="auto"
                  rows={5}
                  value={row.text}
                  readOnly={readOnly}
                  onChange={(event) => onChange(replaceAt(rows, index, { ...row, text: event.target.value }))}
                  className="control font-source text-[0.9375rem] leading-relaxed"
                />
                {!readOnly && (
                  <div>
                    <Button size="sm" variant="quiet" icon={Trash2} onClick={() => onChange(removeAt(rows, index))} className="-ml-1.5">
                      Remove clause
                    </Button>
                  </div>
                )}
              </div>
            </details>
          </li>
        ))}
      </ul>
      {readOnly ? (
        !rows.length && <None />
      ) : (
        <AddRow onClick={() => onChange([...rows, { heading: '', category: 'Other', text: '' }])}>Add clause</AddRow>
      )}
    </div>
  )
}

const None = () => <p className="py-1 text-ink-2">None found</p>
