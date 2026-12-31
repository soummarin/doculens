import { FileUp, LoaderCircle, Menu as MenuIcon, Upload } from 'lucide-react'
import { Suspense, useEffect, useRef, useState } from 'react'
import { Link, Outlet, useLocation, useMatch, useNavigate } from 'react-router-dom'
import { useDashboard, useSystemStatus } from '@/api/queries'
import { ButtonLink, IconButton } from '@/components/ui/Button'
import { LoadingRegion, Notice, Skeleton } from '@/components/ui/Feedback'
import { useUploads } from '@/features/upload/uploadContext'
import { useStored } from '@/hooks/useStored'
import { cx } from '@/lib/cx'
import { plural } from '@/lib/format'
import { SearchBox } from './SearchBox'
import { Sidebar } from './Sidebar'

export function Shell() {
  // The review workspace needs the width, so it remembers its own choice.
  const reviewing = useMatch('/review/:id') !== null
  const [general, setGeneral] = useStored('doculens.sidebar', false)
  const [review, setReview] = useStored('doculens.sidebar.review', true)
  const collapsed = reviewing ? review : general
  const [drawer, setDrawer] = useState(false)
  const { pathname } = useLocation()
  const main = useRef<HTMLElement>(null)
  const first = useRef(true)

  // Move focus with the page, so keyboard and screen reader users start at the new content.
  const section = pathname.split('/').slice(0, 3).join('/')
  useEffect(() => {
    if (first.current) {
      first.current = false
      return
    }
    main.current?.focus({ preventScroll: true })
    window.scrollTo(0, 0)
  }, [section])

  return (
    <div className="flex min-h-dvh">
      <a href="#main" className="sr-only z-[95] rounded-md bg-ink px-3 py-2 text-paper focus:not-sr-only focus:fixed focus:top-3 focus:left-3">
        Skip to content
      </a>

      <aside
        className={cx('sticky top-0 h-dvh shrink-0 border-r border-rule transition-[width] duration-150 max-lg:hidden', collapsed ? 'w-14' : 'w-56')}
      >
        <Sidebar collapsed={collapsed} onToggle={() => (reviewing ? setReview(!collapsed) : setGeneral(!collapsed))} />
      </aside>
      {drawer && <Drawer onClose={() => setDrawer(false)} />}

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar onMenu={() => setDrawer(true)} />
        <WorkerNotice />
        <main ref={main} id="main" tabIndex={-1} className="flex min-h-0 flex-1 flex-col focus-visible:outline-none">
          <Suspense fallback={<PageFallback />}>
            <Outlet />
          </Suspense>
        </main>
      </div>
      <DropAnywhere />
    </div>
  )
}

function PageFallback() {
  return (
    <LoadingRegion label="Loading page" className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-8">
      <Skeleton className="h-8 w-56" />
      <Skeleton className="mt-8 h-64 w-full" />
    </LoadingRegion>
  )
}

function Drawer({ onClose }: { onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => ref.current?.showModal(), [])
  return (
    // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-noninteractive-element-interactions
    <dialog
      ref={ref}
      aria-label="Menu"
      onClose={onClose}
      onClick={(event) => event.target === ref.current && onClose()}
      className="m-0 h-dvh max-h-none w-64 max-w-[85vw] animate-slide-in bg-paper shadow-float"
    >
      <Sidebar drawer collapsed={false} onToggle={onClose} onNavigate={onClose} />
    </dialog>
  )
}

function TopBar({ onMenu }: { onMenu: () => void }) {
  const working = useDashboard().data?.totals.in_progress ?? 0
  // These pages carry their own, larger upload action.
  const own = ['/', '/documents', '/upload'].includes(useLocation().pathname)
  return (
    <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center gap-2 border-b border-rule bg-paper px-3 sm:gap-4 sm:px-5">
      <IconButton icon={MenuIcon} label="Open menu" onClick={onMenu} className="lg:hidden" />
      <SearchBox className="w-full max-w-md min-w-0" />
      <div className="ml-auto flex shrink-0 items-center gap-3">
        <span role="status">
          {working > 0 && (
            <Link to="/documents?status=queued&status=processing" className="flex items-center gap-2 rounded-sm text-sm text-ink-2 hover:text-ink">
              <LoaderCircle aria-hidden className="size-3.5 animate-spin-slow" strokeWidth={2.2} />
              <span className="max-sm:sr-only">Processing {plural(working, 'document', 'documents')}</span>
            </Link>
          )}
        </span>
        {!own && (
          <ButtonLink to="/upload" icon={Upload} className="max-sm:px-2.5">
            <span className="max-sm:sr-only">Upload</span>
          </ButtonLink>
        )}
      </div>
    </header>
  )
}

/** Without the worker, uploads would wait for ever with no explanation. */
function WorkerNotice() {
  const { data } = useSystemStatus()
  if (!data || data.worker.status !== 'unavailable') return null
  return (
    <div className="px-4 pt-4 sm:px-8">
      <Notice
        tone="warning"
        title="Documents are not being processed"
        actions={
          <ButtonLink to="/settings/system" size="sm">
            System status
          </ButtonLink>
        }
      >
        {data.worker.detail ?? data.worker.summary}
      </Notice>
    </div>
  )
}

/** Files can be dropped on any page. They are listed for confirmation before anything is sent. */
function DropAnywhere() {
  const { add } = useUploads()
  const navigate = useNavigate()
  const [over, setOver] = useState(false)
  const depth = useRef(0)

  useEffect(() => {
    const hasFiles = (event: DragEvent) => event.dataTransfer?.types.includes('Files')
    const enter = (event: DragEvent) => {
      if (!hasFiles(event)) return
      depth.current += 1
      setOver(true)
    }
    const leave = (event: DragEvent) => {
      if (!hasFiles(event)) return
      depth.current = Math.max(0, depth.current - 1)
      if (depth.current === 0) setOver(false)
    }
    const allow = (event: DragEvent) => hasFiles(event) && event.preventDefault()
    const drop = (event: DragEvent) => {
      if (!hasFiles(event)) return
      event.preventDefault()
      depth.current = 0
      setOver(false)
      const files = [...(event.dataTransfer?.files ?? [])]
      if (files.length) {
        add(files)
        navigate('/upload')
      }
    }
    window.addEventListener('dragenter', enter)
    window.addEventListener('dragleave', leave)
    window.addEventListener('dragover', allow)
    window.addEventListener('drop', drop)
    return () => {
      window.removeEventListener('dragenter', enter)
      window.removeEventListener('dragleave', leave)
      window.removeEventListener('dragover', allow)
      window.removeEventListener('drop', drop)
    }
  }, [add, navigate])

  if (!over) return null
  return (
    <div className="pointer-events-none fixed inset-0 z-[70] flex items-center justify-center bg-paper/90 p-6">
      <div className="flex size-full flex-col items-center justify-center gap-3 rounded-lg border-2 border-dashed border-ember text-xl font-semibold">
        <FileUp aria-hidden className="size-8 text-ember" strokeWidth={1.5} />
        Drop to add these files
      </div>
    </div>
  )
}
