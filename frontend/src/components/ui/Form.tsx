import { useId, type InputHTMLAttributes, type ReactNode } from 'react'
import { cx } from '@/lib/cx'

export interface ControlProps {
  id: string
  'aria-describedby'?: string
  'aria-invalid'?: true
}

export function FormField({
  label,
  hint,
  error,
  children,
  className,
}: {
  label: string
  hint?: ReactNode
  error?: string | null
  children: (props: ControlProps) => ReactNode
  className?: string
}) {
  const id = useId()
  const note = error ? `${id}-error` : hint ? `${id}-hint` : undefined
  return (
    <div className={cx('flex flex-col gap-1.5', className)}>
      <label htmlFor={id} className="font-medium">
        {label}
      </label>
      {children({ id, 'aria-describedby': note, 'aria-invalid': error ? true : undefined })}
      {error ? (
        <p id={note} role="alert" className="text-sm text-crimson">
          {error}
        </p>
      ) : (
        hint && (
          <p id={note} className="text-sm text-ink-2">
            {hint}
          </p>
        )
      )}
    </div>
  )
}

export function Checkbox({
  indeterminate = false,
  className,
  ...rest
}: { indeterminate?: boolean } & Omit<InputHTMLAttributes<HTMLInputElement>, 'type'>) {
  return (
    <input
      type="checkbox"
      ref={(node) => {
        if (node) node.indeterminate = indeterminate
      }}
      className={cx('check', className)}
      {...rest}
    />
  )
}

/** Radio options laid out as full-width rows with a short explanation. */
export function RadioRows<T extends string>({
  legend,
  name,
  value,
  onChange,
  options,
}: {
  legend: string
  name: string
  value: T
  onChange: (value: T) => void
  options: { value: T; label: string; description?: string }[]
}) {
  return (
    <fieldset>
      <legend className="mb-1.5 font-medium">{legend}</legend>
      <div className="divide-y divide-rule rounded-md border border-rule-strong bg-surface">
        {options.map((option) => (
          <label key={option.value} className="flex items-start gap-3 px-3 py-2.5 transition-colors hover:bg-stone/40">
            <input
              type="radio"
              name={name}
              value={option.value}
              checked={value === option.value}
              onChange={() => onChange(option.value)}
              className="check mt-0.5"
            />
            <span>
              <span className="block font-medium">{option.label}</span>
              {option.description && <span className="block text-sm text-ink-2">{option.description}</span>}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}
