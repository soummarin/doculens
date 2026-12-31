import { useState } from 'react'
import { NavLink, useParams } from 'react-router-dom'
import { ApiError } from '@/api/client'
import { useSaveSettings, useSettings } from '@/api/queries'
import { Page } from '@/components/layout/Page'
import { Button } from '@/components/ui/Button'
import { ErrorState, LoadingRegion, Skeleton } from '@/components/ui/Feedback'
import { useToast } from '@/components/ui/toastContext'
import { GeneralSettings } from '@/features/settings/GeneralSettings'
import { PrivacySettings } from '@/features/settings/PrivacySettings'
import { ProcessingSettings } from '@/features/settings/ProcessingSettings'
import { SystemStatusPanel } from '@/features/settings/SystemStatusPanel'
import { cx } from '@/lib/cx'
import type { Preferences, SettingsResponse } from '@/types/api'
import { NotFoundPage } from './NotFoundPage'

const SECTIONS = [
  { id: 'general', label: 'General' },
  { id: 'processing', label: 'Processing' },
  { id: 'privacy', label: 'Privacy' },
  { id: 'system', label: 'System status' },
]

export function SettingsPage() {
  const { section = 'general' } = useParams()
  const { data, error, refetch } = useSettings()
  const current = SECTIONS.find((item) => item.id === section)
  if (!current) return <NotFoundPage />

  return (
    <Page title="Settings" documentTitle={`${current.label}, Settings`}>
      <div className="grid gap-x-14 gap-y-6 lg:grid-cols-[11rem_minmax(0,48rem)]">
        <nav aria-label="Settings" className="max-lg:-mx-4 max-lg:overflow-x-auto max-lg:border-b max-lg:border-rule max-lg:px-4">
          <ul className="flex gap-5 lg:sticky lg:top-20 lg:flex-col lg:gap-0.5">
            {SECTIONS.map((item) => (
              <li key={item.id}>
                <NavLink
                  to={`/settings/${item.id}`}
                  className={({ isActive }) =>
                    cx(
                      'block font-medium whitespace-nowrap transition-colors max-lg:-mb-px max-lg:border-b-2 max-lg:py-2 lg:border-l-2 lg:py-1.5 lg:pl-3',
                      isActive ? 'border-ember text-ink' : 'border-transparent text-ink-2 hover:text-ink',
                    )
                  }
                >
                  {item.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="min-w-0">
          {section === 'system' ? (
            <SystemStatusPanel />
          ) : error && !data ? (
            <ErrorState error={error} title="Settings could not be loaded" onRetry={() => void refetch()} />
          ) : !data ? (
            <LoadingRegion label="Loading settings" className="flex flex-col gap-4">
              {Array.from({ length: 5 }, (_, row) => (
                <Skeleton key={row} className="h-14" />
              ))}
            </LoadingRegion>
          ) : (
            <SettingsForm section={section} data={data} />
          )}
        </div>
      </div>
    </Page>
  )
}

/** One draft for all sections, so moving between them does not lose an edit. */
function SettingsForm({ section, data }: { section: string; data: SettingsResponse }) {
  const [changes, setChanges] = useState<Partial<Preferences>>({})
  const [errors, setErrors] = useState<Record<string, string>>({})
  const save = useSaveSettings()
  const toast = useToast()
  const draft = { ...data.preferences, ...changes }
  const dirty = Object.entries(changes).some(([key, value]) => JSON.stringify(value) !== JSON.stringify(data.preferences[key as keyof Preferences]))
  const set = (change: Partial<Preferences>) => {
    setChanges((current) => ({ ...current, ...change }))
    setErrors((current) => Object.fromEntries(Object.entries(current).filter(([key]) => !(key in change))))
  }
  const props = { draft, set, errors, limits: data }

  return (
    <form
      noValidate
      onSubmit={(event) => {
        event.preventDefault()
        save.mutate(draft, {
          onSuccess: () => {
            setChanges({})
            setErrors({})
            toast.success('Settings saved')
          },
          onError: (error) => {
            const problems = fieldErrors(error)
            setErrors(problems)
            toast.error(Object.keys(problems).length ? 'Some settings need a different value' : error)
          },
        })
      }}
    >
      {section === 'general' && <GeneralSettings {...props} />}
      {section === 'processing' && <ProcessingSettings {...props} />}
      {section === 'privacy' && <PrivacySettings {...props} savedName={data.preferences.workspace_name} />}
      {(dirty || save.isPending) && (
        <div className="sticky bottom-4 z-10 mt-8 flex animate-pop items-center justify-end gap-2 rounded-md border border-rule-strong bg-surface px-3.5 py-2.5 shadow-float">
          <p role="status" className="mr-auto text-ink-2">
            Changes not saved
          </p>
          <Button
            onClick={() => {
              setChanges({})
              setErrors({})
            }}
          >
            Discard
          </Button>
          <Button type="submit" variant="primary" busy={save.isPending}>
            Save changes
          </Button>
        </div>
      )}
    </form>
  )
}

function fieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || !Array.isArray(error.details)) return {}
  const entries = (error.details as { field?: string; message?: string }[]).filter((item) => item.field && item.message)
  return Object.fromEntries(entries.map((item) => [item.field!.split('.').pop()!, item.message!]))
}
