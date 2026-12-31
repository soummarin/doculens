import { useId, type ReactNode } from 'react'
import type { ControlProps } from '@/components/ui/Form'

/** Name and explanation on the left, control on the right. */
export function SettingRow({
  label,
  description,
  error,
  children,
}: {
  label: string
  description?: ReactNode
  error?: string
  children: (props: ControlProps) => ReactNode
}) {
  const id = useId()
  return (
    <div className="grid gap-x-10 gap-y-2 border-b border-rule py-4 sm:grid-cols-[minmax(0,1fr)_17rem]">
      <div>
        <label htmlFor={id} className="font-medium">
          {label}
        </label>
        {description && (
          <p id={`${id}-note`} className="mt-0.5 max-w-prose text-sm text-ink-2">
            {description}
          </p>
        )}
      </div>
      <div>
        {children({
          id,
          'aria-describedby': error ? `${id}-error` : description ? `${id}-note` : undefined,
          'aria-invalid': error ? true : undefined,
        })}
        {error && (
          <p id={`${id}-error`} role="alert" className="mt-1.5 text-sm text-crimson">
            {error}
          </p>
        )}
      </div>
    </div>
  )
}
