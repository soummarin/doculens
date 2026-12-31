import { ArrowLeft, ArrowRight, Check, Ellipsis, FileOutput, LoaderCircle, RotateCw, Save, Trash2, Undo2 } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useBlocker, useNavigate, useParams } from 'react-router-dom'
import { ApiError } from '@/api/client'
import { isInProgress, useApprove, useNextInQueue, useReject, useReopen, useReview, useSaveFields } from '@/api/queries'
import { Page } from '@/components/layout/Page'
import { Button, ButtonLink, IconButton } from '@/components/ui/Button'
import { ErrorState, LoadingRegion, Notice, Skeleton } from '@/components/ui/Feedback'
import { Menu } from '@/components/ui/Menu'
import { stageText, Status } from '@/components/ui/Status'
import { TabPanel, Tabs } from '@/components/ui/Tabs'
import { useToast } from '@/components/ui/toastContext'
import { DeleteDialog } from '@/features/documents/DeleteDialog'
import { ReprocessDialog } from '@/features/documents/ReprocessDialog'
import { ExportDialog } from '@/features/exports/ExportDialog'
import { ApproveAnywayDialog, LeaveDialog, RejectDialog } from '@/features/review/DecisionDialogs'
import { changesOf, type Draft, type Drafts } from '@/features/review/draft'
import { FieldRow, IssueList } from '@/features/review/FieldRow'
import { Attempts, DetailsPanel, HistoryPanel, TextPanel } from '@/features/review/InfoPanels'
import { Viewer, type Focus } from '@/features/review/Viewer'
import { useFormat, useTypeLabels } from '@/hooks/usePreferences'
import { useTitle } from '@/hooks/useTitle'
import { cx } from '@/lib/cx'
import { plural } from '@/lib/format'
import type { ReviewField, ReviewWorkspace } from '@/types/api'

export function ReviewWorkspacePage() {
  const { id = '' } = useParams()
  const { data, error, refetch } = useReview(id)
  if (error && !data) {
    const gone = error instanceof ApiError && error.status === 404
    return (
      <Page title={gone ? 'This document is no longer here' : 'Review'} intro={gone ? 'It may have been deleted.' : undefined}>
        {gone ? (
          <ButtonLink to="/documents">Browse documents</ButtonLink>
        ) : (
          <ErrorState error={error} title="The document could not be loaded" onRetry={() => void refetch()} />
        )}
      </Page>
    )
  }
  if (!data) return <Loading />
  // A new extraction result is a new form: nothing typed against the old one should survive.
  return <Workspace key={`${id}-${data.version}`} workspace={data} />
}

type Panel = 'fields' | 'text' | 'history' | 'details'
type Open = 'approve' | 'reject' | 'reprocess' | 'delete' | 'export'

function Workspace({ workspace }: { workspace: ReviewWorkspace }) {
  const { document, fields, issues } = workspace
  const { format } = useFormat()
  const typeLabel = useTypeLabels()
  const toast = useToast()
  const navigate = useNavigate()
  const { data: queue } = useNextInQueue(document.id)
  const [panel, setPanel] = useState<Panel>('fields')
  const [open, setOpen] = useState<Open | null>(null)
  const [drafts, setDrafts] = useState<Drafts>({})
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [focus, setFocus] = useState<Focus | null>(null)
  const [showing, setShowing] = useState<'document' | 'panel'>('panel')
  const save = useSaveFields(document.id)
  const approve = useApprove(document.id)
  const reject = useReject(document.id)
  const reopen = useReopen(document.id)
  useTitle(document.filename)

  const changes = useMemo(() => changesOf(fields, drafts, format), [fields, drafts, format])
  const dirty = changes.length > 0

  const blocker = useBlocker(({ currentLocation, nextLocation }) => dirty && currentLocation.pathname !== nextLocation.pathname)
  useEffect(() => {
    if (!dirty) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  const select = useCallback((field: string) => setFocus((current) => ({ field, at: (current?.at ?? 0) + 1 })), [])

  /** From the page or the problem list: bring the field into view and put the cursor in it. */
  const jumpTo = (field: string) => {
    setPanel('fields')
    setShowing('panel')
    select(field)
    requestAnimationFrame(() => {
      const row = window.document.getElementById(`field-${field}`)
      row?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
      row?.querySelector<HTMLElement>('input, textarea, select, button')?.focus({ preventScroll: true })
    })
  }

  const edit = (field: ReviewField, draft: Draft) => {
    setDrafts((current) => ({ ...current, [field.name]: draft }))
    setErrors(({ [field.name]: _, ...rest }) => rest)
  }

  const saveChanges = async () => {
    if (!dirty) return true
    try {
      await save.mutateAsync(changes)
      setDrafts({})
      setErrors({})
      toast.success(changes.length === 1 ? 'Saved 1 change' : `Saved ${changes.length} changes`)
      return true
    } catch (error) {
      if (error instanceof ApiError && error.code === 'invalid_fields') {
        const problems = error.details as Record<string, string>
        setErrors(problems)
        const first = Object.keys(problems)[0]
        if (first) jumpTo(first)
      } else toast.error(error)
      return false
    }
  }

  const finish = async (acknowledge: boolean, comments?: string) => {
    if (!(await saveChanges())) return
    try {
      await approve.mutateAsync({ acknowledge_issues: acknowledge, comments: comments || undefined })
      setOpen(null)
      toast.success('Approved', queue?.next_id ? { label: 'Review next', run: () => navigate(`/review/${queue.next_id}`) } : undefined)
    } catch (error) {
      if (error instanceof ApiError && error.code === 'unresolved_issues') setOpen('approve')
      else toast.error(error)
    }
  }

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 's') {
        event.preventDefault()
        if (workspace.can_edit) void saveChanges()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const busy = isInProgress(document.status)
  const groups = useMemo(() => {
    const map = new Map<string, ReviewField[]>()
    fields.forEach((field) => map.set(field.group, [...(map.get(field.group) ?? []), field]))
    return [...map]
  }, [fields])
  const hasPages = workspace.pages.length > 0

  return (
    <div className="flex h-[calc(100dvh-3.5rem)] min-h-[32rem] flex-col">
      <header className="flex min-h-14 shrink-0 items-center gap-3 border-b border-rule px-3 py-2 sm:px-5">
        <Link
          to="/review"
          aria-label="Back to the review list"
          className="-ml-1 flex size-8 shrink-0 items-center justify-center rounded-md text-ink-2 hover:bg-stone hover:text-ink"
        >
          <ArrowLeft aria-hidden className="size-4" />
        </Link>
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-lg leading-5 font-semibold">{document.filename}</h1>
          <p className="flex items-center gap-3 text-sm text-ink-2">
            {document.document_type && <span>{typeLabel(document.document_type)}</span>}
            <Status status={document.status} job={document.job} />
          </p>
        </div>
        {queue?.next_id && (
          <ButtonLink to={`/review/${queue.next_id}`} size="sm" variant="quiet" className="max-sm:hidden">
            {plural(queue.waiting, 'more', 'more')} waiting
            <ArrowRight aria-hidden className="size-4" />
          </ButtonLink>
        )}
        <Menu
          items={[
            { label: 'Process again', icon: RotateCw, onSelect: () => setOpen('reprocess'), disabled: busy || !workspace.file_available },
            ...(document.status === 'approved' ? [{ label: 'Export', icon: FileOutput, onSelect: () => setOpen('export') }] : []),
            { label: 'Delete', icon: Trash2, onSelect: () => setOpen('delete'), danger: true },
          ]}
          trigger={(props) => <IconButton icon={Ellipsis} label="More actions" {...props} />}
        />
      </header>

      {busy ? (
        <Working workspace={workspace} />
      ) : document.status === 'failed' ? (
        <Failed workspace={workspace} onRetry={() => setOpen('reprocess')} />
      ) : (
        <>
          <div role="group" aria-label="Show" className="grid grid-cols-2 border-b border-rule lg:hidden">
            {(['document', 'panel'] as const).map((side) => (
              <button
                key={side}
                type="button"
                aria-pressed={showing === side}
                onClick={() => setShowing(side)}
                className={cx('py-2 font-medium', showing === side ? 'bg-stone text-ink' : 'text-ink-2')}
              >
                {side === 'document' ? 'Document' : 'Information'}
              </button>
            ))}
          </div>
          <div className="grid min-h-0 flex-1 lg:grid-cols-[minmax(0,1fr)_minmax(26rem,34rem)]">
            <div className={cx('min-h-0 min-w-0', showing !== 'document' && 'max-lg:hidden')}>
              {hasPages && (
                <Viewer
                  documentId={document.id}
                  filename={document.filename}
                  pages={workspace.pages}
                  fields={fields}
                  focus={focus}
                  fileAvailable={workspace.file_available}
                  onSelect={jumpTo}
                />
              )}
            </div>
            <div className={cx('flex min-h-0 min-w-0 flex-col border-rule lg:border-l', showing !== 'panel' && 'max-lg:hidden')}>
              <Tabs
                label="Document information"
                value={panel}
                onChange={setPanel}
                className="shrink-0 px-5"
                tabs={[
                  { id: 'fields', label: 'Fields' },
                  { id: 'text', label: 'Text' },
                  { id: 'history', label: 'History' },
                  { id: 'details', label: 'Details' },
                ]}
              />
              <TabPanel key={panel} id={panel} className="scroll-slim min-h-0 flex-1 overflow-y-auto px-5">
                {panel === 'fields' && (
                  <form
                    aria-label="Extracted fields"
                    onSubmit={(event) => {
                      event.preventDefault()
                      void saveChanges()
                    }}
                    className="flex flex-col gap-6 pt-4 pb-6"
                  >
                    {(issues.length > 0 || workspace.warnings.length > 0) && (
                      <div className="flex flex-col gap-2">
                        <IssueList issues={issues} onSelect={jumpTo} />
                        {workspace.warnings.map((warning) => (
                          <Notice key={warning.code}>{warning.message}</Notice>
                        ))}
                      </div>
                    )}
                    {groups.map(([group, items]) => (
                      <fieldset key={group}>
                        <legend className="w-full border-b border-ink pb-1 text-lg font-semibold">{group}</legend>
                        <div className="flex flex-col pt-1.5">
                          {items.map((field) => (
                            <FieldRow
                              key={field.name}
                              field={field}
                              draft={drafts[field.name]}
                              issues={issues.filter((issue) => issue.field === field.name)}
                              error={errors[field.name]}
                              active={focus?.field === field.name}
                              readOnly={!workspace.can_edit}
                              onChange={(draft) => edit(field, draft)}
                              onFocus={() => focus?.field !== field.name && select(field.name)}
                            />
                          ))}
                        </div>
                      </fieldset>
                    ))}
                    {workspace.can_edit && (
                      <p className="text-sm text-ink-2">
                        <span aria-hidden className="text-ember">
                          *
                        </span>{' '}
                        Needed for a complete record
                      </p>
                    )}
                    <button type="submit" hidden />
                  </form>
                )}
                {panel === 'text' && <TextPanel id={document.id} />}
                {panel === 'history' && <HistoryPanel id={document.id} />}
                {panel === 'details' && <DetailsPanel workspace={workspace} />}
              </TabPanel>
              <footer className="flex shrink-0 flex-wrap items-center gap-2 border-t border-rule bg-surface px-5 py-3">
                {workspace.can_edit ? (
                  <>
                    <p role="status" className="mr-auto text-sm text-ink-2">
                      {dirty && plural(changes.length, 'unsaved change', 'unsaved changes')}
                    </p>
                    <Button onClick={() => setOpen('reject')} disabled={dirty}>
                      Reject
                    </Button>
                    <Button
                      icon={Save}
                      onClick={() => void saveChanges()}
                      disabled={!dirty}
                      busy={save.isPending}
                      title="Save changes (⌘S or Ctrl+S)"
                    >
                      Save
                    </Button>
                    <Button variant="approve" icon={Check} onClick={() => void finish(false)} busy={approve.isPending}>
                      {dirty ? 'Save and approve' : 'Approve'}
                    </Button>
                  </>
                ) : (
                  <Decided
                    workspace={workspace}
                    nextId={queue?.next_id}
                    reopening={reopen.isPending}
                    onReopen={() => reopen.mutate(undefined, { onSuccess: () => toast.success('Reopened'), onError: toast.error })}
                    onExport={() => setOpen('export')}
                  />
                )}
              </footer>
            </div>
          </div>
        </>
      )}

      {open === 'approve' && (
        <ApproveAnywayDialog
          issues={issues.filter((issue) => issue.severity === 'error')}
          busy={approve.isPending}
          onClose={() => setOpen(null)}
          onApprove={(comments) => void finish(true, comments)}
        />
      )}
      {open === 'reject' && (
        <RejectDialog
          busy={reject.isPending}
          onClose={() => setOpen(null)}
          onReject={(comments) =>
            reject.mutate(comments, {
              onSuccess: () => {
                setOpen(null)
                toast.success('Rejected')
              },
              onError: toast.error,
            })
          }
        />
      )}
      {open === 'reprocess' && (
        <ReprocessDialog
          documents={[document]}
          corrected={fields.some((field) => field.is_corrected)}
          onClose={() => setOpen(null)}
          onStarted={() => setDrafts({})}
        />
      )}
      {open === 'delete' && (
        <DeleteDialog documents={[document]} onClose={() => setOpen(null)} onDeleted={() => navigate('/documents', { replace: true })} />
      )}
      {open === 'export' && <ExportDialog ids={[document.id]} onClose={() => setOpen(null)} />}
      {blocker.state === 'blocked' && <LeaveDialog onStay={() => blocker.reset()} onLeave={() => blocker.proceed()} />}
    </div>
  )
}

function Decided({
  workspace,
  nextId,
  reopening,
  onReopen,
  onExport,
}: {
  workspace: ReviewWorkspace
  nextId?: string | null
  reopening: boolean
  onReopen: () => void
  onExport: () => void
}) {
  const format = useFormat()
  const { decision, document } = workspace
  const approved = document.status === 'approved'
  return (
    <>
      <div className="mr-auto min-w-0 basis-40 text-sm">
        <p className="font-medium">
          {approved ? 'Approved' : 'Rejected'}
          {decision?.reviewer && ` by ${decision.reviewer}`}
        </p>
        <p className="line-clamp-2 text-ink-2" title={decision?.comments ?? undefined}>
          {decision?.comments || (decision && format.dateTime(decision.updated_at))}
        </p>
      </div>
      <Button icon={Undo2} busy={reopening} onClick={onReopen}>
        Reopen
      </Button>
      {approved && (
        <Button icon={FileOutput} variant={nextId ? 'secondary' : 'primary'} onClick={onExport}>
          Export
        </Button>
      )}
      {nextId && (
        <ButtonLink to={`/review/${nextId}`} variant="primary">
          Review next
        </ButtonLink>
      )}
    </>
  )
}

function Working({ workspace }: { workspace: ReviewWorkspace }) {
  const { job } = workspace.document
  const share = job?.pages_total && job.stage === 'reading' ? job.pages_done / job.pages_total : null
  return (
    <div role="status" className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center gap-1 px-6 pb-24">
      <LoaderCircle aria-hidden className="mb-3 size-6 animate-spin-slow text-ember" strokeWidth={1.75} />
      <h2 className="text-xl font-semibold">{stageText(job) ?? 'Waiting to start'}</h2>
      <p className="text-ink-2">This page updates by itself. You can also carry on with something else.</p>
      {share !== null && (
        <div aria-hidden className="mt-4 h-1 rounded-full bg-stone-deep">
          <div className="h-full rounded-full bg-ember transition-[width] duration-300" style={{ width: `${share * 100}%` }} />
        </div>
      )}
    </div>
  )
}

function Failed({ workspace, onRetry }: { workspace: ReviewWorkspace; onRetry: () => void }) {
  return (
    <div className="scroll-slim mx-auto w-full max-w-2xl flex-1 overflow-y-auto px-5 py-12">
      <h2 className="text-xl font-semibold">This document could not be processed</h2>
      <p className="mt-1 mb-5 max-w-prose text-ink-2">{workspace.document.error_message ?? 'The reason was not recorded.'}</p>
      <div className="mb-10 flex flex-wrap gap-2">
        <Button variant="primary" icon={RotateCw} onClick={onRetry} disabled={!workspace.file_available}>
          Process again
        </Button>
        <ButtonLink to="/documents">Back to documents</ButtonLink>
      </div>
      <Attempts attempts={workspace.attempts} />
    </div>
  )
}

function Loading() {
  return (
    <LoadingRegion label="Loading document" className="grid h-[calc(100dvh-3.5rem)] lg:grid-cols-[minmax(0,1fr)_minmax(26rem,34rem)]">
      <div className="flex justify-center bg-stone p-6 max-lg:hidden">
        <div className="aspect-[1/1.414] h-full max-w-full bg-surface shadow-page" />
      </div>
      <div className="flex flex-col gap-5 border-l border-rule p-5">
        {Array.from({ length: 7 }, (_, row) => (
          <div key={row}>
            <Skeleton className="mb-1.5 h-4 w-28" />
            <Skeleton className="h-9" />
          </div>
        ))}
      </div>
    </LoadingRegion>
  )
}
