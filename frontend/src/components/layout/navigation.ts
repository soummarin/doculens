import { ChartNoAxesColumn, FileOutput, Files, LayoutList, ScanSearch, Settings2, type LucideIcon } from 'lucide-react'

export interface NavItem {
  to: string
  label: string
  icon: LucideIcon
  end?: boolean
}

export const NAVIGATION: NavItem[] = [
  { to: '/', label: 'Overview', icon: LayoutList, end: true },
  { to: '/documents', label: 'Documents', icon: Files },
  { to: '/review', label: 'Review', icon: ScanSearch },
  { to: '/analytics', label: 'Analytics', icon: ChartNoAxesColumn },
  { to: '/exports', label: 'Exports', icon: FileOutput },
  { to: '/settings', label: 'Settings', icon: Settings2 },
]
