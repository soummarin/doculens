import { CornerDownLeft, Search } from 'lucide-react'
import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { useDocuments } from '@/api/queries'
import { Status } from '@/components/ui/Status'
import { useDebounced } from '@/hooks/useDebounced'
import { useTypeLabels } from '@/hooks/usePreferences'
import { cx } from '@/lib/cx'

/** Looks through file names and extracted values. "/" focuses it from anywhere. */
export function SearchBox({ className }: { className?: string }) {
  const id = useId()
  const navigate = useNavigate()
  const typeLabel = useTypeLabels()
  const input = useRef<HTMLInputElement>(null)
  const [text, setText] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const term = useDebounced(text.trim(), 180)
  const enabled = open && term.length > 1
  const { data, isFetching } = useDocuments({ q: term, page_size: 6 }, { enabled })
  const results = enabled ? (data?.items ?? []) : []

  useEffect(() => {
    const onKey = (event: globalThis.KeyboardEvent) => {
      const typing = (event.target as HTMLElement).closest('input, textarea, select, [contenteditable], dialog')
      if (event.key === '/' && !typing && !event.metaKey && !event.ctrlKey) {
        event.preventDefault()
        input.current?.focus()
      }
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [])

  const leave = (to: string) => {
    setOpen(false)
    setText('')
    setActive(-1)
    input.current?.blur()
    navigate(to)
  }

  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Escape') {
      if (text) setText('')
      else input.current?.blur()
      setActive(-1)
    } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      const step = event.key === 'ArrowDown' ? 1 : -1
      setActive((current) => Math.max(-1, Math.min(results.length - 1, current + step)))
    } else if (event.key === 'Enter' && text.trim()) {
      const chosen = results[active]
      leave(chosen ? `/review/${chosen.id}` : `/documents?q=${encodeURIComponent(text.trim())}`)
    }
  }

  return (
    <div className={cx('relative', className)} onBlur={(event) => !event.currentTarget.contains(event.relatedTarget) && setOpen(false)}>
      <Search aria-hidden className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-ink-3" strokeWidth={1.75} />
      <input
        ref={input}
        type="search"
        role="combobox"
        aria-label="Search documents"
        aria-expanded={enabled}
        aria-controls={id}
        aria-activedescendant={active >= 0 ? `${id}-${active}` : undefined}
        aria-autocomplete="list"
        autoComplete="off"
        placeholder="Search names, numbers and amounts"
        value={text}
        onFocus={() => setOpen(true)}
        onChange={(event) => {
          setText(event.target.value)
          setActive(-1)
          setOpen(true)
        }}
        onKeyDown={onKeyDown}
        className="control pr-9 pl-8.5 [&::-webkit-search-cancel-button]:hidden"
      />
      {!text && (
        <kbd
          aria-hidden
          className="pointer-events-none absolute top-2 right-2 rounded-sm border border-rule px-1.5 font-sans text-xs leading-[1.125rem] text-ink-3 max-sm:hidden"
        >
          /
        </kbd>
      )}
      {enabled && (
        <div className="absolute inset-x-0 top-full z-40 mt-1.5 animate-pop overflow-hidden rounded-md border border-rule bg-surface shadow-float">
          <ul id={id} role="listbox" aria-label="Matching documents" className="p-1">
            {results.map((item, index) => (
              <li key={item.id} id={`${id}-${index}`} role="option" aria-selected={index === active}>
                <button
                  type="button"
                  tabIndex={-1}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => leave(`/review/${item.id}`)}
                  className={cx(
                    'flex w-full items-center gap-3 rounded-sm px-2.5 py-1.5 text-left',
                    index === active ? 'bg-stone' : 'hover:bg-stone/60',
                  )}
                >
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium">{item.party ?? item.filename}</span>
                    <span className="block truncate text-sm text-ink-2">
                      {item.match ?? `${typeLabel(item.document_type)}${item.reference ? ` ${item.reference}` : ''}`}
                    </span>
                  </span>
                  <Status status={item.status} className="text-sm text-ink-2" />
                </button>
              </li>
            ))}
          </ul>
          {!results.length && (
            <p className="px-3.5 pt-1 pb-3 text-ink-2">{isFetching || term !== text.trim() ? 'Searching' : `Nothing matches “${term}”.`}</p>
          )}
          {(data?.total ?? 0) > results.length && (
            <button
              type="button"
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => leave(`/documents?q=${encodeURIComponent(term)}`)}
              className="flex w-full items-center justify-between border-t border-rule px-3.5 py-2 text-sm text-ink-2 hover:bg-stone/60"
            >
              See all {data?.total} matches
              <CornerDownLeft aria-hidden className="size-3.5" />
            </button>
          )}
        </div>
      )}
    </div>
  )
}
