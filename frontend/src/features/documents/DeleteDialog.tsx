import { useDeleteDocuments } from '@/api/queries'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { useToast } from '@/components/ui/toastContext'
import { plural } from '@/lib/format'

export function DeleteDialog({
  documents,
  onClose,
  onDeleted,
}: {
  documents: { id: string; filename: string }[]
  onClose: () => void
  onDeleted?: () => void
}) {
  const remove = useDeleteDocuments()
  const toast = useToast()
  const one = documents.length === 1 ? documents[0] : undefined
  const confirm = () =>
    remove.mutate(
      documents.map((document) => document.id),
      {
        onSuccess: ({ deleted }) => {
          toast.success(`Deleted ${plural(deleted, 'document', 'documents')}`)
          onDeleted?.()
          onClose()
        },
        onError: toast.error,
      },
    )
  return (
    <Dialog
      open
      onClose={onClose}
      title={one ? 'Delete this document?' : `Delete ${documents.length} documents?`}
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="danger" onClick={confirm} busy={remove.isPending}>
            {one ? 'Delete document' : `Delete ${documents.length} documents`}
          </Button>
        </>
      }
    >
      <p className="break-words text-ink-2">
        {one ? <span className="font-medium text-ink">{one.filename}</span> : 'The selected documents'}, with the original {one ? 'file' : 'files'},
        page images, extracted fields and corrections, will be removed from this computer. This cannot be undone.
      </p>
    </Dialog>
  )
}
