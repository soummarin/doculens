import { FileOutput } from 'lucide-react'
import { useState } from 'react'
import { useExport } from '@/api/queries'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { RadioRows } from '@/components/ui/Form'
import { useToast } from '@/components/ui/toastContext'
import { plural } from '@/lib/format'
import { FORMATS, LAYOUTS, type ExportFormat, type ExportLayout } from './exportChoices'

export function ExportDialog({ ids, onClose }: { ids: string[]; onClose: () => void }) {
  const [format, setFormat] = useState<ExportFormat>('xlsx')
  const [layout, setLayout] = useState<ExportLayout>('documents')
  const run = useExport()
  const toast = useToast()
  return (
    <Dialog
      open
      onClose={onClose}
      title={`Export ${plural(ids.length, 'approved record', 'approved records')}`}
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button
            variant="primary"
            icon={FileOutput}
            busy={run.isPending}
            onClick={() =>
              run.mutate(
                { document_ids: ids, format, layout },
                {
                  onSuccess: (name) => {
                    toast.success(`Exported ${name}`)
                    onClose()
                  },
                  onError: toast.error,
                },
              )
            }
          >
            Export
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-5 pt-1">
        <RadioRows legend="Format" name="format" value={format} onChange={setFormat} options={FORMATS} />
        {format === 'csv' && <RadioRows legend="Rows" name="layout" value={layout} onChange={setLayout} options={LAYOUTS} />}
      </div>
    </Dialog>
  )
}
