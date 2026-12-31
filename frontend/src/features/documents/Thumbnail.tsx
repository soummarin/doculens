import { FileText } from 'lucide-react'
import { useState } from 'react'
import { pageImage } from '@/api/client'
import type { DocumentSummary } from '@/types/api'

/** The first page, once it has been read. Until then, a plain sheet. */
export function Thumbnail({ document, onOpen }: { document: DocumentSummary; onOpen?: () => void }) {
  const [broken, setBroken] = useState(false)
  const ready = Boolean(document.page_count) && !broken && ['needs_review', 'approved', 'rejected', 'failed'].includes(document.status)
  const image = ready ? (
    <img src={pageImage(document.id, 1, 120)} alt="" loading="lazy" onError={() => setBroken(true)} className="size-full object-cover object-top" />
  ) : (
    <FileText aria-hidden className="size-4 text-ink-3" strokeWidth={1.5} />
  )
  // On a phone the name needs the room. The preview stays in the row's menu.
  const frame = 'max-[30rem]:hidden relative z-10 flex h-11 w-8.5 shrink-0 items-center justify-center overflow-hidden bg-white shadow-page'
  if (!onOpen || !ready) return <span className={frame}>{image}</span>
  return (
    <button
      type="button"
      onClick={onOpen}
      aria-label={`Preview ${document.filename}`}
      className={`${frame} transition-shadow hover:outline-2 hover:outline-ember`}
    >
      {image}
    </button>
  )
}
