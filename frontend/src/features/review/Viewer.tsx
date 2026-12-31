import { ChevronDown, ChevronUp, Download, Highlighter, Maximize, Minus, Plus } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { API, pageImage } from '@/api/client'
import { IconButton } from '@/components/ui/Button'
import { useStored } from '@/hooks/useStored'
import { cx } from '@/lib/cx'
import type { EvidenceBox, PageInfo, ReviewField } from '@/types/api'

const ZOOMS = [0.5, 0.75, 1, 1.25, 1.5, 2, 3]
const WIDTHS = [900, 1400, 2000, 2600]
const GUTTER = 48

export interface Focus {
  field: string
  /** Changes on every selection, so choosing the same field again scrolls back to it. */
  at: number
}

export function Viewer({
  documentId,
  filename,
  pages,
  fields,
  focus,
  fileAvailable,
  onSelect,
}: {
  documentId: string
  filename: string
  pages: PageInfo[]
  fields: ReviewField[]
  focus: Focus | null
  fileAvailable: boolean
  onSelect: (field: string) => void
}) {
  const scroller = useRef<HTMLDivElement>(null)
  const sheets = useRef(new Map<number, HTMLDivElement>())
  const [zoom, setZoom] = useState(1)
  const [width, setWidth] = useState(0)
  const [page, setPage] = useState(1)
  const [showAll, setShowAll] = useStored('doculens.evidence', true)

  useEffect(() => {
    const node = scroller.current
    if (!node) return
    const observer = new ResizeObserver(() => setWidth(node.clientWidth))
    observer.observe(node)
    return () => observer.disconnect()
  }, [])

  const fit = Math.min(Math.max(width - GUTTER, 240), 1100)
  const sheetWidth = Math.round(fit * zoom)

  // The page counted as current is the one crossing the upper third of the view.
  const onScroll = () => {
    const node = scroller.current
    if (!node) return
    const line = node.scrollTop + node.clientHeight / 3
    let current = 1
    sheets.current.forEach((sheet, number) => {
      if (sheet.offsetTop <= line) current = Math.max(current, number)
    })
    setPage(current)
  }

  const goTo = (number: number) => {
    const sheet = sheets.current.get(number)
    if (sheet) scroller.current?.scrollTo({ top: sheet.offsetTop - 20, behavior: 'smooth' })
  }

  const boxes = useMemo(() => {
    const map = new Map<number, { field: ReviewField; box: EvidenceBox }[]>()
    for (const field of fields) for (const box of field.boxes) map.set(box.page, [...(map.get(box.page) ?? []), { field, box }])
    return map
  }, [fields])

  useEffect(() => {
    const node = scroller.current
    const field = fields.find((item) => item.name === focus?.field)
    const box = field?.boxes.find((item) => item.role === 'value') ?? field?.boxes[0]
    const sheet = box && sheets.current.get(box.page)
    if (!node || !box || !sheet) return
    const top = sheet.offsetTop + box.y * sheet.offsetHeight
    const left = sheet.offsetLeft + box.x * sheet.offsetWidth
    const visible = top > node.scrollTop + 40 && top < node.scrollTop + node.clientHeight - 80
    const across = left > node.scrollLeft && left < node.scrollLeft + node.clientWidth - 60
    if (visible && across) return
    node.scrollTo({ top: visible ? node.scrollTop : top - node.clientHeight / 3, left: across ? node.scrollLeft : left - 60, behavior: 'smooth' })
    // Scroll when a field is chosen, not when values are saved.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focus, width > 0])

  const step = (direction: 1 | -1) => setZoom((current) => ZOOMS[Math.max(0, Math.min(ZOOMS.length - 1, ZOOMS.indexOf(current) + direction))] ?? 1)
  const pixels = sheetWidth * Math.min(window.devicePixelRatio || 1, 2)
  const imageWidth = WIDTHS.find((option) => option >= pixels) ?? WIDTHS[WIDTHS.length - 1]!

  return (
    <section aria-label="Original document" className="flex h-full min-h-0 flex-col bg-stone">
      <div role="toolbar" aria-label="Document view" className="flex h-11 shrink-0 items-center gap-1 border-b border-rule bg-paper px-2">
        <IconButton icon={ChevronUp} label="Previous page" disabled={page <= 1} onClick={() => goTo(page - 1)} />
        <IconButton icon={ChevronDown} label="Next page" disabled={page >= pages.length} onClick={() => goTo(page + 1)} />
        <span className="figures px-1.5 text-sm whitespace-nowrap text-ink-2" aria-live="polite">
          Page {page} of {pages.length}
        </span>
        <span aria-hidden className="mx-1.5 h-5 w-px bg-rule" />
        <IconButton icon={Minus} label="Zoom out" disabled={zoom === ZOOMS[0]} onClick={() => step(-1)} />
        <span className="figures w-10 text-center text-sm text-ink-2">{Math.round(zoom * 100)}%</span>
        <IconButton icon={Plus} label="Zoom in" disabled={zoom === ZOOMS[ZOOMS.length - 1]} onClick={() => step(1)} />
        <IconButton icon={Maximize} label="Fit to width" disabled={zoom === 1} onClick={() => setZoom(1)} className="max-sm:hidden" />
        <span className="ml-auto flex items-center gap-1">
          <IconButton
            icon={Highlighter}
            label="Show all evidence"
            pressed={showAll}
            onClick={() => setShowAll(!showAll)}
          />
          <IconButton
            icon={Download}
            label={fileAvailable ? 'Download original' : 'The original file was removed by the retention rule'}
            disabled={!fileAvailable}
            onClick={() => window.location.assign(`${API}/documents/${documentId}/file`)}
          />
        </span>
      </div>

      {/* Focusable so that it can be scrolled from the keyboard. */}
      <div
        ref={scroller}
        onScroll={onScroll}
        role="region"
        aria-label="Pages"
        tabIndex={0}
        className="scroll-slim relative min-h-0 flex-1 overflow-auto focus-visible:-outline-offset-2"
      >
        <div className="mx-auto flex w-max min-w-full flex-col items-center gap-5 px-6 py-5">
          {pages.map((info) => (
            <div
              key={info.page_number}
              ref={(node) => {
                if (node) sheets.current.set(info.page_number, node)
                else sheets.current.delete(info.page_number)
              }}
              className="relative bg-white shadow-page"
              style={{ width: sheetWidth, aspectRatio: `${info.width} / ${info.height}` }}
            >
              {width > 0 && (
                <img
                  src={pageImage(documentId, info.page_number, imageWidth)}
                  alt={`Page ${info.page_number} of ${filename}`}
                  loading={info.page_number > 2 ? 'lazy' : undefined}
                  draggable={false}
                  className="absolute inset-0 size-full"
                />
              )}
              {(boxes.get(info.page_number) ?? []).map(({ field, box }, index) => (
                <Mark
                  key={`${field.name}-${index}`}
                  field={field}
                  box={box}
                  active={field.name === focus?.field}
                  quiet={!showAll}
                  onSelect={onSelect}
                />
              ))}
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

/** One passage under the highlighter. Chosen passages are filled in; the rest are only underlined. */
function Mark({
  field,
  box,
  active,
  quiet,
  onSelect,
}: {
  field: ReviewField
  box: EvidenceBox
  active: boolean
  quiet: boolean
  onSelect: (field: string) => void
}) {
  if (!active && (quiet || box.role === 'label')) return null
  const pad = 0.0035
  return (
    <button
      type="button"
      tabIndex={-1}
      title={field.label}
      aria-label={`Evidence for ${field.label}`}
      onClick={() => onSelect(field.name)}
      className={cx(
        'absolute rounded-[2px] mix-blend-multiply transition-colors duration-150',
        active ? (box.role === 'label' ? 'border-b-2 border-mark' : 'bg-mark/75') : 'border-b-2 border-mark/70 hover:bg-mark-soft',
      )}
      style={{
        left: `${(box.x - pad) * 100}%`,
        top: `${(box.y - pad / 2) * 100}%`,
        width: `${(box.w + pad * 2) * 100}%`,
        height: `${(box.h + pad) * 100}%`,
      }}
    />
  )
}
