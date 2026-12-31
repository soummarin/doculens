import { ChevronLeft, ChevronRight, Download } from 'lucide-react'
import { useState } from 'react'
import { API, pageImage } from '@/api/client'
import { Button, ButtonLink, IconButton } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { useTypeLabels } from '@/hooks/usePreferences'
import { formatBytes, kindLabel, plural } from '@/lib/format'
import type { DocumentSummary } from '@/types/api'

export function PreviewDialog({ document, onClose }: { document: DocumentSummary; onClose: () => void }) {
  const [page, setPage] = useState(1)
  const [failed, setFailed] = useState(false)
  const typeLabel = useTypeLabels()
  const pages = document.page_count ?? 1
  const turn = (next: number) => {
    setFailed(false)
    setPage(next)
  }
  return (
    <Dialog
      open
      size="lg"
      onClose={onClose}
      title={document.filename}
      description={`${typeLabel(document.document_type)}, ${plural(pages, 'page', 'pages')}, ${kindLabel(document.mime_type)}, ${formatBytes(document.file_size)}`}
      footer={
        <>
          <Button icon={Download} onClick={() => window.location.assign(`${API}/documents/${document.id}/file`)}>
            Download original
          </Button>
          <ButtonLink to={`/review/${document.id}`} variant="primary">
            Open
          </ButtonLink>
        </>
      }
    >
      <div className="flex min-h-72 justify-center bg-stone p-4">
        {failed ? (
          <p className="self-center text-ink-2">This page has no preview. Download the original to see it.</p>
        ) : (
          <img
            key={page}
            src={pageImage(document.id, page, 1100)}
            alt={`Page ${page} of ${document.filename}`}
            onError={() => setFailed(true)}
            className="max-h-[62dvh] bg-white object-contain shadow-page"
          />
        )}
      </div>
      {pages > 1 && (
        <div className="mt-3 flex items-center justify-center gap-2">
          <IconButton icon={ChevronLeft} label="Previous page" disabled={page === 1} onClick={() => turn(page - 1)} />
          <span className="figures text-sm text-ink-2">
            Page {page} of {pages}
          </span>
          <IconButton icon={ChevronRight} label="Next page" disabled={page === pages} onClick={() => turn(page + 1)} />
        </div>
      )}
    </Dialog>
  )
}
