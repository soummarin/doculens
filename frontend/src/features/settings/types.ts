import type { Preferences, SettingsResponse } from '@/types/api'

export interface SectionProps {
  draft: Preferences
  set: (change: Partial<Preferences>) => void
  errors: Record<string, string>
  limits: Pick<SettingsResponse, 'max_upload_mb_ceiling' | 'max_pages_ceiling'>
}
