import { FilePlus2 } from 'lucide-react'
import { useRef } from 'react'
import { cx } from '@/lib/cx'
import { ACCEPT } from './uploadContext'

/** Opens the file picker. Dropping is handled for the whole window, so it works here too. */
export function DropZone({ onFiles, limitMb, compact = false }: { onFiles: (files: File[]) => void; limitMb?: number; compact?: boolean }) {
  const input = useRef<HTMLInputElement>(null)
  return (
    <div>
      <button
        type="button"
        onClick={() => input.current?.click()}
        className={cx(
          'group flex w-full items-center gap-5 rounded-lg border border-dashed border-ink-3 bg-surface transition-colors hover:border-ember hover:bg-ember-soft/30',
          compact ? 'px-4 py-3.5 text-left' : 'flex-col justify-center px-6 py-16 text-center',
        )}
      >
        <FilePlus2 aria-hidden className={cx('shrink-0 text-ember', compact ? 'size-5' : 'size-8')} strokeWidth={1.4} />
        <span>
          <span className={cx('block font-semibold', compact ? 'text-base' : 'text-xl tracking-[-0.01em]')}>
            {compact ? 'Add more files' : 'Drop files here, or choose them'}
          </span>
          <span className="mt-0.5 block text-ink-2">PDF, PNG, JPG or TIFF{limitMb ? `, up to ${limitMb} MB each` : ''}</span>
        </span>
      </button>
      <input
        ref={input}
        type="file"
        multiple
        accept={ACCEPT}
        aria-label="Choose files"
        tabIndex={-1}
        className="sr-only"
        onChange={(event) => {
          onFiles([...(event.target.files ?? [])])
          event.target.value = ''
        }}
      />
    </div>
  )
}
