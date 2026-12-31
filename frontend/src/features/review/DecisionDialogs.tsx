import { useState } from 'react'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { FormField } from '@/components/ui/Form'
import type { Issue } from '@/types/api'

/** Approving with problems open is allowed, but only knowingly. The problems are kept in the history. */
export function ApproveAnywayDialog({
  issues,
  busy,
  onClose,
  onApprove,
}: {
  issues: Issue[]
  busy: boolean
  onClose: () => void
  onApprove: (comments: string) => void
}) {
  const [comments, setComments] = useState('')
  return (
    <Dialog
      open
      onClose={onClose}
      title="Approve with problems open?"
      description="These have not been fixed. They will be recorded with your approval."
      footer={
        <>
          <Button onClick={onClose}>Keep reviewing</Button>
          <Button variant="approve" busy={busy} onClick={() => onApprove(comments)}>
            Approve anyway
          </Button>
        </>
      }
    >
      <ul className="mb-4 list-disc pl-5">
        {issues.map((issue) => (
          <li key={issue.code + issue.message}>{issue.message}</li>
        ))}
      </ul>
      <FormField label="Note (optional)">
        {(props) => (
          <textarea {...props} rows={2} maxLength={2000} className="control" value={comments} onChange={(event) => setComments(event.target.value)} />
        )}
      </FormField>
    </Dialog>
  )
}

export function RejectDialog({ busy, onClose, onReject }: { busy: boolean; onClose: () => void; onReject: (comments: string) => void }) {
  const [comments, setComments] = useState('')
  const [tried, setTried] = useState(false)
  const empty = !comments.trim()
  return (
    <Dialog
      open
      onClose={onClose}
      title="Reject this document?"
      description="Rejected documents cannot be exported. You can reopen the review later."
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="danger" busy={busy} onClick={() => (empty ? setTried(true) : onReject(comments))}>
            Reject document
          </Button>
        </>
      }
    >
      <FormField label="Reason" error={tried && empty ? 'Write a short reason, so others know what was wrong.' : null}>
        {(props) => (
          <textarea
            {...props}
            rows={3}
            maxLength={2000}
            className="control"
            placeholder="For example: duplicate of an invoice already paid"
            value={comments}
            onChange={(event) => setComments(event.target.value)}
          />
        )}
      </FormField>
    </Dialog>
  )
}

export function LeaveDialog({ onStay, onLeave }: { onStay: () => void; onLeave: () => void }) {
  return (
    <Dialog
      open
      onClose={onStay}
      title="Leave without saving?"
      footer={
        <>
          <Button onClick={onStay}>Keep editing</Button>
          <Button variant="danger" onClick={onLeave}>
            Discard changes
          </Button>
        </>
      }
    >
      <p className="text-ink-2">Your changes to this document have not been saved.</p>
    </Dialog>
  )
}
